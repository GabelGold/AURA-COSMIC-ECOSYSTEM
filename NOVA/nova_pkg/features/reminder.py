"""
nova_pkg.features.reminder — extracted capability tools (reminder.*).

P5/P8 extract. Bodies are verbatim from the monolith. Free names
(helpers, constants) are hydrated from monolith at import via `_hydrate()`.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Set

from nova_pkg.core.types import (
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)
from nova_pkg.core.tools_base import CapabilityTool, MemoryBackedTool
from nova_pkg.features.pathutil import cap_resolve_path, cap_truncate

_cap_resolve_path = cap_resolve_path
_cap_truncate = cap_truncate
_MemoryBackedTool = MemoryBackedTool


def _hydrate() -> None:
    """Selective hydrate: only free names referenced in this module (AST)."""
    from nova_pkg.core.mono_lazy import selective_hydrate
    selective_hydrate(globals(), module_file=__file__)


_hydrate()


class ReminderSetTool(_MemoryBackedTool):
    name = "reminder.set"
    description = "Erinnerung setzen. Zeit-Spec: 'in 10min', 'morgen 14:00', 'freitag', '2026-05-20T18:00'."
    risk = CAP_RISK_LOW
    args_schema = {"text": "Erinnerungs-Text", "when": "Zeit-Spec",
                   "recurring": "optional, gleiche Spec-Syntax für nächsten Termin"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        text = args.get("text", "").strip()
        when = args.get("when", "").strip()
        recur = args.get("recurring") or None
        if not text or not when:
            return CapResult(False, error="text und when nötig")
        due = parse_due_at(when)
        if not due:
            return CapResult(False, error="Zeit-Format nicht erkannt: " + when)
        rid = self.memory.add_reminder(text, due, recurring=recur)
        return CapResult(True, output={"id": rid, "due_at": due},
                         summary="Reminder #" + str(rid) + " gesetzt: " + due)

class ReminderListTool(_MemoryBackedTool):
    name = "reminder.list"
    description = "Alle (pending) Erinnerungen listen."
    risk = CAP_RISK_LOW
    args_schema = {"status": "optional: pending|fired|cancelled, default pending"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        st = args.get("status") or "pending"
        rows = self.memory.list_reminders(status=st)
        return CapResult(True, output=rows,
                         summary=str(len(rows)) + " Reminder (" + st + ")")

class ReminderCancelTool(_MemoryBackedTool):
    name = "reminder.cancel"
    description = "Erinnerung absagen."
    risk = CAP_RISK_LOW
    args_schema = {"id": "Reminder-ID"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            rid = int(args.get("id", 0))
        except (TypeError, ValueError):
            return CapResult(False, error="id muss Zahl sein")
        ok = self.memory.cancel_reminder(rid)
        return CapResult(ok, summary=("abgesagt #" + str(rid)) if ok else "nicht gefunden")

__all__ = ['ReminderSetTool', 'ReminderListTool', 'ReminderCancelTool']
