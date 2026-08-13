"""
nova_pkg.features.ha_tools — extracted capability tools (ha.*).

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


class HaConnectTool(_MemoryBackedTool):
    """Home Assistant verbinden mit URL + Long-Lived Access Token."""
    name = "ha.connect"
    description = ("Home-Assistant-Server verbinden. URL (z.B. "
                   "http://homeassistant.local:8123) + Long-Lived Access Token "
                   "(HA Profile -> Sicherheit -> Long-Lived Tokens). HIGH "
                   "(speichert Credentials).")
    risk = CAP_RISK_HIGH
    args_schema = {"url": "z.B. http://homeassistant.local:8123 oder "
                          "http://192.168.0.200:8123",
                   "token": "Long-Lived Access Token aus HA"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        url = (args.get("url") or "").strip().rstrip("/")
        token = (args.get("token") or "").strip()
        if not url or not token:
            return CapResult(False, error="url und token noetig")
        if not (url.startswith("http://") or url.startswith("https://")):
            return CapResult(False,
                             error="url muss mit http:// oder https:// "
                                    "beginnen. Beispiel: "
                                    "http://192.168.0.200:8123")
        # Vor-Pruefung: DNS-Aufloesung. Liefert konkrete Hinweise statt
        # roher 'getaddrinfo failed'-Meldung.
        try:
            parsed = urllib.parse.urlparse(url)
            host = parsed.hostname or ""
            try:
                socket.gethostbyname(host)
            except Exception as dns_err:
                hints = []
                if host.endswith(".local"):
                    hints.append("'" + host + "' ist ein mDNS-Name. "
                                  "Auf Windows ohne Bonjour funktioniert "
                                  "das oft nicht. Nutze stattdessen die "
                                  "feste IP des HA-Rechners "
                                  "(z.B. http://192.168.0.200:8123).")
                elif host.replace(".", "").isdigit():
                    hints.append("IP scheint syntaktisch falsch — "
                                  "korrektes Format: http://192.168.X.Y:8123")
                else:
                    hints.append("Hostname '" + host + "' nicht "
                                  "aufloesbar. Pruefe Schreibweise oder "
                                  "verwende die LAN-IP des HA-Rechners.")
                hints.append("HA-IP findest du in HA unter "
                              "Einstellungen -> System -> Netzwerk, "
                              "oder im Router unter 'Verbundene Geraete'.")
                return CapResult(
                    False,
                    error="DNS-Aufloesung fehlgeschlagen ("
                          + str(dns_err)[:80] + "). "
                          + " ".join(hints))
        except Exception:
            # Kein DNS-Check moeglich — weiter mit dem HTTP-Versuch
            pass
        # Test-Anfrage: /api/ liefert {"message": "API running."}
        # Temporaer in memory schreiben fuer Test
        old_url = self.memory.get_config("ha_url", "")
        old_tok = self.memory.get_config("ha_token", "")
        self.memory.set_config("ha_url", url)
        self.memory.set_config("ha_token", token)
        status, resp = _ha_request(self.memory, "GET", "/")
        if status != 200:
            # Rollback
            self.memory.set_config("ha_url", old_url)
            self.memory.set_config("ha_token", old_tok)
            # Bessere Fehlerklassifikation
            resp_text = str(resp)[:200].lower()
            hint = ""
            if "getaddrinfo" in resp_text:
                hint = (" Tipp: Nutze die feste IP statt eines "
                        "Hostnames (z.B. http://192.168.0.200:8123).")
            elif "connection refused" in resp_text \
                    or "connectionrefused" in resp_text:
                hint = (" Tipp: HA antwortet nicht auf diesem Port — "
                        "ist HA gestartet? Default-Port 8123.")
            elif "timed out" in resp_text or "timeout" in resp_text:
                hint = (" Tipp: HA nicht erreichbar (Timeout). Pruefe "
                        "ob du im gleichen LAN bist und ob die "
                        "Firewall den Port 8123 freigibt.")
            elif "401" in resp_text or "unauthor" in resp_text:
                hint = (" Tipp: Token abgelehnt. Neuen Long-Lived "
                        "Token erzeugen: HA -> Profil -> Sicherheit "
                        "-> Long-Lived Access Tokens -> Token erstellen.")
            elif "403" in resp_text or "forbidden" in resp_text:
                hint = (" Tipp: HA verweigert Zugriff. Pruefe "
                        "trusted-proxies/allow-Liste in der HA-config.")
            return CapResult(False,
                             error="HA-Verbindung fehlgeschlagen: "
                             + str(resp)[:160] + "." + hint)
        msg = resp.get("message", "") if isinstance(resp, dict) else str(resp)
        return CapResult(True, output={"url": url, "verified": True,
                                        "ha_message": msg},
                         summary="🏠 Home Assistant verbunden: " + url
                                  + " (HA sagt: " + msg + ")")

class HaStatusTool(_MemoryBackedTool):
    """HA-Verbindungsstatus + Config-Info."""
    name = "ha.status"
    description = "Home-Assistant-Status anzeigen (URL, Token-Status, API-Reachable)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        url = self.memory.get_config("ha_url", "") or ""
        has_tok = bool(self.memory.get_config("ha_token", ""))
        if not (url and has_tok):
            return CapResult(True, output={"connected": False},
                             summary="🏠 Home Assistant NICHT verbunden. "
                                      "Setup: 'ha.connect url=... token=...' "
                                      "oder /settings.")
        status, resp = _ha_request(self.memory, "GET", "/config", timeout=4.0)
        if status == 200 and isinstance(resp, dict):
            ver = resp.get("version", "?")
            loc = resp.get("location_name", "?")
            return CapResult(True, output={"connected": True, "url": url,
                                            "version": ver, "location": loc},
                             summary="🏠 HA verbunden: " + url + "\n"
                                      "  Version: " + str(ver) + "\n"
                                      "  Location: " + str(loc))
        return CapResult(True, output={"connected": False, "url": url},
                         summary="🏠 HA-Server " + url + " antwortet nicht "
                                  + "(Status " + str(status) + ").")

class HaStatesTool(_MemoryBackedTool):
    """Listet Entities + States aus HA. Filterbar nach Domain."""
    name = "ha.states"
    description = ("Home-Assistant-States listen. domain optional ("
                   "z.B. 'light', 'switch', 'sensor', 'climate'). "
                   "limit default 30.")
    risk = CAP_RISK_LOW
    args_schema = {"domain": "optional: light|switch|sensor|climate|cover|... ",
                   "limit": "max Eintraege (default 30)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        domain = (args.get("domain") or "").strip().lower()
        try:
            lim = max(1, min(200, int(args.get("limit") or 30)))
        except Exception:
            lim = 30
        status, resp = _ha_request(self.memory, "GET", "/states")
        if status != 200:
            return CapResult(False, error="HA-States nicht abrufbar (not configured or connection failed): " + str(resp)[:120])
        if not isinstance(resp, list):
            return CapResult(False, error="Unerwartetes Format von HA")
        entities = resp
        if domain:
            entities = [e for e in entities
                        if e.get("entity_id", "").startswith(domain + ".")]
        entities = entities[:lim]
        if not entities:
            return CapResult(True, output={"entities": []},
                             summary="🏠 Keine Entities" + (
                                 " in Domain '" + domain + "'" if domain else "")
                                 + " gefunden.")
        L = ["🏠 " + str(len(entities)) + " HA-Entities"
             + (" (Domain: " + domain + ")" if domain else "") + ":"]
        for e in entities:
            eid = e.get("entity_id", "?")
            state = e.get("state", "?")
            name = (e.get("attributes", {}) or {}).get("friendly_name", eid)
            L.append("  " + eid.ljust(36) + " " + str(state).ljust(10) + "  "
                     + name[:40])
        return CapResult(True, output={"entities": entities,
                                        "count": len(entities)},
                         summary="\n".join(L))


# ── CONTENT-PIPELINE: Social-Media-Material autonom erzeugen ──────────
# Christians Wunsch (2026-05-20): "Geld mit TikTok/YouTube, freie KIs
# unbegrenzt". Was technisch + legal LIVE geht: NOVA bereitet das ganze
# Material vor (Skript, Voice-Over, Thumbnail-Brief, Publish-ZIP), Christian
# postet manuell (Account-Schutz: kein Bot der gegen ToS klickt).
#
# Alle Tools sind LOW-RISK (schreiben nur lokale Dateien + nutzen Cloud-KI
# wenn Privacy-Mode != never).

class HaToggleTool(_MemoryBackedTool):
    """Schaltet ein HA-Entity (Licht, Schalter, Cover) um."""
    name = "ha.toggle"
    description = ("Home-Assistant-Service aufrufen. service: 'toggle' "
                   "(default), 'turn_on', 'turn_off'. entity_id Pflicht "
                   "(z.B. 'light.wohnzimmer'). HIGH: schaltet reales "
                   "Geraet, braucht Freigabe.")
    risk = CAP_RISK_HIGH
    args_schema = {"entity_id": "z.B. light.wohnzimmer oder switch.kueche",
                   "service": "toggle (default) | turn_on | turn_off"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        eid = (args.get("entity_id") or "").strip()
        svc = (args.get("service") or "toggle").strip().lower()
        if not eid or "." not in eid:
            return CapResult(False, error="entity_id muss 'domain.name' sein "
                                          "(z.B. 'light.wohnzimmer')")
        domain = eid.split(".", 1)[0]
        if svc not in ("toggle", "turn_on", "turn_off"):
            return CapResult(False, error="service muss toggle|turn_on|turn_off sein")
        endpoint = "/services/" + domain + "/" + svc
        status, resp = _ha_request(self.memory, "POST", endpoint,
                                    body={"entity_id": eid})
        if status not in (200, 201):
            return CapResult(False, error="HA-Toggle fehlgeschlagen: "
                                          + str(resp)[:160])
        # Lese neuen State
        st_status, st_resp = _ha_request(self.memory, "GET", "/states/" + eid)
        new_state = (st_resp.get("state") if isinstance(st_resp, dict) else "?")
        return CapResult(True, output={"entity_id": eid, "service": svc,
                                        "new_state": new_state},
                         summary="🏠 " + eid + " -> " + svc + " (jetzt: "
                                  + str(new_state) + ")")


# ── AUTONOMIE-GRAD (0–3) ─────────────────────────────────────────────────
# EIN Regler, wie eigenstaendig NOVA agiert. WICHTIGE harte Grenze: der
# Level steuert nur die PROAKTIVITAET der autonomen Worker — er hebelt
# das ApprovalGate NIE aus. Destruktive (high/critical) Tools brauchen
# auf JEDEM Level Christians ausdrueckliche Freigabe (Gate-Haertung
# bleibt). Default 2 = aktuelles, bewaehrtes Verhalten (kein Regress).
#   0 safe       Worker schlagen nur vor, keine autonomen Aktionen
#   1 cautious   Autopilot/Initiative-Vorarbeit laeuft
#   2 adaptive   + Auto-Provision (Modell-Pull bei Internet)  [DEFAULT]
#   3 autonomous + erlaubt freigegebene Browser/Datei-Regeln (Gate gilt)

__all__ = ['HaConnectTool', 'HaStatusTool', 'HaStatesTool', 'HaToggleTool']
