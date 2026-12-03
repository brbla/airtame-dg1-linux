#!/usr/bin/env python3
"""Run a shell command on the Airtame over /dev/ttyACM1 and print its output."""
import os, sys, termios, time, select, uuid

dev = "/dev/ttyACM1"
cmd = " ".join(sys.argv[1:])
timeout = float(os.environ.get("T", "15"))

fd = os.open(dev, os.O_RDWR | os.O_NOCTTY)
attrs = termios.tcgetattr(fd)
attrs[0] = 0; attrs[1] = 0; attrs[3] = 0  # raw: no iflag/oflag/lflag
attrs[2] |= termios.CLOCAL | termios.CREAD
termios.tcsetattr(fd, termios.TCSANOW, attrs)
termios.tcflush(fd, termios.TCIOFLUSH)

tag = uuid.uuid4().hex[:8]
# Disable colours/echo noise, run command, print end marker.
line = f"export TERM=dumb PS1='' ; stty -echo 2>/dev/null; echo B{tag}; {cmd} 2>&1; echo E{tag}\n"
os.write(fd, line.encode())

buf = b""
end = time.time() + timeout
while time.time() < end:
    r, _, _ = select.select([fd], [], [], 0.2)
    if r:
        buf += os.read(fd, 65536)
        if f"E{tag}".encode() in buf.split(f"echo E{tag}".encode())[-1]:
            break
text = buf.decode(errors="replace").replace("\r", "")
start = text.rfind(f"\nB{tag}\n")
stop = text.rfind(f"E{tag}")
if start != -1 and stop != -1:
    print(text[start + len(tag) + 3:stop].rstrip())
else:
    print("[incomplete]\n" + text)
