#!/usr/bin/env python3
"""
Zjisti údaje o Airtame donglu přes USB sériovou konzoli (bez hesla, přímo root shell).

PŘIPOJ Airtame k počítači USB kabelem a spusť:
    python3 zjisti-zarizeni.py
Skript sám najde správný /dev/ttyACM*, „osahá" zařízení a vypíše:
  model, firmware, síťová rozhraní + IP, MAC adresy, nastavenou WiFi (SSID).

Volby:
  --zapis-env   po detekci zapíše IP donglu do provoz/.env.local
                (AIRTAME_DONGLE_IPS=... pro hlídač spojení v trayi)
  DEV=/dev/ttyACMx   vynutí konkrétní zařízení (jinak se zkouší automaticky)
"""
import os, sys, glob, termios, time, select, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = float(os.environ.get("T", "15"))


def run(dev, cmd, timeout=TIMEOUT):
    """Spustí shell příkaz na zařízení přes sériovku a vrátí jeho výstup (nebo None)."""
    try:
        fd = os.open(dev, os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return None
    try:
        a = termios.tcgetattr(fd)
        a[0] = 0; a[1] = 0; a[3] = 0
        a[2] |= termios.CLOCAL | termios.CREAD
        termios.tcsetattr(fd, termios.TCSANOW, a)
        termios.tcflush(fd, termios.TCIOFLUSH)
        tag = uuid.uuid4().hex[:8]
        line = (f"export TERM=dumb PS1='' ; stty -echo 2>/dev/null; "
                f"echo B{tag}; {cmd} 2>&1; echo E{tag}\n")
        os.write(fd, line.encode())
        buf = b""; end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], 0.2)
            if r:
                buf += os.read(fd, 65536)
                if f"E{tag}".encode() in buf.split(f"echo E{tag}".encode())[-1]:
                    break
        text = buf.decode(errors="replace").replace("\r", "")
        s = text.rfind(f"\nB{tag}\n"); e = text.rfind(f"E{tag}")
        if s != -1 and e != -1:
            return text[s + len(tag) + 3:e].rstrip()
        return None
    finally:
        os.close(fd)


def find_device():
    """Najde /dev/ttyACM*, který odpovídá jako shell donglu."""
    forced = os.environ.get("DEV")
    cands = [forced] if forced else sorted(glob.glob("/dev/ttyACM*"))
    if not cands:
        return None
    for dev in cands:
        out = run(dev, "echo OSAHANO_$(uname -s)", timeout=5)
        if out and "OSAHANO_Linux" in out:
            return dev
    return None


# Jeden příkaz = jedno kolo přes sériovku (rychlejší než mnoho dotazů).
PROBE = r"""
echo '## MODEL'; cat /proc/device-tree/model 2>/dev/null; echo
echo '## FIRMWARE'; (cat /etc/airtame* 2>/dev/null; grep -h VERSION /etc/os-release 2>/dev/null) | head -4
echo '## ROZHRANI_IP'; ip -o -4 addr show 2>/dev/null | awk '{print $2, $4}'
echo '## MAC'; for a in /sys/class/net/*/address; do i=$(basename $(dirname $a)); [ "$i" = lo ] || echo "$i $(cat $a)"; done
echo '## WIFI_SSID'; grep -o '"ssid":"[^"]*"' /config/device-manager.braindb 2>/dev/null | head -1
"""


def parse(out):
    data, cur = {}, None
    for ln in out.splitlines():
        if ln.startswith("## "):
            cur = ln[3:].strip(); data[cur] = []
        elif cur is not None and ln.strip():
            data[cur].append(ln.strip())
    return data


def main():
    print("Hledám Airtame na USB sériovce (/dev/ttyACM*)…")
    dev = find_device()
    if not dev:
        print("\nNenašel jsem zařízení. Zkontroluj:")
        print("  • Airtame je připojený USB kabelem (ne jen napájecím).")
        print("  • Máš práva na /dev/ttyACM* (skupina uucp/dialout, nebo spusť přes sudo).")
        print("  • Vynuť zařízení:  DEV=/dev/ttyACM0 python3 zjisti-zarizeni.py")
        sys.exit(1)
    print(f"Našel jsem: {dev}\n")

    out = run(dev, PROBE, timeout=20)
    if not out:
        print("Zařízení neodpovědělo na dotaz. Zkus to znovu (občas první pokus probudí shell).")
        sys.exit(2)
    d = parse(out)

    def show(key, label):
        vals = d.get(key) or ["(nezjištěno)"]
        print(f"{label}:")
        for v in vals:
            print(f"   {v}")

    print("=" * 48)
    show("MODEL", "Model")
    show("FIRMWARE", "Firmware / OS")
    show("ROZHRANI_IP", "Rozhraní a IPv4")
    show("MAC", "MAC adresy")
    ssid = d.get("WIFI_SSID") or []
    print("WiFi (z konfigurace):")
    print("   " + (ssid[0] if ssid else "(žádná uložená / nenalezeno)"))
    print("=" * 48)

    # vytáhni WiFi IP (ne loopback, ne USB link-local)
    wifi_ips = []
    for row in d.get("ROZHRANI_IP", []):
        parts = row.split()
        if len(parts) == 2:
            ip = parts[1].split("/")[0]
            if not ip.startswith(("127.", "169.254.")):
                wifi_ips.append(ip)

    if wifi_ips:
        print(f"\nIP donglu v síti: {', '.join(wifi_ips)}")
    print("USB link-local donglu bývá: 169.254.13.37")

    if "--zapis-env" in sys.argv:
        ips = ["169.254.13.37"] + wifi_ips
        path = os.path.join(HERE, ".env.local")
        with open(path, "w") as f:
            f.write(f"AIRTAME_DONGLE_IPS={','.join(ips)}\n")
        print(f"\nZapsáno do {path}:  AIRTAME_DONGLE_IPS={','.join(ips)}")
        print("(hlídač spojení v trayi teď bude sledovat tyto IP)")
    else:
        print("\nTip: spusť s  --zapis-env  a IP se rovnou uloží do provoz/.env.local pro tray.")


if __name__ == "__main__":
    main()
