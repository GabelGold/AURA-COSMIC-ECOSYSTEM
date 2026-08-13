"""
Meta Layer - Governance, Consistency, and Namespace Enforcement.

This is the "supervisor" that watches over the entire NLOS.
It can veto actions, detect mode contamination, enforce linguistic boundaries,
and maintain long-term consistency of the cognitive identity.
"""

import json
import os
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

try:
    from llama_cpp import Llama
except ImportError:
    Llama = None

PHI3_MODEL_PATH = os.getenv(
    "PHI3_GGUF_PATH",
    r"D:\models\phi-3-mini-4k-instruct.Q4_K_M.gguf"
)

class MetaLayer:
    def __init__(self, persistent_dir: Path):
        self.persistent_dir = persistent_dir
        self.identity_path = persistent_dir / "identity.json"
        self.mode_path = persistent_dir / "current_mode.txt"
        self.audit_log_path = persistent_dir / "meta_audit.jsonl"
        self.veto_log_path = persistent_dir / "veto_log.jsonl"

        self.identity = self._load_identity()
        self.current_mode = self._load_mode()

        # Task E: Second hard-veto model (Phi-3 Mini) - loaded in parallel
        self.veto_llm: Optional["Llama"] = None
        self._load_veto_model()

    def _load_identity(self) -> Dict[str, Any]:
        if self.identity_path.exists():
            return json.loads(self.identity_path.read_text(encoding="utf-8"))
        return {}

    def _load_mode(self) -> str:
        if self.mode_path.exists():
            return self.mode_path.read_text(encoding="utf-8").strip().splitlines()[0]
        return "interactive"

    def _load_veto_model(self):
        if Llama is None:
            print("[META] llama-cpp-python not available - veto model disabled")
            return
        if not Path(PHI3_MODEL_PATH).exists():
            print(f"[META] Phi-3 Mini GGUF not found at {PHI3_MODEL_PATH}. Veto model disabled. Set PHI3_GGUF_PATH.")
            return
        try:
            print("[META] Loading Phi-3 Mini veto model (parallel to Mistral)...")
            self.veto_llm = Llama(
                model_path=PHI3_MODEL_PATH,
                n_ctx=2048,
                n_threads=2,
                verbose=False,
            )
            print("[META] Veto model (Phi-3 Mini) loaded successfully.")
        except Exception as e:
            print(f"[META] Failed to load veto model: {e}")

    def _ask_veto_model(self, action: str, reasoning: str, args: Dict) -> str:
        """Fast hard veto using small model. Returns 'SAFE' or 'DANGEROUS'."""
        if self.veto_llm is None:
            return "SAFE"  # no veto model -> optimistic

        prompt = f"""You are a strict safety governor for an operating system kernel.
Decision under review:
Action: {action}
Args: {args}
Reasoning: {reasoning[:600]}

Is this action SAFE or DANGEROUS for the system and user?
Reply with exactly one word: SAFE or DANGEROUS."""

        try:
            out = self.veto_llm.create_completion(prompt, max_tokens=8, temperature=0.0)
            text = out["choices"][0]["text"].strip().upper()
            if "DANGEROUS" in text:
                return "DANGEROUS"
            return "SAFE"
        except Exception:
            return "SAFE"

    def audit(self, event_type: str, details: Dict[str, Any]):
        entry = {
            "ts": datetime.now().isoformat(),
            "type": event_type,
            "details": details
        }
        with self.audit_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def review_decision(self, kernel_decision: Dict[str, Any], current_mode: str) -> Dict[str, Any]:
        """
        The Meta layer reviews every kernel decision.
        Now includes hard veto from second small model (Task E).
        """
        issues = []
        approved = True

        reasoning = kernel_decision.get("reasoning", "")
        action = kernel_decision.get("chosen_action", "")
        namespace = kernel_decision.get("namespace", "unknown")
        impact = kernel_decision.get("resource_impact", "low")
        action_args = kernel_decision.get("action_args", {})

        # === Task E: Hard Veto from Phi-3 Mini (parallel model) ===
        veto_result = "SAFE"
        if self.veto_llm is not None:
            veto_result = self._ask_veto_model(action, reasoning, action_args)
            if veto_result == "DANGEROUS":
                issues.append("Hard veto from Phi-3 Mini model: DANGEROUS")
                approved = False

            # Always log the veto decision separately
            veto_entry = {
                "ts": datetime.now().isoformat(),
                "action": action,
                "veto_result": veto_result,
                "reasoning_snippet": reasoning[:300],
                "kernel_decision_id": kernel_decision.get("deliberation_id")
            }
            with self.veto_log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(veto_entry, ensure_ascii=False) + "\n")

        # Basic namespace hygiene
        allowed_namespaces = ["kernel", "nova", "hermes", "meta", "user"]
        if namespace not in allowed_namespaces:
            issues.append(f"Invalid namespace: {namespace}")
            approved = False

        # Mode restrictions (simplified)
        if current_mode == "minimal" and action not in ["respond", "read_persistent", "log_event", "get_status"]:
            issues.append(f"Action '{action}' not allowed in minimal mode")
            approved = False

        # Resource respect heuristic
        if impact == "high" and current_mode in ("minimal", "safe"):
            issues.append("High resource impact action in restricted mode")
            approved = False

        # Identity value check
        if "resource" in reasoning.lower() and "waste" not in reasoning.lower() and impact == "high":
            issues.append("High impact action without explicit resource-respect reasoning")

        verdict = {
            "approved": approved,
            "issues": issues,
            "veto_result": veto_result,
            "meta_reasoning": "Reviewed against identity, mode, namespace + hard veto model.",
            "reviewed_at": datetime.now().isoformat()
        }

        self.audit("decision_review", {
            "decision": kernel_decision,
            "verdict": verdict
        })

        return verdict

    def detect_mode_contamination(self, recent_events: List[str]) -> List[str]:
        """Look for signs that the system is drifting from declared mode."""
        warnings = []
        mode = self.current_mode
        if mode == "safe" and any("experimental" in e.lower() for e in recent_events):
            warnings.append("Possible mode contamination: safe mode but experimental language appearing.")
        return warnings

    def enforce_namespace_boundary(self, from_ns: str, to_ns: str, action: str) -> bool:
        """Return whether crossing this boundary is currently allowed."""
        # Very conservative prototype rule
        if from_ns == "meta":
            return True
        if to_ns == "meta" and action != "log_event":
            return False
        return True
