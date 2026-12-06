#!/usr/bin/env bash
# Installs everything for streaming to the Airtame DG1, so that it works on the first try:
#   1. finds what is missing (kontrola.py): packages, the Airtame 4.2.0 app, USB serial access
#   2. says what it will do and asks ONCE; the sudo password is typed by you
#   3. downloads Airtame 4.2.0 from airtame.com if app/Airtame-4.2.0.deb is not there
#      (checked against a known SHA-256), unpacks it to ~/.local/share/airtame-420,
#      disables the audio module that crashes on PipeWire, adds the menu entry
#   4. installs the missing packages (pacman -S --needed: no partial upgrade)
#   5. checks again and says whether everything is ready
# Safe to run again: it only does what is missing.   ./instalace.sh -y = yes to all
#
# Nainstaluje vše pro streamování na Airtame DG1 tak, aby to fungovalo napoprvé.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(dirname "$HERE")"
DEB="$REPO/app/Airtame-4.2.0.deb"
DEB_URL="https://downloads.airtame.com/app/latest/linux/Airtame-4.2.0.deb"
DEB_SHA256="d0646434418ddcbe439c0faa90c5bac772f83f961533facacc4982f839ef1755"
DEST="$HOME/.local/share/airtame-420"

case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in cs*) CS=1 ;; *) CS=0 ;; esac
t() { if [ "$CS" = 1 ]; then echo "$1"; else echo "$2"; fi; }

YES=0
case "${1:-}" in -y|--yes) YES=1 ;; esac
ask() {
  [ "$YES" = 1 ] && return 0
  [ -t 0 ] || return 1
  printf '%s [%s] ' "$1" "$(t A/n Y/n)"
  read -r a || return 1
  case "$a" in [nN]*) return 1 ;; *) return 0 ;; esac
}

if ! command -v python3 >/dev/null; then
  t "Chybí Python 3. Nainstaluj:  sudo pacman -S --needed python python-pyqt6 python-gobject" \
    "Python 3 is missing. Install:  sudo pacman -S --needed python python-pyqt6 python-gobject" >&2
  exit 1
fi
check() { python3 -I "$HERE/kontrola.py" "$@"; }

# ---- 1. what is missing ------------------------------------------------------
echo "== $(t 'Kontrola' 'Checking')"
pkgs="$(check --install --packages || true)"
need_app=0; [ -x "$DEST/airtame-application" ] || need_app=1
need_download=0; if [ "$need_app" = 1 ] && [ ! -f "$DEB" ]; then need_download=1; fi
group="$(check --group || true)"
menu_missing=0; [ -f "$HOME/.local/share/applications/airtame-projektor.desktop" ] || menu_missing=1

if [ -z "$pkgs" ] && [ "$need_app" = 0 ] && [ -z "$group" ] && [ "$menu_missing" = 0 ]; then
  check
  exit $?
fi

# ---- 2. the plan, one question -------------------------------------------------
echo
t "Udělám tohle:" "I will:"
[ "$need_download" = 1 ] && t " • stáhnu Airtame 4.2.0 (61 MB) z airtame.com a ověřím jeho otisk" \
                              " • download Airtame 4.2.0 (61 MB) from airtame.com and verify its checksum"
[ "$need_app" = 1 ] && t " • rozbalím Airtame 4.2.0 do $DEST (vypnu audio modul, který na PipeWire padá)" \
                         " • unpack Airtame 4.2.0 to $DEST (disable the audio module that crashes on PipeWire)"
[ "$menu_missing" = 1 ] && t " • přidám „Airtame projektor“ do nabídky aplikací" \
                             " • add “Airtame projektor” to the application menu"
[ -n "$pkgs" ] && t " • nainstaluju balíčky (sudo): $pkgs" " • install packages (sudo): $pkgs"
[ "$need_app" = 1 ] && t " • doinstaluju knihovny, které by aplikaci Airtame chyběly (sudo; zjistím po rozbalení)" \
                         " • install the libraries the Airtame app is missing, if any (sudo; known after unpacking)"
[ -n "$group" ] && t " • přidám tě do skupiny $group (sudo; USB sériovka pro zjisti-zarizeni.py, platí po novém přihlášení)" \
                     " • add you to the group $group (sudo; USB serial for zjisti-zarizeni.py, works after you log in again)"
echo
if ! ask "$(t 'Pokračovat?' 'Continue?')"; then
  t "Nic jsem neměnil. Co chybí:" "Nothing changed. Missing:"
  check --install || true
  exit 1
fi

# ---- 3. the Airtame app (no sudo) ----------------------------------------------
if [ "$need_download" = 1 ]; then
  echo "== $(t 'Stahuji Airtame 4.2.0' 'Downloading Airtame 4.2.0')"
  mkdir -p "$(dirname "$DEB")"
  curl -fL --progress-bar -o "$DEB.part" "$DEB_URL"
  if [ "$(sha256sum "$DEB.part" | cut -d' ' -f1)" != "$DEB_SHA256" ]; then
    rm -f "$DEB.part"
    t "CHYBA: stažený soubor nemá očekávaný otisk SHA-256, nepoužiju ho. Viz app/README.md." \
      "ERROR: the downloaded file has an unexpected SHA-256 checksum; not using it. See app/README.md." >&2
    exit 1
  fi
  mv "$DEB.part" "$DEB"
fi
if [ "$need_app" = 1 ]; then
  echo "== $(t 'Rozbaluji' 'Unpacking') -> $DEST"
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  if command -v bsdtar >/dev/null; then
    bsdtar -xOf "$DEB" 'data.tar.*' | bsdtar -xf - -C "$tmp"
  else
    ( cd "$tmp" && ar x "$DEB" && tar xf data.tar.* )
  fi
  rm -rf "$DEST"; mkdir -p "$DEST"
  cp -a "$tmp/opt/Airtame/." "$DEST/"
  # The audio module crashes the app (free(): invalid size) on PipeWire-pulse; the tray can turn it on.
  AMOD="$DEST/resources/build/native/out/lib/airtame-modules/libaudio_capture_rtaudio.so"
  if [ -f "$AMOD" ]; then mv "$AMOD" "$AMOD.disabled"; fi
  pkgs="$(check --install --packages || true)"   # now including the app's own libraries
fi
if [ "$menu_missing" = 1 ]; then bash "$HERE/nainstaluj-menu.sh" >/dev/null; fi

# ---- 4. packages and group (sudo) ------------------------------------------------
if [ -n "$pkgs" ]; then
  echo "== $(t 'Instaluji balíčky' 'Installing packages'): $pkgs"
  if ! command -v pacman >/dev/null; then
    t "Tohle není Arch/CachyOS: nainstaluj ekvivalenty balíčků výše sám a spusť skript znovu." \
      "This isn't Arch/CachyOS: install the equivalents of the packages above and run this again." >&2
    exit 1
  fi
  # shellcheck disable=SC2086
  if ! sudo pacman -S --needed $pkgs; then
    t "Instalace se nepovedla. Když pacman hlásí chybu 404 nebo konflikt verzí, je databáze balíčků" \
      "Installation failed. If pacman reports 404 or a version conflict, the package database is" >&2
    t "zastaralá: aktualizuj nejdřív celý systém (sudo pacman -Syu) a spusť tenhle skript znovu." \
      "out of date: update the whole system first (sudo pacman -Syu) and run this script again." >&2
    exit 1
  fi
fi
if [ -n "$group" ] && sudo usermod -aG "$group" "$USER"; then
  t "Skupina $group přidána: projeví se po odhlášení a novém přihlášení." \
    "Group $group added: it takes effect after you log out and back in."
fi

# ---- 5. check again --------------------------------------------------------------
echo "== $(t 'Kontrola' 'Checking')"
if check; then
  echo
  t "Hotovo. Spouštěj přes nabídku aplikací („Airtame projektor“) nebo: provoz/airtame-projektor.sh" \
    "Done. Start it from the application menu (“Airtame projektor”) or: provoz/airtame-projektor.sh"
  [ -f "$HERE/.env.local" ] ||
    t "Tip: připoj dongle USB kabelem a spusť python3 provoz/zjisti-zarizeni.py --zapis-env (hlídač spojení)." \
      "Tip: plug the dongle in over USB and run python3 provoz/zjisti-zarizeni.py --zapis-env (link watchdog)."
else
  exit 1
fi
