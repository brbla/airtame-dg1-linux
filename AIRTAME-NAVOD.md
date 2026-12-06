# Airtame 1 (DG1) — oživení a provoz bez výrobce

Návod k oživení a používání dongle **Airtame 1. generace (model DG1)** po ukončení
podpory výrobcem. Udržovaný průběžně.

- **Zařízení:** Airtame DG1, i.MX6 Quad, 512 MB RAM, firmware **v4.1.1** (poslední oficiální)
- **Stav:** EOL od 31. 12. 2022, od 7/2024 odstraněno z Airtame Cloud
- **Poslední ověřeno:** 2026-12-02

---

## TL;DR — stav

| Co | Stav |
|----|------|
| Root přístup | ✅ přes USB sériovou konzoli, root bez hesla |
| Připojení k WiFi `MojeWiFi` | ✅ IP `192.168.1.50`, internet + NTP OK |
| Hotspoty „Airtame" | ⛔ vypnuté (uvolnily rádio pro WiFi) |
| Streamování z Linuxu (CachyOS/Wayland) | ✅ starou app **4.2.0** headless přes **Xvfb + portál** (bez okna, bez X11 session) |
| Token z airtame.cloud | ❎ **není potřeba** — blokuje jen cloud, ne lokál |

> **Mýtus o „zabriknutí tokenem":** chybějící token z airtame.cloud blokuje pouze
> vzdálenou cloudovou správu (MDM). Lokální streamování, WiFi i AirPlay fungují bez něj.
> Firmware se **nemuselo nijak upravovat ani „vykosťovat"**.

---

## 1. Přístup k zařízení (root)

Po připojení přes **USB** se dongle hlásí jako složené USB zařízení
(`Netchip 0525:a4aa`, CDC Ethernet + ACM):

- **Sériová konzole:** `/dev/ttyACM*` (root shell **bez hesla**).
  Číslo (`ttyACM0`/`ttyACM1`) se po každém rebootu může změnit — ověř `ls /dev/ttyACM*`.
- **Síť přes USB:** rozhraní se na hostiteli jmenuje `enp0s21f0u1`, zařízení má
  link-local `169.254.13.37`. SSH na něm běží (`sshd` na `169.254.13.37:22`).

### Profil v NetworkManageru (hostitel)
Vytvořeno, aby USB rozhraní dostalo link-local adresu:
```bash
nmcli con add type ethernet ifname enp0s21f0u1 con-name airtame-usb \
  ipv4.method link-local ipv6.method link-local autoconnect yes
# smazání:  nmcli con delete airtame-usb
```

### Pomocný skript pro příkazy přes sériovku
Na hostiteli `scratchpad/at.py` (proměnná `dev` = aktuální `/dev/ttyACMx`):
```bash
T=20 python3 -I at.py 'uname -a; systemctl status airtame-device'
```

---

## 2. Co na zařízení běží

- OS: **Fedora 30**, systemd. Konfigurace v `/config` (persistentní), data v `/data`.
- Klíčové služby: `airtame-device` (= „Brain", HTTP admin API na :80/:8080),
  `airtame-device-network` (`/usr/bin/at-network`, řídí wpa_supplicant + systemd-networkd),
  `airtame-receiver` (TCP streaming na :8002), `airplay-receiver` (:7000).
- Nastavení je v **JSON-lines** souboru `/config/device-manager.braindb`.
- **Záloha původní konfigurace:** `/config/device-manager.braindb.bak` (na zařízení).

### Admin API (REST, bez hesla když `manage_password=false`)
Funkční GET: `/admin/device/timezones`, `/admin/device/resolutions`,
`/admin/device/network-state`, `/admin/device/wifi-scan-results`.
Připojení/odpojení (`/admin/device/connect` …) je za **SRP autentizací**
(`/admin/auth/step1|step2`) — obešlo se přímým zápisem do braindb + root.

---

## 3. Připojení k WiFi (co se udělalo)

WiFi se nedá nastavit přes prohlížeč (výrobce to vypnul). Nastaveno přímo v `braindb`:

1. Zjistit frekvenci sítě z `curl http://169.254.13.37/admin/device/wifi-scan-results`
   (`MojeWiFi` = **5240 MHz**, kanál 48, WPA2-PSK).
2. V `/config/device-manager.braindb` nastavit klíče (skript `scratchpad/setnet.py`):
   ```json
   "network"        → {"ssid":"MojeWiFi","psk":"<heslo>","key_mgmt":"WPA-PSK","frequency":5240}
   "ap_24_enabled"  → false
   "ap_52_enabled"  → false
   ```
   - **`frequency` je povinné** — bez něj at-network hlásí
     `Failed to validate network: Object item not found: frequency`.
   - **Hotspoty musí být vypnuté** — dongle má 2 rádia a obě jinak drží hotspot
     „Airtame", takže nezbývá rádio pro klientské připojení.
3. Restart: `systemctl restart airtame-device` (pozor: **ne** restartovat
   `airtame-device-network` zvlášť za běhu — zasekne se; čistší je `reboot`).
4. Ověření: `curl http://127.0.0.1/admin/device/network-state` → `"online":true`,
   `mode":"client"`, přidělená IP.

> Heslo k WiFi se do tohoto návodu záměrně nepíše (je uložené jen v `braindb` na zařízení).

### Obnova / změna sítě
- Vrátit tovární stav sítě: obnovit `braindb.bak` a `reboot`.
- Jiná WiFi: změnit `ssid`/`psk`/`frequency` v `braindb` (5 GHz pozor na správný kanál).
- IP je z DHCP → na routeru vhodné nastavit **rezervaci pro MAC `aa:bb:cc:dd:ee:ff`**.

---

## 4. Streamování z CachyOS (Linux) → projektor/monitor

Airtame nemá nativní linuxový protokol (AirPlay=Apple, Cast=Chrome/Android,
Miracast=Windows). Jediná cesta je **desktopová aplikace Airtame**.

### Instalace (Flatpak, bez root)
```bash
flatpak install -y --user flathub com.airtame.Client     # v4.16.1
flatpak run com.airtame.Client
```
(Alternativa: AUR `airtame-application`. Pozor: v tomto systému je `yay` přebitý
vlastním nástrojem „keyboardlight" a padá — použij `paru` nebo Flatpak.)

### ⛔ Moderní aplikace (4.16.x) s gen1 NEFUNGUJE
Zjištěná příčina (ověřeno 2026-12-02):
- Aplikace 4.16 inicializuje stream přes HTTP endpoint **`POST /start-streaming`**
  na dongle. Firmware 4.1.1 tento endpoint **nemá** → vrací **404 s prázdným tělem**
  → aplikace spadne na `JSON.parse("")` = **`Unexpected end of JSON input`**
  („Could not connect to device").
- Ani vynucení skrytého přepínače **„Legacy protocol"** (`legacy_streamer=true`,
  interně `streamProtocol:0`) to neřeší — padá dřív, na tom HTTP handshake.
  (Na Linuxu je ten přepínač navíc v UI skrytý: v kódu `f0 = isLinux` ho schovává.)
- Funkční endpointy fw 4.1.1: `GET /device`, `GET /pincode-enabled` (vrací JSON).
  Streaming jde přes **starý „enet" TCP protokol na portu 8002**, ne přes `/start-streaming`.

### ✅ Řešení: stará aplikace 4.2.0 (gen1-kompatibilní)
Verze **4.2.0** (build 6/2021, éra fw 4.1.1) je **čistě starý enet/TCP streamer** —
žádný WebRTC, žádný `/start-streaming`, port 8002. Ověřeno rozborem jejího `app.asar`.

Airtame starší verze stále hostuje (schéma URL):
```
https://downloads.airtame.com/app/latest/linux/Airtame-<verze>.deb
```
Dostupné mj.: 4.0.0, 4.1.0, **4.2.0**, 4.5.0, 4.8.0, 4.10.0, 4.14.0, 3.5.0.
(Od ~4.5+ přibývá WebRTC/conferencing — pro gen1 ber ≤ 4.2.0.)

Instalační skript `provoz/instalace.sh` ho stáhne sám do **`app/Airtame-4.2.0.deb`** (mimo git) a ověří SHA-256.

Spuštění bez instalace (rozbalit `.deb` a spustit binárku):
```bash
mkdir -p ~/airtame-420 && cd ~/airtame-420
ar x /cesta/Airtame-4.2.0.deb && tar xf data.tar.*
cd opt/Airtame && ./airtame-application --no-sandbox
```
(`--no-sandbox` je nutné při běhu z rozbaleného adresáře, protože `chrome-sandbox`
tam není setuid-root. Pro trvalé použití raději `.deb` nainstalovat, pak sandbox funguje.)

Pak v aplikaci vybrat zařízení **Airtame** (IP `192.168.1.50`) → **Connect / Share**.

#### ⚠️ Dvě úpravy nutné k běhu 4.2.0 na CachyOS
1. **Pád na audiu:** aplikace při startu padá (`free(): invalid size` v
   `audio_capture_rtaudio` nad PipeWire-pulse). Zvuk stejně nechceme (jde do Sonos),
   tak crashující modul odstraníme:
   ```bash
   mv opt/Airtame/resources/build/native/out/lib/airtame-modules/libaudio_capture_rtaudio.so{,.disabled}
   ```
2. **Černá obrazovka na Waylandu → řešení Xephyr + portál (viz §4a).**
   Zachytávač `video_capture_x11_2` (X11/MIT-SHM) potřebuje skutečný X framebuffer,
   který Wayland ani XWayland nemají → jinak jen kurzor a okolo černo.

#### Ověřeno
Připojení i stream k dongle **funguje** (receiver log: `streaming session` běžela).
Pozn.: aplikace si zařízení najde přes libovolné rozhraní na stejné síti i přes USB
link (port 8002). Ve finále (dongle u projektoru, bez kabelu) jede stream po WiFi.

## 4a. Wayland bez X11 session — Xephyr + portál (OVĚŘENÉ ŘEŠENÍ)

Airtame 4.2.0 grabuje přes XShm **kořenové okno X serveru**. Na Waylandu (ani v
XWaylandu) žádný skutečný framebuffer není → černo. **Nemusí se ale do X11 session.**
Řešení: dát Airtame **vnořený softwarový X server (Xephyr)**, do kterého se zrcadlí
živá Wayland plocha přes **PipeWire ScreenCast portál** (KDE) a GStreamer.

Řetězec:
```
Wayland plocha ──(portál ScreenCast + GStreamer)──▶ Xephyr :21 ──(XShm grab)──▶ Airtame 4.2.0 ──▶ dongle ──▶ projektor
```

### Spuštění (skripty v repu, složka `provoz/`)
```bash
provoz/instalace.sh         # JEDNOU: rozbalí 4.2.0 do ~/.local/share/airtame-420 + vypne audio modul
provoz/airtame-projektor.sh # spustí Xephyr + Airtame + (po Connectu) zrcadlení
```
Skript tě provede: v okně Airtame dáš **Connect**, okno Xephyru **minimalizuješ**
(`_`, ne `×`), stiskneš **Enter**, pak v portálovém dialogu vybereš, co zrcadlit.

### Dva režimy zrcadlení (v dialogu portálu)
1. **Celá obrazovka (monitor)** — zrcadlí celou plochu. **Nutné minimalizovat okno
   Xephyru**, jinak se capture zacyklí do „nekonečného tunelu" (a zahltí/shodí `:21`).
2. **Jen okno** (např. přehrávač videa) — čisté, bez rizika tunelu, minimalizace
   není nutná. **Doporučeno pro reálné použití** (syn pustí video → sdílí to okno).

### Důležité detaily (proč to dřív padalo)
- Portálový skript `provoz/zrcadlit-plochu.py` (Python + GObject) dělá handshake
  `CreateSession → SelectSources → Start → OpenPipeWireRemote` a pak pustí
  `gst-launch-1.0 pipewiresrc fd=… path=… ! videorate ! … ! ximagesink display=:21`.
- **Proces musí zůstat běžet** — jinak zanikne portál session a stream
  (`Failed to set pipeline to PAUSED`).
- **fd z portálu má CLOEXEC** → před spuštěním gst `os.set_inheritable(fd, True)`
  a `pass_fds=(fd,)`, jinak se fd při exec zavře.
- Pipeline má **videorate 25fps + leaky queue**, aby krátká rekurze nic nepoložila.
- Xephyr i zrcadlení spouštěj **normálně na pozadí** (ne přes odpojený `setsid` —
  v tomhle prostředí to padalo).

### Latence / plynulost
Software grab + enet TCP = latence stovky ms a ~25 fps. Pro prezentaci/video OK.
Pro čistší obraz dej v portálu jen okno přehrávače.

### Skrytí pomocného okna (aby nešlo omylem maximalizovat)
Okno Xephyru má pevný titul `Airtame-vnorena-obrazovka`. KWin pravidlo
(`~/.config/kwinrulesrc`, záloha `*.bak.airtame`) mu **vynutí zákaz maximalizace**
(hlavní pojistka proti „tunelu") a skryje ho z přehledu a Alt-Tab. Titulkový pruh
a položka v panelu zůstávají (kvůli tlačítku minimalizace `_` a vědomému obnovení).
I kdyby se okno obnovilo, **maximalizovat už nejde**, takže tunel nevznikne.
Reload bez odhlášení: `qdbus6 org.kde.KWin /KWin reconfigure`.
(Titul okna proto neměň — pravidlo se páruje podle něj.)

> Ještě čistší je **headless Xvfb** (bez jakéhokoliv okna) — viz §4b, to je teď
> doporučený režim. Xephyr výše je alternativa, když chceš appku vidět a klikat myší.

---

## 4b. Headless (Xvfb) — DOPORUČENÝ režim

Místo Xephyru (okno) se použije **Xvfb** = virtuální X server **úplně bez okna**.
Výhody: není co omylem maximalizovat/zavřít, **tunel nemůže vzniknout ani u celé
plochy**, a appka nepřekáží. Nevýhoda: appka je neviditelná → **ovládá se příkazy**,
ne myší (klik „Connect" obstará skript přes ladicí port appky).

### Spuštění na jeden příkaz
```bash
provoz/instalace.sh         # JEN POPRVÉ
provoz/airtame-projektor.sh # Xvfb + Airtame + skrytí kurzoru + auto-Connect + zrcadlení
# vyskočí jen 1 dialog portálu (vyber MONITOR nebo OKNO); ukončení: Ctrl+C
```
Ovládání: zapnout `airtame-projektor.sh` · vypnout `stop.sh` (nebo Ctrl+C) ·
změnit plocha↔okno = Ctrl+C a spustit znovu. Viditelná varianta: `airtame-projektor-xephyr.sh`.

### Jak to funguje (skripty v `provoz/`)
- `Xvfb :22 -screen 0 1280x720x24` — neviditelný framebuffer.
- `skryj-kurzor.py` — přes **XFixes** (ctypes, bez balíku) skryje kurzor `:22`,
  jinak Airtame přimíchá do obrazu výchozí „X" kurzor. Musí běžet po celou dobu.
- Airtame se pustí s `--remote-debugging-port=9222`.
- `connect-cdp.py` — přes ladicí port najde v DOM tlačítko **„Share screen"** a klikne
  (žádné okno netřeba vidět). Funguje i `DEVICE="..."` pro výběr konkrétního zařízení.
- `zrcadlit-plochu.py` — GStreamer **přes Gst API v Pythonu** (ne gst-launch):
  `pipewiresrc(fd,path) → videoconvert → videoscale → queue(leaky,1) → ximagesink :22`.
  - Nízká latence (žádný videorate, fronta na 1 snímek).
  - **Auto-restart při změně velikosti okna:** probe na src padu hlídá CAPS (rozlišení
    zdroje); při změně po `RESIZE_DEBOUNCE_MS` (500 ms) restartuje pipeline s **čerstvým
    PipeWire fd** (z `OpenPipeWireRemote`), takže se zahodí nahromaděná latence.
    Krátce blikne a jede dál plynule. (Detekce trvá chvíli — compositor pošle novou
    velikost až po vyprázdnění svého bufferu.)
  - Při **zavření** sdíleného okna PipeWire node zanikne → `target not found` → skript
    to pozná a čistě skončí (na projektor pak prosvitne UI Airtame).

### Omezení u sdílení jednoho okna
Sdílené okno během streamu **neměň moc často / nezavírej**. Pro video: otevři přehrávač,
sdílej jeho okno, nesahej na velikost. **Nejrobustnější je sdílet celou obrazovku.**

### Zvuk do Sonos zvlášť (OVĚŘENO)
Video jde na projektor přes Airtame, **zvuk zvlášť na Sonos přes AirPlay**. PipeWire má
funkční RAOP, takže se Sonos hlásí jako běžný zvukový výstup:
```bash
wpctl status | grep -i sonos          # najdi ID (např. "Sonos")
wpctl set-default <ID>                # Sonos = výchozí výstup
```
V trayi nech **Zvuk do projektoru vypnutý** (projektor pak zvuk nedostane).

**Sladění obrazu a zvuku:** gen1 dongle má na videu větší latenci než Sonos na zvuku —
při nulovém zpoždění je zvuk **~1,5 s za obrazem**. Proto se **video zpozdí o ~1,5 s**
(tray → 🎚 Zpoždění videa, nebo `BUFFER=1.5`). Ověřeno: zvuk pak sedí skoro přesně.
Zpoždění lze měnit **za běhu** (SIGUSR1 + soubor `$XDG_RUNTIME_DIR/airtame-buffer`), bez
nového portálového dialogu. Mechanismus = fronta `min-threshold-time` + `sync=false`
(stabilní; `ts-offset` na ximagesink u živého zdroje zamrzá — nepoužívat).
(Audio přímo přes Airtame se neřeší — modul padá, viz výše.)

---

## Fotky z reálného nasazení

![Obraz streamu na plátně](fotky/stream-na-platne.jpg)
*Stream z notebooku (CachyOS/Wayland) promítnutý bezdrátově přes Airtame DG1.*

![Mini-projektor](fotky/projektor.jpg)
*Malý LED projektor, na který Airtame posílá obraz.*

![Dongle Airtame + HDMI](fotky/airtame-dongle.jpg)
*Dongle Airtame 1. generace přes HDMI redukci u projektoru.*

(Fotky jsou bez EXIF/GPS metadat. Originály i webové verze jsou v `fotky/`.)

---

## 5. Diagnostika

```bash
# stav sítě zařízení
curl -s http://192.168.1.50/admin/device/network-state | python3 -m json.tool
# živý log přijímače (přes sériovku)
T=30 python3 -I at.py 'journalctl -u airtame-receiver -n 30 --no-pager'
# log aplikace (hostitel)
tail -f scratchpad/airtame-app.log
```

Příznaky a příčiny:
- `Could not connect to device` + app log `Unexpected end of JSON input`
  → **nezapnutý Legacy protocol**.
- `Unable to open display` → **Wayland**, přepni na X11 nebo sdílej okno.
- Dongle se v appce neukáže → není na stejné síti; zadej IP ručně.

---

## Changelog
- **2026-12-02:** Oživení. Root přes sériovku, připojení k WiFi MojeWiFi
  (IP 192.168.1.50), hotspoty vypnuty, čas synchronizován.
- **2026-12-02 (večer):** Flatpak 4.16.1 s gen1 **nefunguje** — příčina: chybějící
  endpoint `/start-streaming` na fw 4.1.1 (404 → „Unexpected end of JSON input").
  Nalezeno řešení: **stará aplikace 4.2.0** (čistý enet/TCP streamer). Stažena do
  `app/Airtame-4.2.0.deb`.
- **2026-12-02 (noc):** ✅ **Kompletní řetězec funguje na Waylandu bez X11 session.**
  Řešení černé obrazovky: **Xephyr `:21` + zrcadlení přes PipeWire portál + GStreamer**
  (`provoz/zrcadlit-plochu.py`). Ověřeno: živá plocha i konkrétní okno tečou na projektor.
  Spouštěcí skripty: `provoz/instalace.sh`, `provoz/airtame-projektor.sh`.
  Pomocné okno Xephyru skryto/zamčeno KWin pravidlem (nejde maximalizovat).
- **2026-12-03:** ✅ **Headless režim (Xvfb) — doporučený.** Žádné okno (nic nejde
  omylem maximalizovat/zavřít), kurzor skryt přes XFixes (`skryj-kurzor.py`),
  **automatický Connect** přes ladicí port (`connect-cdp.py`), zrcadlení přepsáno na
  Gst API s **auto-restartem při resize okna** (čerstvý PipeWire fd). Spuštění na jeden
  příkaz `provoz/airtame-projektor.sh`, ovládání příkazy (`stop.sh`). Čisté screenshoty
  UI appky (bez osobních údajů) uloženy do `screenshoty/`.
  Otevřené body: (1) doplnit screenshoty streamu bez osobních údajů pro článek orif.cz;
  (2) sladit zvuk do Sonos (ruční posun vůči videu).
- **2026-12-03 (dopl.):** ✅ **Tray ikona** (`provoz/airtame-tray.py`, dvě vlnky ~):
  sdílet/změnit zdroj, režim rychlá odezva ↔ plynulé video (buffer 5 s), přepínač
  **Zvuk do projektoru** (zapne/vypne audio modul Airtame; pojistka vrátí „bez zvuku",
  kdyby modul shazoval appku) a **hlídač streamu** (když spojení s donglem spadne do
  „zombie", sám restartuje appku a znovu připojí). ✅ **Skrytí kurzoru opraveno** —
  XFixesHideCursor Airtame stejně domaloval; teď se na `:22` nastaví **průhledný kurzor**
  (XDefineCursor na kořen i okno ximagesink, obnovuje se i po restartu zrcadlení), takže
  „X" uprostřed obrazu zmizí úplně.
- **2026-12-03 (zvuk na Sonos — HOTOVO):** Video jde na projektor přes Airtame, **zvuk
  zvlášť na Sonos přes AirPlay**. PipeWire má funkční RAOP → Sonos se hlásí jako zvukové
  výstupy (`wpctl status`): „Sonos" (Bookshelf), „Sonos Lampa". Postup: Sonos nastavit
  jako výchozí výstup (`wpctl set-default <id>`), v trayi nechat **Zvuk do projektoru
  vypnutý**. Sladění: **dongl video je pomalejší než Sonos audio** (při nulovém bufferu
  je zvuk ~1,5 s za obrazem), takže se nastaví **zpoždění videa ≈ 1,5 s** (tray →
  🎚 Zpoždění videa). Ověřeno — zvuk sedí skoro přesně. Mechanismus zpoždění opraven na
  **frontu `min-threshold-time` + `sync=false`** (stabilní, nezahazuje); původní
  `ts-offset` na ximagesink u živého zdroje zamrzal. Zpoždění lze měnit **za běhu**
  (SIGUSR1 + soubor `$XDG_RUNTIME_DIR/airtame-buffer`) bez nového portálového dialogu.
