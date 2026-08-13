#!/usr/bin/env python3
"""Install Ultimate routes + optional desktop shortcut."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    from nova_pkg.ultimate.routes import install_ultimate_routes

    r = install_ultimate_routes()
    print("routes:", r)
    # desktop shortcut
    try:
        import subprocess

        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                f"""
$W=New-Object -ComObject WScript.Shell
$d=[Environment]::GetFolderPath('Desktop')
$s=$W.CreateShortcut((Join-Path $d 'NOVA Ultimate.lnk'))
$s.TargetPath='http://127.0.0.1:18791/ultimate'
$s.Description='NOVA Ultimate Launchpad'
$s.Save()
Write-Host 'shortcut ok'
""",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        print("desktop: NOVA Ultimate.lnk (URL)")
    except Exception as exc:
        print("shortcut skip:", exc)
    print("OPEN: http://127.0.0.1:18791/ultimate")
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
