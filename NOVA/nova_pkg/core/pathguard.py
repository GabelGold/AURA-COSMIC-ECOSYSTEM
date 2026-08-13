"""
nova_pkg.core.pathguard — path safety for filesystem tools.

Fixes the weak exact-string denylist in fs.delete (missed System32, etc.).
Policy: prefix-based protection of OS trees, drive roots, and NOVA core files.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class PathDecision:
    """Result of a path policy check."""

    allowed: bool
    path: Path
    reason: str = ""
    protected: bool = False

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "path": str(self.path),
            "reason": self.reason,
            "protected": self.protected,
        }


def resolve_path(p: str) -> Path:
    """Expand ~ and env vars; return absolute resolved Path."""
    return Path(os.path.expandvars(os.path.expanduser(str(p)))).resolve()


def _system_trees() -> List[Path]:
    trees: List[Path] = []
    if sys.platform == "win32":
        candidates = [
            os.environ.get("SystemRoot", r"C:\Windows"),
            os.environ.get("WINDIR", r"C:\Windows"),
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("ProgramData", r"C:\ProgramData"),
        ]
        for c in candidates:
            try:
                trees.append(Path(c).resolve())
            except Exception:
                pass
    else:
        for c in ("/etc", "/usr", "/bin", "/sbin", "/boot", "/lib", "/lib64", "/System"):
            try:
                trees.append(Path(c).resolve())
            except Exception:
                pass
    return trees


def _nova_core_paths() -> List[Path]:
    out: List[Path] = []
    try:
        here = Path(__file__).resolve()
        nova_pkg = here.parents[1]
        nova_root = here.parents[2]
        out.extend([nova_pkg, nova_root / "nova.py", nova_pkg / "monolith.py"])
    except Exception:
        pass
    return out


def is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except Exception:
        return False


def classify_protection(path: Path) -> Tuple[bool, str]:
    """Return (is_protected, reason) for write/delete-sensitive checks."""
    try:
        path = path.resolve()
    except Exception as exc:
        return True, f"unresolvable: {exc}"

    # Drive root (C:\, /)
    if path.parent == path:
        return True, "drive/root is protected"

    parts_l = [p.lower() for p in path.parts]
    if "system32" in parts_l or "syswow64" in parts_l:
        return True, "System32/SysWOW64 is protected"

    for tree in _system_trees():
        if path == tree or is_under(path, tree):
            return True, f"under system tree: {tree}"

    # Exact home directory (not every file under home)
    try:
        home = Path.home().resolve()
        if path == home:
            return True, "user home root is protected"
    except Exception:
        pass

    for core in _nova_core_paths():
        try:
            core_r = core.resolve()
        except Exception:
            continue
        if path == core_r:
            return True, f"NOVA core protected: {core.name}"
        if core_r.is_dir() and is_under(path, core_r) and path.suffix == ".py":
            # protect python sources under nova_pkg
            if "nova_pkg" in parts_l:
                return True, "nova_pkg source is protected from destructive ops"

    return False, ""


def check_path(
    p: str,
    *,
    operation: str = "read",
    must_exist: bool = False,
    must_be_file: bool = False,
    must_be_dir: bool = False,
    context: Optional[dict] = None,
) -> PathDecision:
    """
    Policy check for fs tools.

    operation: read | write | delete | move | mkdir
    context (optional, contextual intelligence):
      invoker: str — e.g. 'christian', 'agent', 'inner_loop'
      admin: bool — elevated session
      allow_backup_paths: bool — permit writes under backup dirs even if nested
      mode: 'strict' | 'normal' | 'agent'
    """
    ctx = context or {}
    mode = str(ctx.get("mode") or "normal").lower()
    invoker = str(ctx.get("invoker") or "").lower()
    admin = bool(ctx.get("admin"))

    try:
        path = resolve_path(p)
    except Exception as exc:
        return PathDecision(False, Path(str(p)), reason=f"resolve failed: {exc}", protected=True)

    op = (operation or "read").lower().strip()
    if op in ("delete", "write", "move"):
        prot, why = classify_protection(path)
        if prot:
            # Contextual softening: never soften System32 / drive root / windows tree
            hard = any(
                x in why.lower()
                for x in ("system32", "syswow64", "system tree", "drive/root", "windows")
            )
            if hard or mode == "strict" or invoker in ("agent", "inner_loop", "proactive"):
                return PathDecision(False, path, reason=why, protected=True)
            # Admin + explicit human invoker: still block hard paths (already returned),
            # for soft protections (home root exact) allow with reason tag
            if admin and invoker in ("christian", "user", "owner") and "home root" in why.lower():
                # still block deleting home root itself
                if op == "delete":
                    return PathDecision(False, path, reason=why + " (admin cannot delete home root)", protected=True)
            return PathDecision(False, path, reason=why, protected=True)

    if op == "mkdir":
        prot, why = classify_protection(path)
        if prot and ("system tree" in why or "drive/root" in why or "System32" in why):
            return PathDecision(False, path, reason=why, protected=True)

    if must_exist and not path.exists():
        return PathDecision(False, path, reason="does not exist")
    if must_be_file and path.exists() and not path.is_file():
        return PathDecision(False, path, reason="not a file")
    if must_be_dir and path.exists() and not path.is_dir():
        return PathDecision(False, path, reason="not a directory")

    return PathDecision(True, path, reason="ok")


def assert_safe_delete(p: str) -> PathDecision:
    return check_path(p, operation="delete", must_exist=True)


def assert_safe_write(p: str) -> PathDecision:
    return check_path(p, operation="write")


# pathutil-compatible aliases
def cap_resolve_path(p: str) -> Path:
    return resolve_path(p)


__all__ = [
    "PathDecision",
    "resolve_path",
    "cap_resolve_path",
    "classify_protection",
    "check_path",
    "assert_safe_delete",
    "assert_safe_write",
    "is_under",
]
