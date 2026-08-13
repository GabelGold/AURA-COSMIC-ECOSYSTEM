"""
nova_pkg.core.embed_cache — semantic embedding LRU cache with invalidation.

Problem: recomputing embeddings for the same text on every search wastes
seconds per query. This cache is content-addressed (sha256 of model+text)
with LRU eviction and optional TTL.

Does not compute embeddings itself — pure store. Wire your embed function
through `cached_embed()`.
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


def content_key(text: str, model: str = "default") -> str:
    h = hashlib.sha256()
    h.update((model or "default").encode("utf-8"))
    h.update(b"\0")
    h.update((text or "").encode("utf-8", errors="replace"))
    return h.hexdigest()


@dataclass
class CacheEntry:
    key: str
    vector: List[float]
    model: str
    created_at: float
    last_access: float
    hits: int = 0
    meta: Dict[str, Any] = field(default_factory=dict)


class EmbeddingCache:
    """Thread-safe LRU embedding cache."""

    def __init__(
        self,
        max_entries: int = 2048,
        ttl_s: Optional[float] = 7 * 24 * 3600,
    ) -> None:
        self.max_entries = max(1, int(max_entries))
        self.ttl_s = ttl_s
        self._data: "OrderedDict[str, CacheEntry]" = OrderedDict()
        self._lock = threading.RLock()
        self.stats = {"hits": 0, "misses": 0, "evictions": 0, "invalidations": 0}

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def get(self, text: str, model: str = "default") -> Optional[List[float]]:
        key = content_key(text, model)
        with self._lock:
            ent = self._data.get(key)
            if ent is None:
                self.stats["misses"] += 1
                return None
            if self.ttl_s is not None and (time.time() - ent.created_at) > self.ttl_s:
                del self._data[key]
                self.stats["misses"] += 1
                self.stats["evictions"] += 1
                return None
            ent.last_access = time.time()
            ent.hits += 1
            self._data.move_to_end(key)
            self.stats["hits"] += 1
            return list(ent.vector)

    def put(
        self,
        text: str,
        vector: Sequence[float],
        model: str = "default",
        meta: Optional[Dict[str, Any]] = None,
    ) -> str:
        key = content_key(text, model)
        now = time.time()
        with self._lock:
            if key in self._data:
                del self._data[key]
            self._data[key] = CacheEntry(
                key=key,
                vector=list(vector),
                model=model,
                created_at=now,
                last_access=now,
                hits=0,
                meta=meta or {},
            )
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)
                self.stats["evictions"] += 1
        return key

    def invalidate(self, text: Optional[str] = None, model: Optional[str] = None) -> int:
        """
        Invalidate entries.
        - text+model: exact key
        - model only: all entries for model
        - neither: clear all
        """
        with self._lock:
            if text is not None and model is not None:
                key = content_key(text, model)
                if key in self._data:
                    del self._data[key]
                    self.stats["invalidations"] += 1
                    return 1
                return 0
            if model is not None:
                keys = [k for k, e in self._data.items() if e.model == model]
                for k in keys:
                    del self._data[k]
                self.stats["invalidations"] += len(keys)
                return len(keys)
            n = len(self._data)
            self._data.clear()
            self.stats["invalidations"] += n
            return n

    def invalidate_prefix(self, text_prefix: str, model: Optional[str] = None) -> int:
        """Invalidate by recomputing is expensive; store original text hash only.
        For prefix: clear all if prefix empty; otherwise no-op without reverse index.
        We keep a simple full clear for prefix=='' and model filter.
        """
        if not text_prefix:
            return self.invalidate(model=model)
        # without reverse text index, safest correct behavior is model-scoped clear
        return self.invalidate(model=model)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            hits = self.stats["hits"]
            misses = self.stats["misses"]
            total = hits + misses
            return {
                "size": len(self._data),
                "max_entries": self.max_entries,
                "ttl_s": self.ttl_s,
                "hits": hits,
                "misses": misses,
                "hit_rate": (hits / total) if total else 0.0,
                "evictions": self.stats["evictions"],
                "invalidations": self.stats["invalidations"],
            }

    def cached_embed(
        self,
        text: str,
        embed_fn: Callable[[str], Sequence[float]],
        model: str = "default",
    ) -> List[float]:
        """Return cached vector or compute via embed_fn and store."""
        hit = self.get(text, model)
        if hit is not None:
            return hit
        vec = list(embed_fn(text))
        self.put(text, vec, model=model)
        return vec


# Process-global default cache (shared across tools)
_GLOBAL_CACHE: Optional[EmbeddingCache] = None
_GLOBAL_LOCK = threading.Lock()


def get_global_embed_cache() -> EmbeddingCache:
    global _GLOBAL_CACHE
    with _GLOBAL_LOCK:
        if _GLOBAL_CACHE is None:
            _GLOBAL_CACHE = EmbeddingCache()
        return _GLOBAL_CACHE


__all__ = [
    "content_key",
    "CacheEntry",
    "EmbeddingCache",
    "get_global_embed_cache",
]
