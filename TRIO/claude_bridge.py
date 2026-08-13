#!/usr/bin/env python3
"""Claude Messages API — Env: ANTHROPIC_API_KEY."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bridge_common import post_json, provider_cfg, require_key


def chat(prompt: str) -> str:
    key = require_key("claude")
    if not key:
        return ""
    cfg = provider_cfg("claude")
    data = post_json(
        cfg["url"],
        {
            "model": cfg["model"],
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        },
        {
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
    )
    blocks = data.get("content") or []
    texts = [b.get("text", "") for b in blocks if isinstance(b, dict)]
    return "\n".join(t for t in texts if t) or json.dumps(data)[:500]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("prompt", nargs="?", default="Antworte mit einem Wort: bereit")
    args = p.parse_args()
    out = chat(args.prompt)
    if not out:
        return 2
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
