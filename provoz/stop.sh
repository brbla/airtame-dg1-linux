#!/usr/bin/env bash
# Ukončí celý Airtame streaming řetězec (zrcadlení, Airtame app, Xvfb/Xephyr).
echo "Ukončuji zrcadlení..."
pkill -f 'zrcadlit-plochu.py' 2>/dev/null
pkill -f 'gst-launch-1.0 .*path=' 2>/dev/null
echo "Ukončuji Airtame aplikaci..."
pkill -f 'airtame-application' 2>/dev/null
echo "Ukončuji Xvfb/Xephyr pomocné displeje..."
pkill -f 'Xvfb :22' 2>/dev/null
pkill -f 'Xephyr :21' 2>/dev/null
sleep 1
echo "Hotovo. Zbylé procesy:"
pgrep -af 'airtame-application|zrcadlit-plochu|gst-launch-1.0 .*path=|Xvfb :22|Xephyr :21' | grep -v 'pgrep' || echo "  (žádné)"
