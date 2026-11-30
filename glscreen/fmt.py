"""Numbers in words, as the app writes them."""

import time


def data(n):
    """Bytes, decimal as iOS counts them: "7.31 GB", "400.5 MB"."""
    if n is None:
        return "—"
    for unit, size in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= size:
            v = n / size
            return f"{v:.2f} {unit}" if v < 10 else f"{v:.1f} {unit}" if v < 100 else f"{v:.0f} {unit}"
    return f"{n} bytes"


def span(seconds):
    """A short duration: "45s", "12m", "3h 5m", "2d 4h"."""
    s = int(seconds or 0)
    if s < 60:
        return f"{s}s"
    m = s // 60
    if m < 60:
        return f"{m}m"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h}h {m}m" if m else f"{h}h"
    d, h = divmod(h, 24)
    return f"{d}d {h}h" if h else f"{d}d"


def ago(ts):
    if not ts:
        return ""
    d = time.time() - ts
    if d < 60:
        return "Now"
    if d < 86400:
        return span(d) + " ago" if d < 3600 else time.strftime("%H:%M", time.localtime(ts))
    if d < 7 * 86400:
        return time.strftime("%a", time.localtime(ts))
    return time.strftime("%-d %b", time.localtime(ts))


def percent(f):
    return "—" if f is None else f"{round(f * 100)}%"


SLOT_LABEL = {"sim1": "SIM 1", "sim2": "SIM 2", "esim": "eSIM"}
UPLINK = {"ethernet": "Ethernet", "repeater": "Wi-Fi", "tethering": "USB Tethering",
          "cellular": "Cellular"}
UPLINK_ICON = {"ethernet": "ethernet-port", "repeater": "wifi", "tethering": "usb",
               "cellular": "radio-tower"}
