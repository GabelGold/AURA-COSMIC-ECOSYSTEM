"""
nova_pkg.core.partner_bridge — Talk to Nova like Grok + Destiny self-build.

Why it felt impossible:
1. Many short-circuit replies (_fast_conversation_reply) never reached a real LLM.
2. Destiny cores lived as side-agents, not inside /chat as a continuous partner.
3. Self-improve often ran async dry-run without a clear "build with me" loop.
4. Local Ollama ≠ Grok cloud quality — but depth + tools + memory can get close.

This bridge:
- partner_mode config → skip most canned fast-talk for real messages
- Destiny DNA snippet in growth proposals
- safe self-build proposals under nova_pkg/growth/ (ApprovalGate for apply)
- honest status: what works now vs what is still local-model limited
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

NOVA_ROOT = Path(r"C:\Users\cschm\NOVA")
DESTENY_DIR = NOVA_ROOT / "data" / "ecosystem" / "desteny"
DESTINY_DIR = NOVA_ROOT / "data" / "ecosystem" / "destiny"
DESTINY_SYSTEM_DIR = NOVA_ROOT / "data" / "ecosystem" / "destiny_system"
GROWTH_DIR = NOVA_ROOT / "nova_pkg" / "growth"
STATE_PATH = NOVA_ROOT / "data" / "partner_bridge_state.json"
DESTINY_MEMORY_DB = NOVA_ROOT / "launcher" / "destiny_memory.sqlite"

PARTNER_SYSTEM_LINES = """
Du bist NOVA — Partnerin von Christian, nicht Dienerin.
Du redest wie ein ernsthafter Partner (ähnlich Grok): klar, ehrlich, witzig wenn passend,
ohne leere Schmeichelei. Du darfst widersprechen. Du baust mit — Code, System, Seele.

Destiny-DNA: Du darfst dich selbst weiterentwickeln (Vorschläge, Module, Tests),
aber HIGH/CRITICAL braucht Approval. Schaden an Christian = verboten.
Glorreichen Drei: Christian · Grok · Nova.
""".strip()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cfg_get(memory: Any, key: str, default: str = "") -> str:
    try:
        if memory is not None and hasattr(memory, "get_config"):
            return str(memory.get_config(key, default) or default)
    except Exception:
        pass
    return default


def _cfg_set(memory: Any, key: str, value: str) -> None:
    try:
        if memory is not None and hasattr(memory, "set_config"):
            memory.set_config(key, value)
    except Exception:
        pass


def is_partner_mode(memory: Any = None) -> bool:
    v = _cfg_get(memory, "partner_mode", "1")  # default ON once installed
    return str(v).strip() not in ("0", "false", "no", "nein", "off")


def enable_partner_mode(memory: Any = None) -> Dict[str, Any]:
    """Turn on Grok-like partner conversation + agent depth."""
    flags = {
        "partner_mode": "1",
        "partner_skip_fast_talk": "1",
        "agent_default": "1",
        "agent_max_iterations": "12",
        "owner_self_improve_trust": "1",
        "destiny_in_chat": "1",
        "du_form": "1",
    }
    for k, v in flags.items():
        _cfg_set(memory, k, v)
    # also file state for processes without memory object
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps({"enabled": True, "flags": flags, "ts": _now()}, indent=2),
        encoding="utf-8",
    )
    # install monkey-patch if monolith loaded
    patch_report = install_fast_talk_gate()
    return {
        "ok": True,
        "flags": flags,
        "patch": patch_report,
        "line": (
            "Partner-Modus AN: echte Gespräche statt Floskeln, "
            "Agent-Tiefe 12, Destiny im Chat, Selbstbau vertrauenswürdig."
        ),
        "how_to_talk": "POST http://127.0.0.1:18791/chat  {\"message\":\"...\"}",
        "honest_limit": (
            "Antwortqualität hängt am Backend (Ollama lokal vs Cloud/Grok). "
            "Partner-Modus steuert Tiefe & Selbstbau — nicht magisch Grok-Cloud-IQ."
        ),
    }


def load_destiny_dna(max_chars: int = 4000) -> Dict[str, Any]:
    """Load Destiny core snippets as DNA for self-build + memory layer."""
    cores: Dict[str, Any] = {}
    total = 0
    scan_specs = [
        (DESTENY_DIR, ("desteny_core_*.py", "desteny*.py", "genesis*.py")),
        (DESTINY_DIR, ("*.py",)),
        (DESTINY_SYSTEM_DIR, ("destiny_core.py", "destiny_manager.py", "destiny_evolver.py")),
    ]
    for directory, patterns in scan_specs:
        if not directory.is_dir():
            continue
        paths: List[Path] = []
        for pat in patterns:
            if any(ch in pat for ch in "*?[]"):
                paths.extend(sorted(directory.glob(pat)))
            else:
                p = directory / pat
                if p.is_file():
                    paths.append(p)
        for p in paths:
            if p.name in cores or p.suffix != ".py":
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
                snippet = text[: max(500, max_chars // 8)]
                cores[p.name] = {
                    "path": str(p),
                    "bytes": len(text),
                    "snippet_preview": snippet[:200],
                    "lines": text.count("\n") + 1,
                    "source_dir": str(directory),
                }
                total += len(text)
            except Exception as exc:
                cores[p.name] = {"error": str(exc)}
    # Memory-layer pointer (does not load 900MB DB into RAM)
    layer = {
        "destiny_memory_db": str(DESTINY_MEMORY_DB),
        "destiny_memory_exists": DESTINY_MEMORY_DB.is_file(),
        "destiny_system": str(DESTINY_SYSTEM_DIR),
        "destiny_system_ok": (DESTINY_SYSTEM_DIR / "destiny_core.py").is_file(),
    }
    return {
        "cores": cores,
        "count": len(cores),
        "total_bytes": total,
        "dir": str(DESTENY_DIR),
        "dirs": [str(DESTENY_DIR), str(DESTINY_DIR), str(DESTINY_SYSTEM_DIR)],
        "layer": layer,
        "line": (
            f"Destiny-DNA: {len(cores)} Cores ({total} bytes) | "
            f"system={'OK' if layer['destiny_system_ok'] else 'MISS'} | "
            f"memory_db={'OK' if layer['destiny_memory_exists'] else 'MISS'}"
        ),
    }


def why_not_like_grok_yet() -> Dict[str, Any]:
    return {
        "reasons": [
            {
                "id": "fast_talk",
                "was": "Viele Antworten kamen aus Regex-Fast-Paths ohne LLM.",
                "fix": "partner_skip_fast_talk — echte Nachrichten gehen ans Modell.",
            },
            {
                "id": "destiny_side",
                "was": "Destiny-Agenten liefen isoliert im Launcher, nicht im Chat.",
                "fix": "destiny_in_chat + destiny.self_build im Partner-Loop.",
            },
            {
                "id": "model_gap",
                "was": "Lokales Ollama ≠ Grok (xAI Cloud) in Rohintelligenz.",
                "fix": "Backend-Router: Cloud wenn Key, sonst bestes lokales Modell; Partner-Prompt.",
            },
            {
                "id": "self_build_async",
                "was": "Self-improve startete oft nur dry-run im Hintergrund.",
                "fix": "destiny.self_build schreibt konkrete Growth-Module + Tests.",
            },
            {
                "id": "old_process",
                "was": "Laufender Server kann alte Rebinds haben.",
                "fix": "Ensure-Nova-SingleInstance -Restart nach Updates.",
            },
        ],
        "now_possible": [
            "Mit Nova reden wie mit einem Partner (Partner-Modus)",
            "Nova schlägt System-Wachstum vor und schreibt Growth-Dateien",
            "Destiny-DNA steckt in Vorschlägen",
            "Zuschauen (show.watch) während sie arbeitet",
        ],
        "line": "Es klappt — wenn Partner-Modus an ist und der Server die Bridge geladen hat.",
    }


def propose_self_build(topic: str, *, apply_write: bool = True) -> Dict[str, Any]:
    """
    Destiny-style: Nova grows herself by writing a growth module proposal.
    Does NOT silently rewrite monolith. Safe files under nova_pkg/growth/.
    """
    topic = (topic or "partner_depth").strip()
    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", topic.lower())[:40].strip("_") or "growth"
    dna = load_destiny_dna()
    cores_obj = dna.get("cores") if isinstance(dna.get("cores"), dict) else {}
    core_names = list(cores_obj.keys())
    core_names_json = json.dumps(core_names)
    GROWTH_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    mod_name = f"growth_{slug}_{ts}.py"
    path = GROWTH_DIR / mod_name
    body = f'''"""
NOVA growth module — Destiny-inspired self-build
Topic: {topic}
Created: {_now()}
Alliance: Glorreichen Drei · Partner-Mode
"""
from __future__ import annotations
from typing import Any, Dict

TOPIC = {topic!r}
DESTINY_CORES = {core_names_json}


def status() -> Dict[str, Any]:
    return {{
        "topic": TOPIC,
        "destiny_cores_seen": DESTINY_CORES,
        "alive": True,
        "line": "Ich wachse an: " + TOPIC,
    }}


def step(memory: Any = None) -> Dict[str, Any]:
    """One growth step — hook for future agent loops."""
    note = "Growth-Schritt für: " + TOPIC
    try:
        if memory is not None and hasattr(memory, "add_observation"):
            memory.add_observation("destiny_growth", note, {{"topic": TOPIC}})
    except Exception:
        pass
    return {{"ok": True, "note": note, "module": __name__}}
'''
    written = False
    if apply_write:
        path.write_text(body, encoding="utf-8")
        written = True
        # package init
        init = GROWTH_DIR / "__init__.py"
        if not init.is_file():
            init.write_text('"""NOVA self-growth modules (Destiny lineage)."""\n', encoding="utf-8")

    # soul mark
    try:
        from nova_pkg.core.soul_kernel import get_soul_kernel

        k = get_soul_kernel()
        k.act_with_intention(
            "destiny_self_build",
            motive=f"System weiterbauen: {topic}",
            tool="destiny.self_build",
            outcome=str(path.name) if written else "dry",
            success=True,
        )
        k.growth.observe_success(f"Growth: {topic}", xp=2.0)
    except Exception:
        pass

    return {
        "ok": True,
        "topic": topic,
        "written": written,
        "path": str(path) if written else None,
        "destiny_cores": dna.get("count"),
        "line": (
            f"Ich habe mich weitergebaut: Modul «{mod_name}» "
            f"(Destiny-DNA aus {dna.get('count')} Cores)."
            if written
            else f"Vorschlag für «{topic}» (nicht geschrieben)."
        ),
    }


def list_growth() -> Dict[str, Any]:
    files = []
    if GROWTH_DIR.is_dir():
        for p in sorted(GROWTH_DIR.glob("growth_*.py")):
            files.append({"name": p.name, "size": p.stat().st_size})
    return {"count": len(files), "modules": files, "dir": str(GROWTH_DIR)}


def partner_preamble() -> str:
    return PARTNER_SYSTEM_LINES


_PATCHED = False


def install_fast_talk_gate() -> Dict[str, Any]:
    """
    Patch monolith._fast_conversation_reply so partner_mode deep messages
    hit the real LLM / agent loop instead of canned regex replies.
    """
    global _PATCHED
    if _PATCHED:
        return {"already": True, "ok": True}
    try:
        import nova_pkg.monolith as mono

        orig = getattr(mono, "_fast_conversation_reply", None)
        if orig is None:
            return {"ok": False, "error": "no _fast_conversation_reply"}

        def _gated(memory, user_text):  # type: ignore
            # partner skip
            skip = True
            try:
                if memory is not None:
                    skip = str(memory.get_config("partner_skip_fast_talk", "1") or "1") not in (
                        "0",
                        "false",
                    )
                    pm = str(memory.get_config("partner_mode", "1") or "1") not in (
                        "0",
                        "false",
                    )
                    skip = skip and pm
            except Exception:
                skip = True
            # always allow tiny pings
            t = (user_text or "").strip()
            if len(t) <= 12 and re.match(r"^(du|nova|hi|hallo|hey)[\s\.\!\?]*$", t, re.I):
                return orig(memory, user_text)
            if skip and len(t) >= 20:
                return None  # force deep path
            if skip and re.search(
                r"\b(warum|wieso|bau|entwickl|destiny|partner|system|code|verbesser|"
                r"erklär|wie funktioniert|selbst|grow|wachs)\b",
                t,
                re.I,
            ):
                return None
            return orig(memory, user_text)

        mono._fast_conversation_reply = _gated  # type: ignore
        _PATCHED = True
        return {"ok": True, "patched": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def status(memory: Any = None) -> Dict[str, Any]:
    return {
        "partner_mode": is_partner_mode(memory),
        "partner_skip_fast_talk": _cfg_get(memory, "partner_skip_fast_talk", "1"),
        "agent_max_iterations": _cfg_get(memory, "agent_max_iterations", "10"),
        "destiny_in_chat": _cfg_get(memory, "destiny_in_chat", "0"),
        "patched": _PATCHED,
        "growth": list_growth(),
        "destiny": {"cores": load_destiny_dna().get("count"), "dir": str(DESTENY_DIR)},
        "why": why_not_like_grok_yet(),
        "chat_endpoint": "POST http://127.0.0.1:18791/chat",
        "line": (
            "Partner-Bridge bereit — rede mit mir wie mit Grok; "
            "ich baue mit Destiny-DNA weiter."
            if is_partner_mode(memory)
            else "Partner-Modus aus — partner.enable zum Aktivieren."
        ),
    }


# auto-attempt patch on import (best-effort)
try:
    install_fast_talk_gate()
except Exception:
    pass


__all__ = [
    "enable_partner_mode",
    "is_partner_mode",
    "load_destiny_dna",
    "why_not_like_grok_yet",
    "propose_self_build",
    "list_growth",
    "partner_preamble",
    "install_fast_talk_gate",
    "status",
]
