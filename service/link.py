# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's connection. The service listens only on this computer's tailnet address; the phone dials in over
TLS 1.3, and both sides pin each other's certificate. The first line of a connection says who speaks, which
protocol number and version, and whether it is a control or a data stream. A data stream comes in on a one-time
ticket the service handed out. The helper ("bridge") answers requests on the control stream and says things of its
own; the alerts app's control stream goes to the alerting part. Missed pings drop the link, and the phone dials in
again by itself."""
import asyncio
import base64
import collections
import contextlib
import errno
import hashlib
import json
import re
import secrets
import socket
import ssl
import time
import unicodedata

import common
import parts
import settings
from wire import Bridge, error, said_can, where
import version
from common import LINK, log

LINE_MAX = 65536                    # a line, from the phone or to it
COMMAND_LIMIT = 5                   # s for an answer, and for a handshake
HELLO_LIMIT = 15                    # s for the phone's greeting, which is looked up first
PING_OPEN, PING_KIT, PING_REST = 2, 25, 240   # s between pings: a window is up / a part is busy / idle
OPEN_PING_LIMIT, OPEN_MISSES = 3, 2  # with a window up, a silent phone is dropped within 10 s
MISSES = 3                          # pings that may go unanswered before the link is dropped
TICKET_LIFE = 15                    # s for a data stream to come in on its ticket
UNPROVEN_EACH, UNPROVEN_ALL = 8, 32  # connections that have not proven themselves: per address, and in all
DOOR_TASKS = 48                     # door data streams at once: 16 live and 32 waiting
NUDGE_AFTER = 2                     # s for the alerts app to connect by itself before it is told to
RETRY = (300, 600, 1800)            # s between tries to start the phone's helper over adb
START_WAIT = 30                     # s the phone has to dial in after its helper was started
FIRST_TRY = 30                      # s after the service starts before the first try
WRONG_CERT_WARNING = 600            # s the "wrong certificate" reason stands
WARN_EVERY = 3600                   # s between two warnings about a wrong certificate
SLEEP_GAP = 5                       # s the clock jumped beyond the sleep of a 20 s tick: slept
PAIR_LIMIT = 15                      # s for the phone's enrollment line
PAIR_LINE_MAX = 4096                 # bytes of the phone's enrollment line
PAIR_EACH = 8                        # enrollment connections from one address for one pairing record
PAIR_HASH = re.compile(r"[0-9a-f]{64}")
PAIR_LINE = re.compile(r"PAIR ([0-9a-f]{32}) ([A-Za-z0-9+/]+={0,2})")
# the name the phone says for itself: printable, at most 40 characters
NAME = re.compile(r"[^\x00-\x1f\x7f]{1,40}")
OPTION_NAME = re.compile(r"[a-z]{2,12}")       # an option's name, as the phone's helper takes it


class Link:
    """The phone's connection, as the service holds it. Parts use: `bridge`, `request`, `ticket`, `phone`,
    `can`, `at_home`, `try_now`, `ended` (see service.py)."""

    def __init__(self, svc):
        self.svc = svc
        self.bridge = None              # the helper's control connection, or None
        self.pending = {}               # request id -> (connection, future) for the first answer
        self.ended = {}                 # request id -> future for a stream that ends (a screen server)
        self.tickets = {}               # one-time ticket -> future of its data stream
        self.sides = {}                 # ticket -> the side that asked for it
        self.data = set()               # writers of open data streams: parts register theirs here
        self.unproven = collections.Counter()
        self.refusals = {}              # why -> (last logged, how many more since)
        self.tls, self.tls_stamp, self.pinned = None, None, {}
        self.pair_tls, self.pair_stamp = None, None
        self.pair_key, self.pair_counts = None, {}
        self.warned_until, self.warned_at = 0.0, float("-inf")
        self.tailscale_off = False
        self.lan_off = False
        self.transport = settings.load().get("link", "tailscale")
        self.needs = None               # what the last try, or the phone's version, asks of the user
        self.tries = 0                  # tries over adb since the phone was last heard
        self.phone = {"name": None, "model": None, "sdk": None, "battery": None, "charging": None, "net": None,
                      "sound": False, "locked": None, "secure": None, "since": int(time.time())}
        self.can = {"bridge": frozenset(), "app": frozenset()}
        self.zone = None                # the phone's IANA zone from its greeting, or None
        self.failed = []                # options the phone could not load, from its greeting
        self.door_tasks = 0             # door data streams running, including those waiting for the site
        self.net_kick = asyncio.Event()
        self.recover_at = None
        self.recover_kick = asyncio.Event()

    # ---------- what the rest of the service reads

    def connected(self):
        return self.bridge is not None

    def at_home(self):
        """The phone and this computer on the same local network: Wi-Fi or cable here, and Wi-Fi on the phone."""
        return self.phone["net"] == "wifi" and common.network_kind() in ("wifi", "cable")

    async def request(self, do, limit=None, utf8=False, **kw):
        """Send one verb to the helper; its answer, or None after `limit` s or without a helper. `utf8`: the
        line keeps its letters as they are, not as \\u escapes."""
        limit = COMMAND_LIMIT if limit is None else limit
        conn = self.bridge
        if not conn:
            return None
        rid = kw.pop("rid", None) or secrets.token_hex(16)
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = (conn, fut)
        try:
            conn.writer.write(json.dumps({"id": rid, "do": do, **kw}, ensure_ascii=not utf8).encode() + b"\n")
            return await asyncio.wait_for(fut, limit)
        except asyncio.TimeoutError:
            log("no_answer", do, limit)
            if do != "ping":
                conn.kick.set()
            return None
        finally:
            self.pending.pop(rid, None)

    def ticket(self, side, life=None):
        """One data stream of the helper or the app: (ticket, future of (reader, writer)). The future is cancelled
        when nobody came in `life` s."""
        life = TICKET_LIFE if life is None else life
        loop = asyncio.get_running_loop()
        t = secrets.token_hex(16)
        came = self.tickets[t] = loop.create_future()
        self.sides[t] = side

        def over():
            self.tickets.pop(t, None)
            self.sides.pop(t, None)
            if not came.done():
                came.cancel()
        timer = loop.call_later(life, over)
        came.add_done_callback(lambda _: timer.cancel())
        came.add_done_callback(lambda _: self.tickets.pop(t, None))
        return t, came

    def heard(self, m):
        """Take in what the phone says of itself; True when something changed."""
        before = dict(self.phone)
        level = m.get("battery")
        self.phone["battery"] = level if type(level) is int and 0 <= level <= 100 else None
        self.phone["charging"] = m.get("charging") is True
        self.phone["net"] = "wifi" if m.get("net") == "wifi" else "cell"
        self.phone["sound"] = m.get("sound") is True
        self.svc.parts.each("power", self.phone["battery"], self.phone["charging"])
        return self.phone != before

    def said_name(self, m):
        """The phone's name, model, size and corner from its greeting: checked, and the pop-ups take the name."""
        name = m.get("name")
        model = m.get("model")
        self.phone["name"] = name if isinstance(name, str) and NAME.fullmatch(name) else None
        self.phone["model"] = model if isinstance(model, str) and NAME.fullmatch(model) else None
        self.phone["sdk"] = m.get("sdk") if type(m.get("sdk")) is int else None
        lo, hi = 100, 20000                  # a phone's side in its own pixels; anything else is taken as absent
        for key in ("width", "height"):
            value = m.get(key)
            self.phone[key] = value if type(value) is int and lo <= value <= hi else None
        short = min(self.phone["width"] or 0, self.phone["height"] or 0) / 2
        corner = m.get("corner")
        self.phone["corner"] = corner if type(corner) is int and short and 0 <= corner <= short else None
        self.phone["dialer"] = m.get("dialer") if isinstance(m.get("dialer"), str) else None
        zone = m.get("zone")
        self.zone = (zone if isinstance(zone, str) and 1 <= len(zone) <= 64
                     and not any(unicodedata.category(c).startswith("C") for c in zone) else None)
        common.PHONE["name"] = self.phone["name"] or self.phone["model"] or "Pocketside"

    def reason(self):
        """Why there is no link right now, in one sentence; None while the helper is connected."""
        if time.monotonic() < self.warned_until:
            return error("wrong_cert")
        if self.bridge:
            return None
        if not common.set_up():
            return error("setup")
        if self.transport == "lan":
            if self.lan_off:
                return error("lan_off_here")
        elif self.tailscale_off:
            return error("tailscale_off_here")
        need = self.needs
        if need and need["code"] in ("bridge_down", "wireless_debugging"):
            return error(need["code"])
        return error("no_route")

    # ---------- listening on the tailnet address only

    async def listen(self):
        loop = asyncio.get_running_loop()
        sock = task = bound = None
        failed = False

        async def takes(s):
            while True:
                try:
                    c, _ = await loop.sock_accept(s)
                except OSError:
                    await asyncio.sleep(1)
                    continue
                c.setblocking(False)
                self.svc.spawn(self.accept(c))

        seen = None                                 # what was logged and published last: only a change is logged
        bound = None                                # (transport, address) the listener is on, or None
        while True:
            if task and task.done() and not task.cancelled():
                task.result()                       # raises: nothing takes connections any more
            transport = settings.load().get("link", "tailscale")
            self.transport = transport
            if transport == "lan":
                running = False
                ip = (common.link_addresses("lan") or [""])[0]
                if ip in ("0.0.0.0", "::", "::0"):
                    ip = ""                         # never bind the wildcard address
                self.lan_off = not ip
                self.tailscale_off = False
                key = (transport, ip, running)
            else:
                self.lan_off = False
                running, addresses = common.tailnet_status(
                    await common.capture("tailscale", "status", "--json", "--peers=false"))
                ip = addresses[0] if addresses else ""
                self.tailscale_off = not ip
                key = (transport, ip, running)
            if key != seen:
                self.pair_sweep()
            here = (transport, ip) if ip else None
            if here != bound or (here is None and key != seen):
                if sock:
                    task.cancel()
                    sock.close()
                    sock = bound = None
                if ip:
                    try:
                        sock = socket.socket()
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        sock.bind((ip, settings.load()["port"]))
                        sock.listen(8)
                        sock.setblocking(False)
                        task, bound, failed = self.svc.spawn(takes(sock)), here, False
                        task.add_done_callback(lambda t: self.net_kick.set())
                        log("listening_lan" if transport == "lan" else "listening")
                    except OSError as e:
                        sock.close()
                        sock = None
                        if not failed:
                            log("listen_failed", errno.errorcode.get(e.errno, "unknown"))
                        failed = True
                elif key != seen:
                    if transport == "lan":
                        log("not_listening_lan")
                    else:
                        log("not_tailnet" if running else "not_listening")
            if key != seen:
                seen = key
                self.svc.publish()
            try:
                # at rest without an address, one look a minute; a listener that failed is tried again in 10 s
                await asyncio.wait_for(self.net_kick.wait(), 600 if bound else (10 if ip else 60))
                await asyncio.sleep(1)
            except asyncio.TimeoutError:
                pass
            self.net_kick.clear()

    # ---------- TLS and the first line

    def context(self):
        """TLS 1.3, and only the certificates we hold. Rebuilt when setup changes them; an old phone's pin and
        sessions are revoked as soon as its certificate is replaced or removed."""
        files = [LINK / n for n in ("computer.crt", "computer.key", "bridge.crt", "app.crt")]
        stamp = tuple(f.stat().st_mtime_ns if f.exists() else 0 for f in files)
        if stamp != self.tls_stamp:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_3
            ctx.num_tickets = 0
            ctx.load_cert_chain(files[0], files[1])
            ctx.verify_mode = ssl.CERT_REQUIRED
            pinned = {}
            for who, f in (("bridge", files[2]), ("app", files[3])):
                if not f.exists():
                    continue
                try:
                    pem = f.read_text()
                    der = ssl.PEM_cert_to_DER_cert(pem.strip())
                    ctx.load_verify_locations(cadata=pem)
                    pinned[der] = who
                except (OSError, ValueError, ssl.SSLError):
                    if who == "bridge":
                        raise
                    log("refused", "app_certificate_unreadable")
            if self.tls_stamp is not None:
                old_app = {d for d, who in self.pinned.items() if who == "app"}
                new_app = {d for d, who in pinned.items() if who == "app"}
                old_bridge = {d for d, who in self.pinned.items() if who == "bridge"}
                new_bridge = {d for d, who in pinned.items() if who == "bridge"}
                self.revoke_sessions(app=old_app != new_app, bridge=old_bridge != new_bridge)
                self.warned_until = 0.0             # setup changed who is who: an old warning is void
            self.tls, self.pinned, self.tls_stamp = ctx, pinned, stamp
        return self.tls

    def clear_pair_files(self):
        """Remove the pairing record and any temporary phone certificate; reset its per-address attempts."""
        for name in ("pair.json", "pair-phone.crt"):
            with contextlib.suppress(OSError):
                (LINK / name).unlink()
        self.pair_key, self.pair_counts = None, {}

    def pair_sweep(self):
        """Drop pairing state that cannot be used: a record outside the LAN transport, or a stale one."""
        if self.transport != "lan" or settings.load().get("link") != "lan":
            self.clear_pair_files()
            return
        self.pair_record()

    def pair_record(self):
        """The active pairing record and its state: (record, "ok"); otherwise (None, reason) with reason in
        missing/bad/expired/other_transport. Pairing exists only in the LAN transport; the token itself is never
        kept in the file, only its hash. Stale records and the temporary certificate are removed here."""
        if self.transport != "lan" or settings.load().get("link") != "lan":
            self.clear_pair_files()
            return None, "other_transport"
        with contextlib.suppress(OSError):
            (LINK / "pair-phone.crt").unlink()
        path = LINK / "pair.json"
        try:
            if not path.is_file():
                return None, "missing"
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            self.clear_pair_files()
            return None, "bad"
        if not isinstance(data, dict):
            self.clear_pair_files()
            return None, "bad"
        digest, exp, replace = data.get("hash"), data.get("exp"), data.get("replace")
        if not (isinstance(digest, str) and PAIR_HASH.fullmatch(digest) and type(exp) is int
                and type(replace) is bool):
            self.clear_pair_files()
            return None, "bad"
        if exp <= time.time():
            self.clear_pair_files()
            return None, "expired"
        return data, "ok"

    def pair_attempt(self, ip, record):
        """Count one enrollment attempt from `ip` for this record; False once it has had its share."""
        key = (record.get("hash"), record.get("exp"))
        if self.pair_key != key:
            self.pair_key, self.pair_counts = key, {}
        count = self.pair_counts.get(ip, 0)
        if count >= PAIR_EACH:
            return False
        self.pair_counts[ip] = count + 1
        return True

    def pair_refused(self, why):
        """A refused enrollment, logged through the same once-a-minute counter as other refusals."""
        key = ("pairing", why)
        last, more = self.refusals.get(key, (-60.0, 0))
        now = time.monotonic()
        if now - last >= 60:
            log("pairing_refused", why)
            self.refusals[key] = (now, 0)
        else:
            self.refusals[key] = (last, more + 1)

    def revoke_sessions(self, app=False, bridge=False):
        """Close sessions whose certificate is no longer pinned after setup or enrollment replaced it."""
        if not (app or bridge):
            return
        for w in list(self.data):
            with contextlib.suppress(Exception):
                w.transport.abort()
        if bridge:
            if self.bridge:
                self.bridge.abort()
            with contextlib.suppress(Exception):
                self.svc.parts.each("dropped")
        elif app:
            part = self.svc.part("alerting") if hasattr(self.svc, "part") else None
            if part is not None:
                with contextlib.suppress(Exception):
                    part.dropped()

    def pair_context(self):
        """The separate TLS 1.3 context for enrollment: the host's certificate, no client certificate requested,
        and no session tickets. Rebuilt when setup changes the host's certificate."""
        files = [LINK / "computer.crt", LINK / "computer.key"]
        stamp = tuple(f.stat().st_mtime_ns if f.exists() else 0 for f in files)
        if stamp != self.pair_stamp:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_3
            ctx.num_tickets = 0
            ctx.load_cert_chain(files[0], files[1])
            ctx.verify_mode = ssl.CERT_NONE
            self.pair_tls, self.pair_stamp = ctx, stamp
        return self.pair_tls

    async def pair_reply(self, writer, line):
        """One fixed answer on the enrollment connection, then it closes."""
        try:
            writer.write(line.encode())
            await asyncio.wait_for(writer.drain(), COMMAND_LIMIT)
        except (OSError, asyncio.TimeoutError, ssl.SSLError):
            pass

    async def serve_pairing(self, reader, writer, state):
        """The enrollment connection: one bounded line `PAIR <token> <base64 DER phone cert>`, checked against the
        active pairing record. Nothing of the bridge or app protocol is served here."""
        try:
            raw = await asyncio.wait_for(reader.readline(), PAIR_LIMIT)
        except (asyncio.TimeoutError, ValueError, OSError, ssl.SSLError):
            self.pair_refused("protocol")
            await self.pair_reply(writer, "ERR protocol\n")
            return
        if not raw.endswith(b"\n") or len(raw) > PAIR_LINE_MAX:
            self.pair_refused("protocol")
            await self.pair_reply(writer, "ERR protocol\n")
            return
        try:
            line = raw[:-1].decode("ascii")
        except UnicodeDecodeError:
            line = ""
        m = PAIR_LINE.fullmatch(line)
        if not m:
            self.pair_refused("protocol")
            await self.pair_reply(writer, "ERR protocol\n")
            return
        token, cert_b64 = m.group(1), m.group(2)
        try:
            der = base64.b64decode(cert_b64, validate=True)
            if not der:
                raise ValueError("empty certificate")
            pem = ssl.DER_cert_to_PEM_cert(der)
            ssl.create_default_context().load_verify_locations(cadata=pem)
        except (ValueError, ssl.SSLError):
            self.pair_refused("protocol")
            await self.pair_reply(writer, "ERR protocol\n")
            return
        record, why = self.pair_record()
        if record is None:
            self.pair_refused("expired" if why == "expired" else "token")
            await self.pair_reply(writer, "ERR token\n")
            return
        digest = hashlib.sha256(token.encode()).hexdigest()
        if not secrets.compare_digest(digest, record["hash"]):
            self.pair_refused("token")
            await self.pair_reply(writer, "ERR token\n")
            return
        pinned = (LINK / "app.crt").exists()
        if pinned and not record["replace"]:
            self.pair_refused("pair")
            await self.pair_reply(writer, "ERR pair\n")
            return
        host_id = common.host_id(LINK)
        if not host_id:
            self.pair_refused("no_host_id")
            await self.pair_reply(writer, "ERR pair\n")
            return
        try:
            common.write_file(LINK / "app.crt", pem)
        except OSError:
            self.pair_refused("write")
            await self.pair_reply(writer, "ERR pair\n")
            return
        if pinned:
            with contextlib.suppress(OSError):
                (LINK / "bridge.crt").unlink()      # the old phone's helper pin goes with the old app pin
        try:
            self.context()                      # rebuild pins now, and close the replaced phone's sessions
        except (OSError, ssl.SSLError):
            self.revoke_sessions(app=True, bridge=True)
        self.clear_pair_files()
        if pinned:
            log("pairing_replaced")
        else:
            log("pairing_used")
        await self.pair_reply(writer, f"OK {host_id}\n")

    def refused(self, why, stranger=False):
        """Logged once a minute for each reason: a program that keeps trying must not flush the log. A stranger's
        certificate also raises the warning, at most once an hour."""
        last, more = self.refusals.get(why, (-60.0, 0))
        now = time.monotonic()
        if now - last >= 60:
            if more:
                log("refused_more", why, more)
            else:
                log("refused", why)
            self.refusals[why] = (now, 0)
        else:
            self.refusals[why] = (last, more + 1)
        if stranger and now - self.warned_at >= WARN_EVERY:
            self.warned_at = now
            self.warned_until = now + WRONG_CERT_WARNING
            self.svc.publish()
            self.svc.spawn(self.warning_over())

    async def warning_over(self):
        """The state shows the warning only until it is over, and not until the next tick."""
        await asyncio.sleep(WRONG_CERT_WARNING)
        self.svc.publish()

    async def accept(self, sock):
        try:
            ip = sock.getpeername()[0]
        except OSError:
            sock.close()
            return
        # by address, so that one program holding connections open cannot keep the phone out
        if self.unproven[ip] >= UNPROVEN_EACH or sum(self.unproven.values()) >= UNPROVEN_ALL:
            sock.close()
            return
        self.unproven[ip] += 1
        writer = None
        try:
            loop = asyncio.get_running_loop()
            record, _ = self.pair_record()
            if record and not self.pair_attempt(ip, record):
                self.pair_refused("token")
                sock.close()
                return
            reader = asyncio.StreamReader(limit=PAIR_LINE_MAX if record else LINE_MAX)
            proto = asyncio.StreamReaderProtocol(reader)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                transport, _ = await loop.connect_accepted_socket(
                    lambda: proto, sock, ssl=self.pair_context() if record else self.context(),
                    ssl_handshake_timeout=COMMAND_LIMIT)
            except ssl.SSLError as e:
                if record:
                    self.pair_refused("handshake_failed")
                elif "PEER_DID_NOT_RETURN_A_CERTIFICATE" in str(e):
                    self.refused("no_certificate")      # anything can knock; only a wrong key is worth a warning
                elif "CERTIFICATE_VERIFY_FAILED" in str(e):
                    self.refused("wrong_certificate", True)
                else:
                    self.refused("handshake_failed")
                return
            except (OSError, ValueError):
                sock.close()
                if record:
                    self.pair_refused("handshake_failed")
                else:
                    self.refused("handshake_failed")
                return
            writer = asyncio.StreamWriter(transport, proto, reader, loop)
            if record:
                await self.serve_pairing(reader, writer, record)
                return
            who = self.pinned.get(transport.get_extra_info("ssl_object").getpeercert(True))
            if not who:
                return self.refused("wrong_certificate", True)
            try:
                hello = json.loads(await asyncio.wait_for(reader.readline(), COMMAND_LIMIT))
                ok = hello["v"] == 1 and hello["who"] == who and hello["stream"] in ("control", "data")
                proto_no = hello.get("proto", 0)
                ok = ok and type(proto_no) is int and proto_no >= 0
            except (OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                ok = False
            if not ok:
                return self.refused("bad_first_line")
            if getattr(self.svc, "plugin_gone", False):
                return
            if hello["stream"] == "data":
                if self.data_stream(who, hello, reader, writer):
                    writer = None           # handed over: the one who asked for the ticket owns it now
                return
            self.unproven[ip] -= 1
            try:
                if who == "bridge":
                    await self.serve_bridge(Bridge(reader, writer, str(hello.get("boot"))[:32],
                                                   str(hello.get("version"))[:20], proto_no))
                else:
                    await self.serve_app(reader, writer, hello)
            finally:
                self.unproven[ip] += 1
        finally:
            self.unproven[ip] -= 1
            if not self.unproven[ip]:
                del self.unproven[ip]
            if writer:
                writer.close()

    def data_stream(self, who, hello, reader, writer):
        """A data stream takes its ticket, once, within its life, or it is a door of the bridge: one task owns the
        writer and closes it in every case. True when the stream was handed to that owner."""
        if "door" in hello and "ticket" not in hello:
            port = hello.get("door")
            if (who != "bridge" or type(port) is not int or not 1024 <= port <= 65535
                    or self.svc.parts.all.get("kit") is None or self.door_tasks >= DOOR_TASKS):
                return False
            self.door_tasks += 1

            async def serve():
                try:
                    await self.svc.parts.door(port, reader, writer)
                except Exception as e:
                    with contextlib.suppress(Exception):
                        self.svc.parts.fault("kit", "door", e)
                finally:
                    self.door_tasks -= 1
                    with contextlib.suppress(Exception):
                        writer.close()

            self.svc.spawn(serve())
            return True
        t = hello.get("ticket")
        if not isinstance(t, str) or who != self.sides.get(t, "bridge"):
            self.refused("other_ticket")
            return False
        fut = self.tickets.pop(t, None)
        if fut is None or fut.done():
            self.refused("unknown_ticket")
            return False
        self.sides.pop(t, None)
        fut.set_result((reader, writer))
        return True

    async def serve_app(self, reader, writer, hello):
        """The alerts app's control stream goes to the alerting part. Without that part, or with another
        protocol number, nothing is said back: the connection is read until it ends."""
        part = self.svc.part("alerting")
        if part is None:
            return self.refused("app_not_served")
        if hello.get("proto", 0) != version.PROTO:
            log("proto_other", hello.get("proto", 0), version.PROTO)
            while await reader.read(LINE_MAX):
                pass
            return
        await part.serve(reader, writer, str(hello.get("boot"))[:32])

    # ---------- the helper's control connection

    async def serve_bridge(self, conn):
        old, self.bridge = self.bridge, conn
        if old:
            old.abort()
            log("disconnected", "replaced")
        self.tries = 0
        self.recover_at = None
        self.needs = None
        self.phone["since"] = int(time.time())
        self.phone["sound"] = False             # until the helper says so
        self.phone["locked"] = self.phone["secure"] = None      # until this connection says how the phone is locked
        self.zone = None                        # until this connection sends its greeting
        self.can["bridge"] = frozenset()        # until it has said what it can do
        self.failed = []
        self.recover_kick.clear()
        log("connected")
        if conn.proto > version.PROTO:          # the phone is newer: this computer's copy is the old one
            log("proto_other", conn.proto, version.PROTO)
            self.needs = {"code": "service_old", "text": common.LINK_TEXT["service_old_proto"], "action": "update",
                          "label": "Finish the update"}
        elif conn.proto != version.PROTO:
            log("proto_other", conn.proto, version.PROTO)
            self.needs = {"code": "phone_old", "text": "Needs your phone on the same Wi-Fi: its copy of Pocketside "
                          "is too old for this computer.", "action": "update", "label": "Update"}
        elif conn.version != version.VERSION:
            self.needs = {"code": "phone_old", "text": common.LINK_TEXT["phone_old"], "action": "update", "label": "Update"}
        self.svc.parts.each("connected", "bridge")
        self.svc.publish()
        tasks = [self.svc.spawn(self.heartbeat(conn))]
        if conn.proto == version.PROTO:
            tasks += [self.svc.spawn(self.greet(conn)), self.svc.spawn(self.nudge_app(conn))]
        why = "closed_by_phone"
        try:
            while line := await conn.reader.readline():
                if not line.endswith(b"\n"):
                    break
                try:
                    m = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(m, dict):
                    continue
                rid = m.get("re")
                if not isinstance(rid, str):
                    if conn.proto != version.PROTO:
                        continue                 # another protocol: only ping answers are read; nothing else is acted on
                    if m.get("type") == "lock":
                        self.phone["locked"] = m.get("locked") is True
                        self.phone["secure"] = m.get("secure") is True
                        self.svc.publish()
                    else:
                        self.svc.parts.each("message", "bridge", m)
                    continue
                if m.get("ended") is True:
                    fut = self.ended.get(rid)
                else:
                    owner, fut = self.pending.get(rid, (None, None))
                    fut = fut if owner is conn else None
                if fut and not fut.done():
                    fut.set_result(m)
        except ValueError:
            why = "line_too_long"
        except (OSError, ssl.SSLError) as e:
            why = type(e).__name__
        finally:
            for t in tasks:
                t.cancel()
            conn.writer.close()
            for owner, fut in list(self.pending.values()):
                if owner is conn and not fut.done():
                    fut.set_result(None)
            if self.bridge is conn:
                self.bridge = None
                self.zone = None
                self.phone["since"] = int(time.time())
                self.phone["battery"] = self.phone["charging"] = None       # the last reading is not news once it is gone
                self.phone["locked"] = self.phone["secure"] = None
                log("disconnected", why)
                self.can["bridge"] = frozenset()
                self.svc.parts.each("disconnected", "bridge")
                self.try_now(30)                # it dials again by itself first
                self.svc.publish()

    def loaded(self, side="bridge"):
        """The options that are loaded now with a part on that side: what the bridge or the app is told it may load."""
        names = []
        for name in sorted(n for n in settings.OPTIONS if n in self.svc.parts.all):
            try:
                d = parts.read_option(name)
            except (OSError, ValueError):
                continue
            if d["phone" if side == "bridge" else "app"]:
                names.append(name)
        return names

    async def greet(self, conn):
        """The greeting: the phone's name, model, size and battery, and which options it may load. When its level
        changes what loads, the phone is told the new list once more, and that is all."""
        m = await self.request("hello", limit=HELLO_LIMIT, options=self.loaded("bridge"))
        if not (m and m.get("ok") and self.bridge is conn):
            return
        self.said_name(m)
        if await self.svc.parts.phone_sdk(self.phone["sdk"]):
            m = await self.request("hello", limit=HELLO_LIMIT, options=self.loaded("bridge"))
            if not (m and m.get("ok") and self.bridge is conn):
                return
            self.said_name(m)
        self.heard(m)
        self.can["bridge"] = said_can(m)
        names = m.get("failed") if isinstance(m.get("failed"), list) else []
        self.failed = [n for n in names if isinstance(n, str) and OPTION_NAME.fullmatch(n)]
        self.svc.parts.each("connected", "bridge")
        self.svc.publish()

    async def nudge_app(self, conn):
        """The alerts app waits longer and longer between its tries, up to a minute. If it is not connected within
        2 s while the helper is, the helper is asked to nudge it. Only while the app is missing."""
        await asyncio.sleep(NUDGE_AFTER)
        part = self.svc.part("alerting")
        if self.bridge is conn and part is not None and not part.connected() and (LINK / "app.crt").exists():
            await self.request("nudge")

    async def heartbeat(self, conn):
        misses = 0
        while self.bridge is conn:
            if not misses:
                mode = self.svc.parts.busy()
                try:
                    await asyncio.wait_for(conn.kick.wait(), PING_OPEN if mode == "open" else
                                           PING_KIT if mode else PING_REST)
                except asyncio.TimeoutError:
                    pass
                conn.kick.clear()
            watching = self.svc.parts.busy() == "open"
            m = await self.request("ping", limit=OPEN_PING_LIMIT if watching else COMMAND_LIMIT)
            if m and m.get("ok"):
                misses = 0
                if self.heard(m):
                    self.svc.publish()
                continue
            if common.network_kind() is None and not watching:
                misses = 0      # this computer has no route: that says nothing about the phone; ask again later
                continue
            misses += 1
            if misses >= (OPEN_MISSES if watching else MISSES):
                log("missed", misses)
                conn.abort()
                return

    def drop(self, why, quiet=False):
        """Close every connection to the phone on purpose. It dials again by itself."""
        if not quiet:
            log("dropping", why)
        self.svc.parts.each("dropped")
        for w in list(self.data):
            w.transport.abort()
        if self.bridge:
            self.bridge.abort()

    # ---------- network changes, sleep and resume

    def network_changed(self):
        self.net_kick.set()
        if self.bridge:
            self.bridge.kick.set()
        else:
            self.try_now(3)
        self.svc.parts.each("network_changed")

    def woke(self):
        """After sleep. The links are asked, not dropped: one that still works is kept, and one the phone has given
        up is reset by its answer."""
        log("woke")
        self.svc.parts.each("woke")
        for w in list(self.data):
            w.transport.abort()
        if self.bridge:
            self.bridge.kick.set()
        self.net_kick.set()
        self.try_now(20)

    # ---------- starting the helper again over adb

    def recover_in(self, seconds):
        self.recover_at = time.monotonic() + seconds
        self.recover_kick.set()

    def try_now(self, seconds):
        """Something changed: try soon, and the long waits start over."""
        self.tries = 0
        self.recover_in(seconds)

    async def recover(self):
        """When the phone has not dialled in, see whether adb can see it, and start the helper there."""
        while True:
            wait = None if self.recover_at is None else max(0, self.recover_at - time.monotonic())
            try:
                await asyncio.wait_for(self.recover_kick.wait(), wait)
                self.recover_kick.clear()
                continue
            except asyncio.TimeoutError:
                pass
            self.recover_kick.clear()           # acted on now; one that comes during the try still counts
            self.recover_at = None
            if self.bridge or not common.set_up():
                continue
            # adb stays off while this computer is locked, or while we do not know, or without a route
            if getattr(self.svc, "plugin_gone", False):
                log("recover_skipped", "plugin_gone")
                self.recover_at = time.monotonic() + 300
                continue
            if self.svc.locked() is not False or common.network_kind() is None or self.svc.parts.busy() == "open":
                log("recover_skipped", "locked_or_unknown")
                self.recover_at = time.monotonic() + 300
                continue
            code, _ = await common.setup_child("bridge", "--auto", common.SETUP_AUTO_LIMIT)
            log("recover", code or "started")
            if not code:                        # started there: give it time to dial in
                for _ in range(int(START_WAIT / 0.5)):
                    if self.bridge:
                        break
                    await asyncio.sleep(0.5)
            if not self.bridge:
                self.needs = self.why_not(code)
                if not self.recover_kick.is_set():          # something asked for a try meanwhile
                    self.recover_at = time.monotonic() + RETRY[min(self.tries, len(RETRY) - 1)]
                    self.tries += 1
            self.svc.publish()

    def why_not(self, code):
        """What to ask of the user when a try has not brought the phone back. Nothing, when it is only away."""
        if code in ("", "bridge_down", "phone_copy"):      # reached: its program would not start or connect
            return {"code": "bridge_down", "text": common.LINK_TEXT["bridge_down"], "action": "reconnect", "label": "Reconnect"}
        if code == "setup":
            return {"code": "setup", "text": "Set up Pocketside again.", "action": "setup", "label": "Set up"}
        if code == "phone_unreachable":       # adb cannot see it; shown only while the alerts app is connected
            return {"code": "wireless_debugging", "text": common.LINK_TEXT["wireless_debugging"], "action": "reconnect",
                    "label": "Reconnect"}
        return None
