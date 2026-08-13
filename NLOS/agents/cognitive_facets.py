"""
Cognitive Facets for the Natural Language OS.

In the full vision (AgentOS / TopoClaw), agents are not separate programs —
they are specialized cognitive resources/facets that live inside the kernel's reasoning.

Nova = Cognitive Resource Manager (attention budget, memory pressure, energy model, facet lifecycle)
Hermes = Inter-facet Communication Bus

In this prototype we simulate their participation by injecting structured "facet thoughts"
into the working context before/after kernel deliberation, and by giving them dedicated primitives.
"""

from typing import Dict, Any
import psutil
import os

class CognitiveFacet:
    def __init__(self, name: str, role: str, capabilities: list[str]):
        self.name = name
        self.role = role
        self.capabilities = capabilities

    def think(self, context_snapshot: str, current_pressure: Dict[str, Any]) -> str:
        """Produce a short 'internal voice' contribution from this facet."""
        return f"[{self.name}] As {self.role}, considering: {context_snapshot[:200]}... Current pressure: {current_pressure}"

# Pre-defined facets for the first version
NOVA = CognitiveFacet(
    "Nova",
    "Cognitive Resource Manager",
    ["memory_management", "attention_budget", "facet_lifecycle", "energy_modeling"]
)

HERMES = CognitiveFacet(
    "Hermes",
    "Inter-Agent Communication Bus",
    ["message_routing", "namespace_translation", "cross_facet_coordination"]
)

def get_facet(name: str) -> CognitiveFacet:
    if name.lower() == "nova":
        return NOVA
    if name.lower() == "hermes":
        return HERMES
    return CognitiveFacet(name, "Generic Facet", [])

# ===================== Task D: Full Nova pre-deliberation resource check =====================
def _get_ram_mb() -> float:
    try:
        vm = psutil.virtual_memory()
        return vm.available / (1024 * 1024)
    except Exception:
        return 2048.0  # optimistic fallback

def _get_cpu_percent() -> float:
    try:
        return psutil.cpu_percent(interval=0.1)
    except Exception:
        return 10.0

class NovaResourceManager(CognitiveFacet):
    def pre_deliberation_check(self, memory, primitives) -> Dict[str, Any]:
        """Called BEFORE every kernel deliberate(). Returns verdict."""
        ram_free_mb = _get_ram_mb()
        cpu = _get_cpu_percent()
        token_ratio = memory.get_context_usage_ratio() if hasattr(memory, "get_context_usage_ratio") else 0.5
        approx_tokens = getattr(memory, "current_tokens_approx", 2000)

        # Hard limit as specified
        if ram_free_mb < 512:
            return {
                "verdict": "BLOCK",
                "reason": f"RAM critically low: {ram_free_mb:.0f} MB free",
                "recommendation": "Free memory first (close other processes or trigger offload).",
                "ram_free_mb": ram_free_mb,
                "cpu": cpu,
                "token_ratio": token_ratio
            }

        # Attention budget / token pressure
        if token_ratio > 0.90:
            return {
                "verdict": "WARN",
                "reason": f"Attention budget nearly exhausted ({token_ratio:.0%})",
                "recommendation": "Strongly recommend /offload or concise responses.",
                "ram_free_mb": ram_free_mb,
                "cpu": cpu
            }

        return {
            "verdict": "OK",
            "ram_free_mb": round(ram_free_mb, 1),
            "cpu_percent": cpu,
            "token_ratio": round(token_ratio, 3),
            "approx_tokens": approx_tokens
        }

# Replace the module-level NOVA with the enhanced one
NOVA = NovaResourceManager(
    "Nova",
    "Cognitive Resource Manager",
    ["memory_management", "attention_budget", "facet_lifecycle", "energy_modeling", "pre_deliberation_check"]
)
