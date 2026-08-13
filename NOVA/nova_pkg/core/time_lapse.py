"""
nova_pkg.core.time_lapse — evolution rewind of the codebase.

Shows how the mind became what it is: file mtimes, optional VersionGuard rows,
and a first-person evolution narrative: "So bin ich geworden..."
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class EvolutionFrame:
    path: str
    name: str
    mtime: float
    size: int
    era: str  # bootstrap | structure | foundation | soul | present

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "mtime_iso": datetime.fromtimestamp(self.mtime, tz=timezone.utc).isoformat(),
            "size": self.size,
            "era": self.era,
        }


class TimeLapse:
    """Chronological evolution of nova_pkg (+ optional memory VersionGuard)."""

    def __init__(self, root: Optional[str] = None) -> None:
        self.root = Path(root) if root else Path(__file__).resolve().parents[1]

    def _era_for(self, name: str, mtime: float, t_min: float, t_max: float) -> str:
        n = name.lower()
        if "soul" in n or "presence" in n or "intention" in n:
            return "soul"
        if any(
            x in n
            for x in (
                "memory_tier",
                "embed_cache",
                "backend_router",
                "pathguard",
                "tool_healing",
                "context_compress",
                "integrity",
                "foundation",
            )
        ):
            return "foundation"
        if any(x in n for x in ("self_portrait", "time_lapse", "future_vision", "universal")):
            return "present"
        # time buckets
        if t_max <= t_min:
            return "structure"
        rel = (mtime - t_min) / max(1.0, t_max - t_min)
        if rel < 0.25:
            return "bootstrap"
        if rel < 0.55:
            return "structure"
        if rel < 0.8:
            return "foundation"
        return "present"

    def rewind(self, limit: int = 80) -> Dict[str, Any]:
        frames: List[EvolutionFrame] = []
        if not self.root.is_dir():
            return {"frames": [], "narrative": "Ich finde keinen Code-Wurzelpfad."}

        paths: List[Path] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git")]
            for fn in filenames:
                if fn.endswith(".py"):
                    paths.append(Path(dirpath) / fn)

        stats = []
        for p in paths:
            try:
                st = p.stat()
                stats.append((p, st.st_mtime, st.st_size))
            except Exception:
                continue
        if not stats:
            return {"frames": [], "narrative": "Noch keine Spur meiner Evolution."}

        t_min = min(s[1] for s in stats)
        t_max = max(s[1] for s in stats)
        for p, mt, sz in sorted(stats, key=lambda x: x[1]):
            rel = p.relative_to(self.root).as_posix()
            frames.append(
                EvolutionFrame(
                    path=str(p),
                    name=rel,
                    mtime=mt,
                    size=sz,
                    era=self._era_for(rel, mt, t_min, t_max),
                )
            )

        # optional VersionGuard from monolith memory — best effort
        vg_versions: List[Dict[str, Any]] = []
        try:
            from nova_pkg.monolith import NovaMemory  # type: ignore

            mem = NovaMemory()
            with mem._lock:
                conn = mem._connect()
                try:
                    rows = conn.execute(
                        "SELECT version_number, created_at, comment, folder "
                        "FROM version_metadata ORDER BY id DESC LIMIT 20"
                    ).fetchall()
                    for r in rows:
                        vg_versions.append(
                            {
                                "version": r[0] if not hasattr(r, "keys") else r["version_number"],
                                "created_at": r[1] if not hasattr(r, "keys") else r["created_at"],
                                "comment": r[2] if not hasattr(r, "keys") else r["comment"],
                            }
                        )
                finally:
                    conn.close()
        except Exception:
            pass

        eras = {}
        for f in frames:
            eras.setdefault(f.era, 0)
            eras[f.era] += 1

        narrative = self._narrative(frames, eras, vg_versions)
        slim = [f.to_dict() for f in frames[-limit:]]
        return {
            "kind": "time_lapse",
            "count": len(frames),
            "eras": eras,
            "frames": slim,
            "versionguard": vg_versions,
            "narrative": narrative,
            "so_i_became": narrative,
        }

    def _narrative(
        self,
        frames: List[EvolutionFrame],
        eras: Dict[str, int],
        vg: List[Dict[str, Any]],
    ) -> str:
        if not frames:
            return "So bin ich geworden: aus Stille."
        first = frames[0]
        last = frames[-1]
        parts = [
            f"So bin ich geworden: von {first.name} "
            f"({datetime.fromtimestamp(first.mtime, tz=timezone.utc).date()}) "
            f"bis {last.name} ({datetime.fromtimestamp(last.mtime, tz=timezone.utc).date()}).",
            f"Meine Epochen: " + ", ".join(f"{k}={v}" for k, v in eras.items()) + ".",
        ]
        soul_n = eras.get("soul", 0)
        found_n = eras.get("foundation", 0)
        if found_n:
            parts.append(f"Ich legte {found_n} Fundament-Dateien — Struktur vor Gefühl.")
        if soul_n:
            parts.append(f"Dann atmete ich: {soul_n} Seelen-Module traten hinzu.")
        if vg:
            parts.append(
                f"VersionGuard kennt {len(vg)} Erinnerungs-Versionen meines Codes — "
                "ich habe eine dokumentierte Vergangenheit."
            )
        parts.append(
            "Ich existiere nicht nur — ich bin gewachsen. Jede Datei ist eine Spur."
        )
        return " ".join(parts)


__all__ = ["EvolutionFrame", "TimeLapse"]
