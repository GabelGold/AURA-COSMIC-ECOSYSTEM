"""User-managed Launchpad layout: pages, order, custom shortcuts."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from nova_pkg.ultimate.catalog import AppCatalog, AppTile, NOVA_ROOT, _desktop_dirs

LAYOUT_PATH = NOVA_ROOT / "data" / "ultimate_layout.json"
ALLOWED_SUFFIXES = {".lnk", ".exe", ".bat", ".cmd", ".pyw", ".url", ".py", ".ps1"}
MAX_PAGES = 6
MAX_TILES_PER_PAGE = 80


def _default_pages() -> List[Dict[str, Any]]:
    # Seed: only everyday Nova apps on page 1 — rest stays in library
    seed = [
        "nova-chat",
        "nova-home",
        "nova-live",
        "nova-approve",
        "nova-diag",
        "nova-settings",
        "nova-help",
    ]
    return [
        {"id": "page-1", "name": "Start", "tile_ids": list(seed)},
        {"id": "page-2", "name": "Arbeit", "tile_ids": []},
        {"id": "page-3", "name": "Rest", "tile_ids": []},
    ]


def _empty_layout() -> Dict[str, Any]:
    return {
        "version": 1,
        "active_page": "page-1",
        "pages": _default_pages(),
        "custom_tiles": {},
        "updated": time.time(),
    }


def load_layout() -> Dict[str, Any]:
    try:
        if LAYOUT_PATH.is_file():
            data = json.loads(LAYOUT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("pages"), list) and data["pages"]:
                data.setdefault("custom_tiles", {})
                data.setdefault("active_page", data["pages"][0]["id"])
                data.setdefault("version", 1)
                return data
    except Exception:
        pass
    lay = _empty_layout()
    save_layout(lay)
    return lay


def save_layout(data: Dict[str, Any]) -> None:
    data = dict(data or {})
    data["updated"] = time.time()
    LAYOUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAYOUT_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _tile_map() -> Dict[str, AppTile]:
    cat = AppCatalog()
    m = {t.id: t for t in cat.all_tiles()}
    lay = load_layout()
    for tid, raw in (lay.get("custom_tiles") or {}).items():
        if not isinstance(raw, dict):
            continue
        try:
            m[tid] = AppTile(
                id=str(raw.get("id") or tid),
                name=str(raw.get("name") or tid)[:48],
                category=str(raw.get("category") or "system"),
                icon=str(raw.get("icon") or "◆"),
                action=str(raw.get("action") or "path"),
                target=str(raw.get("target") or ""),
                args=str(raw.get("args") or ""),
                tags=list(raw.get("tags") or ["custom"]),
                favorite=bool(raw.get("favorite")),
                launches=int(raw.get("launches") or 0),
                last_launch=float(raw.get("last_launch") or 0),
            )
        except Exception:
            continue
    return m


def get_tile(tile_id: str) -> Optional[AppTile]:
    return _tile_map().get(tile_id)


def library_tiles() -> List[AppTile]:
    """All known tiles not currently on any page (or all for picker)."""
    lay = load_layout()
    used = set()
    for p in lay.get("pages") or []:
        for tid in p.get("tile_ids") or []:
            used.add(tid)
    m = _tile_map()
    out = [t for tid, t in m.items() if tid not in used]
    out.sort(key=lambda t: (0 if t.category == "nova" else 1, t.name.lower()))
    return out


def page_tiles(page_id: str) -> List[AppTile]:
    lay = load_layout()
    m = _tile_map()
    for p in lay.get("pages") or []:
        if p.get("id") == page_id:
            out: List[AppTile] = []
            for tid in p.get("tile_ids") or []:
                t = m.get(tid)
                if t:
                    out.append(t)
            return out
    return []


def layout_payload() -> Dict[str, Any]:
    lay = load_layout()
    m = _tile_map()
    pages_out = []
    for p in lay.get("pages") or []:
        tiles = []
        for tid in p.get("tile_ids") or []:
            t = m.get(tid)
            if t:
                tiles.append(t.to_dict())
        pages_out.append(
            {
                "id": p.get("id"),
                "name": p.get("name") or "Seite",
                "tile_ids": list(p.get("tile_ids") or []),
                "tiles": tiles,
                "count": len(tiles),
            }
        )
    lib = [t.to_dict() for t in library_tiles()]
    active = lay.get("active_page") or (pages_out[0]["id"] if pages_out else None)
    return {
        "ok": True,
        "active_page": active,
        "pages": pages_out,
        "library": lib,
        "library_count": len(lib),
        "max_pages": MAX_PAGES,
        "ts": time.time(),
    }


def _find_page(lay: Dict[str, Any], page_id: str) -> Optional[Dict[str, Any]]:
    for p in lay.get("pages") or []:
        if p.get("id") == page_id:
            return p
    return None


def set_active_page(page_id: str) -> Dict[str, Any]:
    lay = load_layout()
    if not _find_page(lay, page_id):
        return {"ok": False, "error": "Seite nicht gefunden"}
    lay["active_page"] = page_id
    save_layout(lay)
    return {"ok": True, "active_page": page_id}


def rename_page(page_id: str, name: str) -> Dict[str, Any]:
    name = (name or "").strip()[:32] or "Seite"
    lay = load_layout()
    p = _find_page(lay, page_id)
    if not p:
        return {"ok": False, "error": "Seite nicht gefunden"}
    p["name"] = name
    save_layout(lay)
    return {"ok": True, "page": {"id": page_id, "name": name}}


def add_page(name: str = "") -> Dict[str, Any]:
    lay = load_layout()
    pages = lay.setdefault("pages", [])
    if len(pages) >= MAX_PAGES:
        return {"ok": False, "error": f"Max. {MAX_PAGES} Seiten"}
    n = len(pages) + 1
    pid = f"page-{int(time.time())}-{n}"
    page = {"id": pid, "name": (name or f"Seite {n}")[:32], "tile_ids": []}
    pages.append(page)
    lay["active_page"] = pid
    save_layout(lay)
    return {"ok": True, "page": page}


def remove_page(page_id: str) -> Dict[str, Any]:
    lay = load_layout()
    pages = lay.get("pages") or []
    if len(pages) <= 1:
        return {"ok": False, "error": "Mindestens eine Seite bleibt"}
    if not _find_page(lay, page_id):
        return {"ok": False, "error": "Seite nicht gefunden"}
    # tiles go back to library automatically (not on any page)
    lay["pages"] = [p for p in pages if p.get("id") != page_id]
    if lay.get("active_page") == page_id:
        lay["active_page"] = lay["pages"][0]["id"]
    save_layout(lay)
    return {"ok": True, "active_page": lay["active_page"]}


def set_page_tiles(page_id: str, tile_ids: List[str]) -> Dict[str, Any]:
    """Replace order of tiles on a page. Duplicates removed; unknown ids dropped later on render."""
    lay = load_layout()
    p = _find_page(lay, page_id)
    if not p:
        return {"ok": False, "error": "Seite nicht gefunden"}
    seen = set()
    clean: List[str] = []
    for tid in tile_ids or []:
        tid = str(tid).strip()
        if not tid or tid in seen:
            continue
        seen.add(tid)
        clean.append(tid)
        if len(clean) >= MAX_TILES_PER_PAGE:
            break
    p["tile_ids"] = clean
    save_layout(lay)
    return {"ok": True, "page_id": page_id, "tile_ids": clean, "count": len(clean)}


def add_tile_to_page(page_id: str, tile_id: str, index: Optional[int] = None) -> Dict[str, Any]:
    lay = load_layout()
    p = _find_page(lay, page_id)
    if not p:
        return {"ok": False, "error": "Seite nicht gefunden"}
    m = _tile_map()
    if tile_id not in m:
        return {"ok": False, "error": "App nicht gefunden"}
    ids: List[str] = list(p.get("tile_ids") or [])
    if tile_id in ids:
        ids.remove(tile_id)
    if index is None or index < 0 or index > len(ids):
        ids.append(tile_id)
    else:
        ids.insert(int(index), tile_id)
    if len(ids) > MAX_TILES_PER_PAGE:
        return {"ok": False, "error": "Seite voll"}
    # remove from other pages (one place only)
    for other in lay.get("pages") or []:
        if other.get("id") == page_id:
            continue
        other_ids = list(other.get("tile_ids") or [])
        if tile_id in other_ids:
            other["tile_ids"] = [x for x in other_ids if x != tile_id]
    p["tile_ids"] = ids
    save_layout(lay)
    return {"ok": True, "page_id": page_id, "tile_id": tile_id}


def remove_tile_from_page(page_id: str, tile_id: str) -> Dict[str, Any]:
    lay = load_layout()
    p = _find_page(lay, page_id)
    if not p:
        return {"ok": False, "error": "Seite nicht gefunden"}
    ids = [x for x in (p.get("tile_ids") or []) if x != tile_id]
    p["tile_ids"] = ids
    save_layout(lay)
    return {"ok": True, "page_id": page_id, "tile_id": tile_id}


def move_tile(
    tile_id: str,
    from_page: str,
    to_page: str,
    index: Optional[int] = None,
) -> Dict[str, Any]:
    if from_page == to_page:
        # reorder within page
        lay = load_layout()
        p = _find_page(lay, from_page)
        if not p:
            return {"ok": False, "error": "Seite nicht gefunden"}
        ids = [x for x in (p.get("tile_ids") or []) if x != tile_id]
        if tile_id not in (p.get("tile_ids") or []):
            # allow move from missing — treat as add
            pass
        if index is None or index < 0 or index > len(ids):
            ids.append(tile_id)
        else:
            ids.insert(int(index), tile_id)
        p["tile_ids"] = ids
        save_layout(lay)
        return {"ok": True, "page_id": to_page, "tile_id": tile_id}
    # remove then add
    r1 = remove_tile_from_page(from_page, tile_id) if from_page else {"ok": True}
    if not r1.get("ok") and from_page:
        # from library
        pass
    return add_tile_to_page(to_page, tile_id, index)


def _safe_path(path: str) -> Optional[Path]:
    try:
        p = Path(path).expanduser().resolve()
    except Exception:
        return None
    if not p.exists() or not p.is_file():
        return None
    if p.suffix.lower() not in ALLOWED_SUFFIXES:
        return None
    # allow common roots only
    allowed_roots = [
        NOVA_ROOT.resolve(),
        Path(os.environ.get("USERPROFILE") or Path.home()).resolve(),
        Path(os.environ.get("PUBLIC") or "C:/Users/Public").resolve(),
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")).resolve(),
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")).resolve(),
        Path(os.environ.get("LOCALAPPDATA", "") or Path.home() / "AppData" / "Local").resolve(),
    ]
    for desk in _desktop_dirs():
        try:
            allowed_roots.append(desk.resolve())
        except Exception:
            pass
    # also parent of common Program Files if shortcut points elsewhere under C:\
    try:
        s = str(p).lower()
        if not (s.startswith("c:\\") or s.startswith("d:\\")):
            return None
    except Exception:
        return None
    # prefer roots check
    for root in allowed_roots:
        try:
            p.relative_to(root)
            return p
        except Exception:
            continue
    # desktop/lnk often under user profile — already covered; allow any user profile subpath
    home = Path(os.environ.get("USERPROFILE") or Path.home()).resolve()
    try:
        p.relative_to(home)
        return p
    except Exception:
        pass
    return None


def _make_custom_id(path: Path) -> str:
    h = hashlib.sha1(str(path).lower().encode("utf-8")).hexdigest()[:10]
    slug = re.sub(r"[^a-z0-9]+", "-", path.stem.lower())[:24].strip("-") or "app"
    return f"custom-{slug}-{h}"


def _icon_for_name(name: str) -> str:
    n = name.lower()
    if "steam" in n:
        return "🎮"
    if "chrome" in n or "edge" in n or "brave" in n:
        return "🌐"
    if "code" in n or "cursor" in n:
        return "💻"
    if "nova" in n:
        return "✦"
    if "helix" in n:
        return "🌀"
    return "◆"


def register_path(path: str, page_id: Optional[str] = None) -> Dict[str, Any]:
    """Add a local file/shortcut as custom tile; optionally place on page."""
    p = _safe_path(path)
    if not p:
        # try match by filename on desktop
        resolved = resolve_by_name(Path(path).name if path else "")
        if resolved.get("ok"):
            p = Path(resolved["path"])
        else:
            return {"ok": False, "error": "Pfad nicht erlaubt oder nicht gefunden"}

    tid = _make_custom_id(p)
    tile = {
        "id": tid,
        "name": p.stem[:48],
        "category": "system",
        "icon": _icon_for_name(p.stem),
        "action": "path",
        "target": str(p),
        "args": "",
        "tags": ["custom", "drop", p.suffix.lower().lstrip(".")],
        "favorite": False,
        "launches": 0,
        "last_launch": 0.0,
    }
    lay = load_layout()
    customs = lay.setdefault("custom_tiles", {})
    customs[tid] = tile
    save_layout(lay)

    result: Dict[str, Any] = {"ok": True, "tile": tile}
    if page_id:
        r = add_tile_to_page(page_id, tid)
        result["added_to_page"] = r
        if not r.get("ok"):
            result["page_error"] = r.get("error")
    return result


def resolve_by_name(filename: str) -> Dict[str, Any]:
    """Match a dropped file name to Desktop / known dirs / catalog."""
    name = (filename or "").strip()
    if not name:
        return {"ok": False, "error": "Dateiname fehlt"}
    stem = Path(name).stem.lower()
    name_l = name.lower()

    candidates: List[Path] = []
    for desk in _desktop_dirs():
        try:
            for p in desk.iterdir():
                if not p.is_file():
                    continue
                if p.suffix.lower() and p.suffix.lower() not in ALLOWED_SUFFIXES:
                    continue
                pl = p.name.lower()
                ps = p.stem.lower()
                if pl == name_l or ps == stem:
                    candidates.append(p)
                elif stem and len(stem) >= 3 and (stem in ps or ps in stem):
                    candidates.append(p)
        except Exception:
            continue
    # catalog desktop + all path tiles
    if not candidates:
        try:
            for t in AppCatalog().all_tiles():
                if (t.action or "").lower() != "path":
                    continue
                tp = Path(t.target)
                if not tp.exists():
                    continue
                pl = tp.name.lower()
                ps = tp.stem.lower()
                if pl == name_l or ps == stem or (stem and len(stem) >= 3 and (stem in ps or ps in stem)):
                    candidates.append(tp)
                elif stem and stem in (t.name or "").lower():
                    candidates.append(tp)
        except Exception:
            pass
    if not candidates:
        return {
            "ok": False,
            "error": (
                f"Nicht gefunden: {name}. "
                "Lege die Verknüpfung auf den Desktop oder wähle sie aus der Bibliothek."
            ),
        }
    candidates = list({str(p.resolve()): p for p in candidates}.values())
    candidates.sort(key=lambda p: (
        0 if p.name.lower() == name_l else 1,
        0 if p.stem.lower() == stem else 1,
        0 if p.suffix.lower() == ".lnk" else 1,
        str(p).lower(),
    ))
    p = candidates[0]
    return {"ok": True, "path": str(p), "name": p.stem}


def drop_files(names: List[str], page_id: str) -> Dict[str, Any]:
    """Register one or more dropped filenames onto a page."""
    if not page_id:
        lay = load_layout()
        page_id = lay.get("active_page") or (lay["pages"][0]["id"] if lay.get("pages") else "")
    if not _find_page(load_layout(), page_id):
        return {"ok": False, "error": "Seite nicht gefunden"}
    added = []
    errors = []
    for name in names or []:
        r = resolve_by_name(str(name))
        if not r.get("ok"):
            # try as full path
            r2 = register_path(str(name), page_id)
            if r2.get("ok"):
                added.append(r2["tile"])
            else:
                errors.append({"name": name, "error": r.get("error") or r2.get("error")})
            continue
        r3 = register_path(r["path"], page_id)
        if r3.get("ok"):
            added.append(r3["tile"])
        else:
            errors.append({"name": name, "error": r3.get("error")})
    return {
        "ok": len(added) > 0,
        "added": added,
        "errors": errors,
        "page_id": page_id,
        "count": len(added),
    }


def reset_layout() -> Dict[str, Any]:
    lay = _empty_layout()
    save_layout(lay)
    return {"ok": True, "layout": layout_payload()}
