"""
nova_pkg.ui — HTTP server + HTML templates (P6).

Templates live in ui/templates/. load_template() reads from disk with
monolith string fallback for missing files.

Server classes are lazy so template helpers work without loading monolith.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

_TEMPLATE_DIR = Path(__file__).parent / "templates"

TEMPLATE_FILES: Dict[str, str] = {
    # Chat-Haupt-UI (sync via tools/_sync_chat_html.py aus Monolith)
    "_NOVA_HTML": "dashboard.html",
    "_NOVA_DASHBOARD_HTML": "dashboard_legacy.html",
    "_NOVA_DASHBOARD_HTML_V2": "dashboard_v2.html",
    "_NOVA_HELP_HTML": "help.html",
    "_NOVA_SETTINGS_HTML": "settings.html",
    "_NOVA_DIAGNOSTICS_HTML": "diagnostics.html",
    "_NOVA_BUDGET_HTML": "budget.html",
    "_NOVA_WELCOME_HTML": "welcome.html",
    "_NOVA_HOME_HTML": "home.html",
    "_NOVA_PROACTIVE_HTML": "proactive.html",
    "_NOVA_GRAPH_HTML": "graph.html",
    "_NOVA_PLUGINS_HTML": "plugins.html",
    "_NOVA_OPS_HTML": "ops.html",
    "_NOVA_OPS_HTML_V2": "ops_v2.html",
    "_NOVA_UPLOADS_HTML": "uploads.html",
    "_NOVA_SEARCH_HTML": "search.html",
    "_NOVA_CALENDAR_HTML": "calendar.html",
    "_NOVA_TIMEMACHINE_HTML": "timemachine.html",
    "_NOVA_BRIEF_HTML": "brief.html",
    "_NOVA_MACROS_HTML": "macros.html",
    "_NOVA_ASK_HTML": "ask.html",
    "_NOVA_API_DOCS_HTML": "api_docs.html",
    "_NOVA_FUTURE_OS_HTML": "future_os.html",
    "_NOVA_AUFGABEN_HTML": "aufgaben.html",
    "_NOVA_BUERO_HTML": "buero.html",
    "_NOVA_PROFIL_HTML": "profil.html",
}


def load_template(name: str) -> str:
    """Load HTML template by file name or monolith variable name."""
    fname = TEMPLATE_FILES.get(name, name)
    if not str(fname).endswith(".html"):
        fname = str(fname) + ".html"
    path = _TEMPLATE_DIR / fname
    if path.is_file():
        return path.read_text(encoding="utf-8")
    path2 = _TEMPLATE_DIR / name
    if path2.is_file():
        return path2.read_text(encoding="utf-8")
    try:
        from nova_pkg import monolith as m

        for key, fn in TEMPLATE_FILES.items():
            if fn == fname or key == name:
                val = getattr(m, key, None)
                if isinstance(val, str) and val:
                    return val
        val = getattr(m, name, None)
        if isinstance(val, str):
            return val
    except Exception:
        pass
    return ""


def list_templates() -> List[str]:
    """Return available template file names on disk."""
    if not _TEMPLATE_DIR.is_dir():
        return []
    return sorted(p.name for p in _TEMPLATE_DIR.glob("*.html"))


def bind_templates_to_monolith() -> int:
    """Overwrite monolith HTML globals with disk templates. Returns count."""
    try:
        from nova_pkg import monolith as m
    except Exception:
        return 0
    n = 0
    for var, fname in TEMPLATE_FILES.items():
        html = load_template(fname)
        if html:
            setattr(m, var, html)
            n += 1
    return n


def __getattr__(name: str) -> Any:
    if name in ("NovaHTTPHandler", "ThreadingHTTPServer"):
        from nova_pkg.ui import server as s

        return getattr(s, name)
    raise AttributeError(name)


__all__ = [
    "NovaHTTPHandler",
    "ThreadingHTTPServer",
    "load_template",
    "list_templates",
    "bind_templates_to_monolith",
    "TEMPLATE_FILES",
]
