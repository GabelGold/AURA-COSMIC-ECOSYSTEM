# NaturalLanguageOS (Mistral-Native OS)

**Vision**: Mistral (or any strong local LLM) is not a program *running under* an OS.  
It **is** the Operating System — a Natural Language Operating System.

This project follows the research directions identified:
- Natural Language OS (Ochiai 2025) — three-layer architecture
- ProbeLogits / Anima OS ideas — kernel-level LLM inference primitives for governance
- MemGPT — virtual context / hierarchical memory + interrupts
- AgentSight — intent-to-action observability
- AgentOS / TopoClaw — multi-agent as cognitive facets + cross-context governance

## Core Principles (enforced)
1. Everything important is expressible and inspectable in natural language.
2. Persistent cognitive identity across boots/sessions.
3. Explicit modes (minimal / interactive / safe / experimental) with strict boundaries.
4. One OS instance per session/runtime (like a process, but cognitive).
5. Linguistic namespaces define security and agent boundaries.
6. The kernel LLM (Mistral) makes decisions via structured reasoning before any action.

## Architecture (three layers)

```
META LAYER (Governance & Supervision)
   - Mode contamination detection
   - Namespace enforcement
   - Consistency maintenance
   - High-level policy (values, hard rules)

RUNTIME LAYER (Cognitive Execution per Session)
   - Boot: load persistent identity + current mode
   - Main loop: observe event → kernel deliberation → action via host primitives
   - Virtual context management (MemGPT-style)
   - Agent facets (Nova, Hermes, etc.) as specialized cognitive resources

PERSISTENT LAYER (Long-term Identity & Rules)
   - Value hierarchies
   - Judgment criteria (e.g. "when is hardware write allowed?")
   - Mode definitions
   - Behavioral rules for scheduling / resource allocation
   - Linguistic namespace boundaries
   - Long-term memory facts (MemGPT disk equivalent)
```

## Current Status
This is an ambitious prototype. Full bare-metal kernel with in-kernel LLM inference (à la Anima OS + ProbeLogits) is extremely heavy.

**Pragmatic development path chosen**:
- Phase 0–1: High-fidelity **userspace prototype** in Python that perfectly mirrors the three layers and the "LLM is the kernel" model.
- Uses local Ollama (Mistral 7B or your chosen model) as the decision kernel.
- Implements MemGPT-style hierarchical memory.
- Embeds previous Nova agents as first-class cognitive facets.
- Strong observability and governance from day one.
- Later: Path to real kernel integration (Rust + llama.cpp / vLLM inside a minimal kernel, or porting onto Anima OS base).

The goal is to have something bootable and usable quickly that demonstrates Level 3 (AI-driven OS) behavior, while keeping the door open to deeper integration.

## Quick Start (after setup)
See `boot/nlos_boot.py` and the instructions below.

This is for isolated lab / research use only.

## Key Files
- `layers/persistent/` — long-term identity, rules, modes (NL + structured)
- `layers/runtime/` — session runtime, main cognitive loop
- `layers/meta/` — governance engine
- `kernel/` — LLM kernel interface + deliberation engine (ProbeLogits-inspired primitives)
- `agents/` — cognitive facets (Nova = Resource Manager, Hermes = Communication Bus, etc.)
- `memory/` — MemGPT-style hierarchical memory manager
- `observability/` — intent-action correlation, loop detection, AgentSight-style tracing
- `boot/` — boot simulator / entry point

## The Surgical Prompt
The long prompt you provided is stored in `docs/surgical_prompt.txt` and is used as the core system prompt for the kernel LLM.

## License / Intent
Pure research / lab experiment in an isolated environment. No production claims.
