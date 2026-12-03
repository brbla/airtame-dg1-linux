#!/usr/bin/env python3
"""
Úplně skryje kurzor myši na X displeji (výchozí :22) tak, aby zmizel i z obrazu,
který Airtame zachytává (XShm + XFixesGetCursorImage).

Jak: nastaví PRŮHLEDNÝ kurzor (XDefineCursor) na kořenové okno i na okno pod
ukazatelem (ximagesink), odsune ukazatel do rohu a v cyklu to obnovuje (aby to
platilo i po restartu zrcadlení, kdy vznikne nové okno). Musí zůstat běžet.

Použití:  DISP=:22 python3 skryj-kurzor.py
"""
import os, sys, time, ctypes, ctypes.util, subprocess

DISP = os.environ.get("DISP", ":22")

class XColor(ctypes.Structure):
    _fields_ = [("pixel", ctypes.c_ulong),
                ("red", ctypes.c_ushort), ("green", ctypes.c_ushort), ("blue", ctypes.c_ushort),
                ("flags", ctypes.c_byte), ("pad", ctypes.c_byte)]

x = ctypes.CDLL(ctypes.util.find_library("X11"))
x.XOpenDisplay.restype = ctypes.c_void_p; x.XOpenDisplay.argtypes = [ctypes.c_char_p]
x.XDefaultRootWindow.restype = ctypes.c_ulong; x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x.XCreateBitmapFromData.restype = ctypes.c_ulong
x.XCreateBitmapFromData.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint]
x.XCreatePixmapCursor.restype = ctypes.c_ulong
x.XCreatePixmapCursor.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
                                  ctypes.POINTER(XColor), ctypes.POINTER(XColor), ctypes.c_uint, ctypes.c_uint]
x.XDefineCursor.restype = ctypes.c_int
x.XDefineCursor.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
x.XFlush.argtypes = [ctypes.c_void_p]

d = x.XOpenDisplay(DISP.encode())
if not d:
    print(f"Nelze otevřít displej {DISP}"); sys.exit(1)
root = x.XDefaultRootWindow(d)
# průhledný kurzor (prázdná 1x1 bitmapa)
pm = x.XCreateBitmapFromData(d, root, ctypes.create_string_buffer(b"\x00" * 8, 8), 1, 1)
col = XColor()
cur = x.XCreatePixmapCursor(d, pm, pm, ctypes.byref(col), ctypes.byref(col), 0, 0)

def pointer_window():
    try:
        out = subprocess.run(["xdotool", "getmouselocation", "--shell"],
                             env={"DISPLAY": DISP}, capture_output=True, text=True, timeout=3).stdout
        for l in out.splitlines():
            if l.startswith("WINDOW="):
                return int(l.split("=")[1])
    except Exception:
        pass
    return 0

# odsun do rohu (jednou)
subprocess.run(["xdotool", "mousemove", "99999", "99999"], env={"DISPLAY": DISP},
               stderr=subprocess.DEVNULL)
x.XDefineCursor(d, root, cur); x.XFlush(d)
print(f"Kurzor na {DISP} skryt (průhledný). Držím skrytý.", flush=True)

while True:
    x.XDefineCursor(d, root, cur)
    w = pointer_window()
    if w:
        x.XDefineCursor(d, w, cur)
    x.XFlush(d)
    time.sleep(2)
