"""
nova_pkg.core.tool_healing — tool-level self-healing.

A single tool failure must not kill the agent turn.
Wraps capability execute() with:

- classified errors (transient vs permanent)
- retry with exponential backoff
- ordered fallback tools
- structured heal log in CapResult.meta

Does NOT bypass ApprovalGate — callers must still gate HIGH/CRITICAL tools
before invoking HealingExecutor.
"""
from __future__ import annotations

import random
import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from nova_pkg.core.types import CapResult


TRANSIENT_MARKERS = (
    "timeout",
    "timed out",
    "temporarily",
    "rate limit",
    "429",
    "503",
    "connection reset",
    "connection refused",
    "temporarily unavailable",
    "busy",
    "try again",
    "errno 10054",
    "errno 10061",
)


@dataclass
class HealEvent:
    attempt: int
    tool: str
    action: str  # retry | fallback | fail | success
    error: str = ""
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "attempt": self.attempt,
            "tool": self.tool,
            "action": self.action,
            "error": self.error[:300],
            "latency_ms": round(self.latency_ms, 1),
        }


def classify_error(err: str) -> str:
    """Return 'transient' or 'permanent'."""
    e = (err or "").lower()
    if any(m in e for m in TRANSIENT_MARKERS):
        return "transient"
    return "permanent"


def _tool_name(tool: Any) -> str:
    return str(getattr(tool, "name", None) or type(tool).__name__)


def _run_tool(tool: Any, args: Dict[str, Any]) -> CapResult:
    if hasattr(tool, "execute") and callable(tool.execute):
        r = tool.execute(args)
        if isinstance(r, CapResult):
            return r
        if isinstance(r, dict):
            return CapResult(
                bool(r.get("success", r.get("ok", False))),
                output=r.get("output"),
                error=r.get("error"),
                summary=str(r.get("summary") or ""),
                meta=dict(r.get("meta") or {}),
            )
        return CapResult(True, output=r, summary=str(r)[:200])
    if callable(tool):
        r = tool(args)
        if isinstance(r, CapResult):
            return r
        return CapResult(True, output=r)
    return CapResult(False, error="not a tool")


@dataclass
class HealingExecutor:
    """Execute a primary tool with retries and fallback chain."""

    primary: Any
    fallbacks: Sequence[Any] = field(default_factory=list)
    max_retries: int = 2
    base_delay_s: float = 0.15
    max_delay_s: float = 2.0
    jitter: bool = True
    sleep_fn: Callable[[float], None] = time.sleep

    def execute(self, args: Dict[str, Any]) -> CapResult:
        chain: List[Any] = [self.primary] + list(self.fallbacks or [])
        log: List[HealEvent] = []
        attempt = 0
        last_err = ""

        for ti, tool in enumerate(chain):
            name = _tool_name(tool)
            retries = self.max_retries if ti == 0 else min(1, self.max_retries)
            for r_i in range(retries + 1):
                attempt += 1
                t0 = time.perf_counter()
                try:
                    result = _run_tool(tool, args)
                except Exception as exc:
                    ms = (time.perf_counter() - t0) * 1000
                    last_err = f"{type(exc).__name__}: {exc}"
                    kind = classify_error(last_err)
                    log.append(
                        HealEvent(attempt, name, "retry" if kind == "transient" else "fail", last_err, ms)
                    )
                    if kind == "permanent" or r_i >= retries:
                        break
                    self._backoff(r_i)
                    continue

                ms = (time.perf_counter() - t0) * 1000
                if result.success:
                    log.append(HealEvent(attempt, name, "success", "", ms))
                    meta = dict(result.meta or {})
                    meta["heal_log"] = [e.to_dict() for e in log]
                    meta["healed"] = attempt > 1 or ti > 0
                    meta["final_tool"] = name
                    return CapResult(
                        True,
                        output=result.output,
                        error=None,
                        summary=result.summary,
                        meta=meta,
                    )

                last_err = result.error or result.summary or "tool failed"
                kind = classify_error(last_err)
                action = "retry" if (kind == "transient" and r_i < retries) else (
                    "fallback" if ti < len(chain) - 1 else "fail"
                )
                log.append(HealEvent(attempt, name, action, last_err, ms))
                if kind == "transient" and r_i < retries:
                    self._backoff(r_i)
                    continue
                break  # next fallback

        return CapResult(
            False,
            error=last_err or "all tools failed",
            summary="Self-heal exhausted",
            meta={
                "heal_log": [e.to_dict() for e in log],
                "healed": False,
                "attempts": attempt,
            },
        )

    def _backoff(self, retry_index: int) -> None:
        delay = min(self.max_delay_s, self.base_delay_s * (2 ** retry_index))
        if self.jitter:
            delay = delay * (0.5 + random.random())
        try:
            self.sleep_fn(delay)
        except Exception:
            pass


def heal_execute(
    primary: Any,
    args: Dict[str, Any],
    *,
    fallbacks: Optional[Sequence[Any]] = None,
    max_retries: int = 2,
) -> CapResult:
    """Convenience wrapper."""
    return HealingExecutor(
        primary=primary,
        fallbacks=fallbacks or [],
        max_retries=max_retries,
    ).execute(args)


__all__ = [
    "HealEvent",
    "HealingExecutor",
    "classify_error",
    "heal_execute",
    "TRANSIENT_MARKERS",
]
