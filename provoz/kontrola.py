#!/usr/bin/env python3
"""
Checks everything streaming to the Airtame needs, says what is missing and which
(Arch/CachyOS) package fixes it. Used by instalace.sh and by the tray app.

    python3 kontrola.py              report (Czech or English by locale)
    python3 kontrola.py --packages   only the missing packages, one line (for instalace.sh)
    python3 kontrola.py --quiet      exit code only: 0 = all required parts are there
    python3 kontrola.py --group      the USB serial group you still need to join (or nothing)

Kontroluje vše, co streamování na Airtame potřebuje, a řekne, co chybí a jaký balíček
(Arch/CachyOS) to opraví.
"""
import ctypes.util
import glob
import grp
import os
import shutil
import subprocess
import sys

APP_DIR = os.path.expanduser("~/.local/share/airtame-420")
APP_BIN = os.path.join(APP_DIR, "airtame-application")
APP_LIBS = os.path.join(APP_DIR, "resources/build/native/out/lib")


def _lang():
    for env in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(env, "")
        if v:
            return "cs" if v.lower().startswith("cs") else "en"
    return "en"


CS = _lang() == "cs"


def t(cs, en):
    return cs if CS else en


class Missing:
    def __init__(self, what, packages=(), required=True, fix=None):
        self.what = what            # what is missing and what it breaks
        self.packages = list(packages)
        self.required = required    # False: only an optional part stops working
        self.fix = fix              # a fix that is not a package (a command, a step)

    def __repr__(self):
        return f"Missing({self.what!r}, {self.packages})"


# Shared libraries of the Airtame app (Electron 2021) -> Arch package.
SONAME_PKG = {
    "libgtk-3": "gtk3", "libgdk-3": "gtk3", "libnss3": "nss", "libnssutil3": "nss",
    "libsmime3": "nss", "libnspr4": "nspr", "libplc4": "nspr", "libplds4": "nspr",
    "libXss": "libxss", "libasound": "alsa-lib", "libcups": "libcups", "libXtst": "libxtst",
    "libatk-1.0": "at-spi2-core", "libatk-bridge-2.0": "at-spi2-core", "libatspi": "at-spi2-core",
    "libdrm": "libdrm", "libgbm": "mesa", "libva": "libva", "libva-drm": "libva",
    "libuuid": "util-linux-libs", "libnotify": "libnotify", "libsecret-1": "libsecret",
    "libXScrnSaver": "libxss", "libxkbcommon": "libxkbcommon", "libavahi-client": "avahi",
    "libavahi-common": "avahi",
}

PORTAL_BACKEND = {"kde": "xdg-desktop-portal-kde", "gnome": "xdg-desktop-portal-gnome",
                  "hyprland": "xdg-desktop-portal-hyprland", "sway": "xdg-desktop-portal-wlr",
                  "river": "xdg-desktop-portal-wlr", "wlroots": "xdg-desktop-portal-wlr"}


def _gst_missing():
    try:
        import gi
        gi.require_version("Gst", "1.0")
        from gi.repository import Gst
    except (ImportError, ValueError):
        return None
    Gst.init(None)
    return [e for e in ("pipewiresrc", "ximagesink", "videoconvert", "videoscale")
            if not Gst.ElementFactory.find(e)]


def _screencast_portal():
    """True when the desktop offers the ScreenCast portal (picking a screen/window)."""
    try:
        import gi
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                      "org.freedesktop.DBus.Properties", "Get",
                      GLib.Variant("(ss)", ("org.freedesktop.portal.ScreenCast", "version")),
                      None, Gio.DBusCallFlags.NONE, 10000, None)
        return True
    except Exception:
        return False


def _app_libs_missing():
    """Sonames the Airtame app can't find on this system (its own libs are bundled)."""
    if not os.path.exists(APP_BIN):
        return []
    env = dict(os.environ, LD_LIBRARY_PATH=f"{APP_DIR}:{APP_LIBS}")
    files = [APP_BIN] + glob.glob(os.path.join(APP_LIBS, "*.so*")) + \
        glob.glob(os.path.join(APP_LIBS, "airtame-modules", "*.so"))
    missing = set()
    for f in files:
        try:
            out = subprocess.run(["ldd", f], capture_output=True, text=True, env=env, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        for line in out.splitlines():
            if "not found" in line:
                missing.add(line.split()[0])
    return sorted(missing)


def _serial_group():
    """Group that may use the dongle's USB serial port (/dev/ttyACM*), or None."""
    for dev in glob.glob("/dev/ttyACM*"):
        try:
            return grp.getgrgid(os.stat(dev).st_gid).gr_name
        except (KeyError, OSError):
            pass
    for g in ("uucp", "dialout"):   # Arch / Debian
        try:
            grp.getgrnam(g)
            return g
        except KeyError:
            pass
    return None


def check(install=False):
    """List of Missing. install=True adds what only instalace.sh needs."""
    out = []
    try:
        import PyQt6.QtWidgets  # noqa: F401
    except ImportError:
        out.append(Missing(t("PyQt6 (ovládání v liště)", "PyQt6 (the tray app)"), ["python-pyqt6"]))
    gst = _gst_missing()
    if gst is None:
        out.append(Missing(t("GStreamer pro Python (zrcadlení obrazovky)",
                             "GStreamer for Python (screen mirroring)"), ["python-gobject", "gstreamer"]))
    else:
        pkgs = []
        if "pipewiresrc" in gst:
            pkgs.append("gst-plugin-pipewire")
        if set(gst) - {"pipewiresrc"}:
            pkgs.append("gst-plugins-base")
        if pkgs:
            out.append(Missing(t("GStreamer prvky " + ", ".join(gst) + " (zrcadlení obrazovky)",
                                 "GStreamer elements " + ", ".join(gst) + " (screen mirroring)"), pkgs))
    if not shutil.which("Xvfb"):
        out.append(Missing(t("Xvfb (neviditelná obrazovka pro aplikaci Airtame)",
                             "Xvfb (the invisible screen for the Airtame app)"), ["xorg-server-xvfb"]))
    if not shutil.which("xdotool"):
        out.append(Missing(t("xdotool (skrytí kurzoru v obraze)", "xdotool (hides the cursor in the picture)"),
                           ["xdotool"], required=False))
    if not ctypes.util.find_library("X11"):
        out.append(Missing("libX11", ["libx11"]))
    if os.environ.get("WAYLAND_DISPLAY") and not _screencast_portal():
        desk = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        backend = next((p for k, p in PORTAL_BACKEND.items() if k in desk), None)
        out.append(Missing(t("portál pro sdílení obrazovky (ScreenCast)", "the screen sharing portal (ScreenCast)"),
                           ["xdg-desktop-portal"] + ([backend] if backend else []),
                           fix=None if backend else t("a backend portálu pro tvoje prostředí",
                                                      "and the portal backend for your desktop")))
    if not os.path.exists(APP_BIN):
        out.append(Missing(t("aplikace Airtame 4.2.0", "the Airtame 4.2.0 app"),
                           fix=t("spusť provoz/instalace.sh", "run provoz/instalace.sh")))
    else:
        libs = _app_libs_missing()
        if libs:
            pkgs = sorted({SONAME_PKG[s.split(".so")[0]] for s in libs if s.split(".so")[0] in SONAME_PKG})
            unknown = [s for s in libs if s.split(".so")[0] not in SONAME_PKG]
            out.append(Missing(t("knihovny pro aplikaci Airtame: ", "libraries for the Airtame app: ") + ", ".join(libs),
                               pkgs, fix=(t("balíček najde: pacman -F ", "find the package: pacman -F ")
                                          + " ".join(unknown)) if unknown else None))
    if install and not (shutil.which("bsdtar") or shutil.which("ar")):
        out.append(Missing(t("bsdtar (rozbalení instalátoru Airtame)", "bsdtar (unpacking the Airtame installer)"),
                           ["libarchive"]))
    g = _serial_group()
    if g and g not in {grp.getgrgid(x).gr_name for x in os.getgroups()}:
        member = os.environ.get("USER", "") in grp.getgrnam(g).gr_mem
        out.append(Missing(
            t(f"přístup k USB sériovce donglu (skupina {g}; jen pro zjisti-zarizeni.py)",
              f"access to the dongle's USB serial port (group {g}; only for zjisti-zarizeni.py)"),
            required=False,
            fix=t("odhlas se a znovu přihlas", "log out and back in") if member
            else f"sudo usermod -aG {g} $USER"))
    return out


def packages(items):
    return sorted({p for m in items for p in m.packages})


def report(items):
    if not items:
        print(t("Vše potřebné je nainstalované.", "Everything needed is installed."))
        return
    for m in items:
        mark = "✗" if m.required else "–"
        line = f" {mark} {m.what}"
        if m.packages:
            line += t("  → balíček ", "  → package ") + " ".join(m.packages)
        if m.fix:
            line += f"  → {m.fix}"
        print(line)
    if packages(items):
        print(t("\nInstalace: ", "\nInstall: ") + "sudo pacman -S --needed " + " ".join(packages(items)))


if __name__ == "__main__":
    install = "--install" in sys.argv
    items = check(install=install)
    if "--packages" in sys.argv:
        print(" ".join(packages(items)))
    elif "--group" in sys.argv:     # the serial group the user still has to be added to
        g = _serial_group()
        print(g if g and os.environ.get("USER", "") not in grp.getgrnam(g).gr_mem else "")
        sys.exit(0)
    elif "--quiet" not in sys.argv:
        report(items)
    sys.exit(1 if any(m.required for m in items) else 0)
