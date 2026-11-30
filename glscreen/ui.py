"""Building pages in GL-Link's style: a page paints itself top to bottom with a `Painter`
(large title, tiles, inset grouped lists, notes) and says what a tap on each part does."""

from PIL import Image

from . import draw as dr
from . import theme as t


def wrap(s, style, max_w, max_lines=None):
    """`s` broken into lines that fit `max_w`; the last line cut with an ellipsis if there
    are more than `max_lines`."""
    lines = []
    for para in str(s).split("\n"):
        line = ""
        # Words for Latin text; characters for CJK, which has no spaces to break at.
        tokens = list(para) if dr._is_cjk(para) else para.split(" ")
        sep = "" if dr._is_cjk(para) else " "
        for tok in tokens:
            trial = (line + sep + tok) if line else tok
            if dr.width(trial, style) <= max_w or not line:
                line = trial
            else:
                lines.append(line)
                line = tok
        lines.append(line)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = dr.fit(lines[-1] + " …", style, max_w)
    return lines


class Layer:
    """A painted page: its image (as tall as its content) and its tappable parts."""

    def __init__(self, img, hits):
        self.img = img
        self.hits = hits  # [((x0, y0, x1, y1), radius, fn)], in the layer's coordinates


class Painter:
    def __init__(self, height=1400):
        self.img = Image.new("RGB", (t.W, height), t.BG)
        self.y = 6
        self.hits = []

    def hit(self, box, fn, radius=0):
        if fn:
            self.hits.append((box, radius, fn))

    def space(self, h):
        self.y += h

    def back(self, title, fn):
        """The back button of a pushed page, as iOS draws it: a chevron and the page before."""
        y = self.y + 10
        dr.icon(self.img, t.MARGIN + 4, y, "chevron-left", 16, t.BLUE)
        w = dr.text(self.img, (t.MARGIN + 14, y + 5), title, t.BODY, t.BLUE, max_w=150)
        self.hit((0, self.y, t.MARGIN + 20 + w, self.y + 22), fn)
        self.y += 22

    def large_title(self, s, detail=None, badge=None):
        y = self.y + 22
        w = dr.text(self.img, (t.MARGIN, y), s, t.LARGE_TITLE, max_w=t.W - 2 * t.MARGIN)
        if badge:
            dr.pill(self.img, t.MARGIN + w + 6, y - 7, badge, t.LABEL2)
        self.y = y + 4
        if detail:
            dr.text(self.img, (t.MARGIN, self.y + 11), detail, t.CAPTION, t.LABEL2,
                    max_w=t.W - 2 * t.MARGIN)
            self.y += 14
        self.y += 6

    def section(self, s):
        self.y += 6
        dr.text(self.img, (t.MARGIN + 4, self.y + 12), s, (12, "semibold"), t.LABEL2)
        self.y += 18

    def note(self, s, fill=t.LABEL2):
        for line in wrap(s, t.CAPTION, t.W - 2 * t.MARGIN - 8):
            dr.text(self.img, (t.MARGIN + 4, self.y + 12), line, t.CAPTION, fill)
            self.y += 14
        self.y += 2

    def card(self, h, fn=None):
        """An empty card the page fills in; returns its box."""
        box = (t.MARGIN, self.y, t.W - t.MARGIN, self.y + h)
        dr.rrect(self.img, box, t.RADIUS, t.CARD)
        self.hit(box, fn, t.RADIUS)
        self.y += h + t.GAP
        return box

    # -- tiles: the app's Overview cards --------------------------------------------

    def tiles(self, tiles, h=62):
        """Two to a row. A tile: dict(icon, tint, caption, value, detail, detail_tint,
        meter, meter_tint, dot, tap, accessory)."""
        tw = (t.W - 2 * t.MARGIN - t.GAP) // 2
        for i, tile in enumerate(tiles):
            if tile is None:
                continue
            col, row = i % 2, i // 2
            x = t.MARGIN + col * (tw + t.GAP)
            y = self.y + row * (h + t.GAP)
            self._tile(x, y, tw, h, tile)
        rows = (len(tiles) + 1) // 2
        self.y += rows * (h + t.GAP)

    def _tile(self, x, y, w, h, tile):
        img = self.img
        box = (x, y, x + w, y + h)
        dr.rrect(img, box, t.RADIUS, t.CARD)
        if tile.get("meter") is not None:
            # A share of something, as a tint filling that much of the card.
            f = max(0.0, min(1.0, tile["meter"]))
            if f > 0:
                card = Image.new("L", (w, h), 0)
                dr.rrect(card, (0, 0, w, h), t.RADIUS, 255)
                mask = Image.new("L", (w, h), 0)
                mask.paste(card.crop((0, 0, max(1, round(w * f)), h)), (0, 0))
                img.paste(dr.mix(t.CARD, tile.get("meter_tint", t.BLUE), 0.32), box, mask)
        tint = tile.get("tint", t.LABEL2)
        dr.icon(img, x + 15, y + 15, tile.get("icon", "info"), 13, tint)
        cap_w = w - 34 - (14 if tile.get("tap") else 0)
        dr.text(img, (x + 25, y + 19), tile.get("caption", ""), t.CAPTION, t.LABEL2, max_w=cap_w)
        if tile.get("tap"):
            dr.icon(img, x + w - 12, y + 15, tile.get("accessory", "chevron-right"), 11, t.LABEL3)
        vw = dr.text(img, (x + 10, y + 41), tile.get("value", "—"), t.VALUE, t.LABEL,
                     max_w=w - 20 - (12 if tile.get("dot") else 0))
        if tile.get("dot"):
            dr.circle(img, x + 10 + vw + 7, y + 35, 3, tile["dot"])
        if tile.get("detail"):
            dr.text(img, (x + 10, y + 55), tile["detail"], t.CAPTION,
                    tile.get("detail_tint", t.LABEL2), max_w=w - 18)
        self.hit(box, tile.get("tap"), t.RADIUS)

    # -- inset grouped lists ----------------------------------------------------------

    def group(self, rows):
        """An inset grouped list. A row: dict(label, detail, value, value_tint, icon,
        icon_tint, badge (draw fn), pills [(text, tint)], bars (n, type), switch (bool),
        tap, chevron, tint (the label's), height)."""
        rows = [r for r in rows if r]
        if not rows:
            return
        heights = [r.get("height", t.ROW_H if not r.get("detail") else 40) for r in rows]
        top = self.y
        box = (t.MARGIN, top, t.W - t.MARGIN, top + sum(heights))
        dr.rrect(self.img, box, t.RADIUS, t.CARD)
        y = top
        for i, (row, h) in enumerate(zip(rows, heights)):
            last = i == len(rows) - 1
            self._row(y, h, row, first=i == 0, last=last)
            if not last:
                x0 = t.MARGIN + (34 if row.get("icon") or row.get("badge") else 12)
                self.img.paste(t.SEPARATOR, (x0, y + h - 1, t.W - t.MARGIN, y + h))
            y += h
        self.y = y + t.GAP

    def _row(self, y, h, row, first, last):
        img = self.img
        x = t.MARGIN + 12
        cy = y + h / 2
        if row.get("icon"):
            dr.icon(img, t.MARGIN + 17, cy, row["icon"], 15, row.get("icon_tint", t.BLUE))
            x = t.MARGIN + 34
        elif row.get("badge"):
            row["badge"](img, t.MARGIN + 17, cy)
            x = t.MARGIN + 34
        right = t.W - t.MARGIN - 10
        if row.get("check"):
            dr.icon(img, right - 6, cy, "check", 14, t.BLUE)
            right -= 18
        if row.get("switch") is not None:
            right -= 34
            dr.switch(img, right, cy, row["switch"], row.get("switch_tint", t.GREEN))
            right -= 8
        elif row.get("tap") and row.get("chevron", True):
            dr.chevron(img, right - 4, cy)
            right -= 14
        if row.get("bars"):
            n, kind = row["bars"]
            right -= 15
            dr.bars(img, right, cy + 5, n, h=10, fill=t.LABEL if n > 1 else t.ORANGE)
            right -= 4
            if kind:
                right -= dr.text(img, (right, cy + 4), kind, t.CAPTION, t.LABEL2, anchor="rs") + 5
        if row.get("value") is not None:
            vw = dr.text(img, (right, cy + 4.5), row["value"], t.BODY_REGULAR,
                         row.get("value_tint", t.LABEL2), anchor="rs", max_w=right - x - 50)
            right -= vw + 8
        label_y = cy + 4.5 if not row.get("detail") else cy - 2
        lw = dr.text(img, (x, label_y), row.get("label", ""), t.BODY,
                     row.get("tint", t.LABEL), max_w=right - x)
        px = x + lw + 6
        for s, tint in row.get("pills", []):
            if px + dr.width(s, t.SMALL) + 10 > right:
                break
            px += dr.pill(img, px, label_y - 4, s, tint) + 4
        if row.get("detail"):
            dr.text(img, (x, cy + 13), row["detail"], t.CAPTION,
                    row.get("detail_tint", t.LABEL2), max_w=right - x)
        r = t.RADIUS if (first or last) else 0
        self.hit((t.MARGIN, y, t.W - t.MARGIN, y + h), row.get("tap") or row.get("on_switch"), r)

    def button(self, s, fn, tint=t.BLUE, filled=False):
        """A full-width button: plain (a tinted label on a card) or filled."""
        box = (t.MARGIN, self.y, t.W - t.MARGIN, self.y + 36)
        dr.rrect(self.img, box, t.RADIUS, tint if filled else t.CARD)
        dr.text(self.img, (t.W / 2, self.y + 18), s, (13, "semibold"),
                t.LABEL if filled else tint, anchor="mm")
        self.hit(box, fn, t.RADIUS)
        self.y += 36 + t.GAP

    def finish(self, min_h):
        h = max(min_h, self.y + 10)
        return Layer(self.img.crop((0, 0, t.W, h)), self.hits)


def slot_badge(n, tint=t.BLUE):
    """The app's SIM badge: the slot's number in an outlined square."""
    def paint(img, cx, cy):
        dr.rrect(img, (cx - 8, cy - 8, cx + 8, cy + 8), 3, tint)
        dr.rrect(img, (cx - 6.5, cy - 6.5, cx + 6.5, cy + 6.5), 2, t.CARD)
        dr.text(img, (cx, cy + 0.5), str(n), (10, "bold"), tint, anchor="mm")
    return paint
