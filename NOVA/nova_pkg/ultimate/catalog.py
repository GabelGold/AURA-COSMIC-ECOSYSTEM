"""App catalog — NOVA functions + desktop shortcuts + common tools."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

NOVA_ROOT = Path(r"C:\Users\cschm\NOVA")
USAGE_PATH = NOVA_ROOT / "data" / "ultimate_usage.json"


@dataclass
class AppTile:
    id: str
    name: str
    category: str  # nova | dev | design | office | system | game | project
    icon: str
    action: str  # url | path | cmd | nova
    target: str
    args: str = ""
    tags: List[str] = field(default_factory=list)
    favorite: bool = False
    launches: int = 0
    last_launch: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _desktop_dirs() -> List[Path]:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    out: List[Path] = []
    seen = set()
    candidates = [
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        home / "OneDrive - Personal" / "Desktop",
        Path(os.environ.get("PUBLIC") or "C:/Users/Public") / "Desktop",
    ]
    try:
        for child in home.iterdir():
            if child.is_dir() and "onedrive" in child.name.lower():
                candidates.append(child / "Desktop")
    except Exception:
        pass
    for p in candidates:
        try:
            if p.is_dir():
                key = str(p.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    out.append(p)
        except Exception:
            continue
    return out


def _load_usage() -> Dict[str, Any]:
    try:
        if USAGE_PATH.is_file():
            return json.loads(USAGE_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"tiles": {}}


def _save_usage(data: Dict[str, Any]) -> None:
    try:
        USAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
        USAGE_PATH.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except Exception:
        pass


class AppCatalog:
    """Build and rank tiles for the launchpad."""

    def __init__(self) -> None:
        self.usage = _load_usage()

    def _nova_tiles(self) -> List[AppTile]:
        base = "http://127.0.0.1:18791"
        return [
            AppTile("nova-chat", "Chat", "nova", "💬", "url", base + "/", tags=["chat", "partner"]),
            AppTile("nova-home", "Home", "nova", "🏠", "url", base + "/home", tags=["dashboard"]),
            AppTile("nova-live", "Live-Check", "nova", "⚡", "url", base + "/live_check", tags=["frisch", "restart"]),
            AppTile("nova-panel", "Desktop Panel", "nova", "🎛", "path",
                    str(NOVA_ROOT / "tools" / "Nova-Desktop-Panel.pyw"), tags=["panel", "knöpfe"]),
            AppTile("nova-approve", "Freigaben", "nova", "🔐", "url", base + "/aufgaben", tags=["approval"]),
            AppTile("nova-diag", "Check", "nova", "🩺", "url", base + "/diagnostics", tags=["health"]),
            AppTile("nova-settings", "Settings", "nova", "⚙", "url", base + "/settings", tags=["config"]),
            AppTile("nova-help", "Hilfe", "nova", "📖", "url", base + "/bedienungsanleitung", tags=["manual"]),
            AppTile("nova-start", "Server Start", "system", "▶", "cmd",
                    "powershell -NoProfile -ExecutionPolicy Bypass -File "
                    f'"{NOVA_ROOT / "tools" / "Ensure-Nova-SingleInstance.ps1"}"',
                    tags=["start", "serve"]),
            AppTile("nova-restart", "Server Neustart", "system", "♻", "cmd",
                    "powershell -NoProfile -ExecutionPolicy Bypass -File "
                    f'"{NOVA_ROOT / "tools" / "Ensure-Nova-SingleInstance.ps1"}" -Restart',
                    tags=["restart"]),
        ]

    def _desktop_tiles(self) -> List[AppTile]:
        tiles: List[AppTile] = []
        seen = set()
        for desk in _desktop_dirs():
            try:
                for p in desk.iterdir():
                    if not p.is_file():
                        continue
                    if p.suffix.lower() not in (".lnk", ".exe", ".bat", ".cmd", ".pyw", ".url"):
                        continue
                    name = p.stem
                    key = name.lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    cat = self._categorize(name)
                    icon = self._icon_for(cat, name)
                    tiles.append(
                        AppTile(
                            id="desk-" + key.replace(" ", "-")[:40],
                            name=name[:48],
                            category=cat,
                            icon=icon,
                            action="path",
                            target=str(p),
                            tags=[cat, "desktop", name.lower()],
                        )
                    )
            except Exception:
                continue
        return tiles

    def _categorize(self, name: str) -> str:
        n = name.lower()
        if any(x in n for x in ("nova", "helix", "hermes", "grok")):
            return "nova"
        if any(x in n for x in ("code", "vs", "python", "git", "cursor", "docker")):
            return "dev"
        if any(x in n for x in ("photoshop", "figma", "paint", "design", "blender")):
            return "design"
        if any(x in n for x in ("word", "excel", "office", "outlook", "teams")):
            return "office"
        if any(x in n for x in ("game", "steam", "roblox", "epic")):
            return "game"
        return "system"

    def _icon_for(self, cat: str, name: str) -> str:
        n = name.lower()
        if "telegram" in n:
            return "✈"
        if "brave" in n or "chrome" in n or "edge" in n or "duck" in n:
            return "🌐"
        if "nova" in n:
            return "✦"
        if "helix" in n:
            return "🌀"
        return {
            "nova": "✦",
            "dev": "💻",
            "design": "🎨",
            "office": "📄",
            "game": "🎮",
            "system": "🔧",
            "project": "📁",
        }.get(cat, "◆")

    def all_tiles(self) -> List[AppTile]:
        tiles = self._nova_tiles() + self._desktop_tiles()
        # apply usage
        u = self.usage.get("tiles") or {}
        for t in tiles:
            meta = u.get(t.id) or {}
            t.launches = int(meta.get("launches") or 0)
            t.last_launch = float(meta.get("last_launch") or 0)
            t.favorite = bool(meta.get("favorite"))
        # rank: favorites, launches, nova first
        def rank(t: AppTile) -> tuple:
            return (
                0 if t.favorite else 1,
                0 if t.category == "nova" else 1,
                -t.launches,
                -t.last_launch,
                t.name.lower(),
            )

        tiles.sort(key=rank)
        return tiles

    def search(self, query: str) -> List[AppTile]:
        q = (query or "").strip().lower()
        if not q:
            return self.all_tiles()
        tokens = q.split()
        hits = []
        for t in self.all_tiles():
            blob = " ".join([t.name, t.category, t.target] + t.tags).lower()
            if all(tok in blob for tok in tokens):
                hits.append(t)
        return hits

    def record(self, tile_id: str) -> None:
        import time

        u = self.usage.setdefault("tiles", {})
        meta = u.setdefault(tile_id, {"launches": 0, "last_launch": 0, "favorite": False})
        meta["launches"] = int(meta.get("launches") or 0) + 1
        meta["last_launch"] = time.time()
        _save_usage(self.usage)

    def suggestions(self) -> List[str]:
        tiles = self.all_tiles()
        top = [t for t in tiles if t.launches > 0][:5]
        if not top:
            return [
                "Starte mit Chat — dein Hauptweg zu Nova.",
                "Live-Check hält UI und Server frisch.",
                "Desktop-Kacheln kommen von deinem Desktop (NOVA, HELIX, …).",
            ]
        names = ", ".join(t.name for t in top[:3])
        return [
            f"Du nutzt oft: {names}.",
            "Tipp: Favoriten markieren — sie bleiben oben.",
            "Suche: tippe z. B. helix, nova, telegram.",
        ]
