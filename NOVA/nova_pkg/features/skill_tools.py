"""
nova_pkg.features.skill_tools — extracted capability tools (skill.*).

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


class SkillAutoLearnTool(_MemoryBackedTool):
    """Voyager-Curriculum-Pattern: analysiert tool_audit der letzten N Stunden,
    erkennt wiederkehrende Tool-Sequenzen (Bigramme + Trigramme die ≥3× in
    Reihenfolge auftraten), schlägt vor sie als Skill-Chain zu speichern.
    2026-05-31 Runde 51 — NOVA lernt automatisch aus Christens Nutzungsmuster."""
    name = "skill.auto_learn"
    description = ("Analysiert Tool-Audit auf wiederkehrende Sequenzen "
                   "(≥3× gleiche Reihenfolge), schlägt Skill-Chains vor.")
    risk = CAP_RISK_LOW
    args_schema = {"hours": "Lookback (default 168 = 7 Tage)",
                   "min_count": "Mindestens N Wiederholungen (default 3)",
                   "max_chain_len": "Max Schritte pro Skill (default 5)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            hours = max(1, min(720, int(args.get("hours", 168))))
            min_count = max(2, int(args.get("min_count", 3)))
            max_len = max(2, min(10, int(args.get("max_chain_len", 5))))
        except Exception:
            hours, min_count, max_len = 168, 3, 5
        cutoff = (datetime.now(timezone.utc)
                  - timedelta(hours=hours)).isoformat()
        # Lade alle erfolgreichen Tool-Calls in zeitlicher Reihenfolge
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                rows = conn.execute(
                    "SELECT tool, timestamp FROM tool_audit "
                    "WHERE success=1 AND timestamp >= ? ORDER BY id ASC",
                    (cutoff,)).fetchall()
            finally:
                conn.close()
        tools_seq = [r["tool"] for r in rows]
        if len(tools_seq) < min_count:
            return CapResult(True, output={"sequences": [], "count": 0},
                             summary="🎓 Zu wenige Tool-Calls für Learning")
        # Filter: skip own-tools die self-meta sind (würden alles dominieren)
        SKIP = {"nova.diagnose_report", "nova.health_report",
                "nova.tool_inventory", "memory.health",
                "anomaly.list", "nova.what_can_i_do",
                "skill.list_chains", "skill.auto_learn",
                "tool.perf_report", "llm.cost_report",
                "memory.pressure", "nova.fleet_status",
                "nova.spoken_briefing", "nova.recent_traces"}
        tools_seq = [t for t in tools_seq if t not in SKIP]
        # Bigram + Trigram + 4-Gram Frequency
        from collections import Counter
        ngram_counts: Dict[int, Counter] = {n: Counter()
                                              for n in range(2, max_len + 1)}
        for n in range(2, max_len + 1):
            for i in range(len(tools_seq) - n + 1):
                ng = tuple(tools_seq[i:i + n])
                # Skip wenn alle gleich (e.g. desktop.move spam)
                if len(set(ng)) < 2:
                    continue
                ngram_counts[n][ng] += 1
        # Sammle wiederkehrende
        suggestions = []
        for n in range(max_len, 1, -1):  # längere zuerst
            for ng, cnt in ngram_counts[n].most_common():
                if cnt < min_count:
                    continue
                # Skip wenn schon als kürzere Sub-Sequenz vorgeschlagen
                if any(set(ng).issubset(set(s["tools"])) and len(s["tools"]) > n
                       for s in suggestions):
                    continue
                suggestions.append({
                    "tools": list(ng),
                    "occurrences": cnt,
                    "length": n,
                    "proposed_name": "auto_"
                                      + "_".join(t.replace(".", "_")
                                                  for t in ng)[:60],
                    "preview_steps": [{"tool": t, "args": {}} for t in ng],
                })
                if len(suggestions) >= 10:
                    break
            if len(suggestions) >= 10:
                break
        return CapResult(True,
                         output={"sequences": suggestions,
                                 "count": len(suggestions),
                                 "analyzed_tools": len(tools_seq),
                                 "lookback_hours": hours},
                         summary=("🎓 " + str(len(suggestions))
                                  + " wiederkehrende Sequenzen aus "
                                  + str(len(tools_seq)) + " Tool-Calls"))

class SkillSaveChainTool(_MemoryBackedTool):
    """Voyager-Pattern: Tool-Chain als wiederverwendbaren Skill speichern.
    2026-05-31 Runde 45 — bisher hatte NOVA nur Text-Templates,
    keine ausführbaren Tool-Sequenzen."""
    name = "skill.save_chain"
    description = ("Tool-Kette als Skill speichern. Beispiel: name='morgens', "
                   "steps=[{tool:'reminder.list',args:{}}, "
                   "{tool:'email.read',args:{'limit':5}}]")
    risk = CAP_RISK_LOW
    args_schema = {
        "name": "Eindeutiger Skill-Name (snake_case)",
        "description": "optional: was macht diese Kette",
        "steps": ("Liste von {tool, args, on_fail} — on_fail: "
                  "'abort' (default) | 'continue'"),
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = (args.get("name") or "").strip()
        if not name:
            return CapResult(False, error="name pflicht")
        if not re.match(r"^[a-z0-9_]+$", name):
            return CapResult(False, error="name muss snake_case sein "
                              "(nur a-z, 0-9, _)")
        steps = args.get("steps")
        if not isinstance(steps, list) or not steps:
            return CapResult(False, error="steps muss nicht-leere Liste sein")
        # Validate jedes step
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                return CapResult(False, error=f"step #{i} kein dict")
            if not step.get("tool"):
                return CapResult(False, error=f"step #{i} ohne tool")
        description = (args.get("description") or "").strip()
        steps_json = json.dumps(steps, ensure_ascii=False)
        try:
            with self.memory._lock:
                conn = self.memory._connect()
                with conn:
                    cur = conn.execute(
                        "INSERT INTO skill_chains(name, description, "
                        "steps_json, created_at) VALUES(?,?,?,?) "
                        "ON CONFLICT(name) DO UPDATE SET "
                        "description=excluded.description, "
                        "steps_json=excluded.steps_json",
                        (name, description, steps_json, _now()))
                    sid = cur.lastrowid
                conn.close()
            return CapResult(True,
                             output={"id": sid, "name": name,
                                     "step_count": len(steps)},
                             summary="🧩 Skill '" + name + "' gespeichert ("
                                      + str(len(steps)) + " Schritte)")
        except Exception as exc:
            return CapResult(False, error="DB-Fehler: " + str(exc)[:150])

class SkillListChainsTool(_MemoryBackedTool):
    """Alle gespeicherten Skill-Chains auflisten."""
    name = "skill.list_chains"
    description = "Alle Tool-Chain-Skills mit Statistiken."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                rows = conn.execute(
                    "SELECT name, description, steps_json, created_at, "
                    "last_used_at, use_count, success_count "
                    "FROM skill_chains ORDER BY use_count DESC, name").fetchall()
            finally:
                conn.close()
        chains = []
        for r in rows:
            d = dict(r)
            try:
                d["steps"] = json.loads(d.pop("steps_json", "[]"))
            except Exception:
                d["steps"] = []
            chains.append(d)
        return CapResult(True, output={"chains": chains,
                                        "count": len(chains)},
                         summary=str(len(chains)) + " Skill-Chains")

class SkillRunChainTool(_MemoryBackedTool):
    """Skill-Chain sequenziell durchs Gate ausführen.
    Jeder Schritt geht durch ApprovalGate (Trust-Liste / Auto-Allow-Low).
    `on_fail: continue` lässt Kette weiterlaufen bei Step-Fail.
    `on_fail: abort` (default) bricht ab."""
    name = "skill.run_chain"
    description = "Gespeicherte Tool-Kette ausführen."
    risk = CAP_RISK_MEDIUM  # kann viel Tools auf einmal aufrufen
    args_schema = {"name": "Skill-Name"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = (args.get("name") or "").strip()
        if not name:
            return CapResult(False, error="name pflicht")
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                row = conn.execute(
                    "SELECT id, steps_json FROM skill_chains WHERE name=?",
                    (name,)).fetchone()
            finally:
                conn.close()
        if not row:
            return CapResult(False, error="Skill '" + name + "' nicht gefunden")
        try:
            steps = json.loads(row["steps_json"])
        except Exception:
            return CapResult(False, error="steps_json korrupt für '"
                              + name + "'")
        gate = (_CAP_REGISTRY._tools.get("nova.diagnose_report")
                or _CAP_REGISTRY._tools.get("memory.health"))
        # Wir brauchen einen Gate-Zugriff. Workaround: dynamisch.
        from_gate = None
        try:
            # Schau ob ApprovalGate-Instance in HTTP-Handler-Klasse
            from_gate = _NovaHTTPHandler.gate
        except Exception:
            from_gate = None
        if from_gate is None:
            # Fallback: instantiiere ein ad-hoc Gate
            from_gate = ApprovalGate(self.memory, _CAP_REGISTRY)
        results = []
        success_count = 0
        for i, step in enumerate(steps):
            tool_name = step.get("tool", "")
            tool_args = step.get("args") or {}
            on_fail = step.get("on_fail", "abort")
            try:
                res = from_gate.request(
                    tool_name, tool_args,
                    request_text="skill:" + name + ":step" + str(i),
                    invoker="skill_chain")
            except Exception as exc:
                res = {"ok": False, "error": str(exc)[:200]}
            step_result = {
                "step": i, "tool": tool_name,
                "executed": res.get("executed", False),
                "ok": res.get("ok", False),
                "summary": (res.get("result") or {}).get("summary", "")[:200],
            }
            results.append(step_result)
            if step_result["ok"] and step_result["executed"]:
                success_count += 1
            elif on_fail == "abort":
                step_result["aborted_chain"] = True
                break
        # Update statistics
        try:
            with self.memory._lock:
                conn = self.memory._connect()
                with conn:
                    conn.execute(
                        "UPDATE skill_chains SET last_used_at=?, "
                        "use_count=use_count+1, "
                        "success_count=success_count+? , "
                        "last_result=? WHERE name=?",
                        (_now(),
                         1 if success_count == len(steps) else 0,
                         json.dumps(results, ensure_ascii=False)[:5000],
                         name))
                conn.close()
        except Exception:
            pass
        all_ok = success_count == len(steps)
        return CapResult(all_ok,
                         output={"name": name, "steps_executed": len(results),
                                 "steps_total": len(steps),
                                 "success_count": success_count,
                                 "results": results},
                         summary=("✓" if all_ok else "⚠")
                                  + " Skill '" + name + "': "
                                  + str(success_count) + "/" + str(len(steps))
                                  + " erfolgreich")

class SkillDeleteChainTool(_MemoryBackedTool):
    """Skill-Chain löschen. Nicht-destruktiv (entfernt nur eine User-
    definierte Sequenz, keine Daten). Daher LOW-risk (2026-05-31 R57)."""
    name = "skill.delete_chain"
    description = "Tool-Chain-Skill löschen (nicht-destruktiv)."
    risk = CAP_RISK_LOW
    args_schema = {"name": "Skill-Name"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = (args.get("name") or "").strip()
        if not name:
            return CapResult(False, error="name pflicht")
        with self.memory._lock:
            conn = self.memory._connect()
            with conn:
                cur = conn.execute(
                    "DELETE FROM skill_chains WHERE name=?", (name,))
                rc = cur.rowcount
            conn.close()
        if rc > 0:
            return CapResult(True, summary="🗑 Skill '" + name + "' gelöscht")
        return CapResult(False, error="Skill '" + name + "' nicht gefunden")

class SkillFailureListTool(_MemoryBackedTool):
    """Listet offene Skill-Failures (unfixed). Voyager-Pattern Input
    fuer skill.self_repair."""
    name = "skill.failures"
    description = ("Listet noch nicht behobene Skill-Fehler. Eingabe "
                   "fuer skill.self_repair.")
    risk = CAP_RISK_LOW
    args_schema = {"limit": "default 20"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            limit = max(1, min(100, int(args.get("limit", 20))))
        except (TypeError, ValueError):
            limit = 20
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                rows = conn.execute(
                    "SELECT f.id, f.skill_id, s.title, s.task, "
                    "f.args_json, f.error, f.occurred_at, "
                    "f.fix_attempts "
                    "FROM skill_failures f LEFT JOIN skills s "
                    "ON s.id = f.skill_id "
                    "WHERE f.fixed_at IS NULL "
                    "ORDER BY f.id DESC LIMIT ?",
                    (limit,)).fetchall()
            finally:
                conn.close()
        items = []
        L = ["⚠️  OFFENE SKILL-FEHLER (" + str(len(rows)) + ")"]
        L.append("=" * 44)
        for r in rows:
            items.append({
                "failure_id": r[0],
                "skill_id": r[1],
                "skill_title": r[2],
                "task": r[3],
                "args": r[4],
                "error": r[5],
                "occurred_at": r[6],
                "fix_attempts": r[7],
            })
            L.append("")
            L.append("#" + str(r[0]) + " skill=" + str(r[1])
                     + " '" + (r[2] or "?")[:40] + "'")
            L.append("  occur: " + (r[6] or "?")[:19]
                     + "  attempts: " + str(r[7]))
            L.append("  error: " + (r[5] or "")[:100])
        if not rows:
            L.append("")
            L.append("(keine offenen Fehler)")
        else:
            L.append("")
            L.append("Fix: 'skill.self_repair failure_id=N'")
        return CapResult(True,
                         output={"failures": items,
                                 "count": len(rows)},
                         summary="\n".join(L))

class SkillSelfRepairTool(_MemoryBackedTool):
    """Voyager-Pattern: iterative Self-Correction fuer fehlerhafte
    Skills. Nutzt ai.consult mit (skill_body + error + args) ->
    Fix-Vorschlag. Approval-Gate fuer Update.
    Risk: HIGH (schreibt Skill-Code)."""
    name = "skill.self_repair"
    description = ("Versucht einen fehlerhaften Skill via ai.consult zu "
                   "fixen. Approval-Gate fuer Update. Max 3 Versuche. "
                   "Optional: verify=1 fuer Voyager-Self-Verification "
                   "(zweiter LLM-Call prueft den Fix vorm Apply).")
    risk = CAP_RISK_HIGH
    args_schema = {
        "failure_id": "ID aus skill.failures (Pflicht)",
        "model": ("Welches AI-Modell? (default ollama wegen Kosten). "
                  "Optionen: ollama, claude, gpt, gemini, openrouter"),
        "dry_run": "1 = nur Fix-Vorschlag zeigen, kein Update",
        "verify": ("1 = Voyager-Self-Verification aktivieren — vorm "
                   "Apply fragt ein zweiter LLM-Call ob der Fix das "
                   "Problem wirklich loest. Default 0 (spart Tokens "
                   "auf alter Hardware). Bei kritischen Skills "
                   "empfohlen."),
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            fid = int(args.get("failure_id", 0))
        except (TypeError, ValueError):
            fid = 0
        if not fid:
            return CapResult(False, error="failure_id fehlt")
        model = (args.get("model") or "ollama").strip().lower()
        dry_run = str(args.get("dry_run", "")).strip() in (
            "1", "true", "yes", "ja")
        # Lade Failure + Skill
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                fr = conn.execute(
                    "SELECT f.id, f.skill_id, f.args_json, f.error, "
                    "f.fix_attempts, s.title, s.task, s.body, s.kind "
                    "FROM skill_failures f LEFT JOIN skills s "
                    "ON s.id = f.skill_id WHERE f.id=?",
                    (fid,)).fetchone()
            finally:
                conn.close()
        if not fr:
            return CapResult(False,
                             error="failure_id #" + str(fid)
                             + " nicht gefunden")
        if fr[4] >= _SKILL_REPAIR_MAX_ATTEMPTS:
            return CapResult(False,
                             error="Max Fix-Versuche ("
                             + str(_SKILL_REPAIR_MAX_ATTEMPTS)
                             + ") fuer Failure #" + str(fid)
                             + " erreicht. Manueller Eingriff "
                             "noetig.")
        skill_id = fr[1]
        args_str = fr[2] or "{}"
        error_str = fr[3] or "(kein Fehler-Text)"
        skill_title = fr[5] or "?"
        skill_body = fr[7] or ""
        skill_kind = fr[8] or "text"
        if not skill_body:
            return CapResult(False,
                             error="Skill #" + str(skill_id)
                             + " hat keinen Body — nichts zu fixen")
        # Voyager-Style Fix-Prompt
        fix_prompt = (
            "Du bist ein Code-Fix-Helfer. Hier ist ein Skill der "
            "fehlgeschlagen ist. Bitte korrigiere ihn.\n\n"
            "SKILL-KIND: " + skill_kind + "\n"
            "SKILL-TITEL: " + skill_title + "\n"
            "SKILL-BODY (aktuell):\n"
            "---\n" + skill_body[:3000] + "\n---\n\n"
            "ARGUMENTE BEIM FEHLER:\n" + args_str + "\n\n"
            "FEHLERMELDUNG:\n" + error_str + "\n\n"
            "AUFGABE: Gib NUR den korrigierten Body zurueck "
            "(ohne erklaerung, ohne Code-Fence, exakt was an "
            "Stelle des alten Body stehen soll). Wenn du "
            "fundamental nichts fixen kannst, antworte mit dem "
            "Wort UNFIXABLE."
        )
        # ai.consult ist via Capability erreichbar
        cap = _CAP_REGISTRY.get("ai.consult")
        if not cap:
            return CapResult(False, error="ai.consult nicht "
                             "verfuegbar")
        try:
            res = cap.execute({"model": model,
                                "question": fix_prompt,
                                "max_tokens": 1200})
        except Exception as e:
            return CapResult(False,
                             error="ai.consult failed: "
                             + repr(e)[:200])
        if not res.success:
            return CapResult(False,
                             error="ai.consult failed: "
                             + (res.error or "?"))
        # Antwort extrahieren
        fix_text = ""
        if res.output and isinstance(res.output, dict):
            fix_text = (res.output.get("answer")
                        or res.output.get("response")
                        or res.output.get("text") or "").strip()
        if not fix_text:
            fix_text = (res.summary or "").strip()
        if not fix_text:
            return CapResult(False,
                             error="Keine Fix-Antwort vom Modell")
        if "UNFIXABLE" in fix_text.upper()[:50]:
            return CapResult(False,
                             error="Modell sagt UNFIXABLE — "
                             "manueller Fix noetig")
        # Sanity-Check: Fix darf nicht radikal kuerzer/laenger sein
        old_len = len(skill_body)
        new_len = len(fix_text)
        if new_len < 0.3 * old_len or new_len > 4.0 * old_len:
            return CapResult(False,
                             error="Fix-Vorschlag verdaechtig "
                             "(Laenge " + str(new_len)
                             + " vs original " + str(old_len)
                             + "). Manueller Review noetig.")
        # Block ZZ-Voyager-Verify (28.05.2026): optionale Self-Verification
        # (arxiv.org/abs/2305.16291). Vor dem Update fragt ein zweiter
        # LLM-Call ob der Fix das Problem wirklich loest. Default OFF —
        # spart Tokens, opt-in fuer kritische Skills.
        verify_on = str(args.get("verify", "")).strip() in (
            "1", "true", "yes", "ja", "an", "on")
        verify_verdict = None
        verify_reason = ""
        if verify_on:
            verify_prompt = (
                "Du bist ein Code-Review-Helfer. Pruefe ob der "
                "vorgeschlagene Fix das Problem wirklich loest.\n\n"
                "ORIGINAL-SKILL (defekt):\n---\n"
                + skill_body[:1500] + "\n---\n\n"
                "FEHLERMELDUNG WAR:\n" + error_str[:600] + "\n\n"
                "ARGUMENTE BEIM FEHLER:\n" + args_str[:400] + "\n\n"
                "VORGESCHLAGENER FIX:\n---\n"
                + fix_text[:1500] + "\n---\n\n"
                "AUFGABE: Antworte EXAKT in dieser Form:\n"
                "VERDICT: JA  oder  VERDICT: NEIN\n"
                "REASON: <ein Satz Begruendung>\n"
                "Keine weiteren Worte, kein Code-Fence."
            )
            try:
                vres = cap.execute({"model": model,
                                    "question": verify_prompt,
                                    "max_tokens": 200})
            except Exception as e:
                # Verify-Call failed — nicht den Fix blockieren, nur
                # markieren. Christian entscheidet via dry_run-Preview.
                verify_verdict = "ERROR"
                verify_reason = "verify-call failed: " + repr(e)[:80]
            else:
                vtext = ""
                if vres.output and isinstance(vres.output, dict):
                    vtext = (vres.output.get("answer")
                             or vres.output.get("response")
                             or vres.output.get("text") or "").strip()
                if not vtext:
                    vtext = (vres.summary or "").strip()
                # Parse VERDICT-Zeile (case-insensitive)
                m_verdict = re.search(r"VERDICT\s*:\s*(JA|NEIN|YES|NO)",
                                       vtext, re.I)
                m_reason = re.search(r"REASON\s*:\s*(.+)",
                                       vtext, re.I)
                if m_verdict:
                    raw = m_verdict.group(1).upper()
                    verify_verdict = ("JA" if raw in ("JA", "YES")
                                       else "NEIN")
                else:
                    verify_verdict = "UNCLEAR"
                verify_reason = (m_reason.group(1).strip()[:200]
                                 if m_reason else vtext[:200])
            # Wenn klares NEIN -> Apply BLOCKIEREN (nicht im dry_run)
            if verify_verdict == "NEIN" and not dry_run:
                return CapResult(
                    False,
                    output={"failure_id": fid, "skill_id": skill_id,
                            "verify_verdict": "NEIN",
                            "verify_reason": verify_reason,
                            "fix_preview": fix_text[:500]},
                    error=("Self-Verification sagt NEIN: "
                           + verify_reason
                           + ". Apply BLOCKIERT. Nutze dry_run=1 "
                           "fuer Vorschau oder fix manuell."))
        if dry_run:
            return CapResult(True,
                             output={"failure_id": fid,
                                     "skill_id": skill_id,
                                     "dry_run": True,
                                     "fix_preview": fix_text[:500],
                                     "old_body_preview":
                                         skill_body[:500],
                                     "verify_verdict": verify_verdict,
                                     "verify_reason": verify_reason},
                             summary=("[DRY RUN] Fix-Vorschlag "
                                      "fuer Skill #"
                                      + str(skill_id)
                                      + " (Failure #"
                                      + str(fid) + ", "
                                      + str(new_len)
                                      + " chars). "
                                      + (("Verify: "
                                          + str(verify_verdict)
                                          + " — "
                                          + verify_reason[:80] + ". ")
                                         if verify_on else "")
                                      + "Echtes Update: dry_run=0"))
        # Update Skill (HIGH-Risk: schreibt Code)
        now = datetime.now().isoformat()
        attempt_no = fr[4] + 1
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                conn.execute(
                    "UPDATE skills SET body=? WHERE id=?",
                    (fix_text, skill_id))
                conn.execute(
                    "UPDATE skill_failures SET fixed_at=?, "
                    "fix_attempts=?, fix_summary=? WHERE id=?",
                    (now, attempt_no,
                     "via " + model + " (" + str(new_len)
                     + " chars)", fid))
                conn.commit()
            finally:
                conn.close()
        return CapResult(True,
                         output={"failure_id": fid,
                                 "skill_id": skill_id,
                                 "model_used": model,
                                 "attempt": attempt_no,
                                 "old_len": old_len,
                                 "new_len": new_len,
                                 "verify_verdict": verify_verdict,
                                 "verify_reason": verify_reason},
                         summary=("✓ Skill #" + str(skill_id)
                                  + " gefixt via " + model
                                  + " (Versuch " + str(attempt_no)
                                  + "/" + str(_SKILL_REPAIR_MAX_ATTEMPTS)
                                  + "). Body "
                                  + str(old_len) + "->"
                                  + str(new_len) + " chars."
                                  + (" · Verify: " + str(verify_verdict)
                                     + " — " + verify_reason[:80]
                                     if verify_on else "")))


# ── Voyager Auto-Curriculum (Phase 5) ─────────────────────────────────────
# Konzept-Quelle: arxiv.org/abs/2305.16291 — "automatic curriculum that
# maximizes exploration based on agent's current state and progress".
# NOVA-Adaption: analysiert skill_failures + tool_audit auf Fehler-
# Cluster und schlaegt vor was als naechstes zu lernen ist. Ohne
# ai.consult (Cloud-frei), nur Auswertung + Vorschlag.

class SkillCurriculumSuggestTool(_MemoryBackedTool):
    """Voyager-Pattern: analysiert Tool-Failures der letzten 30 Tage
    auf Cluster (haeufig fehlende oder kaputte Tools). Schlaegt vor
    welche Skills NOVA als naechstes lernen / fixen sollte. KEIN
    LLM-Aufruf — reine Datenanalyse.
    Risk: LOW (nur lesen + Vorschlaege in skill_curriculum schreiben)."""
    name = "skill.curriculum_suggest"
    description = ("Analysiert Tool-Failures + Skill-Failures auf "
                   "Cluster, schlaegt naechste Lernschritte vor. "
                   "Voyager-Auto-Curriculum, kein LLM noetig.")
    risk = CAP_RISK_LOW
    args_schema = {
        "days": "Tage zurueck schauen (default 30)",
        "min_failures": "Mindest-Failures pro Cluster (default 3)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            days = max(1, min(180, int(args.get("days", 30))))
        except (TypeError, ValueError):
            days = 30
        try:
            min_failures = max(1, int(args.get("min_failures", 3)))
        except (TypeError, ValueError):
            min_failures = 3
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        proposals: List[Dict[str, Any]] = []
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                # Cluster 1: tool_audit-Failures pro tool_name
                try:
                    rows = conn.execute(
                        "SELECT tool, COUNT(*) AS cnt FROM tool_audit "
                        "WHERE success=0 AND timestamp > ? "
                        "GROUP BY tool HAVING cnt >= ? "
                        "ORDER BY cnt DESC LIMIT 10",
                        (cutoff, min_failures)).fetchall()
                    for r in rows:
                        tool_name = (r["tool"] if isinstance(r, sqlite3.Row)
                                      else r[0])
                        cnt = (r["cnt"] if isinstance(r, sqlite3.Row)
                                else r[1])
                        proposals.append({
                            "target_skill": "fix_tool:" + str(tool_name),
                            "why": ("Tool '" + str(tool_name)
                                     + "' ist " + str(cnt)
                                     + "x in letzten "
                                     + str(days) + " Tagen "
                                     + "fehlgeschlagen."),
                            "evidence": "tool_audit",
                            "priority": "HIGH" if cnt >= 10 else "MEDIUM",
                            "fail_count": cnt,
                        })
                except Exception:
                    pass
                # Cluster 2: skill_failures pro skill_id (unfixed)
                try:
                    rows = conn.execute(
                        "SELECT skill_id, COUNT(*) AS cnt FROM "
                        "skill_failures WHERE fixed_at IS NULL "
                        "GROUP BY skill_id HAVING cnt >= ? "
                        "ORDER BY cnt DESC LIMIT 10",
                        (min_failures,)).fetchall()
                    for r in rows:
                        sid = (r["skill_id"] if isinstance(r, sqlite3.Row)
                                else r[0])
                        cnt = (r["cnt"] if isinstance(r, sqlite3.Row)
                                else r[1])
                        proposals.append({
                            "target_skill": "repair_skill:" + str(sid),
                            "why": ("Skill #" + str(sid)
                                     + " hat " + str(cnt)
                                     + " offene Failures."),
                            "evidence": "skill_failures",
                            "priority": "HIGH",
                            "fail_count": cnt,
                        })
                except Exception:
                    pass
                # Speichern in skill_curriculum (dedupe per target_skill)
                now = datetime.now().isoformat()
                saved = 0
                for p in proposals:
                    try:
                        existing = conn.execute(
                            "SELECT id FROM skill_curriculum "
                            "WHERE target_skill=? AND status='proposed'",
                            (p["target_skill"],)).fetchone()
                        if existing:
                            continue
                        conn.execute(
                            "INSERT INTO skill_curriculum "
                            "(target_skill, why, evidence, priority, "
                            "status, created_at) VALUES (?, ?, ?, ?, "
                            "'proposed', ?)",
                            (p["target_skill"], p["why"],
                             p["evidence"], p["priority"], now))
                        saved += 1
                    except Exception:
                        pass
                conn.commit()
            finally:
                conn.close()
        L = ["📚 SKILL-CURRICULUM (Voyager-Auto-Suggest)"]
        L.append("=" * 44)
        L.append("Analyse-Fenster: letzte " + str(days) + " Tage")
        L.append("Mindest-Failures: " + str(min_failures))
        L.append("Vorschlaege: " + str(len(proposals))
                 + " (" + str(saved) + " neu)")
        L.append("")
        for p in proposals[:10]:
            mark = "🔴" if p["priority"] == "HIGH" else "🟡"
            L.append(mark + " " + p["target_skill"]
                     + " (" + str(p["fail_count"]) + "x)")
            L.append("   " + p["why"][:90])
        if not proposals:
            L.append("Keine Fehler-Cluster gefunden — sauber.")
        L.append("")
        L.append("Liste anschauen: 'skill.curriculum_list'")
        L.append("Bei Cloud-Recovery: 'skill.self_repair "
                 "failure_id=X' fuer einzelne Fixes")
        return CapResult(True,
                         output={"proposals": proposals,
                                 "saved": saved,
                                 "days": days},
                         summary="\n".join(L))

class SkillCurriculumListTool(_MemoryBackedTool):
    """Listet alle aktuellen Curriculum-Vorschlaege (status=proposed)."""
    name = "skill.curriculum_list"
    description = ("Listet alle aktiven Curriculum-Vorschlaege "
                   "(Voyager-Pattern).")
    risk = CAP_RISK_LOW
    args_schema = {"limit": "default 20"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            limit = max(1, min(100, int(args.get("limit", 20))))
        except (TypeError, ValueError):
            limit = 20
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                rows = conn.execute(
                    "SELECT id, target_skill, why, priority, status, "
                    "created_at FROM skill_curriculum "
                    "ORDER BY id DESC LIMIT ?",
                    (limit,)).fetchall()
            finally:
                conn.close()
        items = []
        L = ["📋 SKILL-CURRICULUM (" + str(len(rows)) + " Eintraege)"]
        L.append("=" * 44)
        for r in rows:
            d = dict(r) if isinstance(r, sqlite3.Row) else {
                "id": r[0], "target_skill": r[1], "why": r[2],
                "priority": r[3], "status": r[4], "created_at": r[5]}
            items.append(d)
            mark = ("🔴" if d.get("priority") == "HIGH"
                    else ("🟡" if d.get("priority") == "MEDIUM"
                          else "⚪"))
            L.append("")
            L.append("#" + str(d.get("id")) + " " + mark + " ["
                     + str(d.get("status"))
                     + "] " + str(d.get("target_skill")))
            L.append("    " + (str(d.get("why") or ""))[:100])
        if not rows:
            L.append("(keine Vorschlaege)")
            L.append("Generieren: 'skill.curriculum_suggest'")
        return CapResult(True,
                         output={"items": items,
                                 "count": len(rows)},
                         summary="\n".join(L))

__all__ = ['SkillAutoLearnTool', 'SkillSaveChainTool', 'SkillListChainsTool', 'SkillRunChainTool', 'SkillDeleteChainTool', 'SkillFailureListTool', 'SkillSelfRepairTool', 'SkillCurriculumSuggestTool', 'SkillCurriculumListTool']
