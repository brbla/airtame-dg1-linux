#!/usr/bin/env bash
# Idempotentně zajistí běžící "backend": Xvfb :22 + skrytí kurzoru + Airtame 4.2.0
# s ladicím portem + auto-Connect. NESPOUŠTÍ zrcadlení (to řeší zrcadlit-plochu.py).
# Volá se z tray appky i z launcheru. Bezpečné spustit opakovaně.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/airtame-420"
DISP=":22"; PORT="9222"
RES="${RES:-1280x720}"; W="${RES%x*}"; H="${RES#*x}"
DEVICE="${DEVICE:-}"

[ -x "$APP/airtame-application" ] || { echo "Airtame 4.2.0 chybí – spusť instalace.sh"; exit 1; }

# 1) Xvfb
if [ ! -S "/tmp/.X11-unix/X${DISP#:}" ]; then
  Xvfb "$DISP" -screen 0 "${W}x${H}x24" -ac >/dev/null 2>&1 &
  sleep 2
fi
# 2) Skrytí kurzoru
pgrep -f "skryj-kurzor.py" >/dev/null 2>&1 || \
  DISP="$DISP" setsid python3 "$HERE/skryj-kurzor.py" >/dev/null 2>&1 < /dev/null &
# 3) Airtame (binárka má v cestě "airtame-420/airtame-application" – nematchuje tenhle skript)
if ! pgrep -f "airtame-420/airtame-application" >/dev/null 2>&1; then
  ( cd "$APP" && DISPLAY="$DISP" LIBGL_ALWAYS_SOFTWARE=1 setsid \
      ./airtame-application --no-sandbox --disable-gpu --remote-debugging-port="$PORT" \
      >/tmp/airtame-22.log 2>&1 < /dev/null & )
  sleep 4
fi
# 4) Auto-Connect (idempotentní – když už sdílí, tlačítko "Share" tam není a nic se nestane)
PORT="$PORT" DEVICE="$DEVICE" TIMEOUT=40 python3 "$HERE/connect-cdp.py" >/dev/null 2>&1 || true
echo "backend OK ($DISP, port $PORT)"
