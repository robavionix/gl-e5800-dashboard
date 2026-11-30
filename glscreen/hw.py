"""The Mudi 7's panel and touch screen.

- Panel: /dev/fb0, 240x320, RGB565 little-endian. Pillow's "BGR;16" is exactly that layout
  (checked byte for byte), so no numpy.
- Touch: /dev/input/event0 (chsc_cap_touch), multitouch protocol B, coordinates in panel
  pixels: ABS_MT_SLOT 47, ABS_MT_POSITION_X 53, _Y 54, ABS_MT_TRACKING_ID 57 (-1 on lift).
  Found by robavionix/gl-e5800-dashboard; only slot 0 is followed, so a second finger can't
  fold into the first one's gesture.
"""

import os
import queue
import struct
import sys
import threading
import time

EVENT = struct.Struct("qqHHi")
EV_ABS = 3
SLOT, POS_X, POS_Y, TRACKING = 47, 53, 54, 57


class Panel:
    def __init__(self, path="/dev/fb0"):
        self.path = path
        self.fd = None

    def show(self, img):
        data = img.convert("BGR;16").tobytes()
        try:
            if self.fd is None:
                self.fd = os.open(self.path, os.O_RDWR)
            os.pwrite(self.fd, data, 0)
        except OSError:
            if self.fd is not None:
                os.close(self.fd)
            self.fd = None
            raise


class Touch:
    """Reads the touch screen on its own thread; `events` gets ("down"|"move", x, y, t) and
    ("up", x, y, t)."""

    def __init__(self, path="/dev/input/event0", kick=None):
        self.path = path
        self.kick = kick
        self.events = queue.Queue()
        self.error = None
        threading.Thread(target=self._run, name="touch", daemon=True).start()

    def _kick(self):
        if self.kick:
            self.kick()

    def _run(self):
        try:
            f = open(self.path, "rb", buffering=0)
        except OSError as e:
            self.error = f"touch input unavailable ({e.strerror})"
            print(f"touch: {e}", file=sys.stderr)
            return
        slot, down, x, y, moved = 0, False, None, None, False
        while True:
            data = f.read(EVENT.size)
            if not data or len(data) < EVENT.size:
                time.sleep(0.01)  # a FIFO with no writer (the lab) reads empty
                continue
            _, _, typ, code, val = EVENT.unpack(data)
            if typ == 0 and down and moved and x is not None and y is not None:
                # SYN_REPORT: one position per report, however many axes changed.
                self.events.put(("move", x, y, time.monotonic()))
                self._kick()
                moved = False
                continue
            if typ != EV_ABS:
                continue
            if code == SLOT:
                slot = val
            elif slot != 0:
                continue
            elif code == TRACKING:
                if val == -1:
                    if down and x is not None and y is not None:
                        self.events.put(("up", x, y, time.monotonic()))
                        self._kick()
                    down, x, y = False, None, None
                else:
                    down, x, y, moved = True, None, None, False
            elif code in (POS_X, POS_Y) and down:
                first = x is None or y is None
                if code == POS_X:
                    x = val
                else:
                    y = val
                if first and x is not None and y is not None:
                    self.events.put(("down", x, y, time.monotonic()))
                    self._kick()
                elif not first:
                    moved = True
