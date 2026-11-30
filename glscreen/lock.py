"""The lock screen: GL's passcode (`ENABLE_PASSCODE`, `PASSCODE`), asked on waking, as GL's
screen asks it. Nothing else answers until it's entered; wrong codes wait longer each time."""

import math
import time

from PIL import Image

from . import draw as dr
from . import theme as t

KEYS = [("1", 60, 150), ("2", 120, 150), ("3", 180, 150),
        ("4", 60, 196), ("5", 120, 196), ("6", 180, 196),
        ("7", 60, 242), ("8", 120, 242), ("9", 180, 242),
        ("0", 120, 288), ("del", 180, 288)]
R = 20


class Lock:
    def __init__(self, code):
        self.code = code
        self.entry = ""
        self.fails = 0
        self.wait_until = 0.0
        self.shake_at = None
        self.pressed = None

    def key_at(self, x, y):
        for k, kx, ky in KEYS:
            if (x - kx) ** 2 + (y - ky) ** 2 <= (R + 4) ** 2:
                return k
        return None

    def tap(self, x, y):
        """True once the right code is in."""
        if time.monotonic() < self.wait_until:
            return False
        k = self.key_at(x, y)
        if k == "del":
            self.entry = self.entry[:-1]
        elif k:
            self.entry += k
            if len(self.entry) == len(self.code):
                if self.entry == self.code:
                    self.entry, self.fails = "", 0
                    return True
                self.fails += 1
                self.entry = ""
                self.shake_at = time.monotonic()
                if self.fails >= 3:
                    self.wait_until = time.monotonic() + 5 * 2 ** (self.fails - 3)
        return False

    def moving(self):
        now = time.monotonic()
        return (self.shake_at is not None and now - self.shake_at < 0.5) or now < self.wait_until

    def paint(self, img):
        now = time.monotonic()
        img.paste(t.BG, (0, 0, t.W, t.H))
        dr.text(img, (t.W / 2, 62), time.strftime("%H:%M"), (44, "bold"), anchor="ms")
        dr.text(img, (t.W / 2, 82), time.strftime("%A %-d %B"), (12, "semibold"), t.LABEL2, anchor="ms")
        waiting = now < self.wait_until
        if waiting:
            caption, tint = f"Try again in {math.ceil(self.wait_until - now)}s", t.RED
        elif self.shake_at and now - self.shake_at < 1.2:
            caption, tint = "Wrong Passcode", t.RED
        else:
            caption, tint = "Enter Passcode", t.LABEL
        dr.text(img, (t.W / 2, 106), caption, t.CAPTION, tint, anchor="ms")
        shake = 0
        if self.shake_at is not None and now - self.shake_at < 0.5:
            p = (now - self.shake_at) / 0.5
            shake = math.sin(p * math.pi * 6) * 8 * (1 - p)
        n = len(self.code)
        x0 = t.W / 2 - (n - 1) * 8 + shake
        for i in range(n):
            if i < len(self.entry):
                dr.circle(img, x0 + i * 16, 120, 4.5, t.LABEL)
            else:
                dr.circle(img, x0 + i * 16, 120, 4.5, t.LABEL2)
                dr.circle(img, x0 + i * 16, 120, 3.3, t.BG)
        for k, kx, ky in KEYS:
            if k == "del":
                if self.entry:
                    dr.icon(img, kx, ky, "delete", 18, t.LABEL)
                continue
            fill = t.FILL if self.pressed == k else t.CARD_PRESSED
            dr.circle(img, kx, ky, R, dr.mix(t.BG, fill, 0.5 if waiting else 1))
            dr.text(img, (kx, ky + 1), k, (20, "medium"), t.LABEL3 if waiting else t.LABEL, anchor="mm")
