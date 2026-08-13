"""Ultimate API payload helpers + layout actions."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from nova_pkg.ultimate.catalog import AppCatalog, AppTile
from nova_pkg.ultimate.launcher import launch_tile
from nova_pkg.ultimate import layout as lay


def ultimate_payload(query: str = "") -> Dict[str, Any]:
    cat = AppCatalog()
    tiles = cat.search(query) if query else cat.all_tiles()
    # merge custom tiles into catalog view
    try:
        lp = lay.layout_payload()
        custom_ids = set()
        for p in lp.get("pages") or []:
            for t in p.get("tiles") or []:
                if str(t.get("id", "")).startswith("custom-"):
                    custom_ids.add(t["id"])
        # full tile list for legacy clients
    except Exception:
        lp = {"pages": [], "library": []}

    health: Dict[str, Any] = {}
    try:
        from nova_pkg.core.single_instance import probe_health

        health = probe_health(timeout=1.0) or {}
    except Exception as exc:
        health = {"ok": False, "error": str(exc)[:80]}
    by_cat: Dict[str, int] = {}
    for t in tiles:
        by_cat[t.category] = by_cat.get(t.category, 0) + 1
    return {
        "ok": True,
        "tiles": [t.to_dict() for t in tiles],
        "count": len(tiles),
        "categories": by_cat,
        "suggestions": cat.suggestions(),
        "layout": lp if isinstance(lp, dict) else {},
        "health": {
            "ok": health.get("ok"),
            "uptime_sec": health.get("uptime_sec"),
            "single_instance": health.get("single_instance"),
            "pid": health.get("pid"),
        },
        "palette": {
            "cyan": "#00d4ff",
            "violet": "#7b2ffc",
            "gold": "#ffd700",
            "bg": "#0a0a12",
        },
        "line": "Launchpad — deine Seiten, deine Programme.",
        "ts": time.time(),
    }


def record_launch(tile_id: str) -> Dict[str, Any]:
    cat = AppCatalog()
    tiles = {t.id: t for t in cat.all_tiles()}
    t = tiles.get(tile_id) or lay.get_tile(tile_id)
    if not t:
        return {"ok": False, "error": "tile nicht gefunden"}
    result = launch_tile(t)
    if result.get("ok"):
        try:
            cat.record(tile_id)
        except Exception:
            pass
    return {"ok": bool(result.get("ok")), "launch": result, "tile": t.to_dict()}


def search_tiles(query: str) -> Dict[str, Any]:
    cat = AppCatalog()
    hits = cat.search(query)
    return {
        "ok": True,
        "query": query,
        "tiles": [t.to_dict() for t in hits],
        "count": len(hits),
    }


def layout_get() -> Dict[str, Any]:
    return lay.layout_payload()


def layout_action(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch layout mutations from POST body."""
    action = str((payload or {}).get("action") or "").strip().lower()
    if action in ("get", "load", ""):
        return lay.layout_payload()
    if action == "set_active":
        return lay.set_active_page(str(payload.get("page_id") or ""))
    if action == "rename_page":
        return lay.rename_page(str(payload.get("page_id") or ""), str(payload.get("name") or ""))
    if action == "add_page":
        return lay.add_page(str(payload.get("name") or ""))
    if action == "remove_page":
        return lay.remove_page(str(payload.get("page_id") or ""))
    if action == "set_tiles":
        ids = payload.get("tile_ids") or []
        if not isinstance(ids, list):
            return {"ok": False, "error": "tile_ids muss Liste sein"}
        return lay.set_page_tiles(str(payload.get("page_id") or ""), [str(x) for x in ids])
    if action == "add_tile":
        return lay.add_tile_to_page(
            str(payload.get("page_id") or ""),
            str(payload.get("tile_id") or ""),
            payload.get("index"),
        )
    if action == "remove_tile":
        return lay.remove_tile_from_page(
            str(payload.get("page_id") or ""),
            str(payload.get("tile_id") or ""),
        )
    if action == "move_tile":
        return lay.move_tile(
            str(payload.get("tile_id") or ""),
            str(payload.get("from_page") or ""),
            str(payload.get("to_page") or ""),
            payload.get("index"),
        )
    if action == "add_path":
        return lay.register_path(
            str(payload.get("path") or ""),
            str(payload.get("page_id") or "") or None,
        )
    if action == "drop":
        names = payload.get("names") or payload.get("files") or []
        if isinstance(names, str):
            names = [names]
        return lay.drop_files([str(n) for n in names], str(payload.get("page_id") or ""))
    if action == "reset":
        return lay.reset_layout()
    return {"ok": False, "error": f"unbekannte action: {action}"}
