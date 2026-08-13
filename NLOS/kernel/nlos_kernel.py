#!/usr/bin/env python3
"""nlos_kernel — Einstieg auf den restaurierten NLOS-Kernel.

Die Live-Kopie unter D:\\NaturalLanguageOS\\kernel hatte am 29.06.2026
mehrere 161-Byte-Stubs. Diese Blaupause enthält die reparierten Dateien
aus boot/repaired bzw. den .bak-Kopien.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def boot_info() -> dict:
    return {
        "root": str(ROOT),
        "kernel_dir": str(Path(__file__).resolve().parent),
        "restored": True,
        "note": "Use boot/unbreakable_boot.py for the staged boot chain.",
    }


def main() -> int:
    info = boot_info()
    print("NLOS kernel wrapper")
    for k, v in info.items():
        print(f"  {k}: {v}")
    try:
        from llm_kernel import LLMKernel  # type: ignore
        print("  llm_kernel: importable")
        _ = LLMKernel
    except Exception as exc:
        print(f"  llm_kernel: not importable ({exc})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
