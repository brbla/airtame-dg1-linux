#!/usr/bin/env python3
"""
Tray ikona (PyQt6) pro ovládání streamování na Airtame DG1.
Ikona = dvě vlnky (~) nad sebou, jako logo Airtame.

Funkce:
  • Sdílet / změnit zdroj…   – zapne backend a spustí zrcadlení (dialog: okno/obrazovka)
  • Režim: Rychlá odezva / Plynulé video (buffer 5 s)
  • Zvuk do projektoru (on/off) – zapne/vypne audio modul Airtame (s pojistkou proti pádu)
  • Hlídač streamu – když spojení s donglem spadne (zombie), sám reconnectne
  • Vypnout sdílení / Konec
"""
import os, sys, signal, subprocess, threading, time
from PyQt6.QtWidgets import (QApplication, QSystemTrayIcon, QMenu, QSlider, QWidget,
                             QVBoxLayout, QLabel, QWidgetAction)
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath, QAction
from PyQt6.QtCore import Qt, QTimer, QPointF

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.environ.get("RES", "1280x720")
W, H = RES.split("x")
APP_DIR = os.path.expanduser("~/.local/share/airtame-420")
AUDIO_ON = os.path.join(APP_DIR, "resources/build/native/out/lib/airtame-modules/libaudio_capture_rtaudio.so")
AUDIO_OFF = AUDIO_ON + ".disabled"
def _load_local_env():
    # volitelný lokální soubor mimo git (např. IP tvého donglu) – viz .env.local.example
    p = os.path.join(HERE, ".env.local")
    if os.path.exists(p):
        for ln in open(p):
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
_load_local_env()
# IP donglu pro hlídač spojení (čárkou oddělené). Výchozí = USB link-local.
# WiFi IP přidej v provoz/.env.local: AIRTAME_DONGLE_IPS=169.254.13.37,192.168.1.50
DONGLE_IPS = [ip.strip() for ip in
              os.environ.get("AIRTAME_DONGLE_IPS", "169.254.13.37").split(",") if ip.strip()]
BUFFER_CTRL = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "airtame-buffer")

def sh(args, timeout=20):
    return subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)

def make_icon(color="#19b2a6"):
    pm = QPixmap(64, 64); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color)); pen.setWidth(8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    for cy in (24, 44):
        path = QPainterPath(QPointF(7, cy)); x = 7.0; seg = 16.5; up = True
        for _ in range(3):
            path.quadTo(QPointF(x + seg/2, cy - 13 if up else cy + 13), QPointF(x + seg, cy))
            x += seg; up = not up
        p.drawPath(path)
    p.end(); return QIcon(pm)

# ---- stavové dotazy ----
def app_alive():
    try:
        import urllib.request
        urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=3).read()
        return True
    except Exception:
        return False

def stream_established():
    try:
        out = subprocess.run(["ss", "-tnH", "state", "established"],
                             capture_output=True, text=True, timeout=5).stdout
        return ":8002" in out
    except Exception:
        return True   # při chybě radši nehlásit problém

def dongle_reachable():
    for ip in DONGLE_IPS:
        if sh(["ping", "-c", "1", "-W", "1", ip], timeout=4).returncode == 0:
            return True
    return False

class Tray:
    def __init__(self, app):
        self.app = app
        self.mirror = None
        self.starting = False
        self.buffer = 0.0
        self.audio = os.path.exists(AUDIO_ON)   # modul je zapnutý, pokud existuje bez .disabled
        self.sharing_intended = False
        self.bad = 0
        self.icon = make_icon()
        self.tray = QSystemTrayIcon(self.icon)
        self._build_buffer_window()
        self.menu = QMenu(); self._build_menu(); self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_activated)
        self.tray.show()
        self.t1 = QTimer(); self.t1.timeout.connect(self.refresh); self.t1.start(1500)
        self.t2 = QTimer(); self.t2.timeout.connect(self.watchdog); self.t2.start(5000)
        self.refresh()

    def _build_menu(self):
        m = self.menu
        # Stav se ukazuje v bublině u ikony (setToolTip), ne jako řádek v menu –
        # menu je tak kratší a na Waylandu se nic neořízne za panelem.
        self.act_status = QAction("Stav: neaktivní"); self.act_status.setEnabled(False)
        self.act_share = QAction("📺  Sdílet / změnit zdroj…"); self.act_share.triggered.connect(self.share)
        m.addAction(self.act_share)
        self.act_delay = QAction("🎚  Zpoždění videa…")
        self.act_delay.triggered.connect(self.open_buffer_dialog)
        m.addAction(self.act_delay)
        self.act_audio = QAction("Zvuk do projektoru", checkable=True)
        self.act_audio.setChecked(self.audio); self.act_audio.triggered.connect(self.toggle_audio)
        m.addAction(self.act_audio); m.addSeparator()
        self.act_stop = QAction("⏸  Zastavit sdílení (Airtame nechat běžet)")
        self.act_stop.triggered.connect(self.stop_sharing)
        m.addAction(self.act_stop)
        # POZOR: musí být self.act_quit, ne lokální proměnná – jinak ji GC uklidí
        # a položka z menu zmizí (to byla příčina „chybějícího" vypnutí).
        self.act_quit = QAction("⏻  Vypnout Airtame")
        self.act_quit.triggered.connect(self.quit)
        m.addAction(self.act_quit)

    def on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.menu.popup(self.tray.geometry().center())

    # ---- sdílení ----
    def share(self):
        if self.starting: return
        self.starting = True; self.act_status.setText("Stav: spouštím…")
        threading.Thread(target=self._share_worker, daemon=True).start()

    def _share_worker(self):
        try:
            sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
            self._start_mirror()
            self.sharing_intended = True; self.bad = 0
        finally:
            self.starting = False

    def _buf_text(self, s):
        if s <= 0:
            return "Zpoždění videa: 0 s — rychlá odezva"
        return f"Zpoždění videa: {s:.1f} s — plynulé / sync se zvukem"

    def _build_buffer_window(self):
        self.buf_win = QWidget()
        self.buf_win.setWindowTitle("Airtame – zpoždění videa")
        self.buf_win.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self.buf_win); lay.setContentsMargins(16, 14, 16, 14)
        self.buf_label = QLabel(self._buf_text(self.buffer))
        self.buf_slider = QSlider(Qt.Orientation.Horizontal)
        self.buf_slider.setMinimum(0); self.buf_slider.setMaximum(20)   # 0–10 s po 0,5 s
        self.buf_slider.setPageStep(1)
        self.buf_slider.setTickPosition(QSlider.TickPosition.TicksBelow); self.buf_slider.setTickInterval(2)
        self.buf_slider.setValue(int(self.buffer * 2)); self.buf_slider.setMinimumWidth(320)
        hint = QLabel("0 = rychlá odezva · vyšší = plynulé video / sladění se zvukem na Sonos.\n"
                      "Mění se plynule za běhu (krátké bliknutí při přestavbě).")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        self.buf_timer = QTimer(); self.buf_timer.setSingleShot(True)
        self.buf_timer.timeout.connect(lambda: self.set_buffer(self.buf_slider.value() / 2))
        self.buf_slider.valueChanged.connect(self._on_buf_change)
        lay.addWidget(self.buf_label); lay.addWidget(self.buf_slider); lay.addWidget(hint)
        self.buf_win.resize(400, 130)

    def open_buffer_dialog(self):
        self.buf_slider.blockSignals(True)
        self.buf_slider.setValue(int(self.buffer * 2))
        self.buf_slider.blockSignals(False)
        self.buf_label.setText(self._buf_text(self.buffer))
        self.buf_win.show(); self.buf_win.raise_(); self.buf_win.activateWindow()

    def _on_buf_change(self, v):
        self.buf_label.setText(self._buf_text(v / 2))
        self.buf_timer.start(400)   # použít až 400 ms po posledním pohnutí

    def set_buffer(self, sec):
        self.buffer = sec
        self._write_ctrl(sec)
        # změna za běhu přes SIGUSR1 (bez restartu procesu → bez znovuptaní portálu)
        if self.mirror and self.mirror.poll() is None:
            try: os.kill(self.mirror.pid, signal.SIGUSR1)
            except Exception: pass

    def _write_ctrl(self, sec):
        try:
            with open(BUFFER_CTRL, "w") as f: f.write(str(sec))
        except Exception: pass

    def _start_mirror(self):
        self._kill_mirror()
        self._write_ctrl(self.buffer)
        env = {**os.environ, "TARGET_DISPLAY": ":22", "OUT_W": W, "OUT_H": H,
               "BUFFER": str(self.buffer), "BUFFER_CTRL": BUFFER_CTRL}
        self.mirror = subprocess.Popen(["python3", "-I", os.path.join(HERE, "zrcadlit-plochu.py")], env=env)

    def _kill_mirror(self):
        if self.mirror and self.mirror.poll() is None:
            self.mirror.terminate()
            try: self.mirror.wait(3)
            except Exception: self.mirror.kill()
        self.mirror = None
        sh(["pkill", "-f", "zrcadlit-plochu.py"])

    # ---- zvuk ----
    def toggle_audio(self):
        want = self.act_audio.isChecked()
        threading.Thread(target=self._audio_worker, args=(want,), daemon=True).start()

    def _audio_worker(self, want):
        if self.starting: return
        self.starting = True
        try:
            self._set_audio_module(want)
            # restart Airtame, aby se změna projevila (mirror necháme)
            sh(["pkill", "-f", "airtame-420/airtame-application"]); time.sleep(1)
            sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
            if want:
                # pojistka: jestli audio modul shodil appku, vrať se k "bez zvuku"
                time.sleep(5)
                if not app_alive():
                    self._set_audio_module(False)
                    sh(["pkill", "-f", "airtame-420/airtame-application"]); time.sleep(1)
                    sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
                    self.audio = False
                    self.act_audio.setChecked(False)
                    self.tray.showMessage("Airtame", "Zvuk nelze zapnout – modul shazuje appku. Vráceno na bez zvuku.",
                                          self.icon, 6000)
                    return
            self.audio = want
            # po restartu appky obnov sdílení (reconnect + mirror stále běží)
            if self.sharing_intended:
                self._start_mirror()
        finally:
            self.starting = False

    def _set_audio_module(self, enable):
        try:
            if enable and os.path.exists(AUDIO_OFF) and not os.path.exists(AUDIO_ON):
                os.rename(AUDIO_OFF, AUDIO_ON)
            elif not enable and os.path.exists(AUDIO_ON):
                os.rename(AUDIO_ON, AUDIO_OFF)
        except Exception:
            pass

    # ---- hlídač zombie streamu ----
    def watchdog(self):
        if self.starting or not self.sharing_intended: return
        if stream_established():
            self.bad = 0; return
        self.bad += 1
        if self.bad < 2: return          # hystereze: 2× po sobě (~10 s)
        self.bad = 0
        if not dongle_reachable():
            self.act_status.setText("Stav: dongle nedostupný…"); return
        threading.Thread(target=self._reconnect_worker, daemon=True).start()

    def _reconnect_worker(self):
        if self.starting: return
        self.starting = True
        try:
            # restart Airtame + reconnect (mirror běží dál, znovu se nasdílí :22)
            sh(["pkill", "-f", "airtame-420/airtame-application"]); time.sleep(1)
            sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
            if self.mirror is None or self.mirror.poll() is not None:
                self._start_mirror()
        finally:
            self.starting = False

    # ---- stop / konec ----
    def stop_sharing(self):
        # jen zastavit zrcadlení; Airtame zůstane připojený (lze rychle zase Sdílet)
        self.sharing_intended = False
        self._kill_mirror()
        self.act_status.setText("Stav: sdílení zastaveno (Airtame běží)")
        self.tray.showMessage("Airtame", "Sdílení zastaveno. Airtame zůstává připojený.",
                              self.icon, 4000)

    def stop_all(self):
        # vypnout celý řetězec: zrcadlení + Airtame appka + Xvfb
        self.sharing_intended = False
        self._kill_mirror()
        sh(["bash", os.path.join(HERE, "stop.sh")], timeout=30)
        self.act_status.setText("Stav: vypnuto")

    def quit(self):
        self.stop_all()
        self.tray.setVisible(False)
        self.tray.hide()
        self.app.quit()

    # ---- stav ----
    def refresh(self):
        self.act_share.setEnabled(not self.starting)
        self.act_delay.setText(f"🎚  Zpoždění videa… ({self.buffer:.1f} s)")
        if self.starting:
            self.act_status.setText("Stav: pracuji…"); self.tray.setToolTip("Airtame – pracuji…"); return
        airtame = subprocess.run(["pgrep", "-f", "airtame-420/airtame-application"],
                                 capture_output=True).returncode == 0
        mirroring = self.mirror is not None and self.mirror.poll() is None
        mode = f"buffer {self.buffer:.1f} s" if self.buffer else "rychlá odezva"
        au = "zvuk ON" if self.audio else "bez zvuku"
        if mirroring and self.sharing_intended:
            live = stream_established()
            s = f"Stav: {'SDÍLÍ' if live else 'obnovuji spojení…'} ({mode}, {au})"
        elif airtame:
            s = f"Stav: připojeno, nesdílí ({au})"
        else:
            s = "Stav: neaktivní"
        self.act_status.setText(s); self.tray.setToolTip("Airtame – " + s)

def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        print("Systémový tray není dostupný."); sys.exit(1)
    Tray(app); sys.exit(app.exec())

if __name__ == "__main__":
    main()
