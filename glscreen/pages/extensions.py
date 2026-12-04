"""Router extensions on the screen (gllinkd's `/v1/ext`): each one's page, drawn from what it
declares (switches, choices, readings, buttons), and its card as an Overview tile. Nothing
here knows OpenClash or any other extension: they describe themselves."""

from urllib.parse import quote

from .. import draw as dr
from .. import theme as t
from ..app import Page

# SF Symbols the extensions name, as Lucide's.
SYMBOLS = {"paperplane.fill": "send", "arrow.triangle.branch": "split", "globe": "globe",
           "arrow.down": "arrow-down", "arrow.up": "arrow-up", "link": "link", "timer": "timer",
           "cpu": "cpu", "arrow.clockwise": "refresh-cw", "trash": "trash-2"}


def icon_of(symbol, fallback="puzzle"):
    return SYMBOLS.get(symbol or "", fallback)


def rate(v):
    """Bytes a second, as the app writes a speed."""
    if v is None:
        return "—"
    v = float(v)
    for unit, size in (("MB/s", 1e6), ("KB/s", 1e3)):
        if v >= size:
            return f"{v / size:.1f} {unit}"
    return f"{v:.0f} B/s"


def shown(entity):
    """An entity's value in words."""
    v = entity.get("value")
    if v is None:
        return "—"
    unit = entity.get("unit")
    if unit == "B/s":
        return rate(v)
    if entity.get("kind") == "switch":
        return "On" if v else "Off"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v} {unit}" if unit else str(v)


def extensions(store):
    return store.get("ext") or []


def find(store, ext_id):
    return next((e for e in extensions(store) if e.get("id") == ext_id), None)


def set_entity(app, ext, entity, value):
    path = f"/v1/ext/{quote(ext['id'])}/entities/{quote(entity['id'], safe='/')}"
    app.act(f"{entity['name']}…", lambda: app.store.client.put(path, {"value": value}),
            f"{entity['name']}: {value if not isinstance(value, bool) else ('On' if value else 'Off')}",
            refresh=("ext",))


def press(app, ext, entity):
    path = f"/v1/ext/{quote(ext['id'])}/press/{quote(entity['id'], safe='/')}"
    app.act(f"{entity['name']}…", lambda: app.store.client.post(path), entity["name"], refresh=("ext",))


def card_tiles(app):
    """Overview tiles for the extensions' cards."""
    tiles = []
    for ext in extensions(app.store):
        if ext.get("state") != "running":
            continue
        by_id = {e["id"]: e for e in ext.get("entities") or []}
        for card in ext.get("cards") or []:
            ents = [by_id[i] for i in card.get("entities") or [] if i in by_id]
            if not ents:
                continue
            head = next((e for e in ents if e.get("kind") == "switch"), ents[0])
            rest = [shown(e) for e in ents if e is not head and e.get("kind") == "choice"][:2]
            on = head.get("kind") != "switch" or bool(head.get("value"))
            tiles.append({"icon": icon_of(card.get("symbol")), "tint": t.TEAL if on else t.LABEL2,
                          "caption": card.get("title") or ext.get("name"),
                          "value": shown(head), "dot": t.GREEN if on and head.get("kind") == "switch" else None,
                          "detail": " · ".join(rest) if on else (ext.get("status") or ""),
                          "tap": lambda x=ext["id"]: app.push(Extension(app, x))})
    return tiles


class Extension(Page):
    """One extension: its status, then its controls by kind."""
    sources = ("ext",)

    def __init__(self, app, ext_id, back="More"):
        super().__init__(app)
        self.ext_id = ext_id
        self.back_title = back if app.tab == 4 else "Overview"

    def paint(self, p):
        p.back(self.back_title, self.app.pop)
        ext = find(self.store, self.ext_id)
        if not ext:
            p.large_title("Extension")
            p.note("It isn't on the router any more.")
            return
        p.large_title(ext.get("name") or ext["id"], detail=ext.get("status"))
        if ext.get("state") != "running":
            p.note({"stopped": "Starting again…", "crashed": "It kept quitting. Turn it off and on in GL-Link.",
                    "off": "It's turned off. Turn it on in GL-Link."}.get(ext.get("state"), ""), t.ORANGE)
            return
        # Its everyday controls only: sectioned ones (its settings) are for the apps.
        ents = [e for e in ext.get("entities") or [] if not e.get("section")]
        controls = [e for e in ents if e.get("kind") in ("switch", "choice", "text")]
        readings = [e for e in ents if e.get("kind") == "reading"]
        buttons = [e for e in ents if e.get("kind") == "button"]
        if controls:
            p.group([self._row(ext, e) for e in controls])
        if readings:
            p.section("Now")
            p.group([{"icon": icon_of(e.get("symbol"), "activity"), "icon_tint": t.LABEL2,
                      "label": e["name"], "value": shown(e) if e.get("available", True) else "—"}
                     for e in readings])
        if buttons:
            p.section("Actions")
            p.group([{"icon": icon_of(e.get("symbol"), "circle-dot"), "icon_tint": t.BLUE,
                      "label": e["name"], "tint": t.BLUE if e.get("available", True) else t.LABEL3,
                      "chevron": False,
                      "tap": (lambda e=e: self._press(ext, e)) if e.get("available", True) else None}
                     for e in buttons])

    def _row(self, ext, e):
        live = e.get("available", True)
        row = {"icon": icon_of(e.get("symbol"), "settings"), "icon_tint": t.BLUE if live else t.LABEL3,
               "label": e["name"], "tint": t.LABEL if live else t.LABEL3}
        if e["kind"] == "switch":
            on = bool(e.get("value"))
            row.update(switch=on, on_switch=lambda: self._switch(ext, e, not on))
        elif e["kind"] == "text":
            row.update(value=e.get("value") or "Not Set",
                       tap=(lambda: self._type(ext, e)) if live else None)
        else:
            row.update(value=shown(e), tap=(lambda: self.app.push(Choice(self.app, ext["id"], e["id"]))) if live else None)
        return row

    def _type(self, ext, e):
        """A text control (a subscription URL): typed on the keyboard; never prefilled when
        it holds a secret."""
        from .keyboard import Keyboard

        def done(text):
            self.app.pop()
            set_entity(self.app, ext, e, text.strip())
        self.app.push(Keyboard(self.app, e["name"], "Save", done, secret=False, min_len=1))

    def _switch(self, ext, e, on):
        if not on and e.get("confirm"):
            self.app.confirm(f"Turn Off {e['name']}?", e["confirm"], "Turn Off",
                             lambda: set_entity(self.app, ext, e, False), destructive=True)
        else:
            set_entity(self.app, ext, e, on)

    def _press(self, ext, e):
        if e.get("confirm"):
            self.app.confirm(f"{e['name']}?", e["confirm"], e["name"].split()[0],
                             lambda: press(self.app, ext, e))
        else:
            press(self.app, ext, e)


class Choice(Page):
    """A choice's options, the current one checked, as iOS's picker page."""
    sources = ("ext",)

    def __init__(self, app, ext_id, entity_id):
        super().__init__(app)
        self.ext_id, self.entity_id = ext_id, entity_id

    def paint(self, p):
        ext = find(self.store, self.ext_id) or {}
        e = next((x for x in ext.get("entities") or [] if x["id"] == self.entity_id), None)
        p.back(ext.get("name", "Back"), self.app.pop)
        if not e:
            p.large_title("Gone")
            return
        p.large_title(e["name"])
        p.group([{"label": o, "check": o == e.get("value"), "chevron": False,
                  "tap": None if o == e.get("value") else (lambda o=o: self._pick(ext, e, o))}
                 for o in e.get("options") or []])

    def _pick(self, ext, e, o):
        self.app.pop()
        set_entity(self.app, ext, e, o)
