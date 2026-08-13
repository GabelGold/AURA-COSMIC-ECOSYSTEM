#!/usr/bin/env python3
"""List known source roots from the 2026-08-13 scan. Read-only."""
from __future__ import annotations

import json
from pathlib import Path

KNOWN = {
    "nova_live": r"C:\Users\cschm\NOVA",
    "nova_aisystem": r"C:\Users\cschm\AI_SYSTEM",
    "nova_usb": r"F:\NOVA_SYSTEM",
    "nova_admin_stick": r"F:\NOVA_ADMIN_STICK",
    "nlos": r"D:\NaturalLanguageOS",
    "destiny_prod": r"I:\Offline Survival System Emulator\DESTINY-OS_PROD",
    "mdsammlung": r"D:\MDSAMMLUNG",
    "kernel_project": r"E:\kernel_project",
}


def main() -> int:
    report = {k: {"path": v, "exists": Path(v).exists()} for k, v in KNOWN.items()}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
