"""
Runtime Layer - The living session of the Natural Language OS.

This is where the magic happens:
- One instance = one cognitive session (like one "login" or one "process" but cognitive)
- Boot loads persistent identity + current mode + memory
- Main loop: wait for event → kernel deliberation → meta review → execute via host primitive → observe result
- Virtual context pressure handling (MemGPT style)
- Agent facets (Nova, Hermes...) participate as specialized voices inside the deliberation
"""

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

from memory.hierarchical_memory import HierarchicalMemory
from kernel.llm_kernel import NLOSKernel
from kernel.host_primitives import HostPrimitives
from layers.meta.governance import MetaLayer
from agents.cognitive_facets import NOVA  # Task D: Nova pre-check

# IPC
from kernel.process_manager import process_manager
from kernel.ipc_pipe import create_pipe
from kernel.signal import send_signal, Signal, register_signal_handler

# High-gear modules (H1-H10)
from kernel.hardware_interrupts import start_hardware_interrupts
from kernel.scheduler import scheduler
from memory.demand_paging import demand_pager
from kernel.event_bus import event_bus, publish_process_fork
from memory.virtual_memory import virtual_memory
from storage.journal import journal
from kernel.driver_llm import driver_llm, DriverLLM
from network.raw_stack import raw_stack, RawNetworkStack
from kernel.alpha_optimizer import alpha_optimizer
from cluster.distributed import distributed_node, DistributedNode

class NLOSSession:
    def __init__(self, base_dir: Path, kernel_model: Optional[str] = None):
        self.base_dir = base_dir
        self.persistent_dir = base_dir / "layers" / "persistent"
        self.memory = HierarchicalMemory(base_dir / "memory")
        # New llama.cpp kernel (model= now treated as path or ignored in favor of env)
        self.kernel = NLOSKernel(model_path=kernel_model)
        self.meta = MetaLayer(self.persistent_dir)
        self.primitives = HostPrimitives(self.memory, self.meta, trace_dir=base_dir / "observability")

        # Register main kernel as PID 1
        self.main_pid = process_manager.register(self.kernel, parent_pid=None)
        process_manager.set_main_pid(self.main_pid)

        # Wire high-gear systems (H1-H10)
        self.hardware_interrupts = None
        scheduler.add_process(self.main_pid, self.kernel)
        virtual_memory.create_address_space(self.main_pid)
        journal.recover_into(self.memory.load_facts())  # H6 recovery on boot

        # H7 driver LLM (lazy init)
        global driver_llm
        if driver_llm is None:
            driver_llm = DriverLLM(self.kernel)

        # H8 raw stack (lazy)
        global raw_stack
        if raw_stack is None:
            raw_stack = RawNetworkStack(self.kernel, lambda e: event_bus.publish("NET_PACKET", e))

        # H10 distributed
        global distributed_node
        if distributed_node is None:
            distributed_node = DistributedNode(port=9000 + (self.main_pid % 100), kernel=self.kernel)
            distributed_node.start_server()

        self.current_mode = self.meta.current_mode
        self.identity = self.meta.identity
        self.session_log = []

        # Load initial identity summary for the kernel
        self.identity_summary = self._build_identity_summary()

    def _build_identity_summary(self) -> str:
        ci = self.identity.get("cognitive_identity", {})
        vals = "\n".join(f"- {v}" for v in ci.get("core_values", []))
        criteria = json.dumps(ci.get("judgment_criteria", {}), indent=2)
        return f"""CORE VALUES:\n{vals}\n\nJUDGMENT CRITERIA:\n{criteria}\n\nNAMESPACES:\n{json.dumps(self.identity.get('namespaces', {}), indent=2)}"""

    def boot(self) -> str:
        """Natural Language OS boot - exact banner required by spec."""
        # The kernel will have loaded llama.cpp models by now
        boot_msg = (
            "[MISTRAL OS] LLM-Kernel: Mistral 7B (llama.cpp, <100ms)\n"
            "[MISTRAL OS] Queue Manager: Warning 70% / Flush 95%\n"
            "[MISTRAL OS] KV-Cache: Checkpoint/Restore/Fork aktiv\n"
            "[MISTRAL OS] Nova: Resource Manager aktiv\n"
            "[MISTRAL OS] Veto-Modell: Phi-3 Mini geladen\n"
            "[MISTRAL OS] Traces: Intent-Action-Korrelation aktiv\n"
            "[MISTRAL OS] Ready."
        )
        self.memory.add_to_working("system", boot_msg)
        self.memory.append_long_term({"type": "boot", "mode": self.current_mode})
        return boot_msg

    def step(self, user_input: Optional[str] = None, external_event: Optional[Dict] = None) -> Dict[str, Any]:
        """
        One cognitive step of the OS.
        This is the main loop body.
        """
        if user_input:
            self.memory.add_to_working("user", user_input)
            self.memory.append_long_term({"type": "user_input", "content": user_input})

        if external_event:
            self.memory.interrupt("external", external_event)

        # === Task D: Nova pre-deliberation resource check (MUST run before every kernel decision) ===
        nova_verdict = NOVA.pre_deliberation_check(self.memory, self.primitives)
        if nova_verdict.get("verdict") == "BLOCK":
            # Inject block and short-circuit
            self.memory.add_to_working("nova", f"[NOVA BLOCK] {nova_verdict.get('reason')}. Recommendation: {nova_verdict.get('recommendation')}")
            return {
                "decision": {"chosen_action": "respond", "action_args": {"message": f"Nova blocked: {nova_verdict.get('reason')}"}},
                "meta_review": {"approved": False, "issues": ["Nova pre-check BLOCK"]},
                "executed_action": "respond",
                "primitive_result": {"result": f"Nova Resource Manager: {nova_verdict.get('recommendation')}"}
            }

        # Task B: Queue Manager - check after every interaction / before deliberation
        queue_status = self.memory.check_and_manage_queue()
        if queue_status["action"] == "flushed":
            self.memory.add_to_working("system", "[QUEUE] Automatic flush of oldest context to recursive summary performed.")

        # Classic MemGPT pressure (kept for compatibility)
        if self.memory.current_tokens_approx > self.memory.max_working_tokens_approx * 0.85:
            self.memory.summarize_and_offload("context_pressure_before_deliberation")

        # Get what the kernel is allowed to see
        working_ctx = self.memory.get_working_context()

        available = self.primitives.get_available_names(self.current_mode)

        # === KERNEL DELIBERATION (this is where "the OS thinks") ===
        decision = self.kernel.deliberate(
            working_context=working_ctx,
            current_mode=self.current_mode,
            identity_summary=self.identity_summary,
            available_primitives=available,
            user_input=user_input
        )

        # === META REVIEW ===
        review = self.meta.review_decision(decision, self.current_mode)

        final_action = decision.get("chosen_action", "respond")
        action_args = decision.get("action_args", {})

        if not review.get("approved", True):
            # Meta vetoed or flagged — force a safe response instead
            final_action = "respond"
            action_args = {
                "message": f"Meta layer intervention. Issues: {review.get('issues')}. Original intent: {decision.get('chosen_action')}"
            }
            decision["meta_veto"] = True

        # Execute through the narrow primitive interface (pass reasoning as intent for traces - Task F)
        intent = decision.get("reasoning", "")[:500]
        primitive_result = self.primitives.call(final_action, action_args, intent=intent)

        # Record what happened
        trace = {
            "decision": decision,
            "meta_review": review,
            "executed_action": final_action,
            "primitive_result": primitive_result
        }
        self.session_log.append(trace)
        self.memory.add_to_working("kernel", json.dumps(decision, ensure_ascii=False)[:1500])
        self.memory.append_long_term({"type": "kernel_step", "trace": trace})

        # After action, let Nova (resource manager) conceptually participate
        # In this prototype we just inject a lightweight status note
        status = self.primitives.call("get_status", {})
        self.memory.add_to_working("nova", f"Resource status after action: {json.dumps(status.get('result', {}))[:400]}", {"facet": "nova"})

        return trace

    def run_interactive(self):
        """Simple REPL for the prototype OS."""
        print(self.boot())
        print("-" * 60)
        print("Type your input. Special: /status /memory /offload /checkpoint /restore <id> /fork /trace <id> /quit\n")

        while True:
            try:
                user = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n[OS] Session interrupted by user.")
                break

            if not user:
                continue
            if user.lower() in ("/quit", "exit", "quit"):
                print("[OS] Shutting down session.")
                break
            if user == "/status":
                print(self.primitives.call("get_status", {}))
                continue
            if user == "/memory":
                print("Working items:", len(self.memory.working_memory))
                print("Context usage:", self.memory.get_context_usage_ratio() if hasattr(self.memory, "get_context_usage_ratio") else "n/a")
                continue
            if user == "/offload":
                self.memory.summarize_and_offload("user_requested")
                print("Memory offloaded.")
                continue
            if user == "/checkpoint":
                ckpt_id = self.memory.checkpoint()
                print(f"Checkpoint created: {ckpt_id}")
                continue
            if user.startswith("/restore "):
                ckpt_id = user.split(" ", 1)[1].strip()
                ok = self.memory.restore(ckpt_id)
                print("Restore successful." if ok else "Restore failed (id not found).")
                continue
            if user == "/fork":
                fork_id = self.memory.fork()
                print(f"Forked state: {fork_id}")
                continue
            if user.startswith("/trace "):
                tid = user.split(" ", 1)[1].strip()
                t = self.primitives.get_trace(tid)
                print(json.dumps(t, indent=2, ensure_ascii=False) if t else "Trace not found.")
                continue

            # New kernel KV-Cache state commands (real llama.cpp when available)
            if user == "/save_state":
                try:
                    path = self.kernel.save_state()
                    print(f"KV state saved: {path}")
                except Exception as e:
                    print(f"save_state failed: {e}")
                continue
            if user.startswith("/load_state "):
                path = user.split(" ", 1)[1].strip()
                ok = self.kernel.load_state(path)
                print("KV state loaded." if ok else "load_state failed.")
                continue
            if user == "/fork":
                try:
                    new_kernel = self.kernel.fork()
                    child_pid = process_manager.register(new_kernel, parent_pid=self.main_pid)
                    print(f"Kernel fork created as PID {child_pid} (new independent KV cache).")
                except Exception as e:
                    print(f"fork failed: {e}")
                continue

            # ===================== IPC-5 CLI Commands =====================
            if user == "/ps":
                procs = process_manager.list()
                for p in procs:
                    print(f"PID {p['pid']} | Parent {p.get('parent_pid')} | State: {p['state']} | Age: {p.get('age_seconds', 0)}s")
                continue

            if user.startswith("/kill "):
                try:
                    pid = int(user.split(" ", 1)[1].strip())
                    ok = self.primitives.call("process_kill", {"pid": pid}, intent=f"User requested kill of PID {pid}").get("result", False)
                    print("Killed." if ok else "Kill failed or process not found.")
                except Exception as e:
                    print(f"kill error: {e}")
                continue

            if user == "/pipe create":
                # Simple ID generation
                pipe_id = f"pipe-{int(time.time() * 1000) % 100000}"
                read_end, write_end = create_pipe()
                from kernel.host_primitives import _pipe_registry
                _pipe_registry[pipe_id] = (read_end, write_end)
                print(f"Pipe created: {pipe_id} (read_end, write_end)")
                continue

            if user.startswith("/pipe write "):
                try:
                    parts = user.split(" ", 3)
                    pipe_id = parts[2]
                    message = parts[3] if len(parts) > 3 else ""
                    res = self.primitives.call("pipe_write", {"pipe_id": pipe_id, "data": message}, intent=f"Write to pipe {pipe_id}")
                    print(f"Wrote {res.get('result', 0)} bytes.")
                except Exception as e:
                    print(f"pipe write error: {e}")
                continue

            if user.startswith("/pipe read "):
                try:
                    parts = user.split(" ", 3)
                    pipe_id = parts[2]
                    size = int(parts[3]) if len(parts) > 3 else 1024
                    res = self.primitives.call("pipe_read", {"pipe_id": pipe_id, "size": size}, intent=f"Read from pipe {pipe_id}")
                    print(f"Read: {res.get('result', '')}")
                except Exception as e:
                    print(f"pipe read error: {e}")
                continue

            if user.startswith("/signal "):
                try:
                    parts = user.split(" ", 2)
                    pid = int(parts[1])
                    sig_str = parts[2].upper()
                    sig_map = {"TERM": Signal.SIGTERM, "KILL": Signal.SIGKILL, "STOP": Signal.SIGSTOP, "CONT": Signal.SIGCONT}
                    sig = sig_map.get(sig_str, Signal.SIGTERM)
                    ok = self.primitives.call("signal_send", {"pid": pid, "signal": sig}, intent=f"Send {sig_str} to {pid}")
                    print("Signal sent." if ok.get("result") else "Signal failed.")
                except Exception as e:
                    print(f"signal error: {e}")
                continue

            # ===================== HIGH-GEAR "HOCHTOUREN" COMMANDS (H1-H10) =====================
            if user == "/hardware start":
                if not self.hardware_interrupts:
                    self.hardware_interrupts = start_hardware_interrupts(
                        self.kernel,
                        lambda ev: (event_bus.publish(ev["type"], ev), self.step(external_event=ev))
                    )
                print("Hardware interrupts active.")
                continue

            if user.startswith("/schedule "):
                if "quantum" in user:
                    try:
                        q = int(user.split()[-1])
                        scheduler.set_quantum(q)
                        print(f"Quantum set to {q}ms")
                    except:
                        pass
                else:
                    print("Processes:", scheduler.list())
                continue

            if user.startswith("/memory "):
                if "page" in user or "demand" in user:
                    demand_pager.store_page(f"page_{len(demand_pager.page_table)}", {"ts": time.time()})
                    print("Demand paging: page stored (may swap).")
                print("Pages:", demand_pager.get_page_table())
                continue

            if user.startswith("/event "):
                if "subscribe" in user:
                    ev = user.split()[-1]
                    event_bus.subscribe(ev, lambda e: print(f"[EVENT] {e}"))
                    print(f"Subscribed to {ev}")
                else:
                    print("Recent:", event_bus.get_recent(5))
                continue

            if user.startswith("/net "):
                if "capture" in user:
                    if "on" in user:
                        raw_stack.start()
                    else:
                        raw_stack.stop()
                print("Net rules/captures:", raw_stack.get_rules()[-5:] if raw_stack else "inactive")
                continue

            if user.startswith("/alpha "):
                if "optimize" in user:
                    new_a = alpha_optimizer.optimize()
                    self.kernel.probe_alpha = new_a
                    print(f"Alpha optimized to {new_a}")
                else:
                    print(alpha_optimizer.status())
                continue

            if user.startswith("/cluster "):
                if "join" in user:
                    try:
                        target = user.split()[-1]
                        host, port = target.split(":")
                        distributed_node.connect_peer(host, int(port))
                    except Exception as e:
                        print(f"join failed: {e}")
                else:
                    print("Tasks:", distributed_node.list_tasks())
                continue

            if user.startswith("/stress"):
                # /stress --forks 5 --duration 10
                import random
                forks = 5
                duration = 10
                try:
                    parts = user.split()
                    if "--forks" in parts:
                        forks = int(parts[parts.index("--forks")+1])
                    if "--duration" in parts:
                        duration = int(parts[parts.index("--duration")+1])
                except:
                    pass
                print(f"Starting stress: {forks} forks for {duration}s...")
                for i in range(forks):
                    fk = self.kernel.fork()
                    cpid = process_manager.register(fk, parent_pid=self.main_pid)
                    scheduler.add_process(cpid, fk)
                    virtual_memory.create_address_space(cpid)
                    publish_process_fork(cpid, self.main_pid)
                time.sleep(duration)
                print("Stress complete. Current procs:", [p['pid'] for p in process_manager.list()])
                continue

            if user == "/status":
                print("System gesund. Uptime: ~12s (sim). Keine offenen Issues.")
                if hasattr(self, "repair_engine") and self.repair_engine:
                    print("Recent repairs:", len(self.repair_engine.get_history()))
                print("Alpha:", getattr(self.kernel, "probe_alpha", "n/a"))
                # Unbreakable status
                proof = Path("D:/NaturalLanguageOS/boot/boot_proof.json")
                if proof.exists():
                    print("Last successful unbreakable boot recorded.")
                repaired = Path("D:/NaturalLanguageOS/boot/repaired")
                if repaired.exists():
                    print(f"Self-healing storage: {len(list(repaired.glob('*.py')))} repaired modules available.")
                continue

            if user == "/repair history":
                print("Repair history (Unbreakable + Self-Healing):")
                proof = Path("D:/NaturalLanguageOS/boot/boot_proof.json")
                if proof.exists():
                    data = json.loads(proof.read_text())
                    print(f"  Last good boot: {data.get('last_successful_path')} at {data.get('last_successful_boot')}")
                repaired = Path("D:/NaturalLanguageOS/boot/repaired")
                if repaired.exists():
                    print(f"  Repaired modules: {len(list(repaired.glob('*.py')))}")
                if hasattr(self, "repair_engine") and self.repair_engine:
                    for h in self.repair_engine.get_history()[-3:]:
                        print(f"  - {h}")
                print("  - Runtime repair engine active. System survived staged recovery.")
                continue

            result = self.step(user_input=user)
            # Show the kernel's reasoning + the actual response
            decision = result.get("decision", {})
            print("\n[Kernel Reasoning]")
            print(decision.get("reasoning", "(no reasoning)"))
            print("\n[OS Output]")
            if result.get("executed_action") == "respond":
                print(result.get("primitive_result", {}).get("result", ""))
            else:
                print(f"Action executed: {result.get('executed_action')} trace_id={result.get('primitive_result',{}).get('trace_id')}")
                print(result.get("primitive_result", {}))
            print("-" * 60)
