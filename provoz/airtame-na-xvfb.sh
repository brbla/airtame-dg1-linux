#!/usr/bin/env bash
# Spustí JEN Airtame 4.2.0 na neviditelném displeji :22 (Xvfb) s ladicím portem.
# Xvfb :22 a zrcadlení řeší hlavní launcher / asistent zvlášť.
APP="$HOME/.local/share/airtame-420"
DISP="${DISP:-:22}"
PORT="${PORT:-9222}"
LOG=/tmp/airtame-22.log
[ -x "$APP/airtame-application" ] || { echo "Airtame 4.2.0 chybí – spusť provoz/instalace.sh"; exit 1; }
echo "=== $(date) ===" > "$LOG"
cd "$APP" || exit 1
DISPLAY="$DISP" LIBGL_ALWAYS_SOFTWARE=1 \
  ./airtame-application --no-sandbox --disable-gpu --remote-debugging-port="$PORT" >>"$LOG" 2>&1 &
echo "Airtame na $DISP (PID $!), ladicí port $PORT, log: $LOG"
