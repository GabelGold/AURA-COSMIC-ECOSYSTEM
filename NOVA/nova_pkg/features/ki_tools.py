"""
nova_pkg.features.ki_tools — extracted capability tools (ki.*).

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


class KiRoutingProfileTool(_MemoryBackedTool):
    """KI-Routing-Profile: offline, hybrid, online, ollama, tools_only, unleash."""
    name = "ki.profile"
    description = (
        "Zeigt/wechselt NOVA KI-Routing-Profile. "
        "action=list|show|apply|recommend. name=offline_production|hybrid_auto|"
        "online_prefer|local_ollama|local_gguf|tools_only|full_unleash"
    )
    risk = CAP_RISK_LOW
    args_schema = {
        "action": "list (default) | show | apply | recommend",
        "name": "Profilname bei apply/show",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            from core.ai_profiles import (
                apply_profile, current_profile_name, detect_recommended,
                format_overview, show_profile_detail, AI_PROFILES,
            )
        except ImportError as e:
            return CapResult(False, error=str(e)[:120])
        action = (args.get("action") or "list").strip().lower()
        name = (args.get("name") or "").strip().lower()

        if action == "recommend":
            rec, reason = detect_recommended(self.memory)
            applied, err = apply_profile(self.memory, rec)
            if err:
                return CapResult(False, error=err)
            return CapResult(
                True,
                output={"recommended": rec, "reason": reason, "applied": applied},
                summary="✅ Empfohlenes Profil aktiviert: " + rec + "\n  Grund: " + reason,
            )

        if action == "apply":
            if not name:
                return CapResult(False, error="name=... fehlt. ki.profile action=list")
            applied, err = apply_profile(self.memory, name)
            if err:
                return CapResult(False, error=err)
            meta = AI_PROFILES.get(name, {})
            return CapResult(
                True,
                output={"profile": name, "applied": applied},
                summary="✅ Profil aktiv: " + meta.get("icon", "") + " "
                + meta.get("label", name) + " (" + str(len(applied)) + " Keys geändert)",
            )

        if action == "show":
            if not name:
                name = current_profile_name(self.memory)
            return CapResult(True, output={"profile": name},
                             summary=show_profile_detail(name))

        return CapResult(True, output={"profiles": list(AI_PROFILES.keys())},
                         summary=format_overview(self.memory))

class KiBudgetSetTool(_MemoryBackedTool):
    name = "ki.budget_set"
    description = ("Setzt Budget-Caps fuer eine KI. role=planner|executor|"
                   "reviewer|patrol. caps=0 bedeutet unbegrenzt.")
    risk = CAP_RISK_LOW
    args_schema = {"ki_name": "Pflicht",
                   "role": "planner|executor|reviewer|patrol (default executor)",
                   "daily_call_cap": "max Calls/Tag (0=unbegrenzt)",
                   "daily_token_cap": "max Tokens/Tag (0=unbegrenzt)",
                   "enabled": "true|false (default true)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = str(args.get("ki_name") or "").strip()
        if not name:
            return CapResult(False, error="ki_name ist Pflicht")
        role = str(args.get("role") or "executor").strip()
        if role not in ("planner", "executor", "reviewer", "patrol"):
            return CapResult(False,
                             error="role muss planner|executor|reviewer|"
                                   "patrol sein")
        try:
            calls = max(0, int(args.get("daily_call_cap", 0)))
            tokens = max(0, int(args.get("daily_token_cap", 0)))
        except (TypeError, ValueError):
            return CapResult(False, error="caps muessen Integer sein")
        enabled = str(args.get("enabled", "true")).lower() not in (
            "0", "false", "no", "off")
        self.memory.ki_budget_set(name, role=role,
                                   daily_call_cap=calls,
                                   daily_token_cap=tokens,
                                   enabled=enabled)
        return CapResult(
            True,
            output={"ki_name": name, "role": role,
                    "daily_call_cap": calls,
                    "daily_token_cap": tokens, "enabled": enabled},
            summary="🤖 Budget gesetzt: " + name + " (" + role + ") — "
                     + "Calls: " + (str(calls) if calls else "∞")
                     + " · Tokens: " + (str(tokens) if tokens else "∞"))

class KiBudgetStatusTool(_MemoryBackedTool):
    name = "ki.budget_status"
    description = ("Zeigt alle KI-Budgets mit aktueller Auslastung "
                   "(calls_today / cap, tokens_today / cap).")
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        rows = self.memory.ki_budget_all()
        if not rows:
            return CapResult(True, output={"items": []},
                             summary="🤖 Keine KI-Budgets gesetzt. "
                                      "Tipp: ki.budget_set ki_name=... "
                                      "role=... daily_call_cap=...")
        lines = ["🤖 KI-Budgets (" + str(len(rows)) + "):"]
        for r in rows:
            cc = r.get("daily_call_cap") or 0
            ct = r.get("daily_token_cap") or 0
            calls_ratio = (str(r.get("calls_today", 0)) + "/"
                            + (str(cc) if cc else "∞"))
            tokens_ratio = (str(r.get("tokens_today", 0)) + "/"
                             + (str(ct) if ct else "∞"))
            status = "✓" if r.get("enabled") else "✗"
            lines.append("  " + status + " " + r["ki_name"]
                          + " [" + (r.get("role") or "?") + "] "
                          + "calls=" + calls_ratio
                          + " · tokens=" + tokens_ratio)
        return CapResult(True, output={"items": rows},
                         summary="\n".join(lines))

class KiBudgetResetTool(_MemoryBackedTool):
    name = "ki.budget_reset"
    description = ("Setzt Tageszaehler manuell zurueck (calls_today=0, "
                   "tokens_today=0). Ohne ki_name = alle.")
    risk = CAP_RISK_LOW
    args_schema = {"ki_name": "optional (sonst alle)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = str(args.get("ki_name") or "").strip() or None
        n = self.memory.ki_budget_reset(ki_name=name)
        return CapResult(True, output={"reset": n},
                         summary="🤖 " + str(n)
                                  + " KI-Budget(s) zurueckgesetzt"
                                  + (" (" + name + ")" if name else ""))

# ========== ENDE BLOCK Q + R ==========

class KiRegisterTool(_MemoryBackedTool):
    """Registriert eine KI im Multi-KI-Bus."""
    name = "ki.register"
    description = ("Registriert eine KI fuer den Multi-KI-Orchestrator. "
                   "name=eindeutig, kind=ollama|anthropic|openai|grok|"
                   "gemini|groq|deepseek|openrouter|offline|nova. "
                   "Optional: model, endpoint, api_key_ref, meta(json).")
    # 2026-06-05: LOW — Self-Service-Setting im KI-Team-UI. Approval-Gate
    # blockierte den UI-Button.
    risk = CAP_RISK_LOW
    args_schema = {
        "name": "eindeutiger Name (z.B. 'grok_main', 'claude_helper')",
        "kind": "Backend-Typ (ollama|anthropic|grok|gemini|...)",
        "model": "optional: Modellname (z.B. 'gpt-4o-mini')",
        "endpoint": "optional: API-Endpoint (z.B. http://127.0.0.1:11434)",
        "api_key_ref": "optional: Referenz auf API-Key (config-Name)",
        "meta": "optional: weitere Metadaten als JSON",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = (args.get("name") or "").strip()
        kind = (args.get("kind") or "").strip().lower()
        if not name or not re.match(r"^[a-zA-Z0-9_\-\.]{2,60}$", name):
            return CapResult(False,
                             error="name: 2-60 Zeichen [a-zA-Z0-9_-.]")
        if not kind:
            return CapResult(False, error="kind fehlt")
        if (kind not in _KI_KIND_TO_BACKEND
                and kind not in _KI_KIND_TO_BACKEND.values()):
            return CapResult(False,
                             error="unbekannter kind '" + kind + "'. "
                             "Erlaubt: " + ",".join(
                                 sorted(set(_KI_KIND_TO_BACKEND.values()))))
        model = (args.get("model") or "").strip() or None
        endpoint = (args.get("endpoint") or "").strip() or None
        api_key_ref = (args.get("api_key_ref") or "").strip() or None
        meta = args.get("meta") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:
                meta = {"raw": meta[:200]}
        _ensure_ki_bridge_tables(self.memory)
        try:
            with self.memory._lock:
                conn = self.memory._connect()
                try:
                    with conn:
                        conn.execute(
                            "INSERT OR REPLACE INTO ki_registry("
                            "name, kind, model, endpoint, api_key_ref, "
                            "enabled, meta_json, created_at, updated_at) "
                            "VALUES(?,?,?,?,?,1,?,COALESCE("
                            "(SELECT created_at FROM ki_registry "
                            "WHERE name=?),?),?)",
                            (name, kind, model, endpoint, api_key_ref,
                             json.dumps(meta)[:2000], name, _now(), _now()))
                finally:
                    conn.close()
        except Exception as exc:
            return CapResult(False, error="DB-Fehler: " + str(exc)[:200])
        _ki_audit_log(self.memory, "register", ki=name,
                       details={"kind": kind, "model": model})
        return CapResult(
            True, output={"name": name, "kind": kind, "model": model,
                          "endpoint": endpoint},
            summary="🤖 KI '" + name + "' (" + kind + ") registriert."
                     + (" Modell=" + model if model else ""))

class KiUnregisterTool(_MemoryBackedTool):
    """Entfernt eine KI aus dem Multi-KI-Bus."""
    name = "ki.unregister"
    description = "Entfernt eine registrierte KI dauerhaft."
    risk = CAP_RISK_MEDIUM
    args_schema = {"name": "Name der KI"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = (args.get("name") or "").strip()
        if not name:
            return CapResult(False, error="name fehlt")
        _ensure_ki_bridge_tables(self.memory)
        ki = _ki_lookup(self.memory, name)
        if not ki:
            return CapResult(False, error="KI '" + name + "' nicht gefunden")
        try:
            with self.memory._lock:
                conn = self.memory._connect()
                try:
                    with conn:
                        conn.execute(
                            "DELETE FROM ki_registry WHERE name=?", (name,))
                finally:
                    conn.close()
        except Exception as exc:
            return CapResult(False, error="DB-Fehler: " + str(exc)[:200])
        _ki_audit_log(self.memory, "unregister", ki=name,
                       details={"kind": ki.get("kind")})
        return CapResult(True, output={"name": name, "removed": True},
                         summary="🗑 KI '" + name + "' entfernt.")

class KiListTool(_MemoryBackedTool):
    """Listet alle registrierten KIs."""
    name = "ki.list"
    description = ("Listet alle KIs im Multi-KI-Orchestrator inkl. "
                   "Status (enabled/disabled).")
    risk = CAP_RISK_LOW
    args_schema = {"only_enabled": "optional: 1 nur aktive"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        only_enabled = str(args.get("only_enabled") or "").strip() in (
            "1", "true", "yes")
        kis = _ki_list_registry(self.memory, only_enabled=only_enabled)
        swarm = _ki_swarm_enabled(self.memory)
        L = ["🤖 Multi-KI-Orchestrator — registrierte KIs (" + str(len(kis))
             + "):"]
        L.append("  Swarm-Mode: " + ("AN" if swarm else "AUS")
                  + "   (config-key: ki_swarm_mode)")
        for k in kis:
            mark = "✅" if int(k.get("enabled") or 0) == 1 else "❌"
            L.append(mark + " " + k["name"] + "  ("
                      + (k.get("kind") or "?") + ")"
                      + (" model=" + k["model"] if k.get("model") else ""))
        if not kis:
            L.append("  (noch keine KI registriert -- 'ki.register' nutzen)")
        return CapResult(True, output={"kis": kis,
                                        "swarm_mode": swarm,
                                        "count": len(kis)},
                         summary="\n".join(L))

class KiSendMessageTool(_MemoryBackedTool):
    """Sendet eine Nachricht von einer KI an eine andere ueber den Bus.

    Spec-Args (Phase 23): recipient, content, message_type, sender,
    reply_to_id, wait. Legacy-Aliase to_ki/from_ki/kind/parent_msg_id
    werden weiter akzeptiert (Backwards-Compat).
    """
    name = "ki.send_message"
    description = ("Sendet eine Nachricht an 'recipient'. message_type: "
                   "text|task|code|result|error (frei erweiterbar). "
                   "wait=1 dispatcht synchron und liefert die Antwort. "
                   "reply_to_id verkettet zu vorheriger msg_id.")
    # 2026-06-05: LOW — Christian-Override aus Memory (Trust-Always-
    # Ausnahme ki.send_message). UI-KI-Team-Button war sonst tot.
    risk = CAP_RISK_LOW
    args_schema = {
        "recipient": "Empfaenger-KI (registriert)",
        "content": "Inhalt der Nachricht (Text oder JSON-String)",
        "message_type": "text|task|code|result|error|question|broadcast"
                          " (default 'task')",
        "sender": "Absender (default 'nova')",
        "subject": "optional: Betreff/Kontext (max 200 Zeichen)",
        "reply_to_id": "optional: msg_id einer vorigen Nachricht (Thread)",
        "wait": "optional: 1 = synchron dispatchen + Antwort warten",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        # Spec-Args + Legacy-Aliase
        sender = (args.get("sender") or args.get("from_ki")
                   or "nova").strip() or "nova"
        recipient = (args.get("recipient") or args.get("to_ki")
                      or "").strip()
        content = args.get("content") or ""
        if not recipient:
            return CapResult(False,
                             error="recipient fehlt (oder Alias to_ki)")
        if not content or not str(content).strip():
            return CapResult(False, error="content fehlt")
        subject = (args.get("subject") or "").strip()
        msg_type = (args.get("message_type") or args.get("kind")
                     or "task").strip().lower()
        if msg_type not in _KI_MESSAGE_TYPES:
            # frei erweiterbar -- aber nicht stillschweigend auf 'task'
            # zuruecksetzen, sonst verliert man Information. Akzeptieren
            # ist ok; loggen.
            pass
        reply_to = (args.get("reply_to_id") or args.get("parent_msg_id")
                     or "").strip()
        # bool True aus JSON war früher "True" und wurde IGNORIERT
        _w = args.get("wait")
        if isinstance(_w, bool):
            wait = _w
        else:
            wait = str(_w or "").strip().lower() in ("1", "true", "yes", "on")
        # broadcast: an ALLE enabled KIs (ausser sender)
        if msg_type == "broadcast":
            kis = _ki_list_registry(self.memory, only_enabled=True)
            if not kis:
                return CapResult(False,
                                 error="keine aktive KI registriert")
            msg_ids: List[Dict[str, str]] = []
            for k in kis:
                if k["name"] == sender:
                    continue
                mid = _ki_msg_create(
                    self.memory, sender_ki=sender,
                    recipient_ki=k["name"],
                    content=str(content), message_type="task",
                    subject=subject, reply_to_id=reply_to)
                msg_ids.append({"recipient_ki": k["name"],
                                 "msg_id": mid})
                if wait:
                    _ki_dispatch_one(self.memory, _ki_msg_get(
                        self.memory, mid) or {})
            return CapResult(
                True, output={"broadcast": True,
                              "messages": msg_ids,
                              "count": len(msg_ids)},
                summary="📣 Broadcast an " + str(len(msg_ids)) + " KI(s)"
                         + (" synchron versendet" if wait
                             else " erstellt (Worker dispatcht im Hintergrund)"))
        # Einzelner Send
        ki = _ki_lookup(self.memory, recipient)
        if not ki:
            return CapResult(False,
                             error="Ziel-KI '" + recipient + "' nicht "
                             "registriert. Erst 'ki.register'.")
        msg_id = _ki_msg_create(
            self.memory, sender_ki=sender, recipient_ki=recipient,
            content=str(content), message_type=msg_type,
            subject=subject, reply_to_id=reply_to)
        if wait:
            ok, resp = _ki_dispatch_one(
                self.memory, _ki_msg_get(self.memory, msg_id) or {})
            return CapResult(
                ok, output={"msg_id": msg_id,
                            "recipient_ki": recipient,
                            "sender_ki": sender,
                            "message_type": msg_type,
                            "reply_to_id": reply_to or None,
                            "response": resp,
                            "status": "replied" if ok else "failed"},
                error=None if ok else resp,
                summary=("✉️→🤖 " + sender + " → " + recipient + "\n"
                          + "  msg_id: " + msg_id + "\n"
                          + ("  Antwort: " + str(resp)[:600]
                             if ok else "  Fehler: " + str(resp)[:200])))
        return CapResult(
            True, output={"msg_id": msg_id,
                          "recipient_ki": recipient,
                          "sender_ki": sender,
                          "message_type": msg_type,
                          "reply_to_id": reply_to or None,
                          "status": "pending"},
            summary="✉️ msg_id=" + msg_id + " an '" + recipient
                     + "' eingestellt (Worker dispatcht im Hintergrund).")


# Legacy-Alias-Tool fuer Backwards-Compat (frueher 'ki.send').

class KiInboxTool(_MemoryBackedTool):
    """Liest die Inbox einer KI (oder alle Messages)."""
    name = "ki.inbox"
    description = ("Listet Messages im Multi-KI-Bus, optional gefiltert "
                   "nach ki=/recipient=NAME und status=pending|processing|"
                   "replied|failed.")
    risk = CAP_RISK_LOW
    args_schema = {
        "ki": "optional: Filter auf KI-Name (beide Richtungen)",
        "recipient": "optional: Alias für ki= (nur Empfänger-Filter; UI sendet das)",
        "status": "optional: pending|processing|replied|failed",
        "limit": "optional: max Anzahl (default 30, max 500)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        # UI sendet oft recipient=ollama-heavy — früher ignoriert
        ki = (args.get("ki") or args.get("recipient")
              or args.get("to") or "").strip()
        recipient_only = bool(args.get("recipient") or args.get("to")) and not args.get("ki")
        status = (args.get("status") or "").strip().lower()
        try:
            limit = int(args.get("limit") or 30)
        except (TypeError, ValueError):
            limit = 30
        if recipient_only and ki:
            rows = _ki_msg_list_recipient(self.memory, recipient=ki,
                                          status=status, limit=limit)
        else:
            rows = _ki_msg_list(self.memory, ki=ki, status=status,
                                 limit=limit)
        L = ["📬 KI-Inbox (" + str(len(rows)) + " Nachrichten"
             + (", ki=" + ki if ki else "")
             + (", status=" + status if status else "") + "):"]
        for r in rows[:30]:
            preview = (r.get("content") or "")[:80].replace("\n", " ")
            resp = (r.get("response_text") or "")[:60].replace("\n", " ")
            L.append("  [" + str(r.get("timestamp", ""))[:16] + "] "
                      + r.get("sender_ki", "?") + " → "
                      + r.get("recipient_ki", "?")
                      + "  [" + str(r.get("message_type", "?")) + "/"
                      + str(r.get("status", "?")) + "]")
            if r.get("reply_to_id"):
                L.append("    ⮌ reply_to: "
                          + r.get("reply_to_id"))
            if preview:
                L.append("    ↳ " + preview
                          + ("…" if len(r.get("content") or "") > 80
                             else ""))
            if resp:
                L.append("    ✓ " + resp
                          + ("…" if len(r.get("response_text") or "") > 60
                             else ""))
        return CapResult(True, output={"messages": rows,
                                        "count": len(rows)},
                         summary="\n".join(L))

class KiAuditTool(_MemoryBackedTool):
    """Liest das Audit-Log des Multi-KI-Bus."""
    name = "ki.audit"
    description = "Audit-Log des Multi-KI-Bus (letzte N Ereignisse)."
    risk = CAP_RISK_LOW
    args_schema = {"limit": "optional: max Anzahl (default 50)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            limit = max(1, min(int(args.get("limit") or 50), 500))
        except (TypeError, ValueError):
            limit = 50
        _ensure_ki_bridge_tables(self.memory)
        try:
            with self.memory._lock:
                conn = self.memory._connect()
                try:
                    rows = conn.execute(
                        "SELECT * FROM ki_audit ORDER BY id DESC LIMIT ?",
                        (limit,)).fetchall()
                    items = [dict(r) for r in rows]
                finally:
                    conn.close()
        except Exception as exc:
            return CapResult(False, error="DB-Fehler: " + str(exc)[:200])
        L = ["📜 KI-Bridge Audit-Log (" + str(len(items)) + " Eintraege):"]
        for r in items[:25]:
            L.append("  [" + str(r.get("ts", ""))[:19] + "] "
                      + str(r.get("action", ""))
                      + ("  ki=" + r.get("ki") if r.get("ki") else "")
                      + ("  msg=" + r.get("msg_id")[:10]
                         if r.get("msg_id") else ""))
        return CapResult(True, output={"audit": items,
                                        "count": len(items)},
                         summary="\n".join(L))

class KiSwarmToggleTool(_MemoryBackedTool):
    """Schaltet den globalen Swarm-Mode an/aus."""
    name = "ki.swarm_toggle"
    description = ("Schaltet den globalen Swarm-Mode an/aus. Wenn AN, "
                   "verteilt der Worker auch implizite Tasks an mehrere "
                   "registrierte KIs.")
    risk = CAP_RISK_MEDIUM
    args_schema = {"action": "on | off"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        action = (args.get("action") or "").strip().lower()
        if action not in ("on", "off"):
            return CapResult(False, error="action: on | off")
        self.memory.set_config("ki_swarm_mode",
                                 "on" if action == "on" else "off")
        _ki_audit_log(self.memory,
                       "swarm_" + action,
                       details={"by": "ki.swarm_toggle"})
        return CapResult(True,
                         output={"swarm_mode": action},
                         summary=("🐝 Swarm-Mode = "
                                  + ("AN" if action == "on" else "AUS")))

class MultiagentQuorumTool(_MemoryBackedTool):
    """crewAI-Pattern: Multiple KIs antworten parallel auf eine Frage,
    NOVA gruppiert ähnliche Antworten lexikalisch und gibt das Majority-
    Quorum + Dissenters zurück. Statt Aggregation (Synthese) bekommt
    der User Klarheit: 'Wer stimmt überein, wer widerspricht?'.
    2026-05-31 Runde 54."""
    name = "multiagent.quorum"
    description = ("Mehrere KIs antworten parallel. NOVA clustert ihre "
                   "Antworten lexikalisch (Jaccard-Similarity), wählt "
                   "das Majority-Cluster, listet Dissenters separat. "
                   "Anders als orchestrate: kein Aggregator nötig.")
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "question": "Die Frage an alle KIs",
        "participants": "optional: CSV/JSON KI-Namen, default alle aktiven",
        "max_kis": "default 5, max 12",
        "similarity_threshold": ("0.0-1.0, Jaccard-Schwelle für Clustering "
                                  "(default 0.3 — recht permissiv)"),
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        question = (args.get("question") or "").strip()
        if not question:
            return CapResult(False, error="question fehlt")
        try:
            max_kis = max(2, min(int(args.get("max_kis") or 5), 12))
        except Exception:
            max_kis = 5
        try:
            threshold = max(0.0, min(1.0,
                                       float(args.get("similarity_threshold")
                                              or 0.3)))
        except Exception:
            threshold = 0.3
        # Participants holen
        participants_arg = args.get("participants") or ""
        participants: List[str] = []
        if isinstance(participants_arg, list):
            participants = [str(x).strip() for x in participants_arg
                             if str(x).strip()]
        elif isinstance(participants_arg, str):
            s = participants_arg.strip()
            if s:
                if s.startswith("["):
                    try:
                        participants = [str(x).strip()
                                         for x in json.loads(s)
                                         if str(x).strip()]
                    except Exception:
                        participants = []
                else:
                    participants = [p.strip() for p in s.split(",")
                                     if p.strip()]
        if not participants:
            # Default: alle aktiven KIs aus ki_registry
            try:
                with self.memory._lock:
                    conn = self.memory._connect()
                    try:
                        rows = conn.execute(
                            "SELECT name FROM ki_registry "
                            "WHERE active=1 LIMIT ?",
                            (max_kis,)).fetchall()
                        participants = [r["name"] for r in rows]
                    finally:
                        conn.close()
            except Exception:
                participants = []
        if not participants:
            return CapResult(False,
                             error="Keine aktiven KIs für Quorum gefunden. "
                                   "Tipp: ki.send_message setzt KIs auf.")
        participants = participants[:max_kis]
        # An jede KI eine ki.send_message schicken (synchron, sequenziell —
        # parallel ist invasiv ohne async)
        send_tool = _CAP_REGISTRY.get("ki.send_message")
        if not send_tool:
            return CapResult(False, error="ki.send_message Tool nicht verfügbar")
        answers: List[Dict[str, Any]] = []
        for ki_name in participants:
            try:
                _res = send_tool.execute({
                    "recipient_ki": ki_name,
                    "message": question,
                    "message_type": "question",
                })
                if _res.success:
                    answer_text = (_res.output or {}).get("response", "") \
                        if isinstance(_res.output, dict) else ""
                    if not answer_text:
                        answer_text = _res.summary or ""
                    answers.append({"ki": ki_name,
                                    "text": str(answer_text)[:2000],
                                    "ok": True})
                else:
                    answers.append({"ki": ki_name,
                                    "text": _res.error or "",
                                    "ok": False})
            except Exception as exc:
                answers.append({"ki": ki_name,
                                "text": str(exc)[:200],
                                "ok": False})
        # Clustering: Jaccard-Similarity über Token-Sets
        def _tokens(t: str) -> set:
            return set(re.findall(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß]{2,}",
                                    (t or "").lower()))
        valid = [a for a in answers if a["ok"] and a["text"]]
        clusters: List[List[Dict[str, Any]]] = []
        for a in valid:
            ta = _tokens(a["text"])
            placed = False
            for cl in clusters:
                # Vergleiche mit cluster-Centroid (Union der Tokens des
                # ersten Antwort-Token-Sets)
                first_t = _tokens(cl[0]["text"])
                if not first_t or not ta:
                    continue
                jac = (len(ta & first_t)
                       / max(1, len(ta | first_t)))
                if jac >= threshold:
                    cl.append(a)
                    placed = True
                    break
            if not placed:
                clusters.append([a])
        # Sort: größtes Cluster zuerst
        clusters.sort(key=lambda c: -len(c))
        majority = clusters[0] if clusters else []
        dissent = [a for c in clusters[1:] for a in c]
        failed = [a for a in answers if not a["ok"]]
        return CapResult(True,
                         output={
                             "question": question,
                             "participants": participants,
                             "answer_count": len(answers),
                             "valid_count": len(valid),
                             "failed": failed,
                             "majority": {
                                 "size": len(majority),
                                 "kis": [a["ki"] for a in majority],
                                 "representative_answer":
                                 majority[0]["text"] if majority else "",
                             },
                             "dissent": [
                                 {"ki": a["ki"], "text": a["text"]}
                                 for a in dissent],
                             "cluster_count": len(clusters),
                             "quorum_pct": round(
                                 100.0 * len(majority) / len(valid), 1
                             ) if valid else 0,
                         },
                         summary=("👥 Quorum: "
                                  + str(len(majority)) + "/" + str(len(valid))
                                  + " stimmen überein"
                                  + (" (" + ", ".join(a["ki"]
                                                       for a in majority)
                                     + ")" if majority else "")))

class MultiagentOrchestrateTool(_MemoryBackedTool):
    """Verteilt ein Goal an mehrere KIs parallel und aggregiert Antworten.
    Block U: optional Reviewer-Schritt + ApprovalGate-Integration."""
    name = "multiagent.orchestrate"
    description = ("Verteilt ein Goal an mehrere registrierte KIs "
                   "(participants oder alle aktiven) und aggregiert die "
                   "Antworten. aggregator=NAME schickt die Antworten "
                   "abschliessend an eine Aggregator-KI fuer Synthese. "
                   "reviewer=NAME (oder nova_config 'reviewer_ki_name') "
                   "prueft das Ergebnis. require_approval=true schreibt "
                   "einen pending_approval-Eintrag.")
    # 2026-06-05: LOW — UI-KI-Team-Button. require_approval=true behält
    # eigenen Approval-Mechanismus innerhalb des Tools.
    risk = CAP_RISK_LOW
    args_schema = {
        "goal": "Das Ziel/die Frage die alle KIs bearbeiten sollen",
        "participants": "optional: Liste von KI-Namen (CSV oder JSON-Array). "
                          "Default: alle aktiven KIs",
        "aggregator": "optional: KI-Name die alle Antworten zusammenfasst",
        "max_kis": "optional: max Anzahl Teilnehmer (default 5)",
        "reviewer": "optional: KI-Name die das Endergebnis prueft. "
                     "Default aus nova_config 'reviewer_ki_name'",
        "require_approval": "true|false (default false). Schreibt "
                              "pending_approval-Eintrag fuer den User.",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        goal = (args.get("goal") or "").strip()
        if not goal:
            return CapResult(False, error="goal fehlt")
        try:
            max_kis = max(1, min(int(args.get("max_kis") or 5), 12))
        except (TypeError, ValueError):
            max_kis = 5
        # participants normalisieren
        participants_arg = args.get("participants") or ""
        participants: List[str] = []
        if isinstance(participants_arg, list):
            participants = [str(x).strip() for x in participants_arg
                             if str(x).strip()]
        elif isinstance(participants_arg, str):
            s = participants_arg.strip()
            if s.startswith("["):
                try:
                    participants = [str(x).strip()
                                      for x in json.loads(s)
                                      if str(x).strip()]
                except Exception:
                    participants = []
            elif s:
                participants = [p.strip() for p in s.split(",")
                                  if p.strip()]
        if not participants:
            # Alle aktiven KIs nehmen
            kis = _ki_list_registry(self.memory, only_enabled=True)
            participants = [k["name"] for k in kis][:max_kis]
        participants = participants[:max_kis]
        if not participants:
            return CapResult(False,
                             error="keine Teilnehmer "
                             "(participants leer + keine KIs registriert)")
        # ── Block AB: Budget-Pre-Check fuer Teilnehmer ───────────────────
        budget_blocked: Dict[str, str] = {}
        _allowed: List[str] = []
        for _p in participants:
            try:
                _ok_b, _reason_b = self.memory.ki_budget_check(_p)
            except Exception as _exc_b:
                _ok_b, _reason_b = True, ("budget-check-fehler: "
                                          + str(_exc_b)[:80])
            if _ok_b:
                _allowed.append(_p)
            else:
                budget_blocked[_p] = _reason_b
        if not _allowed:
            return CapResult(
                False,
                error=("alle Teilnehmer durch Budget geblockt: "
                       + ", ".join(_n + " (" + _r + ")"
                                    for _n, _r in budget_blocked.items())))
        participants = _allowed
        # ── /Block AB ─────────────────────────────────────────────────────
        aggregator = (args.get("aggregator") or "").strip() or None
        # Dispatch parallel mit ThreadPool fuer kurze Antwortzeiten
        results: Dict[str, Dict[str, Any]] = {}
        msg_ids: Dict[str, str] = {}
        for p in participants:
            mid = _ki_msg_create(
                self.memory, sender_ki="nova", recipient_ki=p,
                content=goal, message_type="task",
                subject="multiagent.orchestrate",
                meta={"orchestrator": True,
                       "participants": participants})
            msg_ids[p] = mid

        def _worker(pname: str) -> None:
            row = _ki_msg_get(self.memory, msg_ids[pname]) or {}
            ok, resp = _ki_dispatch_one(self.memory, row)
            results[pname] = {"ok": ok, "response": resp,
                               "msg_id": msg_ids[pname]}
            # Block AB: Budget-Verbrauch tracken (nur 1 Call pro Dispatch)
            try:
                self.memory.ki_budget_record(pname, calls=1, tokens=0)
            except Exception:
                pass

        threads = []
        for p in participants:
            t = threading.Thread(target=_worker, args=(p,),
                                  daemon=True, name="orch-" + p)
            t.start()
            threads.append(t)
        # Warten mit globalem Timeout
        for t in threads:
            t.join(timeout=120.0)
        # Fehlende ergaenzen
        for p in participants:
            if p not in results:
                results[p] = {"ok": False,
                               "response": "timeout/no-response",
                               "msg_id": msg_ids.get(p, "")}
        # Synthese durch Aggregator (optional)
        synthesis = ""
        aggregator_blocked = ""
        if aggregator:
            # Block AB: Aggregator-Budget-Pre-Check
            try:
                _ok_a, _reason_a = self.memory.ki_budget_check(aggregator)
            except Exception:
                _ok_a, _reason_a = True, ""
            if not _ok_a:
                aggregator_blocked = _reason_a
        if aggregator and not aggregator_blocked:
            joined_parts = []
            for p in participants:
                r = results.get(p, {})
                joined_parts.append("[" + p + "] " + str(r.get("response",
                                                                 ""))[:1500])
            agg_input = ("Goal:\n" + goal + "\n\nAntworten der KIs:\n"
                          + "\n\n".join(joined_parts)
                          + "\n\nFasse die Antworten zu einer kohaerenten "
                          "Synthese mit Pro/Contra und einer Empfehlung "
                          "zusammen.")
            mid = _ki_msg_create(
                self.memory, sender_ki="nova", recipient_ki=aggregator,
                content=agg_input, message_type="task",
                subject="multiagent.synthesis",
                reply_to_id=next(iter(msg_ids.values()), ""),
                meta={"aggregator": True,
                       "orchestration_msg_ids": list(msg_ids.values())})
            ok, synthesis = _ki_dispatch_one(
                self.memory, _ki_msg_get(self.memory, mid) or {})
            if not ok:
                synthesis = "(Aggregator-Fehler: " + str(synthesis)[:200] + ")"
            else:
                # Block AB: Budget-Verbrauch fuer Aggregator-Call
                try:
                    self.memory.ki_budget_record(
                        aggregator, calls=1, tokens=0)
                except Exception:
                    pass
        L = ["🧠 multiagent.orchestrate — " + str(len(participants))
             + " Teilnehmer:"]
        for p in participants:
            r = results.get(p, {})
            mark = "✅" if r.get("ok") else "⚠️"
            L.append(mark + " " + p + ": "
                      + str(r.get("response", ""))[:120].replace("\n", " ")
                      + ("…" if len(str(r.get("response", ""))) > 120
                         else ""))
        # ── Block AB: Budget-geblockte Teilnehmer/Aggregator anzeigen ────
        if budget_blocked:
            L.append("")
            L.append("🚫 Budget-geblockt (kein Dispatch):")
            for _bp, _br in budget_blocked.items():
                L.append("• " + _bp + ": " + _br)
        if aggregator_blocked:
            L.append("")
            L.append("🚫 Aggregator '" + (aggregator or "?")
                     + "' Budget-geblockt: " + aggregator_blocked)
        # ── /Block AB ─────────────────────────────────────────────────────
        if synthesis:
            L.append("")
            L.append("🧬 Synthese (" + (aggregator or "?") + "):")
            L.append(synthesis[:2000])
        # ── Block U: Reviewer-Schritt + ApprovalGate ─────────────────────
        reviewer_arg = (args.get("reviewer") or "").strip()
        if not reviewer_arg:
            try:
                reviewer_arg = (self.memory.get_config(
                    "reviewer_ki_name", "") or "").strip()
            except Exception:
                reviewer_arg = ""
        # Endergebnis zum Pruefen: Synthese bevorzugt, sonst joined results
        final_text = synthesis or "\n\n".join(
            ("[" + p + "] " + str(results.get(p, {}).get("response", ""))
                [:1500]) for p in participants)
        review: Dict[str, Any] = {"reviewer": "", "verdict": "skipped",
                                    "text": ""}
        if reviewer_arg and reviewer_arg not in participants \
                and reviewer_arg != aggregator:
            # Block AB: Reviewer-Budget-Pre-Check
            try:
                _ok_rv, _reason_rv = self.memory.ki_budget_check(reviewer_arg)
            except Exception:
                _ok_rv, _reason_rv = True, ""
            if not _ok_rv:
                review["reviewer"] = reviewer_arg
                review["verdict"] = "skipped_budget"
                review["text"] = "Budget-geblockt: " + _reason_rv
            else:
                # Eigenstaendiger Reviewer-Call
                review_prompt = (
                    "Du bist Reviewer in einem Multi-Agent-Workflow.\n\n"
                    "ZIEL:\n" + goal + "\n\n"
                    "ERGEBNIS (Synthese/Aggregat):\n"
                    + str(final_text)[:3000]
                    + "\n\nAntworte EXAKT in einer dieser zwei Formen:\n"
                    "  'OK: <kurzbegruendung>'    wenn akzeptabel\n"
                    "  'NACHBESSERN: <kritik>'   wenn nicht.\n")
                try:
                    rmid = _ki_msg_create(
                        self.memory, sender_ki="nova",
                        recipient_ki=reviewer_arg,
                        content=review_prompt, message_type="review",
                        subject="multiagent.review",
                        meta={"reviewer_for": list(msg_ids.values())})
                    ok_r, resp_r = _ki_dispatch_one(
                        self.memory,
                        _ki_msg_get(self.memory, rmid) or {})
                    review["reviewer"] = reviewer_arg
                    review["text"] = str(resp_r or "")[:2000]
                    if ok_r:
                        # Block AB: Budget-Verbrauch fuer Reviewer-Call
                        try:
                            self.memory.ki_budget_record(
                                reviewer_arg, calls=1, tokens=0)
                        except Exception:
                            pass
                        up = review["text"].lstrip().upper()
                        if up.startswith("OK"):
                            review["verdict"] = "approved"
                        elif up.startswith("NACHBESSERN"):
                            review["verdict"] = "needs_revision"
                        else:
                            review["verdict"] = "unclear"
                    else:
                        review["verdict"] = "reviewer_error"
                except Exception as exc:
                    review["verdict"] = "reviewer_error"
                    review["text"] = str(exc)[:200]
        # Optional: pending_approval-Eintrag
        approval_id = 0
        require_approval = str(args.get("require_approval", "")).lower() \
            in ("1", "true", "yes", "on")
        if require_approval:
            try:
                approval_id = self.memory.add_pending_approval(
                    tool="multiagent.orchestrate",
                    args={"goal": goal[:500],
                           "participants": participants,
                           "aggregator": aggregator,
                           "reviewer": review.get("reviewer", ""),
                           "verdict": review.get("verdict", "skipped")},
                    request_text=("Multiagent-Ergebnis wartet auf "
                                   "User-Freigabe. Goal: "
                                   + goal[:200]
                                   + ((" · Reviewer: "
                                       + review.get("reviewer", "")
                                       + " ("
                                       + review.get("verdict", "?")
                                       + ")")
                                      if review.get("reviewer") else "")),
                    risk="medium")
            except Exception:
                approval_id = 0
        # Summary-Erweiterung
        if review.get("reviewer"):
            L.append("")
            L.append("🔍 Review (" + review["reviewer"] + ") — "
                     + review["verdict"] + ":")
            L.append(review["text"][:600])
        if approval_id:
            L.append("")
            L.append("⏸  pending_approval #" + str(approval_id)
                     + " — Aktion wartet auf User-Freigabe.")
        # ── /Block U ─────────────────────────────────────────────────────
        _ki_audit_log(self.memory, "orchestrate", ki="",
                       details={"participants": participants,
                                 "aggregator": aggregator,
                                 "reviewer": review.get("reviewer", ""),
                                 "verdict": review.get("verdict", ""),
                                 "approval_id": approval_id,
                                 "goal_len": len(goal),
                                 "budget_blocked": list(
                                     budget_blocked.keys()),
                                 "aggregator_blocked": bool(
                                     aggregator_blocked)})
        return CapResult(
            True, output={"participants": participants,
                          "results": results,
                          "aggregator": aggregator,
                          "synthesis": synthesis,
                          "review": review,
                          "approval_id": approval_id,
                          "msg_ids": msg_ids,
                          "budget_blocked": budget_blocked,
                          "aggregator_blocked": aggregator_blocked},
            summary="\n".join(L))


# ============================================================================
# RUFLO BRIDGE — Multi-Agent Bridge zu ruvnet/ruflo (MIT, npm-basiert).
# Tools rufen die ruflo-CLI als Subprozess. Feature-Kategorie:
# 'ruflo_bridge' (default OFF). Ein-/Ausschalten:
#   features.toggle id=ruflo_bridge action=on confirm=JA-VERANTWORTUNG
#   features.toggle id=ruflo_bridge action=off
# ============================================================================

__all__ = ['KiRoutingProfileTool', 'KiBudgetSetTool', 'KiBudgetStatusTool', 'KiBudgetResetTool', 'KiRegisterTool', 'KiUnregisterTool', 'KiListTool', 'KiSendMessageTool', 'KiInboxTool', 'KiAuditTool', 'KiSwarmToggleTool', 'MultiagentQuorumTool', 'MultiagentOrchestrateTool']
