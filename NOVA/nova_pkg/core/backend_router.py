"""
nova_pkg.core.backend_router — dynamic backend routing with load monitoring.

Tracks per-backend latency EMA, success rate, and consecutive failures.
Routes by intent class (fast/chat/reason/local/offline) using live stats,
not static preference alone.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence


class IntentClass(str, Enum):
    FAST = "fast"          # short answers, prefer low latency
    CHAT = "chat"          # normal conversation
    REASON = "reason"      # multi-step reasoning
    LOCAL = "local"        # privacy / offline preferred
    OFFLINE = "offline"    # hard offline


@dataclass
class BackendStats:
    name: str
    calls: int = 0
    successes: int = 0
    failures: int = 0
    latency_ema_ms: float = 0.0
    last_latency_ms: float = 0.0
    last_error: str = ""
    consecutive_failures: int = 0
    last_used: float = 0.0
    available_hint: bool = True

    @property
    def success_rate(self) -> float:
        if self.calls <= 0:
            return 1.0
        return self.successes / float(self.calls)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "calls": self.calls,
            "successes": self.successes,
            "failures": self.failures,
            "success_rate": round(self.success_rate, 4),
            "latency_ema_ms": round(self.latency_ema_ms, 1),
            "last_latency_ms": round(self.last_latency_ms, 1),
            "consecutive_failures": self.consecutive_failures,
            "last_error": self.last_error[:200],
            "available_hint": self.available_hint,
        }


# Preferred backends per intent (ordered). Names match monolith backend.name values.
INTENT_PREFERENCE: Dict[IntentClass, List[str]] = {
    IntentClass.FAST: ["groq", "gemini", "ollama", "openrouter", "offline"],
    IntentClass.CHAT: ["ollama", "groq", "gemini", "anthropic", "openai", "offline"],
    IntentClass.REASON: ["anthropic", "openai", "gemini", "groq", "ollama", "offline"],
    IntentClass.LOCAL: ["ollama", "llama_cpp", "lmstudio", "offline"],
    IntentClass.OFFLINE: ["offline", "llama_cpp", "ollama"],
}


class BackendRouter:
    """Adaptive router with load / quality monitoring."""

    def __init__(self, alpha: float = 0.3) -> None:
        self.alpha = alpha  # EMA factor
        self._stats: Dict[str, BackendStats] = {}
        self._lock = threading.RLock()

    def stats_for(self, name: str) -> BackendStats:
        with self._lock:
            if name not in self._stats:
                self._stats[name] = BackendStats(name=name)
            return self._stats[name]

    def record(
        self,
        name: str,
        *,
        ok: bool,
        latency_ms: float,
        error: str = "",
    ) -> None:
        with self._lock:
            s = self.stats_for(name)
            s.calls += 1
            s.last_used = time.time()
            s.last_latency_ms = float(latency_ms)
            if s.latency_ema_ms <= 0:
                s.latency_ema_ms = float(latency_ms)
            else:
                s.latency_ema_ms = (
                    self.alpha * float(latency_ms)
                    + (1 - self.alpha) * s.latency_ema_ms
                )
            if ok:
                s.successes += 1
                s.consecutive_failures = 0
                s.last_error = ""
            else:
                s.failures += 1
                s.consecutive_failures += 1
                s.last_error = error or "error"

    def score(self, name: str, intent: IntentClass) -> float:
        """Higher is better."""
        s = self.stats_for(name)
        if s.consecutive_failures >= 3:
            return -1000.0
        # base preference rank
        pref = INTENT_PREFERENCE.get(intent, INTENT_PREFERENCE[IntentClass.CHAT])
        try:
            rank = pref.index(name)
        except ValueError:
            rank = len(pref) + 2
        base = 100.0 - rank * 10.0
        # quality
        base += s.success_rate * 40.0
        # latency penalty (log-ish)
        lat = s.latency_ema_ms or 500.0
        base -= min(40.0, lat / 100.0)
        # failure penalty
        base -= s.consecutive_failures * 15.0
        if not s.available_hint:
            base -= 50.0
        return base

    def classify_intent(self, text: str, *, force_local: bool = False) -> IntentClass:
        t = (text or "").lower()
        if force_local:
            return IntentClass.LOCAL
        if any(k in t for k in ("reason", "denk", "analys", "vergleiche", "warum", "chain")):
            return IntentClass.REASON
        if any(k in t for k in ("schnell", "kurz", "ping", "status", "fast")):
            return IntentClass.FAST
        if any(k in t for k in ("offline", "lokal", "privat", "ohne internet")):
            return IntentClass.LOCAL
        return IntentClass.CHAT

    def pick(
        self,
        candidates: Sequence[Any],
        *,
        intent: IntentClass = IntentClass.CHAT,
        preferred: Optional[str] = None,
        available_fn: Optional[Callable[[Any], bool]] = None,
    ) -> Any:
        """
        Pick best backend object from candidates (must have .name attribute).
        available_fn(backend) -> bool optional.
        """
        if not candidates:
            raise ValueError("no backend candidates")

        def _avail(b: Any) -> bool:
            if available_fn is not None:
                try:
                    return bool(available_fn(b))
                except Exception:
                    return False
            try:
                return bool(b.available()) if hasattr(b, "available") else True
            except Exception:
                return True

        # preferred hard preference if available
        if preferred:
            for b in candidates:
                if getattr(b, "name", None) == preferred and _avail(b):
                    self.stats_for(preferred).available_hint = True
                    return b

        scored: List[Tuple[float, Any]] = []
        for b in candidates:
            name = getattr(b, "name", "unknown")
            ok = _avail(b)
            self.stats_for(name).available_hint = ok
            if not ok:
                continue
            scored.append((self.score(name, intent), b))
        if not scored:
            # last resort: first candidate
            return candidates[0]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1]

    def route_name(
        self,
        candidate_names: Sequence[str],
        *,
        intent: IntentClass = IntentClass.CHAT,
        preferred: Optional[str] = None,
    ) -> str:
        """Pick best name from a list of backend names (no live probes)."""
        names = list(candidate_names)
        if not names:
            raise ValueError("no candidate names")
        if preferred and preferred in names:
            s = self.stats_for(preferred)
            if s.consecutive_failures < 3:
                return preferred
        best_name = names[0]
        best_score = -1e18
        for n in names:
            sc = self.score(n, intent)
            if sc > best_score:
                best_score = sc
                best_name = n
        return best_name

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "backends": {k: v.to_dict() for k, v in self._stats.items()},
                "intent_preference": {k.value: v for k, v in INTENT_PREFERENCE.items()},
            }


_GLOBAL_ROUTER: Optional[BackendRouter] = None
_RLOCK = threading.Lock()


def get_global_router() -> BackendRouter:
    global _GLOBAL_ROUTER
    with _RLOCK:
        if _GLOBAL_ROUTER is None:
            _GLOBAL_ROUTER = BackendRouter()
        return _GLOBAL_ROUTER


def select_backend_routed(
    env: Dict[str, Any],
    memory: Any,
    preferred: Optional[str] = None,
    *,
    user_text: str = "",
    force_local: bool = False,
) -> Any:
    """
    Drop-in enhancement over monolith.select_backend:
    uses dynamic scoring when multiple candidates are available.
    Falls back to monolith select_backend if import works.
    """
    router = get_global_router()
    intent = router.classify_intent(user_text, force_local=force_local)
    try:
        from nova_pkg.monolith import all_backends, select_backend, OfflineBackend
    except Exception:
        from nova_pkg.core.backends import select_backend  # type: ignore

        return select_backend(env, memory, preferred=preferred)

    try:
        candidates = all_backends(memory)
    except Exception:
        return select_backend(env, memory, preferred=preferred)

    try:
        chosen = router.pick(
            candidates,
            intent=intent,
            preferred=preferred,
        )
        return chosen
    except Exception:
        return select_backend(env, memory, preferred=preferred)


__all__ = [
    "IntentClass",
    "BackendStats",
    "BackendRouter",
    "INTENT_PREFERENCE",
    "get_global_router",
    "select_backend_routed",
]
