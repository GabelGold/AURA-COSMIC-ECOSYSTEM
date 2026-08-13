#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-forge: propose improvements. Does not rewrite production files."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]


def suggestions() -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []
    live_db = Path(r"C:\Users\cschm\AI_SYSTEM\data\nova_memory.sqlite")
    if live_db.exists():
        items.append({
            "id": "memory-link",
            "level": "info",
            "text": "Live-Memory existiert (166 MB Klasse). Nur bewusst nach NOVA/data kopieren.",
        })
    nlos_src_stub = Path(r"D:\NaturalLanguageOS\kernel\scheduler.py")
    if nlos_src_stub.exists() and nlos_src_stub.stat().st_size <= 200:
        items.append({
            "id": "nlos-live-stubs",
            "level": "warn",
            "text": "Live-NLOS auf D: hat Kernel-Stubs. Blaupause ist restauriert; D: nicht automatisch überschreiben.",
        })
    if not (ROOT / "NOVA" / "nova_pkg" / "monolith.py").exists():
        items.append({
            "id": "monolith-missing",
            "level": "error",
            "text": "nova_pkg/monolith.py fehlt — Blaupause unvollständig.",
        })
    items.append({
        "id": "destiny-isolation",
        "level": "rule",
        "text": "Destiny bleibt getrennt. Kein Merge in nova.py.",
    })
    items.append({
        "id": "a2a",
        "level": "next",
        "text": "A2A Economy ist in den Quellen als nächster Meilenstein genannt, hier nicht gebaut.",
    })
    return items


def main() -> int:
    payload: Dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "writes_code": False,
        "suggestions": suggestions(),
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
