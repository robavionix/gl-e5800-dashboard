"""Router: Health (as the app's Health page) and the system's readings."""

from .. import draw as dr
from .. import fmt
from .. import theme as t
from ..app import Page
from .common import health_of

LEVEL = {"healthy": ("Healthy", t.GREEN, "heart-pulse"),
         "partial": ("Partial", t.ORANGE, "triangle-alert"),
         "critical": ("Critical", t.RED, "circle-alert")}


class Router(Page):
    title = "Router"
    tab_icon = "router"
    sources = ("snapshot", "health")

    def paint(self, p):
        snap = self.store.get("snapshot") or {}
        system = snap.get("system") or {}
        dev = snap.get("device") or {}
        p.large_title("Router", detail=" · ".join(x for x in (dev.get("name"), dev.get("model")) if x))
        self._health(p)
        mem = None
        if system.get("mem_total_kb") and system.get("mem_avail_kb") is not None:
            mem = 1 - system["mem_avail_kb"] / system["mem_total_kb"]
        store = None
        if system.get("storage_total_kb") and system.get("storage_avail_kb") is not None:
            store = 1 - system["storage_avail_kb"] / system["storage_total_kb"]
        load = system.get("load") or []
        cpu = system.get("cpu_pct")
        bat = snap.get("battery") or {}
        temp = system.get("cpu_temp_c") or bat.get("temp_c")
        p.tiles([
            {"icon": "cpu", "tint": t.BLUE, "caption": "CPU",
             "value": f"{round(cpu)}%" if cpu is not None else (f"{load[0]:.2f}" if load else "—"),
             "detail": "Load " + " · ".join(f"{x:.1f}" for x in load[1:]) if cpu is None and load else "",
             "meter": cpu / 100 if cpu is not None else None},
            {"icon": "memory-stick", "tint": t.PURPLE, "caption": "Memory", "value": fmt.percent(mem),
             "detail": f"{fmt.data((system.get('mem_total_kb') or 0) * 1024)} total" if mem is not None else "",
             "meter": mem, "meter_tint": t.ORANGE if (mem or 0) > 0.85 else t.PURPLE},
            {"icon": "thermometer", "tint": t.ORANGE, "caption": "Temperature",
             "value": f"{round(temp)} °C" if temp is not None else "—",
             "detail": "Processor" if system.get("cpu_temp_c") else ("Battery" if temp else "")},
            {"icon": "hard-drive", "tint": t.TEAL, "caption": "Storage", "value": fmt.percent(store),
             "detail": f"{fmt.data((system.get('storage_avail_kb') or 0) * 1024)} free" if store is not None else "",
             "meter": store},
            {"icon": "clock", "tint": t.INDIGO, "caption": "Uptime",
             "value": fmt.span(system["uptime_s"]) if system.get("uptime_s") else "—", "detail": ""},
            {"icon": "info", "tint": t.LABEL2, "caption": "Firmware",
             "value": system.get("firmware") or dev.get("firmware") or "—", "detail": "GL.iNet"},
        ])
        h = self.store.get("health")
        if h and h.get("services"):
            down = [s for s in h["services"] if s.get("state") != "running"]
            p.section("Services")
            if down:
                p.group([{"label": s.get("title") or s.get("name"),
                          "pills": [("Restarting", t.ORANGE) if s.get("state") == "restarting"
                                    else ("Down", t.RED)]} for s in down])
            running = len(h["services"]) - len(down)
            p.note(f"{running} of {len(h['services'])} watched services running.")

    def _health(self, p):
        level, line = health_of(self.store)
        title, tint, icon = LEVEL.get(level, ("Checking…", t.LABEL2, "heart-pulse"))
        box = p.card(52)
        x0, y0 = box[0], box[1]
        dr.circle(p.img, x0 + 24, y0 + 26, 14, dr.mix(t.CARD, tint, 0.25))
        dr.icon(p.img, x0 + 24, y0 + 26, icon, 15, tint)
        dr.text(p.img, (x0 + 46, y0 + 23), title, t.VALUE, tint)
        dr.text(p.img, (x0 + 46, y0 + 39), line or "", t.CAPTION, t.LABEL2, max_w=box[2] - x0 - 56)
