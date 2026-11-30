"""The on-screen keyboard, for a Wi-Fi password: iOS's layout in miniature, with letters,
capitals and symbols, and the entry shown or hidden."""

from .. import draw as dr
from .. import theme as t
from ..app import Page

LETTERS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
SYMBOLS = ["1234567890", "-/:;()$&@_", ".,?!~#%*+="]
KEY_W, KEY_H, GAP = 21, 30, 2.5
TOP = 120  # in the page; the field and title are above


class Keyboard(Page):
    def __init__(self, app, title, action, done, secret=False, min_len=0):
        super().__init__(app)
        self.prompt, self.action, self.done = title, action, done
        self.secret, self.min_len = secret, min_len
        self.text, self.shift, self.symbols, self.shown = "", False, False, not secret

    def max_scroll(self):
        return 0

    def _button(self, p, x, y, w, label, fn, dark=False, icon=None, tint=t.LABEL):
        dr.rrect(p.img, (x, y, x + w, y + KEY_H), 5, t.FILL if dark else t.CARD_PRESSED)
        if icon:
            dr.icon(p.img, x + w / 2, y + KEY_H / 2, icon, 14, tint)
        else:
            dr.text(p.img, (x + w / 2, y + KEY_H / 2 + 1), label, (14 if len(label) == 1 else 11, "medium"),
                    tint, anchor="mm")
        # The touch area covers half the gap around the key, as iOS's keyboard does: no dead
        # strips between keys.
        p.hit((x - GAP / 2, y - 3, x + w + GAP / 2, y + KEY_H + 3), fn, 5)

    def paint(self, p):
        p.back("Cancel", self.app.pop)
        dr.text(p.img, (t.MARGIN, p.y + 16), self.prompt, (13, "semibold"), max_w=t.W - 20)
        p.space(24)
        box = p.card(34)
        shown = self.text if self.shown else "•" * len(self.text)
        dr.text(p.img, (box[0] + 10, box[1] + 22), shown or " ", t.BODY, max_w=box[2] - box[0] - 44)
        if self.secret:
            p.hit((box[2] - 32, box[1], box[2], box[3]), self._toggle_shown)
            dr.icon(p.img, box[2] - 16, box[1] + 17, "eye-off" if self.shown else "eye", 14, t.LABEL2)
        rows = SYMBOLS if self.symbols else LETTERS
        y = TOP
        for r, row in enumerate(rows):
            n = len(row)
            extra = 2 if r == 2 else 0
            total = n * KEY_W + (n - 1) * GAP
            x = (t.W - total) / 2 if r < 2 else (t.W - total) / 2 + (0 if not extra else 0)
            if r == 2:
                self._button(p, 3, y, 30, "", self._shift, dark=True,
                          icon="arrow-big-up-dash" if self.shift else "arrow-big-up",
                          tint=t.BLUE if self.shift else t.LABEL)
                self._button(p, t.W - 33, y, 30, "", self._delete, dark=True, icon="delete")
            for ch in row:
                c = ch.upper() if self.shift and not self.symbols else ch
                self._button(p, x, y, KEY_W, c, lambda c=c: self._type(c))
                x += KEY_W + GAP
            y += KEY_H + 6
        ok = len(self.text) >= self.min_len
        self._button(p, 3, y, 44, "123" if not self.symbols else "ABC", self._symbols, dark=True)
        self._button(p, 50, y, 120, "space", lambda: self._type(" "))
        dr.rrect(p.img, (173, y, t.W - 3, y + KEY_H), 5, t.BLUE if ok else t.FILL)
        dr.text(p.img, ((173 + t.W - 3) / 2, y + KEY_H / 2 + 1), self.action, (12, "semibold"),
                t.LABEL if ok else t.LABEL3, anchor="mm")
        p.hit((173, y, t.W - 3, y + KEY_H), self._done if ok else None, 5)
        p.y = y + KEY_H + 4

    def _type(self, c):
        if len(self.text) < 63:
            self.text += c
            if self.shift and not self.symbols:
                self.shift = False
            self.changed()

    def _delete(self):
        self.text = self.text[:-1]
        self.changed()

    def _shift(self):
        self.shift = not self.shift
        self.changed()

    def _symbols(self):
        self.symbols = not self.symbols
        self.changed()

    def _toggle_shown(self):
        self.shown = not self.shown
        self.changed()

    def _done(self):
        self.done(self.text)
