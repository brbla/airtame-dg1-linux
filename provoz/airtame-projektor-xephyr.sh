#!/usr/bin/env bash
# Spustí celý řetězec: Xephyr :21 -> Airtame 4.2.0 -> (ty: Connect + minimalizace)
# -> zrcadlení Wayland plochy/okna do :21 (odtud to Airtame streamuje na dongle).
#
# Předpoklad: jednou spuštěné provoz/instalace.sh.
# Použití:
#   airtame-projektor.sh            # zrcadlí (v dialogu vyber monitor NEBO okno)
#   RES=1920x1080 airtame-projektor.sh
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/airtame-420"
DISP=":21"
RES="${RES:-1280x720}"
W="${RES%x*}"; H="${RES#*x}"
MIRROR="$HERE/zrcadlit-plochu.py"

# Missing parts: what and which package (kontrola.py), then the installer does the rest
if ! python3 -I "$HERE/kontrola.py" --quiet; then
  python3 -I "$HERE/kontrola.py"; echo; echo "→ $HERE/instalace.sh"; exit 1
fi
command -v Xephyr >/dev/null || { echo "Chybí Xephyr: sudo pacman -S --needed xorg-server-xephyr"; exit 1; }

cleanup() {
  echo; echo "Ukončuji..."
  pkill -f "zrcadlit-plochu.py" 2>/dev/null
  pkill -f "gst-launch-1.0 .*path=" 2>/dev/null
  [ -n "${AIRTAME_PID:-}" ] && kill "$AIRTAME_PID" 2>/dev/null
  [ -n "${XEPHYR_PID:-}" ] && kill "$XEPHYR_PID" 2>/dev/null
}
trap cleanup INT TERM

# 1) Xephyr (vnořený X se skutečným framebufferem – kvůli XShm grabu Airtame)
if [ ! -S "/tmp/.X11-unix/X${DISP#:}" ]; then
  echo "Spouštím Xephyr $DISP ($RES)..."
  Xephyr "$DISP" -screen "$RES" -resizeable -title "Airtame-vnorena-obrazovka" >/dev/null 2>&1 &
  XEPHYR_PID=$!
  sleep 2
else
  echo "Xephyr $DISP už běží."
fi

# 2) Airtame do :21
echo "Spouštím Airtame 4.2.0 na $DISP..."
( cd "$APP" && DISPLAY="$DISP" LIBGL_ALWAYS_SOFTWARE=1 \
    ./airtame-application --no-sandbox --disable-gpu >/tmp/airtame-21.log 2>&1 ) &
AIRTAME_PID=$!

cat <<EOF

================ TEĎ UDĚLEJ TOTO ================
1) V okně Airtame (uvnitř Xephyru) vyber zařízení a dej CONNECT.
2) Okno "Airtame-vnorena-obrazovka" (Xephyr) MINIMALIZUJ (tlačítko _, NE ×).
   (Když zrcadlíš celou obrazovku, minimalizace brání "nekonečnému tunelu".
    Když v dalším kroku vybereš jen OKNO přehrávače, minimalizace není nutná.)
3) Potvrď stiskem ENTER zde v terminálu.
=================================================
EOF
read -r _

# 3) Zrcadlení plochy/okna do :21 (vyskočí portál – vyber monitor NEBO okno)
echo "Spouštím zrcadlení do $DISP ($RES). V dialogu vyber monitor nebo okno."
TARGET_DISPLAY="$DISP" OUT_W="$W" OUT_H="$H" python3 -I "$MIRROR"
# python běží dokud zrcadlíš; Ctrl+C ukončí a uklidí vše.
