#!/usr/bin/env bash
# Přidá "Airtame projektor" (tray ovládání) do nabídky aplikací, s logem dvou vlnek,
# aby se dal spouštět klikem – funguje v KDE i v launcherech na Hyprlandu (wofi/rofi).
# Spusť:  ./nainstaluj-menu.sh      (odinstalace:  ./nainstaluj-menu.sh --odebrat)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons"
DESKTOP="$APPS/airtame-projektor.desktop"
ICON="$ICONS/airtame-projektor.svg"

if [ "${1:-}" = "--odebrat" ]; then
  rm -f "$DESKTOP" "$ICON"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "Odebráno z nabídky aplikací."
  exit 0
fi

mkdir -p "$APPS" "$ICONS"
cp "$HERE/airtame-tray.svg" "$ICON"

cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Airtame projektor
GenericName=Bezdrátové promítání
Comment=Streamování plochy na Airtame DG1 (ovládání v liště)
Exec=python3 $HERE/airtame-tray.py
Icon=$ICON
Terminal=false
Categories=AudioVideo;
Keywords=airtame;projektor;stream;zrcadleni;
StartupNotify=false
EOF

update-desktop-database "$APPS" 2>/dev/null || true
echo "Hotovo. V nabídce aplikací hledej 'Airtame projektor' (ikona dvě vlnky)."
echo "Spuštění klikem nahodí ovládací ikonu v liště; tam dáš 'Sdílet'."
