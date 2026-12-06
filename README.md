# Airtame DG1 — revival & Linux streaming

Bring a first‑generation **Airtame DG1** wireless HDMI dongle back to life after it
reached end of life, and stream to it from a modern Linux desktop — including
**KDE on Wayland** — with an optional tray app and separate audio to e.g. Sonos.

> 🇨🇿 Podrobný návod je česky v **[AIRTAME-NAVOD.md](AIRTAME-NAVOD.md)**.

This is an **unofficial, community** effort. It is not affiliated with or endorsed by
Airtame. The dongle runs plain Linux inside; nothing here modifies the firmware — it
only talks to the device over its existing interfaces. Use at your own risk.

## What's here

- **`provoz/`** — scripts and a tray app to stream from Linux/Wayland to the dongle.
- **`AIRTAME-NAVOD.md`** — the full how‑to (Czech): root access, Wi‑Fi, the streaming
  pipeline, audio sync.
- **`screenshoty/`** — UI screenshots.
- **`app/`** — note on the Airtame **4.2.0** desktop app (not included; proprietary — the installer
  downloads it from airtame.com).

## The short version

The DG1 is a small ARM Linux box (i.MX6, Fedora 30, last firmware 4.1.1). The modern
Airtame app no longer talks to it, so you use the **old 4.2.0** app (legacy "enet"/TCP
protocol). On Wayland the app captures a black frame (it grabs X11), so we run a
**headless nested X server (Xvfb)** and mirror the real screen/window into it via the
**PipeWire ScreenCast portal + GStreamer**. The dongle captures that invisible display.

## Quick start

1. **Find your device.** Plug the Airtame into your computer with a **USB cable** and run:
   ```bash
   python3 provoz/zjisti-zarizeni.py --zapis-env
   ```
   It probes the dongle over its USB serial console and prints model, firmware, IP, MAC
   and the configured Wi‑Fi — and writes your dongle IP into `provoz/.env.local`.
2. **Install.** Run `provoz/instalace.sh`. It checks what is missing (packages, the Airtame
   4.2.0 app, access to the USB serial port), says what it will do and asks once. Then it
   downloads Airtame 4.2.0 from airtame.com (verified by its SHA-256), unpacks it, installs
   the missing packages with `pacman` and checks the result. Safe to run again.
3. **Stream.** Launch the tray app:
   ```bash
   python3 provoz/airtame-tray.py
   ```
   Use **Share / change source**, pick your screen, and (for separate audio) set your
   speaker as the default output and nudge the **video delay** slider to sync.
   Or run everything from one command: `provoz/airtame-projektor.sh`.

See `provoz/README.md` for the full command reference.

## Requirements

Linux with PipeWire + `xdg-desktop-portal` (tested on CachyOS/KDE Wayland). On Arch/CachyOS
`provoz/instalace.sh` installs the rest:

```sh
sudo pacman -S --needed python-pyqt6 python-gobject gst-plugin-pipewire gst-plugins-base \
    xorg-server-xvfb xdotool
```

`python3 provoz/kontrola.py` lists anything that is missing and the package that fixes it.
The tray app checks the same on start and offers a fix in its menu. For audio to an AirPlay
speaker (Sonos etc.), see [OutSound](https://github.com/brbla/outsound).

## Notes & safety

- No credentials or personal network details are stored in this repo. Device‑specific
  values (your dongle's IP) live in `provoz/.env.local`, which is git‑ignored.
- The Airtame 4.2.0 installer is **not** redistributed here (proprietary).
- Everything talks to the device locally; an airtame.cloud account is **not** required.

## License

Scripts in this repo: MIT (see `LICENSE` if present). "Airtame" is a trademark of its
respective owner; this project is not affiliated with them.
