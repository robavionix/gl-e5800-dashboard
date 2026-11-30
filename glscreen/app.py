"""The screen: a status bar, the page, and a tab bar, as GL-Link's iPhone app is laid out.

Tabs swipe left and right; a tapped row pushes its page, and a swipe right or the back button
returns. Lists scroll with momentum. Anything that changes the router asks first (an iOS
alert), then runs under a spinner, and says how it went.
"""

import math
import queue
import threading
import time
import traceback

from PIL import Image, ImageDraw

from . import draw as dr
from . import fmt
from . import theme as t
from .ui import Painter, wrap

VIEW_H = t.CONTENT_BOTTOM - t.CONTENT_TOP
JITTER = 8           # px a finger may wander and still tap
FLICK = 260.0        # px/s: a flick commits a page turn whatever the distance
FRAME = 1 / 50
# The router's news is drawn at most this often (seconds) while nothing moves: a page takes a
# quarter of a second to paint on the Mudi's CPU.
IDLE_REDRAW = 3.0


def ease_out(p):
    return 1 - (1 - p) ** 4


class Page:
    title = ""
    tab_icon = "info"
    sources = ()      # what to refresh when the page appears

    def __init__(self, app):
        self.app = app
        self.scroll = 0.0
        self.version = 0
        self._layer = None
        self._key = None

    @property
    def store(self):
        return self.app.store

    def changed(self):
        self.version += 1
        self.app.dirty = True

    def paint(self, p):
        raise NotImplementedError

    def signature(self):
        """What the page shows, cheaply, when that's less than its sources (telemetry changes
        every few seconds; the tiles' words don't): it's painted again only when this changes.
        None: whenever one of its sources changes."""
        return None

    def layer(self):
        sig = self.signature()
        if sig is None:
            versions = self.store.versions
            sig = tuple(versions.get(k, 0) for k in self.sources)
        key = (sig, self.version, self.app.minute, self.store.offline)
        if key != self._key:
            p = Painter()
            try:
                self.paint(p)
            except Exception:
                # One page failing mustn't take the screen down: say so on the page.
                traceback.print_exc()
                p = Painter()
                p.large_title(self.title or "Page")
                p.note("This page couldn't be drawn. The log has why.", t.ORANGE)
            self._layer = p.finish(VIEW_H)
            self._key = key
        return self._layer

    def max_scroll(self):
        return max(0, self.layer().img.height - VIEW_H)

    def appear(self):
        if self.sources:
            self.store.refresh(*self.sources)


class App:
    def __init__(self, store, tabs, settings=None, display=None):
        self.store = store
        self.settings = settings
        self.display = display
        self.asleep = False
        self.lock = None
        self.swallow = False
        self.last_touch = time.monotonic()
        self.alerts_seen = 0
        # Set by what needs drawing at once (a touch, the power key); the router's updates are
        # drawn at most once a second.
        self.urgent = False
        self.kick = threading.Event()
        # From other threads (GL's monitor over ubus): "tap", "hold", "wake", "reload".
        self.pending_keys = queue.Queue()
        self.stacks = [[cls(self)] for cls in tabs]
        self.tab = 0
        self.dirty = True
        self.minute = time.strftime("%H:%M")
        self.drag = None
        self.anim = None
        self.momentum = 0.0
        self.pressed = None
        self.dialog = None
        self.busy = None
        self.toast = None
        self._shown_version = None
        self.top.appear()
        if settings and settings.passcode:
            from .lock import Lock
            self.lock = Lock(settings.passcode)

    # -- sleep, wake and the lock ---------------------------------------------------------

    def sleep(self, why="timeout"):
        if self.asleep:
            return
        print(f"screen: asleep ({why}) at {time.monotonic():.2f}", flush=True)
        self.asleep = True
        self.store.paused = True
        if self.display:
            self.display.sleep()
        if self.settings and self.settings.passcode:
            from .lock import Lock
            self.lock = Lock(self.settings.passcode)
        self.dialog = None
        self.drag = None

    def wake(self, why="power key"):
        self.last_touch = time.monotonic()
        if not self.asleep:
            return
        print(f"screen: awake ({why}) at {time.monotonic():.2f}", flush=True)
        self.asleep = False
        self.store.paused = False
        self.store.refresh()
        self.dirty = True
        if self.display:
            self.display.wake(self.settings.brightness if self.settings else 100)

    def power(self, kind):
        self.urgent = True
        now = time.monotonic()
        if kind == "tap":
            # A second tap within a moment of the last turn is a repeat (bounce, or the press
            # passed on twice), not a wish to turn straight back: seen on the Mudi as a wake
            # undone a second later.
            if now - getattr(self, "_last_turn", -10) < 1.2:
                print(f"screen: tap ignored ({now - self._last_turn:.2f} s after the last)", flush=True)
                return
            self._last_turn = now
            if self.asleep:
                self.wake("power key")
            else:
                self.sleep("power key")
        elif kind == "hold":
            self.wake()
            if not self.lock:
                from .pages.more import use_gl_screen
                use_gl_screen(self)

    def reload_settings(self):
        if self.settings:
            self.settings.load()
            if not self.settings.passcode:
                self.lock = None
            if self.display and not self.asleep:
                self.display.wake(self.settings.brightness)
            self.dirty = True

    # -- navigation ---------------------------------------------------------------------

    @property
    def top(self):
        return self.stacks[self.tab][-1]

    def push(self, page):
        prev = self.top
        self.stacks[self.tab].append(page)
        page.appear()
        self.anim = {"kind": "push", "start": time.monotonic(), "dur": 0.32, "from": 0.0,
                     "under": prev}

    def pop(self):
        if len(self.stacks[self.tab]) > 1:
            self.anim = {"kind": "pop", "start": time.monotonic(), "dur": 0.28,
                         "from": (self.drag or {}).get("offset", 0.0) / t.W}

    def select(self, i):
        if i == self.tab:
            # Tapping the tab you're on goes back to its first page, as iOS does.
            del self.stacks[i][1:]
            self.top.scroll = 0
        else:
            self.tab = i
            self.top.appear()
        self.dirty = True

    # -- asking, acting, telling ----------------------------------------------------------

    def confirm(self, title, message, action, fn, destructive=False):
        self.dialog = {"title": title, "message": message,
                       "buttons": [("Cancel", t.BLUE, None),
                                   (action, t.RED if destructive else t.BLUE, fn)]}
        self.dirty = True

    def alert(self, title, message):
        self.dialog = {"title": title, "message": message, "buttons": [("OK", t.BLUE, None)]}
        self.dirty = True

    def act(self, label, fn, done=None, refresh=()):
        """Runs `fn` (a change through gllinkd) off the screen's thread, under a spinner."""
        def run():
            try:
                fn()
                self.say(done or "Done", t.GREEN)
            except Exception as e:
                self.say(str(e) or "That didn't work.", t.RED, 4)
            finally:
                self.busy = None
                self.store.refresh(*refresh)
                self.dirty = True
        self.busy = {"label": label, "start": time.monotonic()}
        threading.Thread(target=run, daemon=True).start()

    def say(self, text, tint=t.LABEL, secs=2.5):
        self.toast = {"text": text, "tint": tint, "until": time.monotonic() + secs}
        self.dirty = True

    # -- touch ----------------------------------------------------------------------------

    def handle(self, kind, x, y, ts):
        if x is None or y is None:
            return
        if self.asleep:
            # Dark is asleep: touches go nowhere, as on GL's screen. The power key wakes it.
            return
        if kind == "down":
            self.last_touch = time.monotonic()
        self.urgent = True
        if self.swallow:
            if kind == "up":
                self.swallow = False
            return
        if self.lock:
            if kind == "down":
                self.lock.pressed = self.lock.key_at(x, y)
            elif kind == "up":
                self.lock.pressed = None
                if self.lock.tap(x, y):
                    self.lock = None
                    self.store.refresh()
            self.dirty = True
            return
        if self.busy:
            return
        if kind == "down":
            self.momentum = 0.0
            self.drag = {"x0": x, "y0": y, "x": x, "y": y, "t": ts, "vx": 0.0, "vy": 0.0,
                         "mode": "pending", "scroll0": self.top.scroll, "offset": 0.0}
            self.pressed = None if self.dialog else self._hit_at(x, y)
            self.dirty = True
            return
        d = self.drag
        if d is None:
            return
        dt = max(1e-3, ts - d["t"])
        d["vx"] = 0.5 * d["vx"] + 0.5 * (x - d["x"]) / dt
        d["vy"] = 0.5 * d["vy"] + 0.5 * (y - d["y"]) / dt
        d["x"], d["y"], d["t"] = x, y, ts
        dx, dy = x - d["x0"], y - d["y0"]
        if kind == "move":
            if d["mode"] == "pending" and not self.dialog and max(abs(dx), abs(dy)) > JITTER:
                in_content = t.CONTENT_TOP <= d["y0"] < t.CONTENT_BOTTOM
                if abs(dx) > abs(dy) and in_content and not self.anim:
                    d["mode"] = "back" if len(self.stacks[self.tab]) > 1 else "pager"
                elif in_content:
                    d["mode"] = "scroll"
                self.pressed = None
            if d["mode"] == "scroll":
                self.top.scroll = min(max(0, d["scroll0"] - dy), self.top.max_scroll())
            elif d["mode"] == "pager":
                edge = (self.tab == 0 and dx > 0) or (self.tab == len(self.stacks) - 1 and dx < 0)
                d["offset"] = dx / 3 if edge else dx
            elif d["mode"] == "back":
                d["offset"] = max(0.0, dx)
            self.dirty = True
            return
        # up
        self.drag = None
        self.pressed = None
        self.dirty = True
        if d["mode"] == "pending":
            self._tap(x, y)
        elif d["mode"] == "scroll":
            self.momentum = -d["vy"]
        elif d["mode"] == "pager":
            go = 0
            if (dx < -t.W * 0.3 or d["vx"] < -FLICK) and self.tab < len(self.stacks) - 1:
                go = 1
            elif (dx > t.W * 0.3 or d["vx"] > FLICK) and self.tab > 0:
                go = -1
            self.anim = {"kind": "pager", "start": time.monotonic(), "dur": 0.3,
                         "from": d["offset"], "to": -go * t.W, "go": go}
        elif d["mode"] == "back":
            if dx > t.W * 0.35 or d["vx"] > FLICK:
                self.drag = d
                self.pop()
                self.drag = None
            else:
                self.anim = {"kind": "snapback", "start": time.monotonic(), "dur": 0.25,
                             "from": d["offset"]}

    def _hit_at(self, x, y):
        if not (t.CONTENT_TOP <= y < t.CONTENT_BOTTOM):
            return None
        page = self.top
        ly = y - t.CONTENT_TOP + page.scroll
        for box, radius, fn in reversed(page.layer().hits):
            if box[0] <= x < box[2] and box[1] <= ly < box[3]:
                return (box, radius, fn)
        return None

    def _tap(self, x, y):
        if self.dialog:
            for box, fn in self.dialog.get("_buttons", []):
                if box[0] <= x < box[2] and box[1] <= y < box[3]:
                    self.dialog = None
                    if fn:
                        fn()
            return
        if y >= t.CONTENT_BOTTOM:
            for i, box in enumerate(self._tab_boxes()):
                if box[0] <= x < box[2]:
                    self.select(i)
            return
        hit = self._hit_at(x, y)
        if hit:
            hit[2]()
            self.dirty = True

    # -- drawing --------------------------------------------------------------------------

    def step(self, now):
        """Advances animations; True while something is moving."""
        moving = False
        if self.momentum:
            page = self.top
            page.scroll = min(max(0, page.scroll + self.momentum * FRAME), page.max_scroll())
            self.momentum *= 0.93
            if abs(self.momentum) < 15 or page.scroll in (0, page.max_scroll()):
                self.momentum = 0.0
            moving = True
        a = self.anim
        if a:
            p = min(1.0, (now - a["start"]) / a["dur"])
            a["p"] = ease_out(p)
            moving = True
            if p >= 1:
                self.anim = None
                if a["kind"] == "pager" and a["go"]:
                    self.tab += a["go"]
                    self.top.appear()
                elif a["kind"] == "pop":
                    self.stacks[self.tab].pop()
        if self.toast and now > self.toast["until"]:
            self.toast = None
            moving = True
        if self.busy:
            moving = True
        minute = time.strftime("%H:%M")
        if minute != self.minute:
            self.minute = minute
            self.dirty = True
        wanted = set(self.top.sources) | {"snapshot", "wan"}
        if self.store.wanted != wanted:
            # Poll what's on screen; the rest waits until its page opens.
            self.store.wanted = wanted
            self.store.wake.set()
        if self.store.version != self._shown_version:
            self._shown_version = self.store.version
            self.dirty = True
        alerts = self.store.live_alerts
        if len(alerts) > self.alerts_seen:
            # Something needs attention: light the screen and say what.
            self.alerts_seen = len(alerts)
            self.wake()
            self.say(alerts[-1].get("title", "Alert"), t.ORANGE, 5)
        s = self.settings
        if s and not s.always_on and not self.asleep and not self.busy \
                and now - self.last_touch > s.timeout:
            self.sleep()
        if self.display and now - getattr(self, "_bl_checked", 0) >= 2:
            # Follow the backlight if something else switched it (GL's low-power monitor).
            self._bl_checked = now
            off = self.display.backlight_off()
            if off is True and not self.asleep:
                print("screen: asleep (backlight turned off elsewhere)", flush=True)
                self.display.on = False
                self.asleep = True
                self.store.paused = True
                self.dialog = None
                self.drag = None
                if self.settings and self.settings.passcode:
                    from .lock import Lock
                    self.lock = Lock(self.settings.passcode)
            elif off is False and self.asleep:
                self.wake("backlight turned on elsewhere")
        if self.lock and self.lock.moving():
            moving = True
        return moving or self.drag is not None

    def _page_at(self, img, page, x):
        layer = page.layer()
        s = round(page.scroll)
        view = layer.img.crop((0, s, t.W, s + VIEW_H))
        img.paste(view, (round(x), t.CONTENT_TOP))

    def frame(self):
        img = Image.new("RGB", (t.W, t.H), t.BG)
        if self.lock:
            self.lock.paint(img)
            return img
        a, d = self.anim, self.drag
        stack = self.stacks[self.tab]
        if a and a["kind"] == "pager":
            off = a["from"] + (a["to"] - a["from"]) * a.get("p", 0)
            self._pager(img, off)
        elif d and d["mode"] == "pager":
            self._pager(img, d["offset"])
        elif a and a["kind"] == "push":
            k = a.get("p", 0)
            self._page_at(img, a["under"], -t.W * 0.3 * k)
            self._dim(img, 0.35 * k)
            self._page_at(img, self.top, t.W * (1 - k))
        elif (a and a["kind"] in ("pop", "snapback")) or (d and d["mode"] == "back"):
            if d and d["mode"] == "back":
                k = d["offset"] / t.W
            elif a["kind"] == "pop":
                k = a["from"] + (1 - a["from"]) * a.get("p", 0)
            else:
                k = (a["from"] / t.W) * (1 - a.get("p", 0))
            self._page_at(img, stack[-2], -t.W * 0.3 * (1 - k))
            self._dim(img, 0.35 * (1 - k))
            self._page_at(img, stack[-1], t.W * k)
        else:
            self._page_at(img, self.top, 0)
            if self.pressed:
                self._press(img, self.pressed)
        img.paste(self._status_bar_image(), (0, 0))
        img.paste(self._tab_bar_image(), (0, t.CONTENT_BOTTOM))
        if self.store.offline and not self.dialog:
            self._banner(img, "GL-Link isn't answering", t.ORANGE)
        if self.toast:
            self._toast(img)
        if self.dialog:
            self._dialog(img)
        if self.busy:
            self._busy(img)
        return img

    def _pager(self, img, off):
        self._page_at(img, self.stacks[self.tab][-1], off)
        if off < 0 and self.tab < len(self.stacks) - 1:
            self._page_at(img, self.stacks[self.tab + 1][-1], t.W + off)
        elif off > 0 and self.tab > 0:
            self._page_at(img, self.stacks[self.tab - 1][-1], off - t.W)

    def _dim(self, img, f):
        if f > 0.01:
            region = (0, t.CONTENT_TOP, t.W, t.CONTENT_BOTTOM)
            img.paste(Image.blend(img.crop(region), Image.new("RGB", (t.W, VIEW_H), t.BG), f),
                      region[:2])

    def _press(self, img, hit):
        (x0, y0, x1, y1), radius, _ = hit
        s = self.top.scroll
        y0, y1 = y0 - s + t.CONTENT_TOP, y1 - s + t.CONTENT_TOP
        box = (int(x0), int(max(y0, t.CONTENT_TOP)), int(x1), int(min(y1, t.CONTENT_BOTTOM)))
        if box[3] <= box[1]:
            return
        w, h = box[2] - box[0], box[3] - box[1]
        mask = Image.new("L", (w, h), 0)
        dr.rrect(mask, (0, y0 - box[1], w, y1 - box[1]), radius, 255)
        lit = Image.blend(img.crop(box), Image.new("RGB", (w, h), t.LABEL), 0.1)
        img.paste(lit, box[:2], mask)

    def _status_bar_image(self):
        """The status bar, drawn again only when what it shows changes."""
        snap = self.store.get("snapshot") or {}
        bat = snap.get("battery") or {}
        live = next((s for s in snap.get("slots") or [] if s.get("active") and s.get("signal")), None)
        sig = (live or {}).get("signal") or {}
        wan = self.store.get("wan") or {}
        wifi = any(i.get("kind") == "repeater" and i.get("online") for i in wan.get("interfaces") or [])
        key = (self.minute, bat.get("percent"), bat.get("charging"), sig.get("bars"),
               sig.get("network_type"), wifi)
        if getattr(self, "_status_key", None) != key:
            img = Image.new("RGB", (t.W, t.STATUS_H), t.BG)
            self._status_bar(img)
            self._status_img, self._status_key = img, key
        return self._status_img

    def _tab_bar_image(self):
        unread = (self.store.get("snapshot") or {}).get("unread") or 0
        key = (self.tab, unread)
        if getattr(self, "_tab_key", None) != key:
            img = Image.new("RGB", (t.W, t.H), t.BG)
            self._tab_bar(img)
            self._tab_img, self._tab_key = img.crop((0, t.CONTENT_BOTTOM, t.W, t.H)), key
        return self._tab_img

    def _status_bar(self, img):
        dr.text(img, (16, 15), self.minute, (13, "semibold"))
        snap = self.store.get("snapshot") or {}
        bat = snap.get("battery")
        x = t.W - 12
        if bat:
            x -= 28
            dr.battery(img, x, 10, bat.get("percent"), bat.get("charging"))
            x -= 6
        live = next((s for s in snap.get("slots") or [] if s.get("active") and s.get("signal")), None)
        if live:
            sig = live["signal"]
            kind = (sig.get("network_type") or "").replace(" SA", "").replace(" NSA", "")
            if kind:
                x -= dr.text(img, (x, 15), kind, (11, "semibold"), anchor="rs") + 4
            x -= 15
            dr.bars(img, x, 14, sig.get("bars") or 0, h=9)
            x -= 6
        wan = self.store.get("wan") or {}
        if any(i.get("kind") == "repeater" and i.get("online") for i in wan.get("interfaces") or []):
            dr.icon(img, x - 7, 10, "wifi", 13)

    def _tab_boxes(self):
        n = len(self.stacks)
        x0, x1 = 8, t.W - 8
        w = (x1 - x0) / n
        return [(x0 + i * w, t.CONTENT_BOTTOM, x0 + (i + 1) * w, t.H) for i in range(n)]

    def _tab_bar(self, img):
        top = t.CONTENT_BOTTOM + 2
        dr.rrect(img, (6, top, t.W - 6, t.H - 4), 17, dr.mix(t.BG, t.CARD, 0.95))
        unread = (self.store.get("snapshot") or {}).get("unread") or 0
        for i, box in enumerate(self._tab_boxes()):
            page = self.stacks[i][0]
            cx = (box[0] + box[2]) / 2
            on = i == self.tab
            if on:
                dr.rrect(img, (box[0] + 1, top + 3, box[2] - 1, t.H - 7), 13, t.CARD_PRESSED)
            tint = t.BLUE if on else t.LABEL
            dr.icon(img, cx, top + 12, page.tab_icon, 14, tint)
            dr.text(img, (cx, top + 27), page.title, (8, "semibold"), tint, anchor="ms")
            if page.title == "Messages" and unread:
                s = str(min(unread, 99))
                bw = max(13, dr.width(s, (8, "bold")) + 7)
                dr.rrect(img, (cx + 3, top + 2, cx + 3 + bw, top + 15), 7, t.RED)
                dr.text(img, (cx + 3 + bw / 2, top + 9), s, (8, "bold"), anchor="mm")

    def _banner(self, img, s, tint):
        w = dr.width(s, t.CAPTION) + 28
        x0 = (t.W - w) / 2
        dr.rrect(img, (x0, t.STATUS_H + 2, x0 + w, t.STATUS_H + 22), 10, dr.mix(t.BG, tint, 0.3))
        dr.icon(img, x0 + 11, t.STATUS_H + 12, "triangle-alert", 10, tint)
        dr.text(img, (x0 + 19, t.STATUS_H + 16), s, t.CAPTION, t.LABEL)

    def _toast(self, img):
        s = self.toast["text"]
        lines = wrap(s, t.CAPTION, t.W - 60, max_lines=3)
        h = 12 + 14 * len(lines)
        w = max(dr.width(line, t.CAPTION) for line in lines) + 24
        x0, y1 = (t.W - w) / 2, t.CONTENT_BOTTOM - 6
        dr.rrect(img, (x0, y1 - h, x0 + w, y1), 12, t.CARD_PRESSED)
        for i, line in enumerate(lines):
            dr.text(img, (t.W / 2, y1 - h + 17 + 14 * i), line, t.CAPTION, self.toast["tint"], anchor="ms")

    def _dialog(self, img):
        d = self.dialog
        self._dim_all(img, 0.55)
        w = 200
        msg = wrap(d.get("message") or "", t.CAPTION, w - 28)
        h = 22 + 18 + 14 * len(msg) + 12 + 38
        x0, y0 = (t.W - w) / 2, (t.H - h) / 2
        dr.rrect(img, (x0, y0, x0 + w, y0 + h), 14, t.CARD_PRESSED)
        dr.text(img, (t.W / 2, y0 + 26), d["title"], (13, "semibold"), anchor="ms", max_w=w - 20)
        for i, line in enumerate(msg):
            dr.text(img, (t.W / 2, y0 + 44 + 14 * i), line, t.CAPTION, t.LABEL2, anchor="ms")
        by = y0 + h - 38
        img.paste(t.SEPARATOR, (int(x0), int(by), int(x0 + w), int(by + 1)))
        buttons = d["buttons"]
        bw = w / len(buttons)
        d["_buttons"] = []
        for i, (label, tint, fn) in enumerate(buttons):
            bx = x0 + i * bw
            if i:
                img.paste(t.SEPARATOR, (int(bx), int(by), int(bx + 1), int(y0 + h)))
            weight = "semibold" if i == len(buttons) - 1 else "medium"
            dr.text(img, (bx + bw / 2, by + 19), label, (13, weight), tint, anchor="mm")
            d["_buttons"].append(((bx, by, bx + bw, y0 + h), fn))

    def _dim_all(self, img, f):
        img.paste(Image.blend(img, Image.new("RGB", img.size, t.BG), f), (0, 0))

    def _busy(self, img):
        self._dim_all(img, 0.5)
        b = self.busy
        w, h = 150, 74
        x0, y0 = (t.W - w) / 2, (t.H - h) / 2
        dr.rrect(img, (x0, y0, x0 + w, y0 + h), 14, t.CARD_PRESSED)
        phase = ((time.monotonic() - b["start"]) * 1.2) % 1
        dr.spinner(img, t.W / 2, y0 + 26, phase)
        secs = int(time.monotonic() - b["start"])
        label = b["label"] + (f" {secs}s" if secs >= 3 else "")
        dr.text(img, (t.W / 2, y0 + 58), label, t.CAPTION, t.LABEL2, anchor="ms", max_w=w - 16)


def run(app, panel, touch, power=None, ubus_keys=None):
    """The screen's loop. It waits for something to happen (a touch, the power key, the
    router's news, the next minute), and draws only then: the router's news at most once a
    second, a touch at once, an animation at 50 frames a second. Dark, it draws nothing and
    wakes only for the power key.

    `power` is the key read directly; it's started only if GL's low-power monitor doesn't pass
    the key on over ubus (`ubus_keys`), so a press is never taken twice."""
    last = 0.0
    dark = False
    started = time.monotonic()
    if app.display:
        app.display.wake(app.settings.brightness if app.settings else 100)
    app.store.on_change = app.kick.set
    direct = None
    while True:
        now = time.monotonic()
        via_ubus = ubus_keys is not None and ubus_keys.is_set()
        if direct is None and power is not None and not via_ubus and now - started > 5:
            direct, power = power(), None   # no word from GL's monitor: read the key itself
        if direct is not None and via_ubus:
            direct = None                   # GL's monitor brings it now: once is enough
        while direct is not None and not direct.events.empty():
            app.power(direct.events.get_nowait())
        while not app.pending_keys.empty():
            kind = app.pending_keys.get_nowait()
            if kind == "reload":
                app.reload_settings()
            elif kind == "wake":
                app.wake()
            else:
                app.power(kind)
        while not touch.events.empty():
            try:
                app.handle(*touch.events.get_nowait())
            except Exception:
                traceback.print_exc()
        moving = app.step(now)
        if app.asleep:
            if not dark:
                # Black before the panel sleeps: waking never flashes what was there.
                panel.show(Image.new("RGB", (t.W, t.H), t.BG))
                dark = True
            app.kick.wait(5)
            app.kick.clear()
            continue
        if dark:
            dark = False
            app.urgent = True
        if moving:
            if now - last >= FRAME:
                panel.show(app.frame())
                app.dirty = app.urgent = False
                last = now
            time.sleep(0.004)
            continue
        if app.dirty and (app.urgent or now - last >= IDLE_REDRAW):
            panel.show(app.frame())
            app.dirty = app.urgent = False
            last = now
            continue
        # Nothing to do: sleep until something happens, a pending redraw is due, or the next
        # minute (the clock, the screen timeout).
        wait = 60 - time.localtime().tm_sec
        if app.dirty:
            wait = max(0.05, IDLE_REDRAW - (now - last))
        if app.toast:
            wait = min(wait, max(0.05, app.toast["until"] - now))
        if app.settings and not app.settings.always_on:
            wait = min(wait, max(0.5, app.settings.timeout - (now - app.last_touch)))
        app.kick.wait(wait)
        app.kick.clear()
