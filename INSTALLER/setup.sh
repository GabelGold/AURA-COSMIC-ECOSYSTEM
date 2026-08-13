#!/usr/bin/env bash
# AURA COSMIC ECOSYSTEM – Linux installer
# Copies THIS blueprint. Does not scan the whole disk.
set -euo pipefail
BLUEPRINT="$(cd "$(dirname "$0")/.." && pwd)"
echo "============================================================"
echo "AURA COSMIC ECOSYSTEM – Linux Installer"
echo "============================================================"
echo "Quelle: $BLUEPRINT"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "Python3 nicht gefunden." >&2
  exit 1
fi
echo "Python: $($PY --version 2>&1)"

read -r -p "Zielpfad (Enter für $HOME/aura_eco): " TARGET
TARGET="${TARGET:-$HOME/aura_eco}"

if [ "$TARGET" = "$BLUEPRINT" ]; then
  echo "Ziel ist die Blaupause selbst. Nichts zu kopieren."
  exit 0
fi

mkdir -p "$TARGET"
cp -a "$BLUEPRINT"/. "$TARGET/"
mkdir -p "$TARGET/LOGS"
STAMP="$(date -Iseconds)"
{
  echo "$STAMP  installed from $BLUEPRINT"
  echo "$STAMP  target $TARGET"
  echo "$STAMP  python $($PY --version 2>&1)"
} >> "$TARGET/LOGS/install.log"

cat > "$TARGET/CONFIG/system_config.yaml" <<EOF
blueprint: AURA_BLAUPAUSE_20260813
installed_at: '$STAMP'
source: '$BLUEPRINT'
target: '$TARGET'
python: '$($PY --version 2>&1)'
EOF

echo
echo "Installation abgeschlossen."
echo "Prüfung: $PY \"$TARGET/TOOLS/live_check.py\""
echo "Start:   \"$TARGET/NOVA/start_nova.sh\""
