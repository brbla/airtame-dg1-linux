#!/usr/bin/env bash
# Jednorázová příprava: rozbalí Airtame 4.2.0 z .deb do ~/.local/share/airtame-420
# a vypne crashující audio modul. Spustit jednou.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEB="$REPO/app/Airtame-4.2.0.deb"
DEST="$HOME/.local/share/airtame-420"

[ -f "$DEB" ] || { echo "CHYBA: nenalezen $DEB"; exit 1; }

echo "Rozbaluji $DEB -> $DEST"
rm -rf "$DEST"; mkdir -p "$DEST"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
cp "$DEB" "$tmp/app.deb"
( cd "$tmp" && ar x app.deb && tar xf data.tar.* )
cp -a "$tmp/opt/Airtame/." "$DEST/"

# Vypnout audio modul (padá na free(): invalid size nad PipeWire-pulse; zvuk nechceme)
AMOD="$DEST/resources/build/native/out/lib/airtame-modules/libaudio_capture_rtaudio.so"
if [ -f "$AMOD" ]; then
  mv "$AMOD" "$AMOD.disabled"
  echo "Audio modul vypnut: $AMOD.disabled"
fi

# Přidat "Airtame projektor" do nabídky aplikací (ikona dvě vlnky, spouští tray)
bash "$(dirname "$0")/nainstaluj-menu.sh" || true

echo "Hotovo. Airtame 4.2.0 je v $DEST"
echo "Spouštěj přes nabídku aplikací ('Airtame projektor') nebo:  provoz/airtame-projektor.sh"
