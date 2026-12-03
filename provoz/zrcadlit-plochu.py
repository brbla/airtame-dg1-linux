#!/usr/bin/env python3
"""
Zrcadlí Wayland obrazovku/okno (přes xdg-desktop-portal ScreenCast / PipeWire)
do X11 displeje (výchozí :22) pomocí GStreameru (pipewiresrc -> ximagesink).
Vyskočí KDE dialog pro výběr obrazovky/okna.

Navíc: detekuje změnu velikosti sdíleného okna (změna rozlišení zdroje) a
automaticky restartuje stream s čerstvým PipeWire fd, aby se nehromadila latence.
"""
import os, sys, random, string, signal
import gi
gi.require_version("Gio", "2.0")
gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst

BUS = "org.freedesktop.portal.Desktop"
OBJ = "/org/freedesktop/portal/desktop"
SC = "org.freedesktop.portal.ScreenCast"
REQ = "org.freedesktop.portal.Request"

TARGET_DISPLAY = os.environ.get("TARGET_DISPLAY", ":22")
OUT_W = int(os.environ.get("OUT_W", "1280"))
OUT_H = int(os.environ.get("OUT_H", "720"))
# Debounce restartu po resize (ms) – ať nerestartuje během tažení myší.
RESIZE_DEBOUNCE_MS = int(os.environ.get("RESIZE_DEBOUNCE_MS", "500"))
# Volitelný strop fps (šetří CPU/pásmo). Prázdné = bez stropu (nejvyšší plynulost).
FPS = os.environ.get("FPS", "").strip()
# Buffer v sekundách: 0 = rychlá odezva (nízká latence), >0 = plynulé video
# (konstantní zpoždění ~N s, vyrovná jitter; pro Sonos nastav stejný delay).
BUFFER = float(os.environ.get("BUFFER", "0") or "0")
# Soubor pro změnu bufferu za běhu: zapiš do něj sekundy a pošli SIGUSR1 →
# pipeline se přestaví BEZ znovuptaní portálu (pro ladění sync se zvukem na Sonos).
BUFFER_CTRL = os.environ.get("BUFFER_CTRL",
                             os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "airtame-buffer"))

Gst.init(None)
conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
sender = conn.get_unique_name()[1:].replace(".", "_")
loop = GLib.MainLoop()
state = {"pipeline": None, "last_wh": None, "resize_timer": 0, "node": None}

def token():
    return "at" + "".join(random.choices(string.ascii_letters + string.digits, k=8))

def call(method, params, fd_list=None):
    return conn.call_with_unix_fd_list_sync(
        BUS, OBJ, SC, method, params, None, Gio.DBusCallFlags.NONE, -1, fd_list, None)

def on_response(path, cb):
    conn.signal_subscribe(BUS, REQ, "Response", path, None,
                          Gio.DBusSignalFlags.NONE,
                          lambda c, s, p, i, sig, params: cb(*params.unpack()))

def req_path(tok):
    return f"{OBJ}/request/{sender}/{tok}"

# ---- portál handshake ----
def create_session():
    tok, stok = token(), token()
    on_response(req_path(tok), on_session_created)
    call("CreateSession", GLib.Variant("(a{sv})", ({
        "handle_token": GLib.Variant("s", tok),
        "session_handle_token": GLib.Variant("s", stok)},)))

def on_session_created(resp, results):
    if resp != 0:
        print("CreateSession chyba:", resp); loop.quit(); return
    state["session"] = results["session_handle"]
    select_sources()

def select_sources():
    tok = token()
    on_response(req_path(tok), on_sources_selected)
    call("SelectSources", GLib.Variant("(oa{sv})", (state["session"], {
        "handle_token": GLib.Variant("s", tok),
        "types": GLib.Variant("u", 1 | 2),     # 1=MONITOR, 2=WINDOW
        "multiple": GLib.Variant("b", False),
        "cursor_mode": GLib.Variant("u", 2),   # embedded
        "persist_mode": GLib.Variant("u", 0),
    })))

def on_sources_selected(resp, results):
    if resp != 0:
        print("SelectSources chyba:", resp); loop.quit(); return
    start()

def start():
    tok = token()
    on_response(req_path(tok), on_started)
    call("Start", GLib.Variant("(osa{sv})", (state["session"], "", {
        "handle_token": GLib.Variant("s", tok)})))

def on_started(resp, results):
    if resp != 0:
        print("Start chyba/zrušeno:", resp); loop.quit(); return
    state["node"] = results["streams"][0][0]
    build_pipeline()

def open_pw_fd():
    val, fdlist = call("OpenPipeWireRemote",
                       GLib.Variant("(oa{sv})", (state["session"], {})), None)
    return fdlist.get(val.unpack()[0])

# ---- GStreamer pipeline + detekce resize ----
def build_pipeline():
    old = state["pipeline"]
    if old:
        old.set_state(Gst.State.NULL)
    fd = open_pw_fd()
    rate = f"videorate ! video/x-raw,framerate={FPS}/1 ! " if FPS else ""
    if BUFFER > 0:
        # Pevné zpoždění N s: fronta drží aspoň N s dat (min-threshold-time) a sink
        # kreslí snímky hned, jak z fronty vypadnou (sync=false). Nic se nezahazuje
        # ani neblokuje → konstantní, stabilní zpoždění (pro sladění se zvukem na Sonos).
        # (ts-offset na ximagesink u živého zdroje zamrzal, proto tahle cesta.)
        buf_ns = int(BUFFER * 1e9)
        q = (f"queue max-size-buffers=0 max-size-bytes=0 "
             f"max-size-time={buf_ns + 2_000_000_000} min-threshold-time={buf_ns}")
        sinkprops = "sync=false"
    else:
        # Rychlá odezva: minimální latence, zahazuj staré snímky.
        q = "queue leaky=downstream max-size-buffers=1 max-size-time=0 max-size-bytes=0"
        sinkprops = "sync=false"
    desc = (
        f"pipewiresrc name=pwsrc fd={fd} path={state['node']} do-timestamp=true ! "
        f"{rate}"
        f"videoconvert ! videoscale ! "
        f"video/x-raw,width={OUT_W},height={OUT_H} ! "
        f"{q} ! "
        f"ximagesink display={TARGET_DISPLAY} {sinkprops}"
    )
    pipe = Gst.parse_launch(desc)
    pwsrc = pipe.get_by_name("pwsrc")
    pwsrc.get_static_pad("src").add_probe(
        Gst.PadProbeType.EVENT_DOWNSTREAM, on_src_event)
    b = pipe.get_bus(); b.add_signal_watch()
    b.connect("message::error", on_bus_error)
    pipe.set_state(Gst.State.PLAYING)
    state["pipeline"] = pipe
    print(f"Zrcadlení běží -> {TARGET_DISPLAY} (node {state['node']}, fd {fd})", flush=True)

def on_src_event(pad, info):
    ev = info.get_event()
    if ev and ev.type == Gst.EventType.CAPS:
        s = ev.parse_caps().get_structure(0)
        okw, w = s.get_int("width"); okh, h = s.get_int("height")
        if okw and okh:
            wh = (w, h)
            if state["last_wh"] and wh != state["last_wh"]:
                # zdroj změnil velikost → debounced restart
                if state["resize_timer"]:
                    GLib.source_remove(state["resize_timer"])
                state["resize_timer"] = GLib.timeout_add(RESIZE_DEBOUNCE_MS, do_restart)
            state["last_wh"] = wh
    return Gst.PadProbeReturn.OK

def do_restart():
    state["resize_timer"] = 0
    print("Detekována změna velikosti okna → restart streamu.", flush=True)
    build_pipeline()
    return False  # jednorázově

def on_bus_error(bus, msg):
    err, dbg = msg.parse_error()
    txt = str(err)
    print("GStreamer chyba:", txt, flush=True)
    if "target not found" in (dbg or "") or "target not found" in txt:
        print("Sdílené okno zřejmě zaniklo (zavřeno). Ukončuji zrcadlení.", flush=True)
        if state["pipeline"]:
            state["pipeline"].set_state(Gst.State.NULL)
        loop.quit()

def on_sigusr1():
    global BUFFER
    try:
        v = float(open(BUFFER_CTRL).read().strip())
    except Exception as e:
        print("SIGUSR1: nelze přečíst buffer:", e, flush=True); return True
    if v != BUFFER and state["pipeline"]:
        BUFFER = v
        print(f"Buffer změněn na {BUFFER:.1f} s → přestavuji pipeline.", flush=True)
        build_pipeline()
    return True  # handler ponechat

GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, on_sigusr1)

create_session()
loop.run()
print("Konec zrcadlení.")
