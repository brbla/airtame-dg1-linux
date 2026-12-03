#!/usr/bin/env bash
# Přepne, co se zrcadlí (jiné okno / celá obrazovka) BEZ odpojení od dongle.
# Restartuje jen zrcadlicí část → znovu vyskočí dialog portálu.
# Airtame i Xvfb běží dál.
#
# Použití:  ./prepni-zdroj.sh        (pak v dialogu vyber okno NEBO monitor)
#           RES=1920x1080 ./prepni-zdroj.sh
HERE="$(cd "$(dirname "$0")" && pwd)"
DISP=":22"
RES="${RES:-1280x720}"; W="${RES%x*}"; H="${RES#*x}"

echo "Přepínám zdroj zrcadlení – za chvíli vyskočí dialog portálu..."
pkill -f 'zrcadlit-plochu.py' 2>/dev/null
pkill -f 'gst-launch-1.0 .*path=' 2>/dev/null
sleep 1
nohup env TARGET_DISPLAY="$DISP" OUT_W="$W" OUT_H="$H" \
  python3 -I "$HERE/zrcadlit-plochu.py" >/tmp/zrcadleni.log 2>&1 &
echo "Spuštěno (PID $!). V dialogu vyber NOVÉ okno nebo CELOU OBRAZOVKU."
echo "Log: /tmp/zrcadleni.log"
