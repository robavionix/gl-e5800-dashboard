"""Overview: the router at a glance, in the app's tiles."""

from .. import fmt
from .. import theme as t
from ..app import Page
from .common import health_of, in_use, slot_tile


class Overview(Page):
    title = "Overview"
    tab_icon = "gauge"
    sources = ("snapshot", "wan", "health", "ext")

    def signature(self):
        snap = self.store.get("snapshot") or {}
        dev = snap.get("device") or {}
        return repr((dev.get("name"), dev.get("model"),
                     [{k: v for k, v in tile.items() if not callable(v)} for tile in self._tiles()]))

    def paint(self, p):
        dev = (self.store.get("snapshot") or {}).get("device") or {}
        p.large_title(dev.get("name") or "Router", badge=dev.get("model"))
        p.tiles(self._tiles())

    def _tiles(self):
        snap = self.store.get("snapshot") or {}
        system = snap.get("system") or {}
        tiles = [self._internet(), self._battery(snap.get("battery"))]
        live = next((s for s in snap.get("slots") or [] if s.get("active")), None)
        tiles.append(slot_tile(self.app, live) if live else None)
        tiles.append(self._health())
        tiles.append({"icon": "users", "tint": t.TEAL, "caption": "Devices",
                      "value": str(system.get("clients", "—")), "detail": "Connected"})
        tiles.append({"icon": "clock", "tint": t.INDIGO, "caption": "Uptime",
                      "value": fmt.span(system.get("uptime_s")) if system.get("uptime_s") else "—",
                      "detail": f"Firmware {system['firmware']}" if system.get("firmware") else ""})
        from .extensions import card_tiles
        tiles.extend(card_tiles(self.app))
        return [x for x in tiles if x]

    def _internet(self):
        wan = self.store.get("wan") or {}
        iface = in_use(wan)
        caption = "Internet"
        if not iface:
            return {"icon": "globe", "tint": t.RED, "caption": caption, "value": "Offline",
                    "detail": "No uplink online", "tap": self._open_internet}
        return {"icon": fmt.UPLINK_ICON.get(iface["kind"], "globe"), "tint": t.GREEN,
                "caption": caption, "value": fmt.UPLINK.get(iface["kind"], iface["kind"]),
                "dot": t.GREEN, "detail": iface.get("detail") or "", "tap": self._open_internet}

    def _open_internet(self):
        from .internet import Internet
        self.app.push(Internet(self.app))

    @staticmethod
    def _battery(b):
        if not b:
            return None
        pct = b.get("percent") or 0
        charging = b.get("charging")
        low = pct <= 20 and not charging
        return {"icon": "battery-charging" if charging else "battery", "caption": "Battery",
                "tint": t.GREEN if charging else (t.RED if low else t.GREEN),
                "value": f"{pct}%", "detail": "Charging" if charging else "On battery",
                "meter": pct / 100, "meter_tint": t.RED if low else t.GREEN}

    def _health(self):
        level, detail = health_of(self.store)
        tint = {"healthy": t.GREEN, "partial": t.ORANGE, "critical": t.RED}.get(level, t.LABEL2)
        return {"icon": "heart-pulse", "tint": tint, "caption": "Health",
                "value": level.title() if level else "Checking",
                "detail": detail, "detail_tint": t.LABEL2 if level in (None, "healthy") else tint,
                "tap": lambda: self.app.select(2)}
