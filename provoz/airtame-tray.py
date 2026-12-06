#!/usr/bin/env python3
"""
Tray icon (PyQt6) to control streaming to an Airtame DG1.
Icon = two stacked tildes (~), like the Airtame logo.

Language: auto by system locale (LC_ALL/LC_MESSAGES/LANG). Czech for cs*, English otherwise.
Jazyk: automaticky podle locale systému. Čeština pro cs*, jinak angličtina.

Features / Funkce:
  • Share / change source   – start backend and mirroring (dialog: window/screen)
  • Video delay slider       – smooth playback / sync with Sonos audio
  • Audio to projector (on/off) – toggles Airtame audio module (with crash guard)
  • Stream watchdog          – auto-reconnect when the dongle link drops (zombie)
  • Stop sharing / Turn off
"""
import os, sys, signal, subprocess, threading, time, locale, shutil
try:
    from PyQt6.QtWidgets import (QApplication, QSystemTrayIcon, QMenu, QSlider, QWidget,
                                 QVBoxLayout, QLabel, QWidgetAction)
    from PyQt6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath, QAction
    from PyQt6.QtCore import Qt, QTimer, QPointF
except ImportError:
    # started from the menu there is no terminal: say it in a desktop notification
    cs = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").startswith("cs")
    msg = ("Chybí PyQt6 (balíček python-pyqt6). Spusť provoz/instalace.sh." if cs else
           "PyQt6 is missing (package python-pyqt6). Run provoz/instalace.sh.")
    print(msg, file=sys.stderr)
    try:
        subprocess.run(["notify-send", "-a", "Airtame", "Airtame", msg], timeout=5)
    except Exception:
        pass
    sys.exit(1)

# ---- localization / lokalizace ----
def _detect_lang():
    v = os.environ.get("AIRTAME_LANG", "")
    if not v:
        for env in ("LC_ALL", "LC_MESSAGES", "LANG"):
            v = os.environ.get(env, "")
            if v:
                break
    if not v:
        try:
            v = locale.getlocale()[0] or ""
        except Exception:
            v = ""
    return "cs" if v.lower().startswith("cs") else "en"

LANG = _detect_lang()

TR = {
    "menu_share":   {"cs": "📺  Sdílet / změnit zdroj…",            "en": "📺  Share / change source…"},
    "menu_delay":   {"cs": "🎚  Zpoždění videa… ({v:.1f} s)",       "en": "🎚  Video delay… ({v:.1f} s)"},
    "menu_audio":   {"cs": "Zvuk do projektoru",                    "en": "Audio to projector"},
    "menu_stop":    {"cs": "⏸  Zastavit sdílení (Airtame nechat běžet)", "en": "⏸  Stop sharing (keep Airtame running)"},
    "menu_quit":    {"cs": "⏻  Vypnout Airtame",                    "en": "⏻  Turn off Airtame"},

    "st_inactive":  {"cs": "Stav: neaktivní",                       "en": "Status: inactive"},
    "st_starting":  {"cs": "Stav: spouštím…",                       "en": "Status: starting…"},
    "st_working":   {"cs": "Stav: pracuji…",                        "en": "Status: working…"},
    "tip_working":  {"cs": "Airtame – pracuji…",                    "en": "Airtame – working…"},
    "st_dongle":    {"cs": "Stav: dongle nedostupný…",              "en": "Status: dongle unreachable…"},
    "st_stopped":   {"cs": "Stav: sdílení zastaveno (Airtame běží)","en": "Status: sharing stopped (Airtame running)"},
    "st_off":       {"cs": "Stav: vypnuto",                         "en": "Status: off"},
    "st_share_fmt": {"cs": "Stav: {s} ({mode}, {au})",              "en": "Status: {s} ({mode}, {au})"},
    "st_conn_fmt":  {"cs": "Stav: připojeno, nesdílí ({au})",       "en": "Status: connected, not sharing ({au})"},
    "live_sharing": {"cs": "SDÍLÍ",                                 "en": "SHARING"},
    "live_reconn":  {"cs": "obnovuji spojení…",                     "en": "reconnecting…"},
    "mode_buffer":  {"cs": "buffer {v:.1f} s",                      "en": "buffer {v:.1f} s"},
    "mode_fast":    {"cs": "rychlá odezva",                         "en": "fast response"},
    "au_on":        {"cs": "zvuk ON",                               "en": "audio ON"},
    "au_off":       {"cs": "bez zvuku",                             "en": "no audio"},
    "tip_prefix":   {"cs": "Airtame – ",                            "en": "Airtame – "},

    "buf_title":    {"cs": "Airtame – zpoždění videa",              "en": "Airtame – video delay"},
    "buf_text0":    {"cs": "Zpoždění videa: 0 s — rychlá odezva",   "en": "Video delay: 0 s — fast response"},
    "buf_text_fmt": {"cs": "Zpoždění videa: {s:.1f} s — plynulé / sync se zvukem",
                     "en": "Video delay: {s:.1f} s — smooth / A/V sync"},
    "buf_hint":     {"cs": "0 = rychlá odezva · vyšší = plynulé video / sladění se zvukem na Sonos.\n"
                           "Mění se plynule za běhu (krátké bliknutí při přestavbě).",
                     "en": "0 = fast response · higher = smoother video / sync with Sonos audio.\n"
                           "Changes live (brief flicker while rebuilding)."},

    "notif_audio_fail": {"cs": "Zvuk nelze zapnout – modul shazuje appku. Vráceno na bez zvuku.",
                         "en": "Audio can't be enabled – the module crashes the app. Reverted to no audio."},
    "notif_stopped":    {"cs": "Sdílení zastaveno. Airtame zůstává připojený.",
                         "en": "Sharing stopped. Airtame stays connected."},

    "no_tray":      {"cs": "Systémový tray není dostupný.",         "en": "System tray is not available."},

    "menu_fix":     {"cs": "⚠  Chybí: {what} – opravit…",          "en": "⚠  Missing: {what} – fix…"},
    "notif_missing":{"cs": "Chybí: {what}. Klikni v nabídce na „opravit“ (spustí instalaci).",
                     "en": "Missing: {what}. Click “fix” in the menu (runs the installer)."},
    "notif_backend":{"cs": "Airtame se nespustil: {msg}",           "en": "Airtame did not start: {msg}"},
    "notif_mirror": {"cs": "Zrcadlení obrazovky se nespustilo: {msg}",
                     "en": "Screen mirroring did not start: {msg}"},
    "notif_noterm": {"cs": "Nenašel jsem terminál. Spusť sám: {cmd}",
                     "en": "No terminal found. Run it yourself: {cmd}"},
}

def tr(key, **fmt):
    d = TR.get(key, {})
    s = d.get(LANG) or d.get("en") or key
    return s.format(**fmt) if fmt else s

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.environ.get("RES", "1280x720")
W, H = RES.split("x")
APP_DIR = os.path.expanduser("~/.local/share/airtame-420")
AUDIO_ON = os.path.join(APP_DIR, "resources/build/native/out/lib/airtame-modules/libaudio_capture_rtaudio.so")
AUDIO_OFF = AUDIO_ON + ".disabled"
def _load_local_env():
    # optional local file outside git (e.g. your dongle IP) – see .env.local.example
    p = os.path.join(HERE, ".env.local")
    if os.path.exists(p):
        for ln in open(p):
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
_load_local_env()
# Dongle IPs for the link watchdog (comma-separated). Default = USB link-local.
# Add your WiFi IP in provoz/.env.local: AIRTAME_DONGLE_IPS=169.254.13.37,192.168.1.50
DONGLE_IPS = [ip.strip() for ip in
              os.environ.get("AIRTAME_DONGLE_IPS", "169.254.13.37").split(",") if ip.strip()]
BUFFER_CTRL = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "airtame-buffer")

MIRROR_LOG = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "airtame-zrcadleni.log")
INSTALLER = os.path.join(HERE, "instalace.sh")
sys.path.insert(0, HERE)
import kontrola  # noqa: E402  (what is missing + which package fixes it)

def last_line(text):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else "?"

def open_in_terminal(cmd):
    """Run cmd in a terminal window that stays open at the end. False = no terminal."""
    inner = f"{cmd}; echo; read -rp '{'Enter = zavřít' if LANG == 'cs' else 'Enter = close'} ' _"
    for term, args in (("konsole", ["-e"]), ("gnome-terminal", ["--"]), ("kgx", ["--"]),
                       ("kitty", []), ("alacritty", ["-e"]), ("foot", []), ("wezterm", ["start", "--"]),
                       ("xfce4-terminal", ["-x"]), ("xterm", ["-e"])):
        if shutil.which(term):
            subprocess.Popen([term, *args, "bash", "-c", inner], start_new_session=True)
            return True
    return False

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

# ---- state queries ----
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
        return True   # on error, don't falsely report a problem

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
        self.audio = os.path.exists(AUDIO_ON)   # module is enabled if it exists without .disabled
        self.sharing_intended = False
        self.bad = 0
        self.problems = []          # kontrola.Missing that stop streaming
        self.pending_msg = None     # notification from a worker thread, shown by refresh()
        self.icon = make_icon()
        self.tray = QSystemTrayIcon(self.icon)
        self._build_buffer_window()
        self.menu = QMenu(); self._build_menu(); self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_activated)
        self.tray.show()
        self.t1 = QTimer(); self.t1.timeout.connect(self.refresh); self.t1.start(1500)
        self.t2 = QTimer(); self.t2.timeout.connect(self.watchdog); self.t2.start(5000)
        threading.Thread(target=self._check_worker, daemon=True).start()
        self.refresh()

    # ---- what is missing ----
    def _check_worker(self, notify=True):
        try:
            self.problems = [m for m in kontrola.check() if m.required]
        except Exception:
            self.problems = []
        if self.problems and notify:
            self.pending_msg = tr("notif_missing", what=self._problem_text())

    def _problem_text(self):
        return "; ".join(m.what for m in self.problems)

    def fix(self):
        if not open_in_terminal(f"bash {INSTALLER!r}"):
            self.tray.showMessage("Airtame", tr("notif_noterm", cmd=INSTALLER), self.icon, 10000)
            return
        # check again once the installer had time to finish
        QTimer.singleShot(60000, lambda: threading.Thread(
            target=self._check_worker, args=(False,), daemon=True).start())

    def _build_menu(self):
        m = self.menu
        # Status is shown in the icon tooltip (setToolTip), not as a menu row –
        # keeps the menu short so nothing gets clipped behind the panel on Wayland.
        self.act_status = QAction(tr("st_inactive")); self.act_status.setEnabled(False)
        self.act_fix = QAction(""); self.act_fix.triggered.connect(self.fix)
        self.act_fix.setVisible(False)
        m.addAction(self.act_fix)
        self.act_share = QAction(tr("menu_share")); self.act_share.triggered.connect(self.share)
        m.addAction(self.act_share)
        self.act_delay = QAction(tr("menu_delay", v=self.buffer))
        self.act_delay.triggered.connect(self.open_buffer_dialog)
        m.addAction(self.act_delay)
        self.act_audio = QAction(tr("menu_audio"), checkable=True)
        self.act_audio.setChecked(self.audio); self.act_audio.triggered.connect(self.toggle_audio)
        m.addAction(self.act_audio); m.addSeparator()
        self.act_stop = QAction(tr("menu_stop"))
        self.act_stop.triggered.connect(self.stop_sharing)
        m.addAction(self.act_stop)
        # NOTE: must be self.act_quit, not a local variable – otherwise GC collects it
        # and the item disappears from the menu (this caused the "missing" turn-off).
        self.act_quit = QAction(tr("menu_quit"))
        self.act_quit.triggered.connect(self.quit)
        m.addAction(self.act_quit)

    def on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.menu.popup(self.tray.geometry().center())

    # ---- sharing ----
    def share(self):
        if self.starting: return
        if self.problems:
            self.tray.showMessage("Airtame", tr("notif_missing", what=self._problem_text()), self.icon, 10000)
            self._check_worker(notify=False)     # maybe fixed meanwhile: next click will tell
            return
        self.starting = True; self.act_status.setText(tr("st_starting"))
        threading.Thread(target=self._share_worker, daemon=True).start()

    def _share_worker(self):
        try:
            r = subprocess.run(["bash", os.path.join(HERE, "backend-start.sh")],
                               capture_output=True, text=True, timeout=90)
            if r.returncode != 0:
                self.pending_msg = tr("notif_backend", msg=last_line(r.stdout + r.stderr))
                return
            self._start_mirror()
            self.sharing_intended = True; self.bad = 0
            time.sleep(6)   # the portal dialog is up by now, or the mirror failed
            if self.mirror is not None and self.mirror.poll() not in (None, 0):
                try:
                    self.pending_msg = tr("notif_mirror", msg=last_line(open(MIRROR_LOG).read()))
                except OSError:
                    self.pending_msg = tr("notif_mirror", msg="?")
                self.sharing_intended = False
        finally:
            self.starting = False

    def _buf_text(self, s):
        if s <= 0:
            return tr("buf_text0")
        return tr("buf_text_fmt", s=s)

    def _build_buffer_window(self):
        self.buf_win = QWidget()
        self.buf_win.setWindowTitle(tr("buf_title"))
        self.buf_win.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self.buf_win); lay.setContentsMargins(16, 14, 16, 14)
        self.buf_label = QLabel(self._buf_text(self.buffer))
        self.buf_slider = QSlider(Qt.Orientation.Horizontal)
        self.buf_slider.setMinimum(0); self.buf_slider.setMaximum(20)   # 0–10 s in 0.5 steps
        self.buf_slider.setPageStep(1)
        self.buf_slider.setTickPosition(QSlider.TickPosition.TicksBelow); self.buf_slider.setTickInterval(2)
        self.buf_slider.setValue(int(self.buffer * 2)); self.buf_slider.setMinimumWidth(320)
        hint = QLabel(tr("buf_hint"))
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
        self.buf_timer.start(400)   # apply 400 ms after the last move

    def set_buffer(self, sec):
        self.buffer = sec
        self._write_ctrl(sec)
        # live change via SIGUSR1 (no process restart → no portal re-prompt)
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
        log = open(MIRROR_LOG, "w")
        self.mirror = subprocess.Popen(["python3", "-I", os.path.join(HERE, "zrcadlit-plochu.py")], env=env,
                                       stdout=log, stderr=subprocess.STDOUT)
        log.close()

    def _kill_mirror(self):
        if self.mirror and self.mirror.poll() is None:
            self.mirror.terminate()
            try: self.mirror.wait(3)
            except Exception: self.mirror.kill()
        self.mirror = None
        sh(["pkill", "-f", "zrcadlit-plochu.py"])

    # ---- audio ----
    def toggle_audio(self):
        want = self.act_audio.isChecked()
        threading.Thread(target=self._audio_worker, args=(want,), daemon=True).start()

    def _audio_worker(self, want):
        if self.starting: return
        self.starting = True
        try:
            self._set_audio_module(want)
            # restart Airtame so the change takes effect (keep the mirror)
            sh(["pkill", "-f", "airtame-420/airtame-application"]); time.sleep(1)
            sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
            if want:
                # guard: if the audio module crashed the app, fall back to "no audio"
                time.sleep(5)
                if not app_alive():
                    self._set_audio_module(False)
                    sh(["pkill", "-f", "airtame-420/airtame-application"]); time.sleep(1)
                    sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
                    self.audio = False
                    self.act_audio.setChecked(False)
                    self.tray.showMessage("Airtame", tr("notif_audio_fail"), self.icon, 6000)
                    return
            self.audio = want
            # after the app restart, resume sharing (reconnect + mirror still running)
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

    # ---- zombie-stream watchdog ----
    def watchdog(self):
        if self.starting or not self.sharing_intended: return
        if stream_established():
            self.bad = 0; return
        self.bad += 1
        if self.bad < 2: return          # hysteresis: 2 in a row (~10 s)
        self.bad = 0
        if not dongle_reachable():
            self.act_status.setText(tr("st_dongle")); return
        threading.Thread(target=self._reconnect_worker, daemon=True).start()

    def _reconnect_worker(self):
        if self.starting: return
        self.starting = True
        try:
            # restart Airtame + reconnect (mirror keeps running, re-share :22)
            sh(["pkill", "-f", "airtame-420/airtame-application"]); time.sleep(1)
            sh(["bash", os.path.join(HERE, "backend-start.sh")], timeout=90)
            if self.mirror is None or self.mirror.poll() is not None:
                self._start_mirror()
        finally:
            self.starting = False

    # ---- stop / quit ----
    def stop_sharing(self):
        # only stop mirroring; Airtame stays connected (quick to Share again)
        self.sharing_intended = False
        self._kill_mirror()
        self.act_status.setText(tr("st_stopped"))
        self.tray.showMessage("Airtame", tr("notif_stopped"), self.icon, 4000)

    def stop_all(self):
        # turn off the whole chain: mirror + Airtame app + Xvfb
        self.sharing_intended = False
        self._kill_mirror()
        sh(["bash", os.path.join(HERE, "stop.sh")], timeout=30)
        self.act_status.setText(tr("st_off"))

    def quit(self):
        self.stop_all()
        self.tray.setVisible(False)
        self.tray.hide()
        self.app.quit()

    # ---- status ----
    def refresh(self):
        if self.pending_msg:
            msg, self.pending_msg = self.pending_msg, None
            self.tray.showMessage("Airtame", msg, self.icon, 10000)
        self.act_fix.setVisible(bool(self.problems))
        if self.problems:
            self.act_fix.setText(tr("menu_fix", what=self._problem_text()))
        self.act_share.setEnabled(not self.starting)
        self.act_delay.setText(tr("menu_delay", v=self.buffer))
        if self.starting:
            self.act_status.setText(tr("st_working")); self.tray.setToolTip(tr("tip_working")); return
        airtame = subprocess.run(["pgrep", "-f", "airtame-420/airtame-application"],
                                 capture_output=True).returncode == 0
        mirroring = self.mirror is not None and self.mirror.poll() is None
        mode = tr("mode_buffer", v=self.buffer) if self.buffer else tr("mode_fast")
        au = tr("au_on") if self.audio else tr("au_off")
        if mirroring and self.sharing_intended:
            live = stream_established()
            s = tr("st_share_fmt", s=(tr("live_sharing") if live else tr("live_reconn")), mode=mode, au=au)
        elif airtame:
            s = tr("st_conn_fmt", au=au)
        else:
            s = tr("st_inactive")
        self.act_status.setText(s); self.tray.setToolTip(tr("tip_prefix") + s)

def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        print(tr("no_tray")); sys.exit(1)
    Tray(app); sys.exit(app.exec())

if __name__ == "__main__":
    main()
