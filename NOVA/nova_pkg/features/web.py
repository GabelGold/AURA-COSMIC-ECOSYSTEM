"""
nova_pkg.features.web — extracted capability tools (web.*).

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


class WebFetchTool(CapabilityTool):
    name = "web.fetch"
    description = "URL abrufen. Wenn HTML: extrahiert nur sichtbaren Text."
    risk = CAP_RISK_MEDIUM
    args_schema = {"url": "http(s)-URL", "raw": "optional bool, default False",
                   "timeout": "Sekunden, default 20"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        url = args.get("url", "").strip()
        if not url:
            return CapResult(False, error="url fehlt")
        if not url.startswith(("http://", "https://")):
            return CapResult(False, error="nur http(s) erlaubt")
        if not has_internet():
            return CapResult(False, error="Kein Internet — offline-Modus aktiv")
        timeout = int(args.get("timeout") or 20)
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "NOVA/0.1 (+local; capability-engine)"
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                status = resp.status
            try:
                txt = raw.decode("utf-8")
            except Exception:
                txt = raw.decode("cp1252", errors="replace")
            if args.get("raw") or "html" not in ctype.lower():
                content = txt
            else:
                ex = _SimpleTextExtractor()
                ex.feed(txt)
                content = ex.get_text()
            return CapResult(True, output=_cap_truncate(content, 8000),
                             summary=str(status) + " " + ctype + " (" + str(len(raw)) + " B)",
                             meta={"url": url, "status": status, "content_type": ctype,
                                   "bytes": len(raw)})
        except urllib.error.HTTPError as exc:
            return CapResult(False, error="HTTP " + str(exc.code) + ": " + str(exc))
        except Exception as exc:
            return CapResult(False, error=str(exc))

class WebSearchTool(CapabilityTool):
    name = "web.search"
    description = "Web-Suche via DuckDuckGo HTML (kein Key nötig)."
    risk = CAP_RISK_MEDIUM
    args_schema = {"query": "Suchbegriff", "max_results": "default 6"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        q = args.get("query", "").strip()
        if not q:
            return CapResult(False, error="query fehlt")
        if not has_internet():
            return CapResult(False, error="Kein Internet — Web-Suche nicht möglich. Tipp: 'memory.search' für lokale Suche.")
        n = int(args.get("max_results") or 6)
        # Block ZZ-WebSearch (2026-05-31): DDG-HTML blockt UA "NOVA capability"
        # (Bot-Detection -> Anomaly-Page -> 0 Treffer). Echter Browser-UA hilft
        # meistens. Plus: Wikipedia-API als Fallback wenn DDG immer noch leer.
        results: List[Dict[str, str]] = []
        _BROWSER_UA = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/130.0.0.0 Safari/537.36"
        )
        # Versuch 1: DDG HTML
        try:
            url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote(q)
            req = urllib.request.Request(url, headers={
                "User-Agent": _BROWSER_UA,
                "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
            })
            with urllib.request.urlopen(req, timeout=20) as resp:
                html_text = resp.read().decode("utf-8", errors="replace")
            for m in re.finditer(
                r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                html_text, re.S):
                href_raw = m.group(1)
                title_html = m.group(2)
                href = href_raw
                qs = urllib.parse.urlparse(href_raw).query
                if qs:
                    params = urllib.parse.parse_qs(qs)
                    if "uddg" in params:
                        href = urllib.parse.unquote(params["uddg"][0])
                title = re.sub(r"<[^>]+>", "", title_html)
                title = html.unescape(title).strip()
                if href.startswith("http") and title:
                    results.append({"title": title, "url": href,
                                    "source": "ddg"})
                if len(results) >= n:
                    break
        except Exception:
            pass  # DDG kann blockieren, weiter zum Fallback

        # Versuch 2: Wikipedia-API wenn DDG nichts liefert
        if not results:
            try:
                wp_url = ("https://de.wikipedia.org/w/api.php?action=opensearch"
                          "&search=" + urllib.parse.quote(q) +
                          "&limit=" + str(n) + "&namespace=0&format=json")
                req = urllib.request.Request(wp_url, headers={
                    "User-Agent": "NOVA/1.0 (personal assistant)",
                })
                with urllib.request.urlopen(req, timeout=15) as resp:
                    wp_data = json.loads(resp.read().decode("utf-8", "replace"))
                # opensearch format: [query, [titles], [descriptions], [urls]]
                if isinstance(wp_data, list) and len(wp_data) >= 4:
                    titles = wp_data[1] or []
                    descs = wp_data[2] or []
                    urls = wp_data[3] or []
                    for i in range(min(len(titles), len(urls), n)):
                        results.append({
                            "title": titles[i],
                            "url": urls[i],
                            "snippet": descs[i] if i < len(descs) else "",
                            "source": "wikipedia",
                        })
            except Exception:
                pass

        return CapResult(True, output=results,
                         summary=(str(len(results)) + " Treffer für '"
                                  + q + "'"
                                  + (" (DDG blockt? Wikipedia-Fallback)"
                                     if results and results[0].get("source")
                                     == "wikipedia" else "")),
                         meta={"query": q, "count": len(results)})


# ── Tools: System / Clipboard ─────────────────────────────────────────────

class WebAutomateTool(_MemoryBackedTool):
    name = "web.automate"
    description = ("Bedient eine Webseite/Desktop-App wie ein Mensch "
                   "(Formulare/Buttons/Dropdowns/Tippen/Pop-ups/Datei-"
                   "Upload), vision-gefuehrt. Robuste Fehlerbehandlung; "
                   "CAPTCHA -> Uebergabe an dich (loest es NICHT). "
                   "CRITICAL: NOVA fordert an, DU gibst frei.")
    risk = CAP_RISK_CRITICAL
    args_schema = {"task": "Was genau tun (Klartext, ein Ziel)",
                   "url": "optional: URL zuerst im Browser oeffnen",
                   "login_email": "optional: E-Mail fuer Login-Felder",
                   "login_password": "optional: Passwort (nur RAM, Audit redacted)",
                   "file_to_upload": "optional: lokale Datei fuer "
                   "Upload-Dialog (Pfad)",
                   "max_steps": "optional: max Aktionen (default 6, "
                   "hart begrenzt 1..12)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        task = str(args.get("task") or "").strip()
        if not task:
            return CapResult(False, error="task (Klartext-Ziel) noetig")
        try:
            max_steps = max(1, min(12, int(str(
                args.get("max_steps", "6")) or "6")))
        except Exception:
            max_steps = 6
        upl = str(args.get("file_to_upload") or "").strip()
        if upl and not _cap_resolve_path(upl).exists():
            return CapResult(False, error="file_to_upload nicht "
                             "gefunden: " + upl)
        url = str(args.get("url") or "").strip()
        login_email = str(args.get("login_email") or "").strip()
        login_password = str(args.get("login_password") or "").strip()
        log: List[str] = []
        if url:
            ok, info = _open_url_in_browser(url)
            if not ok:
                return CapResult(False, error="Browser-Open-Fehler: " + info)
            log.append("Browser geoeffnet: " + info)
            time.sleep(4)
        import tempfile

        def _shot() -> Optional[Path]:
            p = Path(tempfile.gettempdir()) / (
                "nova_wa_" + str(int(time.time() * 1000)) + ".png")
            ok, _e = take_screenshot(p, "full")
            return p if ok and p.exists() else None

        history = ""
        for step in range(max_steps):
            shot = _shot()
            if not shot:
                return CapResult(False, error="Screenshot fehlgeschlagen "
                                 "(Schritt " + str(step + 1) + ")",
                                 output={"log": log})
            cred_hint = ""
            if login_email:
                cred_hint += (
                    "\nLOGIN E-MAIL (exakt tippen): " + login_email + "\n")
            if login_password:
                cred_hint += (
                    "\nLOGIN PASSWORT (exakt tippen wenn Passwort-Feld aktiv): "
                    + login_password + "\n")
            prompt = (
                "Du steuerst Maus/Tastatur, um diese Aufgabe zu "
                "erfuellen: \"" + task + "\".\n"
                + cred_hint
                + ("Eine hochzuladende Datei liegt bereit unter: " + upl
                   + " (im Datei-Dialog diesen Pfad eintippen + Enter).\n"
                   if upl else "")
                + "Bisher: " + (history or "(noch nichts)") + "\n"
                "Analysiere den Screenshot und gib GENAU EIN JSON-Objekt "
                "zurueck, nichts sonst:\n"
                "{\"action\":\"click|type|key|done|captcha|stuck\","
                "\"x\":<int>,\"y\":<int>,\"text\":\"<bei type/key>\","
                "\"reason\":\"<kurz>\"}\n"
                "- click: x,y = exakte Pixel des Ziels.\n"
                "- type: zuerst Feld anklicken (x,y) dann text.\n"
                "- key: SendKeys (z.B. {ENTER},{TAB},^a).\n"
                "- done: Aufgabe sichtbar erfuellt.\n"
                "- captcha: ein CAPTCHA/Bot-Check ist sichtbar (NICHT "
                "loesen — nur melden).\n"
                "- stuck: du kommst nicht weiter / Seite unklar.")
            try:
                resp, vprov = vision_describe(self.memory, shot, prompt)
            except Exception as exc:
                resp, vprov = "⚠️ " + str(exc)[:100], "error:exc"
            try:
                shot.unlink()
            except Exception:
                pass
            if vprov.startswith("error") or (isinstance(resp, str) and resp.startswith("⚠️")):
                return CapResult(False, error="Vision-Fehler: " + resp[:140],
                                 output={"log": log, "vision_provider": vprov})
            log.append("Vision: " + vprov)
            d = _ap_json(resp)
            if not d:
                log.append("Schritt " + str(step + 1)
                           + ": Vision-Antwort unklar -> Abbruch, "
                           "Uebergabe an dich")
                return CapResult(True, output={"status": "needs_human",
                                 "log": log, "raw": (resp or "")[:300]},
                                 summary="🟡 Brauche dich: Seite/Antwort "
                                 "unklar. Bitte selbst weitermachen.\n"
                                 + "\n".join(log))
            act = str(d.get("action", "")).lower()
            why = str(d.get("reason", ""))[:120]
            if act == "captcha":
                return CapResult(
                    True, output={"status": "captcha_human_required",
                                  "log": log},
                    summary="🛡️ CAPTCHA erkannt — ich loese das NICHT "
                    "automatisch. Bitte loese es kurz selbst, dann sag "
                    "mir 'weiter'. (" + why + ")")
            if act == "done":
                log.append("Fertig: " + why)
                return CapResult(True, output={"status": "done",
                                 "log": log, "steps": step + 1},
                                 summary="✅ Aufgabe erledigt: " + task
                                 + "\n" + "\n".join(log))
            if act == "stuck":
                return CapResult(True, output={"status": "needs_human",
                                 "log": log},
                                 summary="🟡 Komme nicht weiter ("
                                 + why + "). Uebergabe an dich.\n"
                                 + "\n".join(log))
            try:
                if act == "click":
                    x, y = int(d.get("x")), int(d.get("y"))
                    ok, e = desktop_mouse_click(x, y)
                    log.append("click(%d,%d) %s — %s" % (
                        x, y, "ok" if ok else ("FEHL:" + str(e)), why))
                elif act == "type":
                    if d.get("x") is not None and d.get("y") is not None:
                        desktop_mouse_click(int(d["x"]), int(d["y"]))
                        time.sleep(0.4)
                    ok, e = desktop_send_keys(str(d.get("text", "")))
                    log.append("type — " + why)
                elif act == "key":
                    ok, e = desktop_send_keys(str(d.get("text", "")))
                    log.append("key '" + str(d.get("text", ""))[:20]
                               + "' — " + why)
                else:
                    log.append("unbekannte Aktion '" + act
                               + "' -> Uebergabe")
                    return CapResult(True, output={"status": "needs_human",
                                     "log": log}, summary="🟡 Unklare "
                                     "Aktion — bitte selbst weiter.\n"
                                     + "\n".join(log))
            except Exception as exc:
                return CapResult(True, output={"status": "needs_human",
                                 "log": log, "error": str(exc)[:120]},
                                 summary="🟡 Aktion fehlgeschlagen ("
                                 + str(exc)[:80] + ") — Uebergabe an "
                                 "dich.\n" + "\n".join(log))
            history = (history + " | " + act + ":" + why)[-400:]
            time.sleep(2.5)
        return CapResult(True, output={"status": "max_steps", "log": log},
                         summary="🟡 Schritt-Limit erreicht ohne klares "
                         "'fertig' — bitte pruefen/uebernehmen.\n"
                         + "\n".join(log))

__all__ = ['WebFetchTool', 'WebSearchTool', 'WebAutomateTool']
