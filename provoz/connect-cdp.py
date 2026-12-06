#!/usr/bin/env python3
"""
Najde v běžící Airtame 4.2.0 appce (přes její --remote-debugging-port) tlačítko
"Share screen" a klikne na něj. Bez potřeby vidět okno (funguje i na Xvfb).

Použití:
  PORT=9222 python3 connect-cdp.py            # počká na tlačítko a klikne
  PORT=9222 DRY=1 python3 connect-cdp.py       # jen vypíše, co vidí (neklikne)
  PORT=9222 DEVICE="Airtame" python3 connect-cdp.py  # vybere konkrétní zařízení
"""
import os, sys, json, time, socket, base64, struct, urllib.request

PORT = os.environ.get("PORT", "9222")
DRY = os.environ.get("DRY", "")
DEVICE = os.environ.get("DEVICE", "")        # substring názvu zařízení; prázdné = první
TIMEOUT = int(os.environ.get("TIMEOUT", "40"))

def targets():
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=5))

def pick_main(ts):
    # hlavní okno appky (ne "Notification")
    cand = [t for t in ts if t.get("type") == "page" and "app.as" in t.get("url", "")]
    for t in cand:
        if "notification" not in t.get("title", "").lower():
            return t
    return cand[0] if cand else None

class WS:
    def __init__(self, url):
        hostport, path = url[5:].split("/", 1)
        host, port = hostport.split(":")
        self.s = socket.create_connection((host, int(port)), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}:{port}\r\n"
                        "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.rest = buf.split(b"\r\n\r\n", 1)[1]
    def send(self, obj):
        p = json.dumps(obj).encode(); m = os.urandom(4)
        h = bytearray([0x81])
        n = len(p)
        if n < 126: h.append(0x80 | n)
        elif n < 65536: h.append(0x80 | 126); h += struct.pack(">H", n)
        else: h.append(0x80 | 127); h += struct.pack(">Q", n)
        h += m
        self.s.sendall(bytes(h) + bytes(b ^ m[i % 4] for i, b in enumerate(p)))
    def _rd(self, n):
        b = self.rest[:n]; self.rest = self.rest[n:]
        while len(b) < n:
            c = self.s.recv(65536)
            if not c: raise RuntimeError("closed")
            need = n - len(b); b += c[:need]; self.rest = c[need:]
        return b
    def recv(self):
        b0, b1 = self._rd(2); ln = b1 & 0x7f
        if ln == 126: ln = struct.unpack(">H", self._rd(2))[0]
        elif ln == 127: ln = struct.unpack(">Q", self._rd(8))[0]
        return self._rd(ln).decode(errors="replace")
    def ev(self, expr, mid=1, timeout=15):
        self.send({"id": mid, "method": "Runtime.evaluate",
                   "params": {"expression": expr, "returnByValue": True, "awaitPromise": True}})
        end = time.time() + timeout
        while time.time() < end:
            m = json.loads(self.recv())
            if m.get("id") == mid:
                return m.get("result", {}).get("result", {}).get("value")
        raise TimeoutError

# JS: zjisti stav – jestli už appka sdílí, a jestli je tam tlačítko "Share".
JS_STATE = r"""
(() => {
  const txt = (document.body.innerText||'').toLowerCase();
  const btns = [...document.querySelectorAll('button')].map(b => (b.textContent||'').trim()).filter(Boolean);
  const sharing = /sharing screen|stop sharing/.test(txt);
  const hasShare = btns.some(b => /share/i.test(b));
  return JSON.stringify({sharing, hasShare, btns});
})()
"""
def js_click(device):
    dev = json.dumps(device)
    return r"""
(() => {
  const want = %s.toLowerCase();
  const btns = [...document.querySelectorAll('button')];
  // tlačítko s textem obsahujícím "share"
  let share = btns.filter(b => /share/i.test(b.textContent||''));
  if (want) {
    // vyber to blízko řádku se zařízením
    share = share.filter(b => {
      const row = b.closest('li,div,tr,section') || b.parentElement;
      return row && (row.textContent||'').toLowerCase().includes(want);
    }).concat(share);
  }
  if (share.length) { share[0].click(); return 'clicked:'+(share[0].textContent||'').trim(); }
  return 'no-share-button';
})()
""" % dev

def main():
    end = time.time() + TIMEOUT
    tgt = None
    while time.time() < end and not tgt:
        try: tgt = pick_main(targets())
        except Exception: pass
        if not tgt: time.sleep(1)
    if not tgt:
        print("CDP: hlavní okno appky nenalezeno"); sys.exit(2)
    ws = WS(tgt["webSocketDebuggerUrl"])
    ws.send({"id": 99, "method": "Runtime.enable"});
    try: ws.recv()
    except Exception: pass
    import json as _json
    mid = 2
    found = False
    while time.time() < end:
        try:
            st = _json.loads(ws.ev(JS_STATE, mid=mid)); mid += 1
            if st.get("sharing"):
                print("Už se sdílí – nic nedělám."); return
            if st.get("hasShare"):
                found = True
                break
            print("čekám na zařízení… tlačítka:", st.get("btns"))
        except Exception as e:
            print("…", e)
        time.sleep(1.2)
    if not found:
        # exit 3 = the app runs but sees no dongle (backend-start.sh / the tray report it)
        print("Dongle nenalezen: je zapnutý a ve stejné síti jako počítač?"
              if os.environ.get("LANG", "").startswith("cs") else
              "Dongle not found: is it on and on the same network as this computer?")
        sys.exit(3)
    if DRY:
        print("DRY: neklikám."); return
    res = ws.ev(js_click(DEVICE), mid=mid)
    print("výsledek:", res)

if __name__ == "__main__":
    main()
