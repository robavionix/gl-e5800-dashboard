"""What several pages show the same way."""

from .. import fmt
from .. import theme as t


def in_use(wan):
    """The uplink carrying traffic: the first online one in priority order."""
    ifaces = sorted((wan or {}).get("interfaces") or [], key=lambda i: i.get("priority", 99))
    return next((i for i in ifaces if i.get("online")), None)


def health_of(store):
    """(level, a line about it) from the full health, else the snapshot's summary."""
    h = store.get("health")
    if h:
        issues = h.get("issues") or []
        if issues:
            return h.get("level"), issues[0].get("text", "")
        services = h.get("services") or []
        running = sum(1 for s in services if s.get("state") == "running")
        return h.get("level"), f"{running} of {len(services)} services running"
    summary = ((store.get("snapshot") or {}).get("system") or {}).get("health")
    if summary:
        return summary.get("level"), summary.get("issue") or (
            f"{summary.get('running')} of {summary.get('watched')} services running")
    return None, "Not reported yet"


def usage_share(slot):
    u, lim = slot.get("usage_bytes"), slot.get("limit_bytes")
    return u / max(lim, 1) if u is not None and lim else None


def slot_tile(app, slot):
    """A SIM as Overview's tile shows it."""
    label = fmt.SLOT_LABEL.get(slot["slot"], slot["slot"])
    sig = slot.get("signal") or {}
    bars = sig.get("bars")
    parts = [sig["network_type"]] if sig.get("network_type") else []
    share = usage_share(slot)
    if share is not None:
        parts.append(f"{fmt.percent(share)} used")
    elif slot.get("usage_bytes") is not None:
        parts.append(f"{fmt.data(slot['usage_bytes'])} used")

    def open_slot():
        from .cellular import Slot
        app.push(Slot(app, slot["slot"]))

    return {"icon": "signal", "caption": label,
            "tint": t.LABEL2 if bars is None else (t.ORANGE if bars <= 1 else t.GREEN),
            "value": slot.get("operator") or label,
            "detail": slot.get("failure") or " · ".join(parts) or "No signal",
            "detail_tint": t.ORANGE if slot.get("failure") else t.LABEL2,
            "meter": share, "meter_tint": t.ORANGE if (share or 0) > 0.85 else t.BLUE,
            "tap": open_slot}
