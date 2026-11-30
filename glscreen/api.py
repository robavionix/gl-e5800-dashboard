"""gllinkd's API, the screen's only source of router data and only way to change anything.

The screen is a paired device of its own ("Router Screen"): its token is in a root-only file,
and it can be revoked from the app like any phone. On the router gllinkd is reached on its
loopback, its certificate pinned; in the lab, over plain HTTP from the VM to the Mac.
"""

import base64
import json
import os
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


class ApiError(Exception):
    """A no from gllinkd (its `message` is meant to be shown), or no answer."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Client:
    def __init__(self, base, token, cert=None, timeout=10):
        self.base = base.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.ctx = None
        self._conn = None
        self._conn_lock = threading.Lock()
        if base.startswith("https"):
            # gllinkd's own self-signed certificate, pinned: trusted for this and nothing else.
            self.ctx = ssl.create_default_context(cafile=cert)
            self.ctx.check_hostname = False

    def call(self, method, path, body=None, timeout=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Authorization", f"Bearer {self.token}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout, context=self.ctx) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            try:
                message = json.loads(e.read()).get("message")
            except Exception:
                message = None
            if not message and e.code == 503:
                message = "GL-Link is still reading the router. Try again in a moment."
            raise ApiError(message or f"GL-Link said no ({e.code}).", e.code) from None
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise ApiError("GL-Link isn't answering.") from e

    def get(self, path):
        """A read over one kept-alive connection: a TLS handshake costs the router's CPU far
        more than the request. (Changes go one connection each, from their own threads.)"""
        import http.client
        with self._conn_lock:
            for attempt in (1, 2):
                try:
                    if self._conn is None:
                        u = urllib.parse.urlsplit(self.base)
                        if u.scheme == "https":
                            self._conn = http.client.HTTPSConnection(
                                u.hostname, u.port or 443, timeout=self.timeout, context=self.ctx)
                        else:
                            self._conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=self.timeout)
                    self._conn.request("GET", path, headers={"Authorization": f"Bearer {self.token}"})
                    r = self._conn.getresponse()
                    raw = r.read()
                    if r.status >= 400:
                        try:
                            message = json.loads(raw).get("message")
                        except Exception:
                            message = None
                        if not message and r.status == 503:
                            message = "GL-Link is still reading the router. Try again in a moment."
                        raise ApiError(message or f"GL-Link said no ({r.status}).", r.status)
                    return json.loads(raw) if raw else None
                except ApiError:
                    raise
                except (OSError, http.client.HTTPException, ValueError) as e:
                    try:
                        if self._conn:
                            self._conn.close()
                    except OSError:
                        pass
                    self._conn = None
                    if attempt == 2:
                        raise ApiError("GL-Link isn't answering.") from e

    def post(self, path, body=None):
        return self.call("POST", path, body if body is not None else {})

    def put(self, path, body):
        return self.call("PUT", path, body)


class Events:
    """`WS /v1/events`: what changed, as it changes. A small client (RFC 6455, text frames,
    ping and close) since the router's Python has no WebSocket package."""

    def __init__(self, client):
        u = urllib.parse.urlsplit(client.base)
        self.host, self.tls = u.hostname, u.scheme == "https"
        self.port = u.port or (443 if self.tls else 80)
        self.client = client
        self.sock = None

    def connect(self):
        raw = socket.create_connection((self.host, self.port), timeout=10)
        sock = self.client.ctx.wrap_socket(raw) if self.tls else raw
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall((f"GET /v1/events HTTP/1.1\r\nHost: {self.host}:{self.port}\r\n"
                      "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                      f"Authorization: Bearer {self.client.token}\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(1024)
            if not chunk:
                raise ApiError("events: closed during the handshake")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ApiError("events: refused")
        self.buf = head.split(b"\r\n\r\n", 1)[1]
        sock.settimeout(75)  # gllinkd pings every 30 s; silence past this is a dead link
        self.sock = sock

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("events: closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send(self, opcode, payload=b""):
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def messages(self):
        """Yields each event as a dict until the connection ends."""
        parts = b""
        while True:
            b0, b1 = self._read(2)
            opcode, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            payload = self._read(n)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 0x9:
                self._send(0xA, payload)
            elif opcode == 0x8:
                return
            elif opcode in (0x0, 0x1):
                parts += payload
                if b0 & 0x80:
                    try:
                        yield json.loads(parts)
                    except ValueError:
                        pass
                    parts = b""

    def close(self):
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        self.sock = None


# What's kept fresh, and how often (seconds) while the screen is on. With the events stream
# up, the snapshot's parts arrive as they change and it's read only now and then.
SOURCES = {
    "snapshot": ("/v1/snapshot", 5),      # device, system, battery, SIM slots, unread
    "wan": ("/v1/wan", 10),               # uplinks and the SIM choice
    "health": ("/v1/system/health", 30),
    "plans": ("/v1/wan/cellular/settings", 60),
    "sms": ("/v1/sms", 30),
    "settings": ("/v1/system/settings", 60),
    "wifi": ("/v1/wifi", 30),
    "vpn": ("/v1/vpn", 30),
    "alerts": ("/v1/alerts", 60),
    "ext": ("/v1/ext", 15),               # router extensions: their entities and cards
}
LIVE_EVERY = {"snapshot": 60, "wifi": 120, "ext": 120}


class Store:
    """The router as last read, refreshed on a thread. `version` changes with every new
    value, so the screen redraws only when something did."""

    def __init__(self, client):
        self.client = client
        self.data = {}
        self.errors = {}
        self.updated = {}
        self.version = 0
        self.last_ok = None
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.paused = False
        self.live = False          # the events stream is up
        self.live_alerts = []      # alerts raised since the screen started
        self.on_change = None      # called (from another thread) when something changed
        self.versions = {}         # per source: pages repaint only for what they show
        # What's polled: the visible page's sources and the status bar's. None: everything.
        self.wanted = None
        self.events = Events(client)
        threading.Thread(target=self._run, name="store", daemon=True).start()
        threading.Thread(target=self._listen, name="events", daemon=True).start()

    def _listen(self):
        backoff = 2
        while True:
            if self.paused:
                time.sleep(1)
                continue
            try:
                self.events.connect()
                self.live, backoff = True, 2
                print("events: connected", flush=True)
                self.refresh("snapshot", "wifi")
                for ev in self.events.messages():
                    if self.paused:
                        break
                    self._apply(ev)
            except (OSError, ApiError, ValueError):
                pass
            finally:
                self.live = False
                self.events.close()
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)

    def _apply(self, ev):
        kind, data = ev.get("type"), ev.get("data")
        with self.lock:
            snap = dict(self.data.get("snapshot") or {})
            touched = "snapshot"
            if kind == "battery.changed":
                snap["battery"] = data
            elif kind == "cellular.changed":
                snap["slots"] = data
            elif kind == "telemetry.tick":
                snap["system"] = data
            elif kind == "wifi.changed":
                self.data["wifi"] = data
                touched = "wifi"
            elif kind == "ext.changed":
                exts = [x for x in (self.data.get("ext") or []) if x.get("id") != data.get("id")]
                exts.append(data)
                self.data["ext"] = sorted(exts, key=lambda x: x.get("name", ""))
                touched = "ext"
            elif kind == "alert.raised":
                self.live_alerts.append(data)
                self.updated.pop("alerts", None)
                touched = "alerts"
            elif kind and kind.startswith("sms."):
                # The poller reads them again, at once.
                self.updated.pop("sms", None)
                self.updated.pop("snapshot", None)
                touched = None
            else:
                return
            self.last_ok = time.monotonic()
            if touched == "snapshot":
                # Telemetry repeats itself often: an unchanged snapshot redraws nothing.
                touched = None if self.data.get("snapshot") == snap else touched
                if touched:
                    self.data["snapshot"] = snap
            if touched:
                self.version += 1
                self.versions[touched] = self.versions.get(touched, 0) + 1
        self.wake.set()
        if touched and self.on_change:
            self.on_change()

    def get(self, key, default=None):
        with self.lock:
            return self.data.get(key, default)

    def refresh(self, *keys):
        with self.lock:
            for k in keys or SOURCES:
                self.updated.pop(k, None)
        self.wake.set()

    @property
    def offline(self):
        """No answer for 20 s: say so on screen."""
        return self.last_ok is None or time.monotonic() - self.last_ok > 20

    def _run(self):
        while True:
            if not self.paused:
                now = time.monotonic()
                for key, (path, every) in SOURCES.items():
                    if self.wanted is not None and key not in self.wanted:
                        continue
                    if self.live:
                        every = LIVE_EVERY.get(key, every)
                    if now - self.updated.get(key, -1e9) < every:
                        continue
                    try:
                        value = self.client.get(path)
                        err = None
                    except ApiError as e:
                        value, err = None, e
                    with self.lock:
                        self.updated[key] = now
                        if err is None:
                            self.last_ok = time.monotonic()
                            if self.data.get(key) != value:
                                self.data[key] = value
                                self.version += 1
                                self.versions[key] = self.versions.get(key, 0) + 1
                                if self.on_change:
                                    self.on_change()
                            self.errors.pop(key, None)
                        else:
                            # 503 "collecting": keep what was there, try again soon. 404: this
                            # gllinkd hasn't got it; don't ask again for a while.
                            self.errors[key] = str(err)
                            if err.status == 404:
                                self.updated[key] = now + 3600
                            elif err.status == 503:
                                self.updated[key] = now - every + 3
                            if err.status is None:
                                self.version += 1  # the offline banner may need drawing
            self.wake.wait(1)
            self.wake.clear()
