"""Internet: the uplinks in the order the router tries them, and which one is in use."""

from .. import fmt
from .. import theme as t
from ..app import Page
from .common import in_use


class Internet(Page):
    title = "Internet"
    sources = ("wan",)

    def paint(self, p):
        p.back("Overview", self.app.pop)
        wan = self.store.get("wan") or {}
        policy = {"failover": "Failover", "balance": "Load Balance"}.get(wan.get("policy"), "—")
        p.large_title("Internet", detail=policy)
        used = in_use(wan)
        rows = []
        for i in sorted(wan.get("interfaces") or [], key=lambda i: i.get("priority", 99)):
            kind = i.get("kind")
            if used is i:
                pills, tint = [("In Use", t.BLUE)], t.GREEN
            elif i.get("online"):
                pills, tint = [("Online", t.GREEN)], t.GREEN
            elif i.get("available"):
                pills, tint = [("Offline", t.ORANGE)], t.ORANGE
            else:
                pills, tint = [], t.LABEL3
            rows.append({"icon": fmt.UPLINK_ICON.get(kind, "globe"), "icon_tint": tint,
                         "label": fmt.UPLINK.get(kind, kind), "pills": pills,
                         "detail": i.get("detail") or ("Not connected" if not i.get("available") else None)})
        p.section("Uplinks")
        p.group(rows)
        p.button("Wi-Fi Repeater…", self._repeater)
        if wan.get("policy") == "failover":
            p.note("The first one online carries the internet; the others wait in this order.")

    def _repeater(self):
        from .repeater import Repeater
        self.app.push(Repeater(self.app, back="Internet"))
