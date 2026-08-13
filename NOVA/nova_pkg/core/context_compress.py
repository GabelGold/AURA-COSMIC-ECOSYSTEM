"""
nova_pkg.core.context_compress — contextual prompt compression.

When conversations grow, stuffing every turn into the prompt explodes
latency and cost. This module:

1. Keeps recent turns verbatim (headroom for dialogue continuity).
2. Compresses older turns into dense bullet summaries (stdlib extractive).
3. Optionally accepts an LLM summarizer callback for higher quality.

No forced cloud deps — pure Python summarization by default.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Union


TurnLike = Union[Dict[str, Any], Any]


def _role(t: TurnLike) -> str:
    if isinstance(t, dict):
        return str(t.get("role") or "")
    return str(getattr(t, "role", "") or "")


def _content(t: TurnLike) -> str:
    if isinstance(t, dict):
        return str(t.get("content") or "")
    return str(getattr(t, "content", "") or "")


def approx_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token for de/en mix)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def extractive_summary(text: str, max_sentences: int = 3, max_chars: int = 400) -> str:
    """
    Lightweight extractive summary: score sentences by length + keyword density.
    """
    text = (text or "").strip()
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    # split sentences
    parts = re.split(r"(?<=[.!?])\s+", text)
    if len(parts) <= max_sentences:
        return text[:max_chars] + ("…" if len(text) > max_chars else "")
    keywords = {
        "nova", "fehler", "error", "wichtig", "todo", "fix", "memory",
        "backend", "christian", "muss", "soll", "nicht", "ja", "nein",
    }
    scored = []
    for i, s in enumerate(parts):
        s = s.strip()
        if not s:
            continue
        low = s.lower()
        score = min(len(s), 200) / 50.0
        score += sum(1 for k in keywords if k in low) * 2
        score += 1.0 if i == 0 else 0  # prefer first
        scored.append((score, i, s))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen = sorted(scored[:max_sentences], key=lambda x: x[1])
    out = " ".join(s for _, _, s in chosen)
    if len(out) > max_chars:
        out = out[: max_chars - 1] + "…"
    return out


@dataclass
class CompressResult:
    turns: List[Dict[str, str]]  # role, content (possibly compressed)
    original_tokens: int
    compressed_tokens: int
    kept_verbatim: int
    summarized: int
    strategy: str

    @property
    def ratio(self) -> float:
        if self.original_tokens <= 0:
            return 1.0
        return self.compressed_tokens / float(self.original_tokens)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "turns": self.turns,
            "original_tokens": self.original_tokens,
            "compressed_tokens": self.compressed_tokens,
            "kept_verbatim": self.kept_verbatim,
            "summarized": self.summarized,
            "ratio": round(self.ratio, 4),
            "strategy": self.strategy,
        }


def compress_turns(
    turns: Sequence[TurnLike],
    *,
    max_tokens: int = 3000,
    keep_recent: int = 8,
    summarizer: Optional[Callable[[str], str]] = None,
) -> CompressResult:
    """
    Compress a turn list to fit approximately max_tokens.

    Recent `keep_recent` turns stay verbatim. Older turns become
    role-tagged summaries (extractive or via summarizer callback).
    """
    items = list(turns or [])
    original = sum(approx_tokens(_content(t)) for t in items)
    if not items:
        return CompressResult([], 0, 0, 0, 0, "empty")

    if original <= max_tokens:
        out = [{"role": _role(t), "content": _content(t)} for t in items]
        return CompressResult(out, original, original, len(items), 0, "passthrough")

    keep_recent = max(1, int(keep_recent))
    if len(items) <= keep_recent:
        # still too big — hard truncate each
        out = []
        for t in items:
            c = _content(t)
            if approx_tokens(c) > max_tokens // max(1, len(items)):
                c = extractive_summary(c, max_chars=max(80, (max_tokens * 4) // len(items)))
            out.append({"role": _role(t), "content": c})
        ct = sum(approx_tokens(x["content"]) for x in out)
        return CompressResult(out, original, ct, 0, len(out), "truncate_all")

    old = items[:-keep_recent]
    recent = items[-keep_recent:]
    sum_fn = summarizer or (lambda s: extractive_summary(s))

    # budget for old half of tokens
    recent_toks = sum(approx_tokens(_content(t)) for t in recent)
    budget_old = max(200, max_tokens - recent_toks)

    compressed_old: List[Dict[str, str]] = []
    used = 0
    summarized = 0
    # group consecutive old turns into chunks of ~3 for denser summary
    chunk: List[TurnLike] = []
    for t in old:
        chunk.append(t)
        if len(chunk) >= 3:
            blob = "\n".join(f"{_role(x)}: {_content(x)}" for x in chunk)
            sm = sum_fn(blob)
            if not sm.startswith("[summary]"):
                sm = "[summary] " + sm
            tok = approx_tokens(sm)
            if used + tok > budget_old and compressed_old:
                break
            compressed_old.append({"role": "system", "content": sm})
            used += tok
            summarized += len(chunk)
            chunk = []
    if chunk:
        blob = "\n".join(f"{_role(x)}: {_content(x)}" for x in chunk)
        sm = sum_fn(blob)
        if not sm.startswith("[summary]"):
            sm = "[summary] " + sm
        compressed_old.append({"role": "system", "content": sm})
        summarized += len(chunk)

    out = compressed_old + [{"role": _role(t), "content": _content(t)} for t in recent]
    # final enforce
    while out and sum(approx_tokens(x["content"]) for x in out) > max_tokens and len(out) > keep_recent:
        out.pop(0)

    ct = sum(approx_tokens(x["content"]) for x in out)
    return CompressResult(
        turns=out,
        original_tokens=original,
        compressed_tokens=ct,
        kept_verbatim=len(recent),
        summarized=summarized,
        strategy="layered_extractive" if summarizer is None else "layered_llm",
    )


def turns_to_prompt(turns: Sequence[Dict[str, str]]) -> str:
    """Render compressed turns as a simple transcript string."""
    lines = []
    for t in turns:
        role = t.get("role") or "user"
        content = t.get("content") or ""
        lines.append(f"{role.upper()}: {content}")
    return "\n".join(lines)


__all__ = [
    "approx_tokens",
    "extractive_summary",
    "CompressResult",
    "compress_turns",
    "turns_to_prompt",
]
