"""More: Wi-Fi, the repeater, VPN and alerts; this screen; restarting the router."""

from .. import theme as t
from ..app import Page
from .alerts import alerts_of


def use_gl_screen(app):
    """Hands the panel to GL's screen, through gllinkd (`PUT /v1/system/screen`)."""
    app.confirm("Use GL's Screen?",
                "GL-Link's screen stops. Switch back from GL-Link on your iPhone or Mac.",
                "Use GL's", lambda: app.act(
                    "Switching…", lambda: app.store.client.put("/v1/system/screen", {"ui": "gl"}),
                    "GL's screen is starting"))


class More(Page):
    title = "More"
    tab_icon = "ellipsis"
    sources = ("settings", "wifi", "vpn", "alerts", "ext")

    def paint(self, p):
        p.large_title("More")
        wifi = self.store.get("wifi") or {}
        on = sum(1 for n in wifi.get("networks") or [] if n.get("enabled"))
        up = wifi.get("uplink")
        client = (self.store.get("vpn") or {}).get("client") or {}
        vpn_state = {"connected": "On", "connecting": "Connecting"}.get(client.get("state"), "Off")
        alerts = alerts_of(self.store)
        p.section("Network")
        p.group([
            {"icon": "wifi", "icon_tint": t.BLUE, "label": "Wi-Fi",
             "value": f"{on} on" if wifi else None, "tap": self._open("wifi")},
            {"icon": "radio-receiver", "icon_tint": t.GREEN, "label": "Wi-Fi Repeater",
             "value": up.get("ssid") if up else "Off", "tap": self._open("repeater")},
            {"icon": "shield", "icon_tint": t.INDIGO, "label": "VPN", "value": vpn_state,
             "tap": self._open("vpn")},
            {"icon": "bell", "icon_tint": t.RED, "label": "Alerts",
             "value": str(len(alerts)) if alerts else None, "tap": self._open("alerts")},
        ])
        from .extensions import Extension, extensions, icon_of
        exts = extensions(self.store)
        if exts:
            p.section("Extensions")
            p.group([{"icon": icon_of(x.get("symbol")), "icon_tint": t.TEAL, "label": x.get("name"),
                      "value": {"running": None, "off": "Off", "crashed": "Stopped"}.get(x.get("state"), "…"),
                      "detail": x.get("status"),
                      "tap": lambda i=x["id"]: self.app.push(Extension(self.app, i))} for x in exts])
        p.section("This Screen")
        p.group([
            {"icon": "monitor-smartphone", "icon_tint": t.BLUE, "label": "Use GL's Screen",
             "tap": lambda: use_gl_screen(self.app)},
        ])
        p.note("Brightness, the timeout and the passcode are GL's screen settings, in GL's web "
               "admin panel.")
        p.section("Router")
        p.group([
            {"icon": "rotate-ccw", "icon_tint": t.ORANGE, "label": "Restart", "chevron": False,
             "tap": self._restart},
        ])
        fw = ((self.store.get("settings") or {}).get("firmware") or {}).get("version")
        if fw:
            p.note(f"Firmware {fw}. Everything else is in GL-Link on your iPhone or Mac.")

    def _open(self, which):
        def go():
            if which == "wifi":
                from .wifi import Wifi
                self.app.push(Wifi(self.app))
            elif which == "repeater":
                from .repeater import Repeater
                self.app.push(Repeater(self.app, back="More"))
            elif which == "vpn":
                from .vpn import Vpn
                self.app.push(Vpn(self.app))
            else:
                from .alerts import Alerts
                self.app.push(Alerts(self.app))
        return go

    def _restart(self):
        self.app.confirm(
            "Restart the Router?",
            "Everything connected loses internet for about a minute.", "Restart",
            lambda: self.app.act("Restarting…", lambda: self.store.client.post("/v1/system/reboot"),
                                 "Restarting: back in about a minute"), destructive=True)
