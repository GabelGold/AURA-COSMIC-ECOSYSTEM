"""
nova_pkg.features.icloud_tools — extracted capability tools (icloud.*).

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


class IcloudConnectTool(_MemoryBackedTool):
    """Konfiguriert iCloud-Zugang in einem Schritt: setzt IMAP/SMTP/CalDAV
    auf Apple-Server, speichert App-Passwort verschluesselt in nova_config.
    Testet die Verbindung sofort. HIGH: speichert Zugangsdaten."""
    name = "icloud.connect"
    description = ("iCloud-Mail+Kalender verbinden mit Apple-ID + "
                   "app-spezifischem Passwort. App-PW erzeugen unter "
                   "appleid.apple.com → Sign-In and Security → App-"
                   "Specific Passwords. HIGH (speichert Credentials).")
    risk = CAP_RISK_HIGH
    args_schema = {"apple_id": "deine iCloud-Mail (z.B. christian@me.com)",
                   "app_password": "16-Zeichen-App-Passwort (NICHT dein "
                                   "Account-Passwort)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        aid = (args.get("apple_id") or "").strip()
        pw = (args.get("app_password") or "").strip()
        if not aid or not pw:
            return CapResult(False, error="apple_id und app_password noetig")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", aid):
            return CapResult(False, error="apple_id muss eine E-Mail sein")
        # IMAP-Verbindung testen
        import imaplib
        try:
            M = imaplib.IMAP4_SSL(_ICLOUD_IMAP_HOST, _ICLOUD_IMAP_PORT)
            try:
                M.login(aid, pw)
                M.select("INBOX", readonly=True)
            finally:
                try:
                    M.logout()
                except Exception:
                    pass
        except Exception as exc:
            return CapResult(False, error="iCloud-IMAP-Login fehlgeschlagen: "
                             + str(exc)[:140] + " — App-Passwort korrekt? "
                             "appleid.apple.com -> Sign-In and Security -> "
                             "App-Specific Passwords")
        # Alles ok -> Config persistieren (sowohl fuer email.read als auch
        # fuer mail.send, und icloud_*-Keys fuer Calendar)
        cfg = {
            "email_imap_host": _ICLOUD_IMAP_HOST,
            "email_imap_port": str(_ICLOUD_IMAP_PORT),
            "email_user": aid,
            "email_pass": pw,
            "smtp_host": _ICLOUD_SMTP_HOST,
            "smtp_port": str(_ICLOUD_SMTP_PORT),
            "smtp_user": aid,
            "smtp_pass": pw,
            "smtp_use_tls": "1",
            "icloud_apple_id": aid,
            "icloud_app_password": pw,
        }
        for k, v in cfg.items():
            self.memory.set_config(k, v)
        return CapResult(True, output={"apple_id": aid,
                                       "imap": _ICLOUD_IMAP_HOST,
                                       "smtp": _ICLOUD_SMTP_HOST,
                                       "verified": True},
                         summary="🍎 iCloud verbunden als " + aid + ". "
                                  "email.read + mail.send + "
                                  "icloud.calendar.upcoming sind jetzt nutzbar.")

class IcloudStatusTool(_MemoryBackedTool):
    """Zeigt ob iCloud verbunden ist + welche Apple-ID."""
    name = "icloud.status"
    description = "iCloud-Verbindungsstatus zeigen (Apple-ID, was verbunden ist)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        aid = self.memory.get_config("icloud_apple_id", "") or ""
        has_pw = bool(self.memory.get_config("icloud_app_password", ""))
        imap_ok = (self.memory.get_config("email_imap_host", "")
                   == _ICLOUD_IMAP_HOST)
        smtp_ok = (self.memory.get_config("smtp_host", "")
                   == _ICLOUD_SMTP_HOST)
        if not (aid and has_pw):
            return CapResult(True, output={"connected": False},
                             summary="🍎 iCloud NICHT verbunden. "
                                      "Setup: 'icloud.connect apple_id=... "
                                      "app_password=...' oder via /settings.")
        L = ["🍎 iCloud verbunden:",
             "  Apple-ID: " + aid,
             "  IMAP (Mail lesen): " + ("✅ " + _ICLOUD_IMAP_HOST
                                         if imap_ok else "⚠️ falsch konfiguriert"),
             "  SMTP (Mail senden): " + ("✅ " + _ICLOUD_SMTP_HOST
                                          if smtp_ok else "⚠️ falsch konfiguriert"),
             "  CalDAV: " + _ICLOUD_CALDAV_BASE,
             "",
             "Nutze: 'email.read', 'icloud.calendar.upcoming', "
             "'mail.send to=... subject=... body=...'"]
        return CapResult(True, output={"connected": True, "apple_id": aid,
                                        "imap": imap_ok, "smtp": smtp_ok},
                         summary="\n".join(L))

class IcloudCalendarUpcomingTool(_MemoryBackedTool):
    """Liest die naechsten Termine aus dem iCloud-Kalender via CalDAV."""
    name = "icloud.calendar.upcoming"
    description = ("Naechste Termine aus iCloud-Kalender (CalDAV, stdlib). "
                   "Braucht 'icloud.connect' davor. Read-only.")
    risk = CAP_RISK_LOW
    args_schema = {"days": "Zeitfenster in Tagen (default 14, max 60)",
                   "limit": "max Termine (default 15)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        if not (self.memory.get_config("icloud_apple_id", "")
                and self.memory.get_config("icloud_app_password", "")):
            return CapResult(False, error="iCloud nicht verbunden. "
                             "Setup: 'icloud.connect ...' oder /settings.")
        try:
            days = max(1, min(60, int(args.get("days") or 14)))
            lim = max(1, min(50, int(args.get("limit") or 15)))
        except Exception:
            days, lim = 14, 15
        cal_url = _icloud_default_calendar(self.memory)
        if not cal_url:
            return CapResult(False, error="Konnte CalDAV-Kalender nicht "
                             "finden (Login ok? Kalender vorhanden?)")
        # Time-range REPORT
        now = datetime.utcnow()
        end = now + __import__("datetime").timedelta(days=days)
        start_s = now.strftime("%Y%m%dT%H%M%SZ")
        end_s = end.strftime("%Y%m%dT%H%M%SZ")
        body = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<c:calendar-query xmlns:d="DAV:" '
                'xmlns:c="urn:ietf:params:xml:ns:caldav">'
                '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
                '<c:filter><c:comp-filter name="VCALENDAR">'
                '<c:comp-filter name="VEVENT">'
                '<c:time-range start="' + start_s + '" end="' + end_s + '"/>'
                '</c:comp-filter></c:comp-filter></c:filter>'
                '</c:calendar-query>')
        status, txt, _ = _icloud_caldav_request(self.memory, "REPORT",
                                                 cal_url, body, depth="1")
        if status not in (207, 200):
            return CapResult(False, error="CalDAV " + str(status) + ": "
                             + txt[:160])
        # Parse VEVENTs (simple line-based — ics ist line-based)
        events: List[Dict[str, Any]] = []
        for vev in re.findall(r"BEGIN:VEVENT.*?END:VEVENT", txt, re.S):
            def _f(field: str) -> str:
                m = re.search(r"^" + field + r"[^:\r\n]*:([^\r\n]+)",
                              vev, re.M)
                return m.group(1).strip() if m else ""
            summary = _f("SUMMARY")
            dtstart = _f("DTSTART")
            location = _f("LOCATION")
            if not dtstart:
                continue
            events.append({"summary": summary, "dtstart": dtstart,
                            "location": location})
        # Sortiere nach dtstart-string (ICS-Format sortiert chronologisch)
        events.sort(key=lambda e: e.get("dtstart", ""))
        events = events[:lim]
        if not events:
            return CapResult(True, output={"events": [], "days": days},
                             summary="📅 Keine Termine in den naechsten "
                             + str(days) + " Tagen.")

        def _fmt_dt(s: str) -> str:
            # 20260520T143000Z -> 2026-05-20 14:30
            try:
                if "T" in s:
                    d, t = s.split("T", 1)
                    t = t.rstrip("Z")[:6]
                    return (d[:4] + "-" + d[4:6] + "-" + d[6:8] + " "
                            + t[:2] + ":" + t[2:4])
                return s[:4] + "-" + s[4:6] + "-" + s[6:8]
            except Exception:
                return s

        L = ["📅 " + str(len(events)) + " Termine in den naechsten "
             + str(days) + " Tagen:"]
        for e in events:
            line = "  • " + _fmt_dt(e["dtstart"]) + "  " + (e["summary"]
                                                              or "(ohne Titel)")
            if e.get("location"):
                line += "  @ " + e["location"][:40]
            L.append(line)
        return CapResult(True, output={"events": events, "days": days},
                         summary="\n".join(L))


# ── iCloud CalDAV/CardDAV WRITE — Phase 17b ─────────────────────────────

class IcloudCalendarCreateTool(_MemoryBackedTool):
    """Erstellt einen Termin im iCloud-Kalender via CalDAV PUT.
    HIGH-Risk: schreibt in deinen Kalender."""
    name = "icloud.calendar.create"
    description = ("Termin in iCloud-Kalender erstellen. start: 'YYYY-MM-DD' "
                   "(ganztaegig) ODER 'YYYY-MM-DD HH:MM'. end optional "
                   "(default +1h). HIGH (schreibt in deinen Kalender).")
    risk = CAP_RISK_HIGH
    args_schema = {"title": "Termin-Titel",
                   "start": "'2026-05-21' oder '2026-05-21 14:30'",
                   "end": "optional: Ende, gleiche Formate",
                   "location": "optional: Ort",
                   "description": "optional: Notiz",
                   "all_day": "optional: '1' fuer ganztaegig"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        if not (self.memory.get_config("icloud_apple_id", "")
                and self.memory.get_config("icloud_app_password", "")):
            return CapResult(False, error="iCloud nicht verbunden. "
                             "Setup: 'icloud.connect ...' oder /settings.")
        title = (args.get("title") or "").strip()
        start_raw = (args.get("start") or "").strip()
        if not title or not start_raw:
            return CapResult(False, error="title und start noetig")
        cal_url = _icloud_default_calendar(self.memory)
        if not cal_url:
            return CapResult(False, error="CalDAV-Kalender nicht gefunden")
        all_day = str(args.get("all_day") or "").strip() in ("1", "true",
                                                              "yes", "ja")
        # Wenn start nur Datum + nicht explizit all_day: trotzdem als ganztaegig
        is_date_only = bool(re.match(r"^\d{4}-\d{2}-\d{2}$", start_raw))
        if is_date_only and not all_day:
            all_day = True
        start_ics = _icloud_parse_dt(start_raw)
        if not start_ics:
            return CapResult(False, error="start ungueltig. Format: "
                             "'2026-05-21' oder '2026-05-21 14:30'")
        end_raw = (args.get("end") or "").strip()
        if end_raw:
            end_ics = _icloud_parse_dt(end_raw)
            if not end_ics:
                return CapResult(False, error="end ungueltig")
        else:
            if all_day:
                # +1 Tag
                y, mo, d = int(start_ics[:4]), int(start_ics[4:6]), int(start_ics[6:8])
                from datetime import date as _date, timedelta as _td
                nd = _date(y, mo, d) + _td(days=1)
                end_ics = nd.strftime("%Y%m%d")
            else:
                # +1h
                y, mo, d = int(start_ics[:4]), int(start_ics[4:6]), int(start_ics[6:8])
                h, mi = int(start_ics[9:11]), int(start_ics[11:13])
                from datetime import datetime as _dt, timedelta as _td
                nd = _dt(y, mo, d, h, mi) + _td(hours=1)
                end_ics = nd.strftime("%Y%m%dT%H%M%SZ")
        uid = "nova-" + secrets.token_hex(8) + "@nova.local"
        loc = _icloud_ical_escape(args.get("location") or "")
        desc = _icloud_ical_escape(args.get("description") or "")
        summary = _icloud_ical_escape(title)
        # Build VCALENDAR/VEVENT
        if all_day:
            dt_lines = ("DTSTART;VALUE=DATE:" + start_ics + "\r\n"
                        + "DTEND;VALUE=DATE:" + end_ics)
        else:
            dt_lines = ("DTSTART:" + start_ics + "\r\n"
                        + "DTEND:" + end_ics)
        now_z = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        ical = ("BEGIN:VCALENDAR\r\n"
                "VERSION:2.0\r\n"
                "PRODID:-//NOVA//Calendar 0.1//EN\r\n"
                "BEGIN:VEVENT\r\n"
                "UID:" + uid + "\r\n"
                + "DTSTAMP:" + now_z + "\r\n"
                + dt_lines + "\r\n"
                + _icloud_ical_fold("SUMMARY:" + summary) + "\r\n")
        if loc:
            ical += _icloud_ical_fold("LOCATION:" + loc) + "\r\n"
        if desc:
            ical += _icloud_ical_fold("DESCRIPTION:" + desc) + "\r\n"
        ical += "END:VEVENT\r\nEND:VCALENDAR\r\n"
        event_url = cal_url.rstrip("/") + "/" + uid + ".ics"
        import base64
        aid_s = self.memory.get_config("icloud_apple_id", "") or ""
        pw_s = self.memory.get_config("icloud_app_password", "") or ""
        auth = base64.b64encode((aid_s + ":" + pw_s).encode("utf-8")).decode("ascii")
        headers = {
            "Authorization": "Basic " + auth,
            "Content-Type": "text/calendar; charset=utf-8",
            "User-Agent": "NOVA/0.1 CalDAV",
            "If-None-Match": "*",
        }
        req = urllib.request.Request(event_url, data=ical.encode("utf-8"),
                                      headers=headers, method="PUT")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                status = resp.status
        except urllib.error.HTTPError as e:
            return CapResult(False, error="CalDAV PUT "
                             + str(e.code) + ": "
                             + str(e.read().decode("utf-8", "replace"))[:160])
        except Exception as exc:
            return CapResult(False, error="Fehler: " + str(exc)[:160])
        if status not in (201, 204):
            return CapResult(False, error="CalDAV unerwarteter Status: "
                             + str(status))
        when = (start_ics[:4] + "-" + start_ics[4:6] + "-" + start_ics[6:8]
                + ("" if all_day else " "
                   + start_ics[9:11] + ":" + start_ics[11:13]))
        return CapResult(True,
                         output={"uid": uid, "url": event_url,
                                 "title": title, "start": when,
                                 "all_day": all_day},
                         summary="📅 Termin angelegt: '" + title + "' am "
                                  + when + (" (ganztaegig)" if all_day else ""))

class IcloudCalendarDeleteTool(_MemoryBackedTool):
    """Loescht einen Termin via UID oder URL. HIGH."""
    name = "icloud.calendar.delete"
    description = ("Termin in iCloud-Kalender loeschen. uid ODER url. "
                   "HIGH (loescht aus deinem Kalender).")
    risk = CAP_RISK_HIGH
    args_schema = {"uid": "Termin-UID (z.B. 'nova-abc@nova.local')",
                   "url": "vollstaendige Termin-URL (alternativ)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        if not (self.memory.get_config("icloud_apple_id", "")
                and self.memory.get_config("icloud_app_password", "")):
            return CapResult(False, error="iCloud nicht verbunden.")
        uid = (args.get("uid") or "").strip()
        url = (args.get("url") or "").strip()
        if not uid and not url:
            return CapResult(False, error="uid oder url noetig")
        if not url:
            cal_url = _icloud_default_calendar(self.memory)
            if not cal_url:
                return CapResult(False, error="Kalender nicht gefunden")
            url = cal_url.rstrip("/") + "/" + uid + ".ics"
        status, txt, _ = _icloud_caldav_request(
            self.memory, "DELETE", url, body=None, depth="0")
        if status not in (200, 204, 404):
            return CapResult(False, error="DELETE " + str(status)
                             + ": " + txt[:160])
        return CapResult(True, output={"deleted": True, "url": url},
                         summary="🗑 Termin geloescht: " + url)

class IcloudReminderListTool(_MemoryBackedTool):
    """Listet offene Erinnerungen aus iCloud Reminders."""
    name = "icloud.reminders"
    description = ("Apple-Erinnerungen lesen (CalDAV VTODO). Read-only. "
                   "Args: completed='1' fuer erledigte, limit (default 30).")
    risk = CAP_RISK_LOW
    args_schema = {"completed": "'1' fuer auch erledigte (default nur offen)",
                   "limit": "max Anzahl (default 30)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        if not (self.memory.get_config("icloud_apple_id", "")
                and self.memory.get_config("icloud_app_password", "")):
            return CapResult(False, error="iCloud nicht verbunden.")
        rl = _icloud_reminder_list_url(self.memory)
        if not rl:
            return CapResult(False, error="Keine Reminder-Liste gefunden. "
                             "Apple Erinnerungen-App auf einem Geraet "
                             "geoeffnet?")
        try:
            lim = max(1, min(100, int(args.get("limit") or 30)))
        except Exception:
            lim = 30
        completed = str(args.get("completed") or "").strip() in ("1", "true", "yes")
        body = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<c:calendar-query xmlns:d="DAV:" '
                'xmlns:c="urn:ietf:params:xml:ns:caldav">'
                '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
                '<c:filter><c:comp-filter name="VCALENDAR">'
                '<c:comp-filter name="VTODO"/>'
                '</c:comp-filter></c:filter>'
                '</c:calendar-query>')
        status, txt, _ = _icloud_caldav_request(
            self.memory, "REPORT", rl, body, depth="1")
        if status not in (207, 200):
            return CapResult(False, error="CalDAV " + str(status)
                             + ": " + txt[:160])
        reminders = []
        for v in re.findall(r"BEGIN:VTODO.*?END:VTODO", txt, re.S):
            def _f(field):
                m = re.search(r"^" + field + r"[^:\r\n]*:([^\r\n]+)", v, re.M)
                return m.group(1).strip() if m else ""
            done = "STATUS:COMPLETED" in v
            if not completed and done:
                continue
            reminders.append({
                "summary": _f("SUMMARY"),
                "due": _f("DUE"),
                "status": "completed" if done else "open",
                "priority": _f("PRIORITY"),
                "uid": _f("UID"),
            })
        reminders = reminders[:lim]
        if not reminders:
            return CapResult(True, output={"reminders": []},
                             summary="📝 Keine "
                                      + ("Erinnerungen" if completed
                                         else "offenen Erinnerungen") + ".")
        L = ["📝 " + str(len(reminders)) + " Erinnerung(en):"]
        for r in reminders:
            mark = "✓" if r["status"] == "completed" else "○"
            line = "  " + mark + " " + (r["summary"] or "(ohne Titel)")
            if r.get("due"):
                line += "  → " + r["due"][:10]
            L.append(line)
        return CapResult(True, output={"reminders": reminders},
                         summary="\n".join(L))

class IcloudReminderCreateTool(_MemoryBackedTool):
    """Erstellt eine Erinnerung (VTODO) in iCloud Reminders.
    HIGH (schreibt in deine Reminders)."""
    name = "icloud.reminder.create"
    description = ("Erinnerung in iCloud erstellen. due optional "
                   "('YYYY-MM-DD' oder 'YYYY-MM-DD HH:MM'). HIGH.")
    risk = CAP_RISK_HIGH
    args_schema = {"title": "Was zu tun ist",
                   "due": "optional: Faelligkeit",
                   "notes": "optional: Notiz",
                   "priority": "optional 1 (hoch) bis 9 (niedrig)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        if not (self.memory.get_config("icloud_apple_id", "")
                and self.memory.get_config("icloud_app_password", "")):
            return CapResult(False, error="iCloud nicht verbunden.")
        title = (args.get("title") or "").strip()
        if not title:
            return CapResult(False, error="title noetig")
        rl = _icloud_reminder_list_url(self.memory)
        if not rl:
            return CapResult(False, error="Reminder-Liste nicht gefunden")
        uid = "nova-rem-" + secrets.token_hex(8) + "@nova.local"
        now_z = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        summary = _icloud_ical_escape(title)
        notes = _icloud_ical_escape(args.get("notes") or "")
        due_raw = (args.get("due") or "").strip()
        due_ics = _icloud_parse_dt(due_raw) if due_raw else None
        try:
            prio = int(args.get("priority") or 0)
            prio = max(0, min(9, prio))
        except Exception:
            prio = 0
        ical = ("BEGIN:VCALENDAR\r\n"
                "VERSION:2.0\r\n"
                "PRODID:-//NOVA//Reminders 0.1//EN\r\n"
                "BEGIN:VTODO\r\n"
                "UID:" + uid + "\r\n"
                + "DTSTAMP:" + now_z + "\r\n"
                + "STATUS:NEEDS-ACTION\r\n"
                + _icloud_ical_fold("SUMMARY:" + summary) + "\r\n")
        if due_ics:
            if "T" in due_ics:
                ical += "DUE:" + due_ics + "\r\n"
            else:
                ical += "DUE;VALUE=DATE:" + due_ics + "\r\n"
        if prio:
            ical += "PRIORITY:" + str(prio) + "\r\n"
        if notes:
            ical += _icloud_ical_fold("DESCRIPTION:" + notes) + "\r\n"
        ical += "END:VTODO\r\nEND:VCALENDAR\r\n"
        url = rl.rstrip("/") + "/" + uid + ".ics"
        import base64
        aid_s = self.memory.get_config("icloud_apple_id", "") or ""
        pw_s = self.memory.get_config("icloud_app_password", "") or ""
        auth = base64.b64encode((aid_s + ":" + pw_s).encode("utf-8")).decode("ascii")
        headers = {
            "Authorization": "Basic " + auth,
            "Content-Type": "text/calendar; charset=utf-8",
            "User-Agent": "NOVA/0.1 CalDAV",
            "If-None-Match": "*",
        }
        req = urllib.request.Request(url, data=ical.encode("utf-8"),
                                      headers=headers, method="PUT")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                status = resp.status
        except urllib.error.HTTPError as e:
            return CapResult(False, error="CalDAV PUT "
                             + str(e.code) + ": "
                             + str(e.read().decode("utf-8", "replace"))[:160])
        except Exception as exc:
            return CapResult(False, error="Fehler: " + str(exc)[:160])
        if status not in (201, 204):
            return CapResult(False, error="Status " + str(status))
        return CapResult(True,
                         output={"uid": uid, "url": url, "title": title,
                                 "due": due_raw},
                         summary="📝 Erinnerung erstellt: '" + title + "'"
                                  + (" (faellig " + due_raw + ")" if due_raw
                                     else ""))

class IcloudContactsSearchTool(_MemoryBackedTool):
    """Sucht Kontakte aus iCloud (CardDAV). Read-only."""
    name = "icloud.contacts.search"
    description = ("Apple-Kontakte durchsuchen (Name/Mail/Telefon). "
                   "Read-only.")
    risk = CAP_RISK_LOW
    args_schema = {"query": "Suchtext (Name, Mail oder Teilstring)",
                   "limit": "max Treffer (default 20)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        q = (args.get("query") or "").strip().lower()
        if not q:
            return CapResult(False, error="query noetig")
        try:
            lim = max(1, min(50, int(args.get("limit") or 20)))
        except Exception:
            lim = 20
        ab = _icloud_carddav_addressbook(self.memory)
        if not ab:
            return CapResult(False, error="CardDAV-Adressbuch nicht gefunden")
        body = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<c:addressbook-query xmlns:d="DAV:" '
                'xmlns:c="urn:ietf:params:xml:ns:carddav">'
                '<d:prop><d:getetag/><c:address-data/></d:prop>'
                '</c:addressbook-query>')
        status, txt = _carddav_request(self.memory, "REPORT", ab, body, "1")
        if status not in (207, 200):
            return CapResult(False, error="CardDAV " + str(status)
                             + ": " + txt[:160])
        contacts = []
        for vc in re.findall(r"BEGIN:VCARD.*?END:VCARD", txt, re.S):
            def _f(field):
                m = re.search(r"^" + field + r"[^:\r\n]*:([^\r\n]+)", vc, re.M)
                return m.group(1).strip() if m else ""
            fn = _f("FN")
            emails = re.findall(r"^EMAIL[^:\r\n]*:([^\r\n]+)", vc, re.M)
            phones = re.findall(r"^TEL[^:\r\n]*:([^\r\n]+)", vc, re.M)
            blob = (fn + " " + " ".join(emails) + " "
                    + " ".join(phones)).lower()
            if q in blob:
                contacts.append({"name": fn,
                                 "emails": [e.strip() for e in emails],
                                 "phones": [p.strip() for p in phones]})
        contacts = contacts[:lim]
        if not contacts:
            return CapResult(True, output={"contacts": []},
                             summary="👥 Keine Treffer fuer '" + q + "'.")
        L = ["👥 " + str(len(contacts)) + " Treffer:"]
        for c in contacts:
            line = "  • " + (c["name"] or "(ohne Name)")
            if c["emails"]: line += "  " + c["emails"][0]
            if c["phones"]: line += "  " + c["phones"][0]
            L.append(line)
        return CapResult(True, output={"contacts": contacts},
                         summary="\n".join(L))


# ── UNIVERSAL SERVICE CONNECTOR (Phase 17c) ─────────────────────────────
# Ein generisches Framework, damit NOVA sich mit ALLEN moeglichen Diensten
# verbinden kann, ohne fuer jeden Service ein separates Tool zu bauen.
# Jeder Service hat ein Profil mit: auth-Methode, setup-URL, Feldern,
# zugehoerigen Tools, Verbindungs-Test.
# Christians Wunsch (2026-05-20): "Sie muss selber fuer alles einen Weg
# finden, sich zu verbinden — mit meinem Einverstaendnis."

__all__ = ['IcloudConnectTool', 'IcloudStatusTool', 'IcloudCalendarUpcomingTool', 'IcloudCalendarCreateTool', 'IcloudCalendarDeleteTool', 'IcloudReminderListTool', 'IcloudReminderCreateTool', 'IcloudContactsSearchTool']
