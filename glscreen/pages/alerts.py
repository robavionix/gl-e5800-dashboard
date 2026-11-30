"""Alerts: what GL-Link raised about the router (battery low, a data limit near, a SIM
without service, an outage), newest first."""

from .. import draw as dr
from .. import fmt
from .. import theme as t
from ..app import Page
from ..ui import wrap

ICON = {"battery_low": ("battery-low", t.RED), "data_limit": ("gauge", t.ORANGE),
        "no_service": ("signal", t.ORANGE), "internet_down": ("globe", t.ORANGE),
        "uplink_changed": ("arrow-left-right", t.BLUE), "automation_ran": ("zap", t.PURPLE),
        "automation_notice": ("zap", t.ORANGE)}


def alerts_of(store):
    """The router's recent alerts, with any raised since they were read; newest first."""
    seen, out = set(), []
    for a in (store.get("alerts") or []) + list(store.live_alerts):
        key = (a.get("kind"), a.get("ts"), a.get("title"))
        if key not in seen:
            seen.add(key)
            out.append(a)
    return sorted(out, key=lambda a: a.get("ts", 0), reverse=True)


class Alerts(Page):
    title = "Alerts"
    sources = ("alerts",)

    def paint(self, p):
        p.back("More", self.app.pop)
        items = alerts_of(self.store)
        p.large_title("Alerts")
        if not items:
            p.space(24)
            dr.icon(p.img, t.W / 2, p.y + 14, "bell", 28, t.LABEL3)
            dr.text(p.img, (t.W / 2, p.y + 48), "No Alerts", t.TITLE, t.LABEL2, anchor="ms")
            p.space(56)
            p.note("Battery, data, service and outage alerts show here as GL-Link raises them.")
            return
        for a in items[:20]:
            icon, tint = ICON.get(a.get("kind"), ("triangle-alert", t.ORANGE))
            lines = wrap(a.get("body") or "", t.CAPTION, t.W - 2 * t.MARGIN - 44, max_lines=3)
            box = p.card(34 + 14 * len(lines))
            x0, y0 = box[0], box[1]
            dr.icon(p.img, x0 + 17, y0 + 17, icon, 15, tint)
            ww = dr.text(p.img, (box[2] - 10, y0 + 21), fmt.ago(a.get("ts")), t.CAPTION, t.LABEL2, anchor="rs")
            dr.text(p.img, (x0 + 34, y0 + 21), a.get("title") or "", (13, "semibold"),
                    max_w=box[2] - x0 - 50 - ww)
            for i, line in enumerate(lines):
                dr.text(p.img, (x0 + 34, y0 + 37 + 14 * i), line, t.CAPTION, t.LABEL2)
