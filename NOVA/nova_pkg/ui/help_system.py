"""
nova_pkg.ui.help_system — klare Alltagshilfe + Suchfenster auf jeder Seite.

Bedienungsanleitung: kurz, Tagesweg zuerst.
Suche: /api/v1/help/search
Seite: /bedienungsanleitung
Widget: F1 / Strg+K / Button unten rechts
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

NOVA_ROOT = Path(r"C:\Users\cschm\NOVA")
MANUAL_PATHS = [
    NOVA_ROOT / "BEDIENUNGSANLEITUNG.md",
    Path(__file__).resolve().parents[2] / "BEDIENUNGSANLEITUNG.md",
]
WIDGET_JS = Path(__file__).resolve().parent / "static" / "nova_help_widget.js"

# Feste Alltags-Karteikarten (unabhängig von MD-Chaos) — immer klar
DAILY_CARDS: List[Dict[str, Any]] = [
    {
        "id": "start",
        "title": "1. Starten",
        "tags": ["start", "boot", "desktop", "öffnen"],
        "body": (
            "Doppelklick Desktop: NOVA oder Nova 2026 Start.\n"
            "Browser: http://127.0.0.1:18791\n"
            "Manchmal 30–90 Sekunden warten. Nur ein Server — mehrere Fenster okay."
        ),
        "actions": [
            {"label": "NOVA öffnen", "href": "http://127.0.0.1:18791"},
            {"label": "Home", "href": "/home"},
        ],
    },
    {
        "id": "chat",
        "title": "2. Mit Nova reden",
        "tags": ["chat", "reden", "partner", "sprechen", "frage"],
        "body": (
            "Im Browser den Chat öffnen und einfach tippen.\n"
            "Beispiele: „Was kannst du?“, „Erinnerst du dich an …?“, „Mach …“.\n"
            "Chat ist der Hauptweg — nicht alle Tools auswendig lernen."
        ),
        "actions": [
            {"label": "Zur Startseite / Chat", "href": "/"},
        ],
    },
    {
        "id": "hilfe",
        "title": "3. Hilfe holen",
        "tags": ["hilfe", "help", "suche", "f1", "anleitung"],
        "body": (
            "Überall: Button „Hilfe“ unten rechts.\n"
            "Tasten: F1 oder Strg+K.\n"
            "Suchbegriff eintippen, z. B. start, chat, neustart, maus."
        ),
        "actions": [
            {"label": "Diese Anleitung", "href": "/bedienungsanleitung"},
        ],
    },
    {
        "id": "stopp",
        "title": "4. Beenden / Neustart / Alles frisch",
        "tags": ["beenden", "neustart", "stopp", "restart", "tot", "hängt", "frisch", "cache", "live"],
        "body": (
            "Ein Klick: http://127.0.0.1:18791/live_check → „Alles frisch“.\n"
            "Server neu: Button „Server neu starten“ auf derselben Seite.\n"
            "Beenden: Desktop „Nova Beenden“."
        ),
        "actions": [
            {"label": "Live-Check", "href": "/live_check"},
            {"label": "Health", "href": "/health"},
        ],
    },
    {
        "id": "probleme",
        "title": "Wenn etwas nicht geht",
        "tags": ["problem", "fehler", "langsam", "lädt", "timeout", "ollama"],
        "body": (
            "Seite lädt nicht → 1 Minute warten, F5.\n"
            "Chat stumm → Ollama prüfen, dann NOVA neu starten.\n"
            "Zwei Novas → Single-Instance-Skript.\n"
            "Komplett tot → Desktop NOVA nochmal."
        ),
        "actions": [
            {"label": "Health", "href": "/health"},
            {"label": "Home", "href": "/home"},
        ],
    },
    {
        "id": "maus",
        "title": "Zuschauen (Maus) — optional",
        "tags": ["maus", "show", "zuschauen", "demo", "tastatur", "winken"],
        "body": (
            "Im Chat: „Zeig mir was, winke mit der Maus.“\n"
            "Standard: nur Maus bewegen.\n"
            "Tippen/Klicken nur nach deiner Freigabe."
        ),
        "actions": [],
    },
    {
        "id": "mehr",
        "title": "Mehr (selten)",
        "tags": ["destiny", "eid", "experiment", "partner", "growth", "f-sync", "desktop"],
        "body": (
            "Partner-Modus / Destiny-Wachstum / Notfall-Eid / Experimente / F:-Sync\n"
            "nur wenn du es bewusst willst — nicht für den täglichen Start."
        ),
        "actions": [],
    },
]


def manual_path() -> Path:
    for p in MANUAL_PATHS:
        if p.is_file():
            return p
    return MANUAL_PATHS[0]


def load_manual_text() -> str:
    p = manual_path()
    if p.is_file():
        return p.read_text(encoding="utf-8", errors="replace")
    return "# NOVA\n\nAnleitung fehlt.\n"


def _card_to_section(c: Dict[str, Any]) -> Dict[str, Any]:
    body = c.get("body") or ""
    return {
        "id": c["id"],
        "title": c["title"],
        "body": body,
        "tags": list(c.get("tags") or []),
        "snippet": re.sub(r"\s+", " ", body).strip()[:200],
        "search_blob": (
            c["title"] + " " + " ".join(c.get("tags") or []) + " " + body
        ).lower(),
        "actions": list(c.get("actions") or []),
        "source": "daily",
    }


def parse_sections(text: Optional[str] = None) -> List[Dict[str, Any]]:
    """Alltagskarten zuerst, dann optionale MD-Abschnitte (ohne Tags-Zeilen-Müll)."""
    sections = [_card_to_section(c) for c in DAILY_CARDS]
    # MD nur als Ergänzung, grobe ## -Überschriften, aber ohne den Tagesweg zu verwässern
    raw = text if text is not None else load_manual_text()
    current: Optional[Dict[str, Any]] = None
    md_secs: List[Dict[str, Any]] = []
    for line in raw.splitlines():
        if line.startswith("## "):
            if current and current["body"].strip():
                md_secs.append(current)
            title = line[3:].strip()
            # Skip if already covered by daily cards (similar titles)
            sid = re.sub(r"[^a-zA-Z0-9]+", "-", title).strip("-").lower() or "sec"
            current = {"id": "md-" + sid, "title": title, "body": "", "tags": [], "actions": []}
            continue
        if current is None:
            continue
        if line.strip().lower().startswith("tags:"):
            continue  # no raw tags dump in body
        current["body"] += line + "\n"
    if current and current["body"].strip():
        md_secs.append(current)
    for s in md_secs:
        body = re.sub(r"\s+", " ", s["body"]).strip()
        s["snippet"] = body[:180] + ("…" if len(body) > 180 else "")
        s["search_blob"] = (s["title"] + " " + s["body"]).lower()
        s["source"] = "manual"
        # only add if not redundant with daily
        if not any(s["title"].lower() in d["title"].lower() or d["title"].lower() in s["title"].lower() for d in sections):
            sections.append(s)
    return sections


def search_help(query: str, *, limit: int = 10) -> Dict[str, Any]:
    q = (query or "").strip().lower()
    limit = max(1, min(20, int(limit)))
    sections = parse_sections()
    if not q:
        # empty query → only daily cards
        daily = [s for s in sections if s.get("source") == "daily"][:limit]
        return {
            "ok": True,
            "query": query,
            "results": [
                {
                    "id": s["id"],
                    "title": s["title"],
                    "snippet": s["snippet"],
                    "tags": s.get("tags") or [],
                }
                for s in daily
            ],
            "count": len(daily),
        }
    tokens = [t for t in re.split(r"\s+", q) if t]
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for s in sections:
        blob = s.get("search_blob") or ""
        score = 0.0
        for t in tokens:
            if t in s["title"].lower():
                score += 6
            if t in (s.get("tags") or []):
                score += 5
            if t in blob:
                score += 1 + min(3, blob.count(t)) * 0.15
        if s.get("source") == "daily":
            score += 0.5  # prefer daily
        if score > 0:
            scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    results = [
        {
            "id": s["id"],
            "title": s["title"],
            "snippet": s["snippet"],
            "tags": s.get("tags") or [],
            "score": round(sc, 2),
        }
        for sc, s in scored[:limit]
    ]
    return {"ok": True, "query": query, "results": results, "count": len(results)}


def inject_help_widget(page_html: str) -> str:
    if not page_html or not isinstance(page_html, str):
        return page_html
    if "nova_help_widget" in page_html or "__NOVA_HELP_WIDGET__" in page_html:
        return page_html
    low = page_html[:200].lower()
    if "<html" not in low and "<!doctype" not in low:
        return page_html
    tag = (
        '\n<script src="/static/nova_help_widget.js" defer></script>\n'
        "<!-- nova_help_widget -->\n"
    )
    if "</body>" in page_html:
        return page_html.replace("</body>", tag + "</body>", 1)
    if "</html>" in page_html:
        return page_html.replace("</html>", tag + "</html>", 1)
    return page_html + tag


def interactive_manual_html(highlight_q: str = "") -> str:
    """Klare Karten-UI — kein Markdown-Müll, Alltag zuerst."""
    cards = [_card_to_section(c) for c in DAILY_CARDS]
    cards_html = []
    for i, c in enumerate(cards):
        actions = ""
        for a in c.get("actions") or []:
            actions += (
                f'<a class="btn" href="{html.escape(a.get("href") or "#")}">'
                f'{html.escape(a.get("label") or "Link")}</a>'
            )
        paras = "".join(
            f"<p>{html.escape(p.strip())}</p>"
            for p in (c["body"] or "").split("\n")
            if p.strip()
        )
        cards_html.append(
            f'<article class="card" id="{html.escape(c["id"])}" data-search="{html.escape(c["search_blob"])}">'
            f'<div class="num">{i+1 if i < 4 else "·"}</div>'
            f'<div class="card-body">'
            f'<h2>{html.escape(c["title"])}</h2>'
            f'{paras}'
            f'<div class="actions">{actions}</div>'
            f"</div></article>"
        )

    q_attr = html.escape(highlight_q or "")
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NOVA — So benutzt du sie</title>
<style>
:root {{
  color-scheme: dark;
  --bg: #0a0c14;
  --card: #12162a;
  --line: rgba(255,255,255,.08);
  --text: #e8eaf0;
  --dim: #9aa3b5;
  --accent: #7eb0ff;
  --ok: #5ddea0;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; min-height: 100vh;
  font-family: "Segoe UI", system-ui, sans-serif;
  background: radial-gradient(ellipse at 20% 0%, #1a2040 0%, var(--bg) 55%);
  color: var(--text);
}}
.top {{
  display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
  padding: 14px 20px; border-bottom: 1px solid var(--line);
  background: rgba(0,0,0,.35); position: sticky; top: 0; z-index: 10;
}}
.top strong {{ color: var(--accent); font-size: 15px; letter-spacing: .3px; }}
.top a {{ color: var(--dim); text-decoration: none; font-size: 13px; }}
.top a:hover {{ color: var(--accent); }}
.wrap {{ max-width: 720px; margin: 0 auto; padding: 28px 20px 100px; }}
h1 {{ font-size: 28px; margin: 0 0 8px; font-weight: 700; }}
.lead {{ color: var(--dim); font-size: 16px; margin: 0 0 22px; line-height: 1.5; }}
#q {{
  width: 100%; padding: 14px 16px; border-radius: 12px;
  border: 1px solid var(--line); background: rgba(0,0,0,.35);
  color: #fff; font-size: 16px; margin-bottom: 22px; outline: none;
}}
#q:focus {{ border-color: var(--accent); }}
.card {{
  display: grid; grid-template-columns: 48px 1fr; gap: 14px;
  background: var(--card); border: 1px solid var(--line);
  border-radius: 16px; padding: 18px 18px 16px; margin-bottom: 14px;
  transition: opacity .15s, outline .15s;
}}
.card.hidden {{ display: none; }}
.num {{
  width: 40px; height: 40px; border-radius: 12px;
  background: rgba(126,176,255,.15); color: var(--accent);
  display: flex; align-items: center; justify-content: center;
  font-weight: 700; font-size: 16px;
}}
.card h2 {{ margin: 0 0 10px; font-size: 18px; font-weight: 650; }}
.card p {{ margin: 0 0 8px; color: var(--dim); font-size: 15px; line-height: 1.55; }}
.actions {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
.btn {{
  display: inline-block; padding: 8px 14px; border-radius: 999px;
  background: rgba(126,176,255,.18); color: var(--accent);
  text-decoration: none; font-size: 13px; font-weight: 600;
  border: 1px solid rgba(126,176,255,.35);
}}
.btn:hover {{ background: var(--accent); color: #0a0c14; }}
.foot {{
  margin-top: 28px; padding-top: 16px; border-top: 1px solid var(--line);
  color: var(--dim); font-size: 13px; line-height: 1.5;
}}
.hint {{ font-size: 13px; color: var(--dim); margin: -8px 0 18px; }}
</style>
</head>
<body>
<div class="top">
  <strong>NOVA · Alltag</strong>
  <a href="/">Chat / Start</a>
  <a href="/home">Home</a>
  <a href="/health">Status</a>
  <span style="color:var(--dim);font-size:12px">F1 = Hilfe auf jeder Seite</span>
</div>
<div class="wrap">
  <h1>So benutzt du NOVA</h1>
  <p class="lead">Vier Schritte für jeden Tag. Kein Fachchinesisch. Wenn etwas hängt — Karte „Wenn etwas nicht geht“.</p>
  <input id="q" type="search" placeholder="Suchen: start, chat, neustart, maus…" value="{q_attr}" autocomplete="off" />
  <p class="hint">Oder überall: Button „Hilfe“ unten rechts · Taste F1</p>
  {''.join(cards_html)}
  <div class="foot">
    Merke: <b>Ein Server</b>, Chat ist der Hauptweg, bei Chaos einmal sauber neu starten.<br>
    Datei: BEDIENUNGSANLEITUNG.md · Stand 2026-08-02
  </div>
</div>
<script src="/static/nova_help_widget.js" defer></script>
<script>
(function(){{
  var q = document.getElementById('q');
  var cards = Array.prototype.slice.call(document.querySelectorAll('.card'));
  function filter(){{
    var v = (q.value || '').toLowerCase().trim();
    cards.forEach(function(c){{
      var blob = (c.getAttribute('data-search') || c.innerText || '').toLowerCase();
      c.classList.toggle('hidden', !!(v && blob.indexOf(v) < 0));
    }});
  }}
  q.addEventListener('input', filter);
  if (q.value) filter();
  if (location.hash) {{
    var el = document.getElementById(location.hash.slice(1));
    if (el) el.scrollIntoView({{behavior:'smooth', block:'start'}});
  }}
}})();
</script>
</body>
</html>
"""


def install_help_into_monolith() -> Dict[str, Any]:
    report: Dict[str, Any] = {"ok": False, "actions": []}
    try:
        import nova_pkg.monolith as mono

        orig = getattr(mono, "_inject_theme", None)
        if orig and not getattr(mono, "_help_widget_wrapped", False):

            def _wrapped(html: str) -> str:
                try:
                    out = orig(html)
                except Exception:
                    out = html
                return inject_help_widget(out)

            mono._inject_theme = _wrapped  # type: ignore
            mono._help_widget_wrapped = True
            report["actions"].append("wrapped_inject_theme")

        Handler = getattr(mono, "_NovaHTTPHandler", None) or getattr(
            mono, "NovaHTTPHandler", None
        )
        if Handler is None:
            for name in dir(mono):
                obj = getattr(mono, name, None)
                if (
                    isinstance(obj, type)
                    and hasattr(obj, "do_GET")
                    and "HTTPHandler" in name
                ):
                    Handler = obj
                    break

        if Handler is not None:
            # always re-patch with latest handlers (idempotent replace)
            orig_get = getattr(Handler, "_help_orig_do_GET", None) or Handler.do_GET
            Handler._help_orig_do_GET = orig_get  # type: ignore

            def do_GET(self):  # type: ignore
                path = (getattr(self, "path", "") or "").split("?", 1)[0]
                try:
                    if path == "/api/v1/help/search":
                        from urllib.parse import parse_qs, urlparse

                        qs = parse_qs(urlparse(self.path).query)
                        q = (qs.get("q") or [""])[0]
                        limit = int((qs.get("limit") or ["10"])[0])
                        self._json(200, search_help(q, limit=limit))
                        return
                    if path in (
                        "/bedienungsanleitung",
                        "/BEDIENUNGSANLEITUNG.md",
                        "/manual",
                        "/anleitung",
                    ):
                        from urllib.parse import parse_qs, urlparse

                        qs = parse_qs(urlparse(self.path).query)
                        q = (qs.get("q") or [""])[0]
                        if path.endswith(".md"):
                            data = load_manual_text().encode("utf-8")
                            self.send_response(200)
                            self.send_header(
                                "Content-Type", "text/markdown; charset=utf-8"
                            )
                            self.send_header("Content-Length", str(len(data)))
                            self.end_headers()
                            self.wfile.write(data)
                            return
                        self._html(interactive_manual_html(q))
                        return
                    if path == "/static/nova_help_widget.js":
                        data = (
                            WIDGET_JS.read_bytes()
                            if WIDGET_JS.is_file()
                            else b"/* missing */"
                        )
                        self.send_response(200)
                        self.send_header(
                            "Content-Type", "application/javascript; charset=utf-8"
                        )
                        self.send_header("Cache-Control", "no-cache")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return
                except Exception as exc:
                    try:
                        self._json(500, {"ok": False, "error": str(exc)[:200]})
                        return
                    except Exception:
                        pass
                return orig_get(self)

            Handler.do_GET = do_GET  # type: ignore
            Handler._help_routes_patched = True
            report["actions"].append("patched_do_GET")

        report["ok"] = True
        report["sections"] = len(parse_sections())
        report["manual"] = str(manual_path())
    except Exception as exc:
        report["error"] = str(exc)[:200]
    return report


try:
    install_help_into_monolith()
except Exception:
    pass


__all__ = [
    "DAILY_CARDS",
    "parse_sections",
    "search_help",
    "inject_help_widget",
    "interactive_manual_html",
    "install_help_into_monolith",
    "load_manual_text",
    "manual_path",
]
