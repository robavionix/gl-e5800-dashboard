"""Messages: the texts the router's SIMs received, newest first; one, read in full."""

from .. import draw as dr
from .. import fmt
from .. import theme as t
from ..app import Page
from ..ui import wrap


def conversations(sms):
    """Newest message per sender, newest first, with the unread count."""
    by_peer = {}
    for m in sorted(sms or [], key=lambda m: m.get("ts", 0), reverse=True):
        c = by_peer.setdefault(m.get("peer", "?"), {"last": m, "unread": 0, "all": []})
        c["all"].append(m)
        if m.get("dir") == "in" and not m.get("read"):
            c["unread"] += 1
    return list(by_peer.values())


class Messages(Page):
    title = "Messages"
    tab_icon = "message-square"
    sources = ("sms",)

    def paint(self, p):
        convs = conversations(self.store.get("sms"))
        unread = sum(c["unread"] for c in convs)
        p.large_title("Messages", detail=f"{unread} unread" if unread else None)
        if self.store.get("sms") is None:
            p.note("Loading…")
            return
        if not convs:
            p.space(30)
            dr.icon(p.img, t.W / 2, p.y + 14, "message-square", 28, t.LABEL3)
            dr.text(p.img, (t.W / 2, p.y + 48), "No Messages", t.TITLE, t.LABEL2, anchor="ms")
            p.space(60)
            return
        box = p.card(52 * len(convs))
        y = box[1]
        for i, c in enumerate(convs):
            m = c["last"]
            if c["unread"]:
                dr.circle(p.img, t.MARGIN + 9, y + 16, 3.5, t.BLUE)
            when = fmt.ago(m.get("ts"))
            ww = dr.text(p.img, (t.W - t.MARGIN - 10, y + 19), when, t.CAPTION, t.LABEL2, anchor="rs")
            dr.text(p.img, (t.MARGIN + 18, y + 19), m.get("peer", ""), (13, "semibold"),
                    max_w=t.W - 2 * t.MARGIN - 40 - ww)
            dr.text(p.img, (t.MARGIN + 18, y + 37), (m.get("body") or "").replace("\n", " "),
                    t.CAPTION, t.LABEL2, max_w=t.W - 2 * t.MARGIN - 28)
            if i < len(convs) - 1:
                p.img.paste(t.SEPARATOR, (t.MARGIN + 18, y + 51, t.W - t.MARGIN, y + 52))
            r = t.RADIUS if i in (0, len(convs) - 1) else 0
            p.hit((t.MARGIN, y, t.W - t.MARGIN, y + 52),
                  lambda peer=m.get("peer"): self.app.push(Thread(self.app, peer)), r)
            y += 52


class Thread(Page):
    """One sender's messages, as bubbles; marked read on opening."""
    sources = ("sms",)

    def __init__(self, app, peer):
        super().__init__(app)
        self.peer = peer
        self.marked = False

    def appear(self):
        super().appear()
        unread = [m["seq"] for m in self.store.get("sms") or []
                  if m.get("peer") == self.peer and m.get("dir") == "in" and not m.get("read")]
        if unread:
            def mark():
                try:
                    self.store.client.post("/v1/sms/read", {"seqs": unread})
                finally:
                    self.store.refresh("sms", "snapshot")
            import threading
            threading.Thread(target=mark, daemon=True).start()

    def paint(self, p):
        p.back("Messages", self.app.pop)
        msgs = sorted((m for m in self.store.get("sms") or [] if m.get("peer") == self.peer),
                      key=lambda m: m.get("ts", 0))
        p.large_title(self.peer or "Unknown", detail=fmt.SLOT_LABEL.get((msgs[-1] if msgs else {}).get("slot"), ""))
        max_w = t.W - 2 * t.MARGIN - 50
        for m in msgs:
            lines = wrap(m.get("body") or "", t.BODY_REGULAR, max_w - 20)
            w = max(dr.width(line, t.BODY_REGULAR) for line in lines) + 20
            h = 12 + 17 * len(lines)
            mine = m.get("dir") == "out"
            x0 = t.W - t.MARGIN - w if mine else t.MARGIN
            dr.rrect(p.img, (x0, p.y, x0 + w, p.y + h), 14, t.BLUE if mine else t.CARD_PRESSED)
            for i, line in enumerate(lines):
                dr.text(p.img, (x0 + 10, p.y + 19 + 17 * i), line, t.BODY_REGULAR)
            p.y += h + 3
            stamp = fmt.ago(m.get("ts"))
            dr.text(p.img, (x0 + (w - 4 if mine else 4), p.y + 9), stamp, (9, "medium"), t.LABEL3,
                    anchor="rs" if mine else "ls")
            p.y += 16
