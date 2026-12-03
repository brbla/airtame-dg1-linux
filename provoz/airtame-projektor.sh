#!/usr/bin/env bash
# HEADLESS spuštění (doporučené): bez jakéhokoliv pomocného okna.
#   Xvfb :22 (neviditelný) + skrytí kurzoru + Airtame 4.2.0 + automatický Connect
#   + zrcadlení Wayland plochy/okna do :22 → dongle → projektor.
#
# Předpoklad: jednou spuštěné provoz/instalace.sh.
# Použití:
#   ./airtame-projektor.sh                 # zrcadlí (v dialogu vyber monitor NEBO okno)
#   RES=1920x1080 ./airtame-projektor.sh    # jiné rozlišení
#   DEVICE="Airtame" ./airtame-projektor.sh # vybrat konkrétní zařízení podle názvu
#
# Ukončení: Ctrl+C (uklidí vše). Nebo kdykoliv: ./stop.sh
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/airtame-420"
DISP=":22"
PORT="9222"
RES="${RES:-1280x720}"
W="${RES%x*}"; H="${RES#*x}"
DEVICE="${DEVICE:-}"

[ -x "$APP/airtame-application" ] || { echo "Airtame 4.2.0 chybí – spusť nejdřív: $HERE/instalace.sh"; exit 1; }
command -v Xvfb >/dev/null || { echo "Chybí Xvfb (balík xorg-server-xvfb)."; exit 1; }
command -v xdotool >/dev/null || echo "Pozn.: xdotool chybí – auto-Connect přes CDP by měl stačit."

cleanup() {
  echo; echo "Ukončuji..."
  pkill -f "zrcadlit-plochu.py" 2>/dev/null
  pkill -f "gst-launch-1.0 .*path=" 2>/dev/null
  pkill -f "airtame-application" 2>/dev/null
  pkill -f "skryj-kurzor.py" 2>/dev/null
  [ -n "${XVFB_PID:-}" ] && kill "$XVFB_PID" 2>/dev/null
}
trap cleanup INT TERM

# 1) Xvfb (neviditelný X se skutečným framebufferem – kvůli XShm grabu Airtame)
if [ ! -S "/tmp/.X11-unix/X${DISP#:}" ]; then
  echo "Spouštím Xvfb $DISP (${RES})..."
  Xvfb "$DISP" -screen 0 "${W}x${H}x24" -ac >/dev/null 2>&1 &
  XVFB_PID=$!
  sleep 2
else
  echo "Xvfb $DISP už běží."
fi

# 2) Skrýt kurzor na :22 (ať není v obraze „X")
DISP="$DISP" python3 "$HERE/skryj-kurzor.py" >/dev/null 2>&1 &

# 3) Airtame do :22 s ladicím portem
echo "Spouštím Airtame 4.2.0 (headless na $DISP)..."
( cd "$APP" && DISPLAY="$DISP" LIBGL_ALWAYS_SOFTWARE=1 \
    ./airtame-application --no-sandbox --disable-gpu --remote-debugging-port="$PORT" \
    >/tmp/airtame-22.log 2>&1 ) &
sleep 4

# 4) Automatický Connect (klik „Share screen" přes CDP)
echo "Připojuji k zařízení (auto-Connect)..."
PORT="$PORT" DEVICE="$DEVICE" TIMEOUT=40 python3 "$HERE/connect-cdp.py" || \
  echo "Auto-Connect se nepodařil – zkus znovu, nebo zkontroluj, že je dongle na síti."

# 5) Zrcadlení plochy/okna do :22
cat <<EOF

================ ZRCADLENÍ ================
Za chvíli vyskočí dialog portálu – vyber:
  • CELÁ OBRAZOVKA  = zrcadlí celou plochu (plynulé),
  • JEN OKNO        = zrcadlí jedno okno (pro video; okno pak neměň/nezavírej).
Ukončení celého streamu: Ctrl+C.
===========================================
EOF
TARGET_DISPLAY="$DISP" OUT_W="$W" OUT_H="$H" python3 -I "$HERE/zrcadlit-plochu.py"
# python drží zrcadlení; po jeho konci ukliď:
cleanup
