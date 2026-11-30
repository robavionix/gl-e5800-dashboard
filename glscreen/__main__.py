"""python3 -m glscreen [--preview DIR]

On the router: draws on /dev/fb0 and reads /dev/input/event0, with data from gllinkd on its
loopback. --preview renders each page to PNGs from the same live data, without the hardware.
"""

import argparse
import os
import sys
import time

from . import theme as t
from .api import Client, Store
from .app import App, run
from .pages.cellular import Cellular, Slot
from .pages.internet import Internet
from .pages.messages import Messages, Thread, conversations
from .pages.more import More
from .pages.overview import Overview
from .pages.router import Router

TABS = [Overview, Cellular, Router, Messages, More]


def main():
    ap = argparse.ArgumentParser(prog="glscreen")
    ap.add_argument("--api", default=os.environ.get("GLSCREEN_API", "https://127.0.0.1:9443"))
    ap.add_argument("--token-file", default="/etc/gl-link/screen.token")
    ap.add_argument("--cert", default="/etc/gl-link/tls/cert.pem")
    ap.add_argument("--fb", default="/dev/fb0")
    ap.add_argument("--touch", default="/dev/input/event0")
    ap.add_argument("--power-key", default="/dev/input/event1")
    ap.add_argument("--preview", metavar="DIR")
    args = ap.parse_args()
    try:
        with open(args.token_file) as f:
            token = f.read().strip()
    except OSError as e:
        sys.exit(f"glscreen: no token ({e}). Pair the screen: gllinkd devices local screen")
    client = Client(args.api, token, args.cert if args.api.startswith("https") else None)
    store = Store(client)
    if args.preview:
        preview(App(store, TABS), store, args.preview)
        return
    from .hw import Panel, Touch
    from .power import Display, GlScreenObject, PowerKey, Settings
    app = App(store, TABS, Settings(), Display())

    def on_key(kind):
        app.pending_keys.put(kind)
        app.kick.set()

    obj = GlScreenObject(on_reload=lambda: on_key("reload"), on_wake=lambda: on_key("wake"), on_key=on_key)
    run(app, Panel(args.fb), Touch(args.touch, kick=app.kick.set),
        lambda: PowerKey(args.power_key, kick=app.kick.set), ubus_keys=obj.registered)


def preview(app, store, out):
    """Each page, a pushed page, an alert and the spinner, as PNGs at 2x."""
    os.makedirs(out, exist_ok=True)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not all(store.get(k) is not None for k in ("snapshot", "wan", "sms")):
        time.sleep(0.3)

    def shot(name):
        app.step(time.monotonic())
        app.frame().resize((t.W * 2, t.H * 2)).save(os.path.join(out, f"{name}.png"))

    for i, cls in enumerate(TABS):
        app.tab = i
        shot(f"{i + 1}-{cls.title.lower()}")
    app.tab = 0
    app.stacks[0].append(Internet(app))
    shot("6-internet")
    app.stacks[0][1:] = [Slot(app, "sim1")]
    shot("7-sim")
    app.stacks[0][1:] = []
    convs = conversations(store.get("sms"))
    if convs:
        app.tab = 3
        app.stacks[3].append(Thread(app, convs[0]["last"].get("peer")))
        shot("8-thread")
        app.stacks[3][1:] = []
    from .pages.alerts import Alerts
    from .pages.keyboard import Keyboard
    from .pages.repeater import Repeater
    from .pages.vpn import Vpn
    from .pages.wifi import Wifi
    app.tab = 4
    for n, page in (("11-wifi", Wifi(app)), ("12-vpn", Vpn(app)), ("13-alerts", Alerts(app)),
                    ("15-keyboard", Keyboard(app, "Password for Cabin", "Join", None, True, 8))):
        app.stacks[4][1:] = [page]
        shot(n)
    rep = Repeater(app, back="More")
    try:
        rep.result = store.client.call("GET", "/v1/wan/repeater/networks", timeout=30)
    except Exception as e:
        rep.error = str(e)
    app.stacks[4][1:] = [rep]
    shot("14-repeater")
    app.stacks[4][1:] = []
    from .lock import Lock
    app.lock = Lock("0000")
    app.lock.entry = "00"
    shot("16-lock")
    app.lock = None
    app.tab = 1
    app.confirm("Use eSIM?", "Cellular data drops for a few seconds while the modem switches.",
                "Switch", None)
    shot("9-alert")
    app.dialog = None
    app.busy = {"label": "Switching SIM…", "start": time.monotonic() - 0.3}
    shot("10-busy")


if __name__ == "__main__":
    main()
