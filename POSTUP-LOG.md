# Airtame DG1 — průběžný log práce

Nejnovější nahoře. Časy lokální.

## 2026-12-02 večer

- ✅ **Root** na dongle přes USB sériovku (`/dev/ttyACM*`), bez hesla.
- ✅ **WiFi**: připojeno ke `MojeWiFi`, IP `192.168.1.50`, hotspoty vypnuty
  (v `/config/device-manager.braindb`: `network` + `frequency:5240`, `ap_*_enabled:false`).
  Záloha: `/config/device-manager.braindb.bak` na zařízení.
- ⛔ **Moderní app 4.16** s gen1 nefunguje (chybí endpoint `/start-streaming` → 404).
- ✅ **Stará app 4.2.0** (čistý enet/TCP, port 8002) — stažena do `app/Airtame-4.2.0.deb`.
  - Nutno odstranit crashující audio modul: `libaudio_capture_rtaudio.so` (pad `free(): invalid size`).
  - Spustit s `--no-sandbox --disable-gpu`.
- ✅ **Stream k dongle funguje** (ověřeno: 15s session; test pattern i obraz dorazily na projektor).
- ⚠️ **Wayland**: Airtame grabuje X11 root přes XShm → na Waylandu (i v Xwaylandu) černo.
  - ❌ Xwayland rootful = černo (nemá skutečný framebuffer).
  - ✅ **Xephyr** (vnořený X se skutečným framebufferem) = funguje! Test pattern se streamoval.
    `Xephyr :21 -screen 1280x720 -resizeable`, pak Airtame s `DISPLAY=:21`.
- 🟡 **Zrcadlení živé plochy do :21** (řeší se):
  - Portál KDE ScreenCast + GStreamer `pipewiresrc ! ximagesink display=:21`.
  - Skript: `airtame-old/zrcadlit-plochu.py`. Oprava: proces musí zůstat běžet
    (jinak zaniká portál session → `Failed to set pipeline to PAUSED`).
  - Pozor na „nekonečný tunel": okno Xephyru na ploše minimalizovat.

### Otevřené body
1. Spolehlivě rozběhnout zrcadlení plochy → :21 (detached běh).
2. Doladit rozlišení na projektor, skrýt okno Airtame / Xephyr z capture.
3. Screenshoty pro článek na orif.cz.
4. Trvalá instalace (ať to přežije reboot / scratchpad cleanup): přesunout 4.2.0 + skripty do ~.

### Update (zrcadlení plochy) — vyřešeno technicky
- Portál+GStreamer zrcadlení funguje. Opravené chyby:
  1. proces musí zůstat běžet (jinak zaniká portál session),
  2. fd z portálu má CLOEXEC → `os.set_inheritable(fd,True)` + `pass_fds`,
  3. rekurze (tunel) zahltí a shodí `:21` → pipeline zpevněn (videorate 25fps + leaky queue),
     a hlavně **správné pořadí**: připojit Airtame → minimalizovat Xephyr → až pak mirror.
- Xephyr i mirror spouštět přes běh na pozadí (harness), setsid detach tu padá.

## 2026-12-02 noc — HOTOVO ✅

- ✅ **Kompletní řetězec ověřen uživatelem:** Wayland plocha → Xephyr :21 →
  Airtame 4.2.0 → dongle → projektor. Čistě, bez tunelu, bez X11 session.
- ✅ Zrcadlení umí i **jen konkrétní okno** (volba v portálovém dialogu) — pro
  reálné použití (video) lepší: žádný tunel, netřeba minimalizovat.
- ✅ **Trvalé skripty v repu:** `provoz/instalace.sh`, `provoz/airtame-projektor.sh`,
  `provoz/zrcadlit-plochu.py`. (Scratchpad už není potřeba.)
- ✅ **Pomocné okno Xephyru zamčeno KWin pravidlem** (`~/.config/kwinrulesrc`,
  záloha `*.bak.airtame`): nejde maximalizovat, skryté z panelu/Alt-Tab, bez rámečku.
- ✅ Návod `AIRTAME-NAVOD.md` aktualizován (sekce 4a + changelog).

### Zbývá (až bude čas)
1. **Screenshoty pro článek na orif.cz** (vyžaduje běžící stream + interakci).
2. Volitelně **Xvfb** místo Xephyru (bez okna) + auto-Connect — úplně odstraní
   riziko omylem obnoveného okna. Chybí balík `xorg-server-xvfb`.
3. **Zvuk do Sonos** se sladěným zpožděním vůči videu (ruční buffer).
4. `setnet.py` (s heslem) zůstává jen ve scratchpadu — do repu/článku NEDÁVAT.

## 2026-12-03 — headless režim (finální)

- ✅ Přechod na **Xvfb (bez okna)** místo Xephyru — doporučený režim.
  Vyřešilo to „nejde ovládat okno / jde omylem maximalizovat / tunel".
- ✅ **Auto-Connect** headless přes CDP (`connect-cdp.py`) — klik „Share screen"
  naslepo přes ladicí port appky. Ověřeno (log: FrameSender produced N frames).
- ✅ **Kurzor skryt ÚPLNĚ** (`skryj-kurzor.py`): XFixesHideCursor nestačil (Airtame
  domaluje kurzor přes XFixesGetCursorImage), proto **průhledný kurzor** přes
  XDefineCursor na kořen i okno ximagesink, obnovovaný v cyklu (i po restartu zrcadlení).
- ✅ **Tray ikona** (`airtame-tray.py`, dvě vlnky): sdílet/změnit zdroj, režim
  rychlá/plynulá (buffer 5 s), přepínač **Zvuk do projektoru** (s pojistkou proti pádu
  appky) a **hlídač zombie streamu** (sleduje ESTABLISHED na dongle `:8002`; při výpadku
  sám restartuje Airtame a reconnectne).
- ✅ **Nízká latence** zrcadlení (přepis na Gst API; žádný videorate, fronta 1 snímek).
- ✅ **Auto-restart při resize** sdíleného okna (probe na CAPS → restart s čerstvým
  PipeWire fd). Funguje; detekce chvíli trvá (compositor pošle novou velikost pozdě).
- ✅ Čisté screenshoty UI (`screenshoty/01-seznam-zarizeni.png`, `02-sdileni-aktivni.png`).
- Spuštění: `provoz/airtame-projektor.sh` (vše naráz), `provoz/stop.sh` (vypnout).
- Nainstalováno uživatelem: `xorg-server-xvfb`, `xdotool`.

- ✅ **Zvuk na Sonos přes AirPlay (sladěno).** PipeWire RAOP → Sonos jako sink
  (`wpctl set-default`), zvuk do projektoru vypnutý. Dongl video je pomalejší než
  Sonos audio → sladí **video buffer ≈ 1,5 s**. Mechanismus zpoždění: fronta
  `min-threshold-time` + `sync=false` (stabilní; `ts-offset` na ximagesink zamrzal).
  Změna zpoždění za běhu přes SIGUSR1 + `$XDG_RUNTIME_DIR/airtame-buffer`.

### Zbývá
1. Screenshot(y) samotného streamu bez osobních údajů (neutrální okno/obsah).
