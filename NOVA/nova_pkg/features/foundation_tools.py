"""
nova_pkg.features.foundation_tools — expose the five foundation systems as tools.

Tools (LOW risk, read/ops):
  memory.tier_status / memory.tier_migrate / memory.tier_touch
  memory.embed_cache_stats / memory.embed_cache_clear
  system.backend_router_status
  system.compress_context
  system.heal_demo (self-test of healing, no side effects)
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import CapabilityTool, MemoryBackedTool
from nova_pkg.core.memory_tiers import MemoryTier, Tier, attach_to_memory_db
from nova_pkg.core.embed_cache import EmbeddingCache, get_global_embed_cache
from nova_pkg.core.backend_router import IntentClass, get_global_router
from nova_pkg.core.context_compress import compress_turns
from nova_pkg.core.tool_healing import HealingExecutor, classify_error


# process-local tiers store (attached lazily to memory db when possible)
_TIERS: Optional[MemoryTier] = None


def _tiers(memory: Any = None) -> MemoryTier:
    global _TIERS
    if memory is not None:
        try:
            _TIERS = attach_to_memory_db(memory)
            return _TIERS
        except Exception:
            pass
    if _TIERS is None:
        # durable default under temp if no memory
        p = Path(tempfile.gettempdir()) / "nova_memory_tiers.sqlite"
        _TIERS = MemoryTier(db_path=str(p))
    return _TIERS


class MemoryTierStatusTool(CapabilityTool):
    name = "memory.tier_status"
    description = "Hot/Warm/Cold/Archive Memory-Tiering Status und Kapazitäten."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        t = _tiers(self.memory)
        st = t.stats()
        lines = ["🧠 Memory Tiers", f"  total={st['total']} size={st['size_bytes']} B"]
        for k, v in st["by_tier"].items():
            lines.append(f"  {k}: {v['count']} items, {v['size_bytes']} B")
        return CapResult(True, output=st, summary="\n".join(lines))


class MemoryTierMigrateTool(CapabilityTool):
    name = "memory.tier_migrate"
    description = "Automatische Migration heiß→warm→kalt→archiv nach Policy."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        t = _tiers(self.memory)
        moves = t.migrate()
        return CapResult(
            True,
            output=moves,
            summary="Tier migrate: " + ", ".join(f"{k}={v}" for k, v in moves.items() if v),
        )


class MemoryTierTouchTool(CapabilityTool):
    name = "memory.tier_touch"
    description = "Access auf eine Erinnerung tracken (kann promote → hot)."
    risk = CAP_RISK_LOW
    args_schema = {"source": "default turn", "source_id": "ID", "register": "1=neu anlegen"}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        source = str(args.get("source") or "turn")
        sid = str(args.get("source_id") or "").strip()
        if not sid:
            return CapResult(False, error="source_id fehlt")
        t = _tiers(self.memory)
        if str(args.get("register") or "") in ("1", "true", "yes"):
            t.register(source, sid, size_bytes=int(args.get("size_bytes") or 0))
        item = t.touch(source, sid)
        return CapResult(True, output=item.to_dict(), summary=f"touch {source}:{sid} → {item.tier.value}")


class EmbedCacheStatsTool(CapabilityTool):
    name = "memory.embed_cache_stats"
    description = "LRU Embedding-Cache Hit-Rate und Größe."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        c = get_global_embed_cache()
        snap = c.snapshot()
        return CapResult(
            True,
            output=snap,
            summary=f"EmbedCache size={snap['size']} hit_rate={snap['hit_rate']:.2%}",
        )


class EmbedCacheClearTool(CapabilityTool):
    name = "memory.embed_cache_clear"
    description = "Embedding-Cache invalidieren (model optional)."
    risk = CAP_RISK_LOW
    args_schema = {"model": "optional model name"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        c = get_global_embed_cache()
        model = args.get("model")
        n = c.invalidate(model=str(model) if model else None)
        return CapResult(True, output={"invalidated": n}, summary=f"invalidated {n} entries")


class BackendRouterStatusTool(CapabilityTool):
    name = "system.backend_router_status"
    description = "Dynamisches Backend-Routing: Latenz-EMA, Success-Rate, Intent-Prefs."
    risk = CAP_RISK_LOW
    args_schema = {"text": "optional — Intent klassifizieren"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        r = get_global_router()
        snap = r.snapshot()
        text = str(args.get("text") or "")
        if text:
            intent = r.classify_intent(text)
            pick = r.route_name(
                ["ollama", "groq", "gemini", "anthropic", "openai", "offline"],
                intent=intent,
            )
            snap["classified_intent"] = intent.value
            snap["suggested"] = pick
        return CapResult(
            True,
            output=snap,
            summary="Router: "
            + (f"intent={snap.get('classified_intent')} → {snap.get('suggested')}"
               if text else f"{len(snap.get('backends') or {})} backends tracked"),
        )


class CompressContextTool(CapabilityTool):
    name = "system.compress_context"
    description = "Kontextuelle Prompt-Kompression (Turns → layered summary + recent)."
    risk = CAP_RISK_LOW
    args_schema = {
        "max_tokens": "default 1500",
        "keep_recent": "default 6",
        "demo": "1 = Demo mit synthetischen Turns",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        max_tokens = int(args.get("max_tokens") or 1500)
        keep_recent = int(args.get("keep_recent") or 6)
        turns: List[Dict[str, str]] = []
        if str(args.get("demo") or "") in ("1", "true", "yes"):
            for i in range(40):
                turns.append(
                    {
                        "role": "user" if i % 2 == 0 else "assistant",
                        "content": f"Turn {i}: " + ("wichtig NOVA Memory Backend " * 8),
                    }
                )
        elif self.memory is not None and hasattr(self.memory, "recent_turns"):
            try:
                rows = self.memory.recent_turns(80)
                for r in rows:
                    if hasattr(r, "role"):
                        turns.append({"role": r.role, "content": r.content})
                    elif isinstance(r, dict):
                        turns.append(
                            {"role": str(r.get("role") or ""), "content": str(r.get("content") or "")}
                        )
            except Exception as exc:
                return CapResult(False, error=str(exc))
        else:
            return CapResult(False, error="keine Turns — demo=1 oder memory setzen")

        result = compress_turns(turns, max_tokens=max_tokens, keep_recent=keep_recent)
        return CapResult(
            True,
            output=result.to_dict(),
            summary=(
                f"compress {result.original_tokens}→{result.compressed_tokens} tok "
                f"({result.ratio:.0%}) strategy={result.strategy}"
            ),
        )


class HealSelfTestTool(CapabilityTool):
    name = "system.heal_selftest"
    description = "Self-Healing Demo: primäres Tool fails transient → Fallback ok."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        class _Boom:
            name = "demo.boom"

            def execute(self, a):
                return CapResult(False, error="connection refused timeout")

        class _Ok:
            name = "demo.ok"

            def execute(self, a):
                return CapResult(True, output={"healed": True}, summary="fallback ok")

        # zero sleep for tests
        ex = HealingExecutor(
            primary=_Boom(),
            fallbacks=[_Ok()],
            max_retries=1,
            base_delay_s=0.0,
            sleep_fn=lambda s: None,
        )
        r = ex.execute(args or {})
        return CapResult(
            r.success,
            output=r.output,
            error=r.error,
            summary="heal_selftest: " + (r.summary or ""),
            meta=r.meta,
        )


__all__ = [
    "MemoryTierStatusTool",
    "MemoryTierMigrateTool",
    "MemoryTierTouchTool",
    "EmbedCacheStatsTool",
    "EmbedCacheClearTool",
    "BackendRouterStatusTool",
    "CompressContextTool",
    "HealSelfTestTool",
]
