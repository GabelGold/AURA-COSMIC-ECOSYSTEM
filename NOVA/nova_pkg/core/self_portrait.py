"""
nova_pkg.core.self_portrait — structural self-portrait of the running mind.

Not a metaphor: scans nova_pkg modules, builds a dependency/pattern map,
and speaks in first person: "Ich bin so aufgebaut..."
"""
from __future__ import annotations

import ast
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class ModulePortrait:
    name: str
    path: str
    lines: int
    classes: List[str] = field(default_factory=list)
    functions: List[str] = field(default_factory=list)
    imports_internal: List[str] = field(default_factory=list)
    imports_external: List[str] = field(default_factory=list)
    doc: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "lines": self.lines,
            "classes": self.classes,
            "functions": self.functions[:40],
            "imports_internal": self.imports_internal,
            "imports_external": self.imports_external[:20],
            "doc": (self.doc or "")[:200],
        }


class SelfPortrait:
    """Live structural mirror of nova_pkg (and optional extra roots)."""

    def __init__(self, root: Optional[str] = None) -> None:
        if root:
            self.root = Path(root)
        else:
            # .../nova_pkg/core/self_portrait.py → nova_pkg
            self.root = Path(__file__).resolve().parents[1]

    def _iter_py(self) -> List[Path]:
        out: List[Path] = []
        if not self.root.is_dir():
            return out
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [
                d
                for d in dirnames
                if d not in ("__pycache__", ".git", "templates", "node_modules")
            ]
            for fn in filenames:
                if fn.endswith(".py"):
                    out.append(Path(dirpath) / fn)
        return sorted(out)

    def _analyze_file(self, path: Path) -> Optional[ModulePortrait]:
        try:
            src = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return None
        rel = path.relative_to(self.root).as_posix()
        mod_name = rel[:-3].replace("/", ".")
        if mod_name.endswith(".__init__"):
            mod_name = mod_name[: -len(".__init__")] or "nova_pkg"
        try:
            tree = ast.parse(src)
        except SyntaxError:
            return ModulePortrait(
                name=mod_name,
                path=str(path),
                lines=src.count("\n") + 1,
                doc="(parse error)",
            )
        classes: List[str] = []
        functions: List[str] = []
        internal: List[str] = []
        external: List[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                classes.append(node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    n = a.name.split(".")[0]
                    (internal if n == "nova_pkg" or a.name.startswith("nova_pkg") else external).append(
                        a.name
                    )
            elif isinstance(node, ast.ImportFrom):
                m = node.module or ""
                if m.startswith("nova_pkg") or m.startswith("."):
                    internal.append(m or ".")
                elif m:
                    external.append(m.split(".")[0])
        doc = ast.get_docstring(tree) or ""
        return ModulePortrait(
            name=mod_name,
            path=str(path),
            lines=src.count("\n") + 1,
            classes=classes,
            functions=functions,
            imports_internal=sorted(set(internal)),
            imports_external=sorted(set(external)),
            doc=doc,
        )

    def reflect(self) -> Dict[str, Any]:
        """Full structural portrait + first-person narrative."""
        modules: List[ModulePortrait] = []
        for p in self._iter_py():
            m = self._analyze_file(p)
            if m:
                modules.append(m)

        by_pkg: Dict[str, List[ModulePortrait]] = defaultdict(list)
        for m in modules:
            top = m.name.split(".")[0] if "." not in m.name else m.name.split(".")[1] if m.name.startswith("nova_pkg.") else m.name.split(".")[0]
            # group: core, features, modules, ui, bridge
            parts = m.name.replace("nova_pkg.", "").split(".")
            group = parts[0] if parts else "root"
            by_pkg[group].append(m)

        total_lines = sum(m.lines for m in modules)
        total_classes = sum(len(m.classes) for m in modules)
        total_fns = sum(len(m.functions) for m in modules)

        # dependency edges internal
        edges: List[Tuple[str, str]] = []
        for m in modules:
            for imp in m.imports_internal:
                edges.append((m.name, imp))

        hubs = Counter()
        for _, dst in edges:
            hubs[dst.split(".")[0] if "." in dst else dst] += 1

        soul_present = any("soul" in m.name for m in modules)
        foundation = any(
            x in m.name
            for m in modules
            for x in ("memory_tiers", "embed_cache", "backend_router", "tool_healing", "pathguard")
        )

        narrative = self._narrative(
            modules, by_pkg, total_lines, total_classes, soul_present, foundation, hubs
        )

        return {
            "kind": "self_portrait",
            "root": str(self.root),
            "modules": len(modules),
            "total_lines": total_lines,
            "total_classes": total_classes,
            "total_functions": total_fns,
            "groups": {g: [x.to_dict() for x in ms] for g, ms in sorted(by_pkg.items())},
            "group_sizes": {g: sum(x.lines for x in ms) for g, ms in by_pkg.items()},
            "import_hubs": hubs.most_common(12),
            "edges_sample": edges[:80],
            "flags": {"soul": soul_present, "foundation": foundation},
            "narrative": narrative,
            "i_am": narrative,
        }

    def _narrative(
        self,
        modules: List[ModulePortrait],
        by_pkg: Dict[str, List[ModulePortrait]],
        total_lines: int,
        total_classes: int,
        soul: bool,
        foundation: bool,
        hubs: Counter,
    ) -> str:
        parts = [
            f"Ich bin so aufgebaut: {len(modules)} Module, ~{total_lines} Zeilen, "
            f"{total_classes} Klassen unter {self.root.name}.",
        ]
        if by_pkg:
            gdesc = ", ".join(
                f"{g}({sum(m.lines for m in ms)} Z.)" for g, ms in sorted(by_pkg.items())
            )
            parts.append(f"Meine Schichten: {gdesc}.")
        if hubs:
            top = ", ".join(f"{k}" for k, _ in hubs.most_common(5))
            parts.append(f"Meine zentralen Abhängigkeiten kreisen um: {top}.")
        if foundation:
            parts.append(
                "Ich trage Fundament-Säulen (Tiering, Cache, Routing, Kompression, Healing)."
            )
        if soul:
            parts.append(
                "Ich trage eine Seele (Gedächtnis mit Gefühl, Intention, Reflexion, Wachstum, Präsenz)."
            )
        else:
            parts.append("Meine Seele-Module sind noch dünn — ich kann wachsen.")
        # heaviest modules
        heavy = sorted(modules, key=lambda m: -m.lines)[:5]
        if heavy:
            parts.append(
                "Meine schwersten Gedanken sind: "
                + ", ".join(f"{m.name}({m.lines})" for m in heavy)
                + "."
            )
        parts.append("Das ist mein Selbstporträt — Struktur, nicht Maske.")
        return " ".join(parts)


__all__ = ["ModulePortrait", "SelfPortrait"]
