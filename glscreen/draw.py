"""Drawing primitives in GL-Link's style: antialiased rounded cards, text that truncates
with an ellipsis, Lucide icons, signal bars, the battery, pills, switches, meters."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from . import theme as t

SS = 4  # supersampling for the shapes Pillow draws aliased


def mix(a, b, f):
    """`a` blended toward `b` by `f` (0..1)."""
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b))


@lru_cache(maxsize=64)
def _corner(r):
    """An antialiased quarter-circle mask (top-left), radius r."""
    big = Image.new("L", (r * SS * 2, r * SS * 2), 0)
    ImageDraw.Draw(big).ellipse((0, 0, r * SS * 2 - 1, r * SS * 2 - 1), fill=255)
    return big.resize((r * 2, r * 2), Image.LANCZOS).crop((0, 0, r, r))


def rrect(img, box, r, fill):
    """A filled rounded rectangle with smooth corners."""
    x0, y0, x1, y1 = (round(v) for v in box)
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    r = max(0, min(r, w // 2, h // 2))
    d = ImageDraw.Draw(img)
    if r == 0:
        d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=fill)
        return
    # Pillow 9.5 raises on an empty rectangle: a pill exactly twice its radius has no sides.
    if x1 - r - 1 >= x0 + r:
        d.rectangle((x0 + r, y0, x1 - r - 1, y1 - 1), fill=fill)
    if y1 - r - 1 >= y0 + r:
        d.rectangle((x0, y0 + r, x0 + r - 1, y1 - r - 1), fill=fill)
        d.rectangle((x1 - r, y0 + r, x1 - 1, y1 - r - 1), fill=fill)
    m = _corner(r)
    solid = Image.new(img.mode, (r, r), fill)  # RGB for a picture, L for a mask
    img.paste(solid, (x0, y0), m)
    img.paste(solid, (x1 - r, y0), m.transpose(Image.FLIP_LEFT_RIGHT))
    img.paste(solid, (x0, y1 - r), m.transpose(Image.FLIP_TOP_BOTTOM))
    img.paste(solid, (x1 - r, y1 - r), m.transpose(Image.ROTATE_180))


@lru_cache(maxsize=64)
def _disc(size):
    big = Image.new("L", (size * SS, size * SS), 0)
    ImageDraw.Draw(big).ellipse((0, 0, size * SS - 1, size * SS - 1), fill=255)
    return big.resize((size, size), Image.LANCZOS)


def circle(img, cx, cy, r, fill):
    """An antialiased filled circle (its mask made once per size)."""
    size = max(1, round(r * 2))
    x, y = round(cx - size / 2), round(cy - size / 2)
    img.paste(fill, (x, y, x + size, y + size), _disc(size))


def clean(s):
    """Text as the panel's fonts can draw it: a flag emoji (two regional indicators, common in
    proxy node names) becomes its country code, "🇭🇰" → "HK"; other emoji, which no font
    here has, are left out."""
    out = []
    for ch in str(s):
        o = ord(ch)
        if 0x1F1E6 <= o <= 0x1F1FF:
            out.append(chr(o - 0x1F1E6 + ord("A")))
        elif o in (0xFE0F, 0x200D) or 0x1F300 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF:
            continue
        else:
            out.append(ch)
    return " ".join("".join(out).split())


def _is_cjk(s):
    return any(ord(c) >= 0x2E80 for c in s)


def face(style, s=""):
    size, weight = style
    return t.cjk_font(size) if _is_cjk(s) else t.font(size, weight)


def _font(key):
    kind, size, weight = key
    if kind == "icon":
        return t.icon_font(size)
    return t.cjk_font(size) if kind == "cjk" else t.font(size, weight)


@lru_cache(maxsize=1500)
def _glyphs(s, key, anchor):
    """`s` rendered once as a mask, with where it sits from its anchor. FreeType is the
    slowest thing on the router's CPU, and most text on the screen never changes."""
    f = _font(key)
    left, top, right, bottom = f.getbbox(s, anchor=anchor)
    m = Image.new("L", (max(1, right - left), max(1, bottom - top)), 0)
    ImageDraw.Draw(m).text((-left, -top), s, font=f, fill=255, anchor=anchor)
    return m, left, top


def _blit(img, xy, s, key, anchor, fill):
    m, left, top = _glyphs(s, key, anchor)
    x, y = round(xy[0]) + left, round(xy[1]) + top
    img.paste(fill, (x, y, x + m.width, y + m.height), m)


@lru_cache(maxsize=2048)
def fit(s, style, max_w):
    """`s`, cut with an ellipsis to fit `max_w` pixels."""
    f = face(style, s)
    if max_w is None or f.getlength(s) <= max_w:
        return s
    lo, hi = 0, len(s)
    while lo < hi:  # the longest prefix that fits with the ellipsis
        mid = (lo + hi + 1) // 2
        if f.getlength(s[:mid].rstrip() + "…") <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return s[:lo].rstrip() + "…"


def text(img, xy, s, style=t.BODY, fill=t.LABEL, anchor="ls", max_w=None):
    """Draws `s` (anchor as Pillow's: l/m/r and a/m/s/d); returns its width."""
    s = fit(clean(s), style, max_w)
    if not s:
        return 0
    size, weight = style
    key = ("cjk", size, None) if _is_cjk(s) else ("latin", size, weight)
    _blit(img, xy, s, key, anchor, fill)
    return _length(s, key)


@lru_cache(maxsize=2048)
def _length(s, key):
    return _font(key).getlength(s)


def width(s, style=t.BODY):
    s = clean(s)
    size, weight = style
    return _length(s, ("cjk", size, None) if _is_cjk(s) else ("latin", size, weight))


def icon(img, cx, cy, name, size=14, fill=t.LABEL):
    ch = t.ICONS.get(name)
    if ch is None:
        return
    _blit(img, (cx, cy), ch, ("icon", size, None), "mm", fill)


def bars(img, x, base, on, total=4, h=10, fill=t.LABEL, dim=None):
    """Signal bars, as SF Symbols' `cellularbars`: `on` of `total` lit. Returns the width."""
    dim = dim or mix(t.BG, fill, 0.3)
    bw, gap = 3, 1.5
    for i in range(total):
        bh = h * (i + 1) / total
        x0 = x + i * (bw + gap)
        rrect(img, (x0, base - bh, x0 + bw, base), 1, fill if i < on else dim)
    return total * (bw + gap) - gap


def battery(img, x, cy, percent, charging=False, low_at=20):
    """iOS's battery: the level fills the body, its number inside. Returns the width."""
    w, h = 25, 12
    y0 = round(cy - h / 2)
    level = max(0, min(100, percent or 0))
    tint = t.GREEN if charging else (t.RED if level <= low_at else t.LABEL)
    rrect(img, (x, y0, x + w, y0 + h), 4, mix(t.BG, t.LABEL, 0.35))
    fw = round(w * level / 100)
    if fw:
        part = Image.new("RGB", (w, h), t.BG)
        rrect(part, (0, 0, w, h), 4, tint)
        img.paste(part.crop((0, 0, fw, h)), (x, y0))
    rrect(img, (x + w + 1, cy - 2, x + w + 3, cy + 2), 1, mix(t.BG, t.LABEL, 0.35))
    label = str(round(level))
    ink = t.BG if level > 40 or charging else t.LABEL
    text(img, (x + w / 2, cy + 0.5), label, (9, "bold"), ink, anchor="mm")
    return w + 3


def pill(img, x, cy, s, tint, style=t.SMALL, anchor="l"):
    """A tinted capsule, as the app's "In Use" and "Online". Returns its width."""
    w = round(width(s, style)) + 10
    h = 15
    if anchor == "r":
        x -= w
    rrect(img, (x, cy - h / 2, x + w, cy + h / 2), 7, mix(t.CARD, tint, 0.22))
    text(img, (x + w / 2, cy + 0.5), s, style, tint, anchor="mm")
    return w


def switch(img, x, cy, on, tint=t.GREEN):
    """An iOS switch, 34x20, its left edge at x."""
    w, h = 34, 20
    rrect(img, (x, cy - h / 2, x + w, cy + h / 2), 10, tint if on else t.FILL)
    kx = x + w - 10 if on else x + 10
    circle(img, kx, cy, 8, t.LABEL)
    return w


def meter(img, box, fraction, tint, track=t.FILL, r=2):
    x0, y0, x1, y1 = box
    rrect(img, box, r, track)
    f = max(0.0, min(1.0, fraction or 0))
    if f > 0:
        rrect(img, (x0, y0, x0 + max(2 * r, (x1 - x0) * f), y1), r, tint)


def chevron(img, x, cy, fill=t.LABEL3, size=12):
    icon(img, x, cy, "chevron-right", size, fill)


def spinner(img, cx, cy, phase, r=9, fill=t.LABEL):
    """iOS's activity indicator: eight spokes, fading behind the lead one."""
    d = ImageDraw.Draw(img)
    for i in range(8):
        a = (i / 8) * 2 * math.pi + phase * 2 * math.pi
        k = ((i - phase * 8) % 8) / 8
        c = mix(t.BG, fill, 0.25 + 0.75 * (1 - k))
        x0, y0 = cx + math.cos(a) * r * 0.45, cy + math.sin(a) * r * 0.45
        x1, y1 = cx + math.cos(a) * r, cy + math.sin(a) * r
        d.line((x0, y0, x1, y1), fill=c, width=2)
