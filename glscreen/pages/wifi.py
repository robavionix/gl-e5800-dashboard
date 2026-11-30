"""Wi-Fi: the router's networks on and off, and what the repeater is joined to."""

from urllib.parse import quote

from .. import theme as t
from ..app import Page


class Wifi(Page):
    title = "Wi-Fi"
    sources = ("wifi",)

    def paint(self, p):
        p.back("More", self.app.pop)
        wifi = self.store.get("wifi")
        p.large_title("Wi-Fi")
        if wifi is None:
            err = self.store.errors.get("wifi")
            p.note(err or "Loading…", t.ORANGE if err else t.LABEL2)
            return
        nets = wifi.get("networks") or []
        main = [n for n in nets if not n.get("guest")]
        guest = [n for n in nets if n.get("guest")]
        for title, group in (("Networks", main), ("Guest", guest)):
            if not group:
                continue
            p.section(title)
            p.group([{"icon": "wifi", "icon_tint": t.BLUE if n.get("enabled") else t.LABEL3,
                      "label": n.get("ssid") or n.get("name"), "detail": n.get("band"),
                      "switch": bool(n.get("enabled")),
                      "on_switch": lambda n=n: self._toggle(n)} for n in group])
        p.note("Turning off the network your phone is on disconnects it.")
        up = wifi.get("uplink")
        p.section("Wi-Fi Repeater")
        p.group([{"icon": "wifi", "icon_tint": t.GREEN if up else t.LABEL3,
                  "label": up.get("ssid") if up else "Not Joined",
                  "detail": " · ".join(x for x in (up.get("band"), f"{up['signal']} dBm" if up.get("signal") else None) if x) if up else "Join a network",
                  "tap": self._repeater}])

    def _repeater(self):
        from .repeater import Repeater
        self.app.push(Repeater(self.app, back="Wi-Fi"))

    def _toggle(self, n):
        on = not n.get("enabled")
        ssid = n.get("ssid") or n.get("name")

        def go():
            self.app.act(("Turning on " if on else "Turning off ") + ssid + "…",
                         lambda: self.store.client.put(f"/v1/wifi/networks/{quote(n['name'])}", {"enabled": on}),
                         f"{ssid} {'on' if on else 'off'}", refresh=("wifi",))
        if on:
            go()
        else:
            self.app.confirm(f"Turn Off {ssid}?", "Devices on it disconnect.", "Turn Off", go, True)
