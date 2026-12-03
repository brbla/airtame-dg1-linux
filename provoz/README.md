# provoz/ — streamování na Airtame DG1 (Wayland, bez kabelu)

Řetězec: **Wayland plocha/okno → neviditelný X (Xvfb/Xephyr) → Airtame 4.2.0 → dongle → projektor.**
Teorie viz `../AIRTAME-NAVOD.md` (sekce 4 a 4a).

## Rychlý start
```bash
./instalace.sh          # JEN POPRVÉ: rozbalí Airtame 4.2.0 + vypne audio modul
./airtame-projektor.sh  # pokaždé: vše naráz; v dialogu vyber MONITOR nebo OKNO
# ...stream běží; ukončení: Ctrl+C  (nebo z jiného terminálu: ./stop.sh)
```
`RES=1920x1080 ./airtame-projektor.sh` změní rozlišení.
`DEVICE="Airtame" ./airtame-projektor.sh` vybere zařízení podle názvu.

## Dva režimy (doporučený = headless, bez okna)
- **`airtame-projektor.sh`** — HEADLESS (Xvfb, žádné okno). Nic nepřekáží, nejde nic
  omylem maximalizovat/zavřít, kurzor skrytý, Connect proběhne sám. **Ovládá se příkazy**
  (ne myší – appka je neviditelná). Doporučeno pro projektor.
- **`airtame-projektor-xephyr.sh`** — VIDITELNÉ ovládací okno (Xephyr), appku klikáš sám.
  Okno je zamčené proti maximalizaci (KWin pravidlo). Hodí se, když chceš appku vidět.

## Ovládání (headless)
- Spustit vše: `./airtame-projektor.sh`
- Ukončit vše: `./stop.sh` (nebo Ctrl+C v běžícím launcheru)
- Změnit co se sdílí (plocha ↔ okno): Ctrl+C a spustit launcher znovu.

## Tray ikona (nejpohodlnější ovládání)
```bash
python3 airtame-tray.py   # ikona dvou vlnek (~) v liště; nech běžet
```
Menu: **Sdílet / změnit zdroj…**, **🎚 Zpoždění videa…** (otevře okénko s táhlem
0–10 s po 0,5 s; 0 = rychlá odezva, vyšší = plynulejší video / sladění se zvukem na
Sonos; mění se za běhu přes SIGUSR1, bez znovuptaní portálu),
**Zvuk do projektoru** (on/off), **Vypnout sdílení**, **Konec**. Řádek *Stav* ukazuje,
co se děje. Obsahuje **hlídač streamu**: když spadne spojení s donglem (zombie),
sám restartuje Airtame a znovu připojí.

## Soubory
- `zjisti-zarizeni.py` — **detekce donglu přes USB** (model, firmware, IP, MAC, WiFi);
  `--zapis-env` uloží IP donglu do `.env.local` pro hlídač v trayi.
- `.env.local.example` — vzor lokální konfigurace (zkopíruj na `.env.local`, mimo git).
- `instalace.sh` — jednorázová příprava appky do `~/.local/share/airtame-420`.
- `airtame-tray.py` — **tray ikona** (ovládání, hlídač streamu, přepínač zvuku/režimu).
- `airtame-projektor.sh` / `-xephyr.sh` — spouštěče z terminálu (headless / viditelný).
- `backend-start.sh` — idempotentně nahodí Xvfb+kurzor+Airtame+connect (volá tray/launcher).
- `prepni-zdroj.sh` — přepne sdílený zdroj (okno/obrazovka) bez odpojení.
- `zrcadlit-plochu.py` — zrcadlení plochy/okna přes PipeWire portál + GStreamer
  (nízká latence; `BUFFER=5` = plynulé video; `FPS=` strop; auto-restart při resize okna).
- `connect-cdp.py` — automatický „Share screen" přes ladicí port appky (idempotentní).
- `skryj-kurzor.py` — **úplně skryje kurzor** na `:22` (průhledný kurzor přes XDefineCursor,
  obnovuje se i po restartu zrcadlení).
- `stop.sh` — ukončí celý řetězec.
- `at.py` — příkazy na dongle přes USB sériovku.

## Důležité / omezení
- **Sdílení JEDNOHO okna:** okno během streamu **neměň velikost a nezavírej** – PipeWire
  zdroj se při změně velikosti renegociuje (velká latence) a při zavření zanikne
  (`target not found`) → na projektor pak prosvitne UI Airtame. Pro video: otevři
  přehrávač, sdílej jeho okno, nesahej na velikost. Nejrobustnější je **celá obrazovka**.
- WiFi heslo zařízení není nikde v repu (jen v `braindb` na dongle).
