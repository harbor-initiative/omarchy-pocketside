# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Doors: a port of this computer that the phone's browser reaches at the same address.

The phone listens on its own loopback and passes each connection through the bridge; here it is checked once that
the port is the user's own web page, and every connection that comes is passed on, byte for byte. Nothing listens
here. At rest there is no timer; with a door open, one timer for the next moment a door could close.
Commands answer at once: what came of them is in the state as `kit.said`."""
import asyncio
import collections
import ipaddress
import os
import re
import socket
import ssl
import time
import unicodedata
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import common
import page
from common import log

from . import TEXT

IDLE, MOST, LOCKED = 1800, 28800, 600     # s: no byte since the last one; open since; locked, and no byte that long
LINK_LOST = 75                            # s: a link lost longer than this does not reopen a door by itself
# s: a page's first answer (a dev server may build it first), the same after a restart, the other questions, a site, the phone
HEAD_WAIT, AGAIN_WAIT, JSON_WAIT, CONNECT, OPEN_LIMIT = 30, 90, 2, 3, 8
MOST_DOORS, MOST_LIVE = 3, 16
BUF = 32768
REFUSED = frozenset({47561, 5037, 5041, 5555, 9222, 9229, 2375, 2376, 2379, 5984, 6443, 9200, 10250, 11434, 15672,
                     8384})                                  # our own port and the doors for remote control
RANK = {"nothing": 0, "owner": 1, "slow": 2, "http": 3, "remote": 4}   # which reason stands when several candidates failed
URL_MAX = page.URL_MAX

V4, V6 = ipaddress.IPv4Address, ipaddress.IPv6Address
# where a connection to the host can land, in the order the listeners are looked for
CANDIDATES = {"127.0.0.1": [V4("127.0.0.1"), V6("::ffff:127.0.0.1"), V4("0.0.0.0"), V6("::")],
              "::1": [V6("::1"), V6("::")]}
Row = collections.namedtuple("Row", "ip port uid inode")
TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
TLS.check_hostname = False
TLS.verify_mode = ssl.CERT_NONE         # no look at the certificate: a self-made one is what a local site often has
HEAD = "HEAD / HTTP/1.1"
VERSION = "GET /json/version HTTP/1.1"
LISTING = "GET /json/list HTTP/1.1"


def hosts_for(host):
    """Where a door leads here: the number in the address; for a name first ::1, then 127.0.0.1."""
    return [host] if host in CANDIDATES else ["::1", "127.0.0.1"]


def phone_code(m, link=True):
    """The code of an answer of the phone that is not ok: the three it can name, else failed. The answer is the
    phone's, so it may be anything. None because the link went: it can't be reached."""
    if m is None and not link:
        return "no_route"
    error = m.get("error") if isinstance(m, dict) else None
    return error if error in ("taken", "many", "browser") else "failed"


def listeners(text, v6):
    """The LISTEN rows of a /proc/net/tcp (v6 False) or tcp6 table: address, port, user number, inode. The text is taken
    as it is, so a made-up table can be tested. Other states and broken lines are left out."""
    rows = []
    for line in text.splitlines()[1:]:
        f = line.split()
        if len(f) < 10 or f[3] != "0A":
            continue
        try:
            raw, port = f[1].split(":")
            octets = bytes.fromhex(raw)
            if len(octets) != (16 if v6 else 4):
                continue
            # the kernel prints each 32-bit word of the address in the machine's order
            words = b"".join(octets[i:i + 4][::-1] for i in range(0, len(octets), 4))
            ip = V6(words) if v6 else V4(words)
            rows.append(Row(ip, int(port, 16), int(f[7]), int(f[9])))
        except ValueError:
            continue
    return rows


def read_listeners():
    rows = []
    for name, v6 in (("tcp", False), ("tcp6", True)):
        try:
            with open(f"/proc/net/{name}") as f:
                rows += listeners(f.read(), v6)
        except OSError:
            pass
    return rows


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


DOOR_NAMES = ("localhost", "127.0.0.1", "::1")


def check_local(text):
    """A page on this computer that the phone opens at the same address: (url, port, host, https, None). Else
    (None, None, None, None, the key that says why not): "local" for another loopback address, "port" for none or
    one below 1024. host is localhost, 127.0.0.1, ::1 or a *.localhost name; 0.0.0.0 and [::] are localhost."""
    def no(why):
        return None, None, None, None, why
    if not isinstance(text, str):
        return no("not_web")
    s = text.strip()
    if len(s) > 2 * URL_MAX:
        return no("long")
    m = re.match(r"(https?)://", s, re.I)
    if not m or any(page._unseen(c) for c in s):
        return no("not_web")
    scheme, rest = m[1].lower(), s[m.end():]
    end = next((i for i, c in enumerate(rest) if c in "?#"), len(rest))
    head, tail = rest[:end].replace("\\", "/"), rest[end:]
    authority, slash, path = head.partition("/")
    if "@" in authority:
        return no("user")
    if authority.startswith("["):
        m = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\](?::([0-9]{0,5}))?", authority)
        if not m:
            return no("not_web")
        try:
            ip = ipaddress.ip_address(m[1])
        except ValueError:
            return no("not_web")
        host, port = f"[{m[1].lower()}]", m[2]
    else:
        host, _, port = authority.partition(":")
        try:
            host = unquote(host, errors="strict")
            host = unicodedata.normalize("NFKC", host).replace("\u3002", ".").lower()
            if any(page._unseen(c) for c in host):
                return no("not_web")
            host = ".".join(x if x.isascii() else "xn--" + x.encode("punycode").decode() for x in host.split("."))
        except UnicodeError:
            return no("not_web")
        if not re.fullmatch(r"[a-z0-9._-]+", host) or not host.strip("."):
            return no("not_web")
    if port and not (re.fullmatch("[0-9]{1,5}", port) and int(port) <= 65535):
        return no("not_web")
    url = f"{scheme}://{host}" + (f":{port}" if port else "") + quote(slash + path + tail,
                                                                         safe="!#$%&'()*+,-./:;<=>?@[]^_`{|}~")
    if len(url) > URL_MAX:
        return no("long")
    u = urlsplit(url)
    name = (u.hostname or "").rstrip(".")
    try:
        port = u.port
    except ValueError:
        return no("not_web")
    if port is None or port < 1024:
        return no("port")
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.is_unspecified:
            name = "localhost"
        elif ip.is_loopback and str(ip) in DOOR_NAMES:
            name = str(ip)
        elif ip.is_loopback:
            return no("local")
        else:
            return no("local")
    elif name not in DOOR_NAMES and not name.endswith(".localhost"):
        return no("local")
    netloc = (f"[{name}]" if ":" in name else name) + f":{port}"
    return urlunsplit(u._replace(netloc=netloc)), port, name, u.scheme == "https", None


async def probe(host, port, tls, line, wait, most):
    """What the port says to one request within `wait` s, at most `most` bytes; b"" when nothing came in time."""
    loop = asyncio.get_running_loop()
    end, data = loop.time() + wait, b""
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(host, port, ssl=TLS if tls else None,
                                                              server_hostname="localhost" if tls else None), wait)
    except (OSError, asyncio.TimeoutError):
        return b""
    try:
        w.write(f"{line}\r\nHost: localhost:{port}\r\nConnection: close\r\n\r\n".encode("ascii"))
        await w.drain()
        while len(data) < most and (left := end - loop.time()) > 0:
            piece = await asyncio.wait_for(r.read(most - len(data)), left)
            if not piece:
                break
            data += piece
    except (OSError, asyncio.TimeoutError):
        pass                            # what came before the end is the answer
    finally:
        w.close()
    return data


def is_remote(version, listing):
    """Whether the answers to /json/version and /json/list are those of a debugger. Many a site gives its page for
    every path, and the page may speak of node.js: an answer that says it is HTML, and is, counts for nothing."""
    said = []
    for x in (version, listing):
        head, _, body = x.partition(b"\r\n\r\n")
        begins = re.search(rb"[<{\[]", body)     # a page or JSON; a chunk's length may stand before it
        page = re.search(rb"\r\ncontent-type:[ \t]*text/html", head, re.I) and begins and begins[0] == b"<"
        said.append(b"" if page else x)
    return any(b"webSocketDebuggerUrl" in x for x in said) or b"node.js" in said[0].lower()


class Conn:
    """One connection through a door: the phone's stream and the site's, closed together."""

    def __init__(self, writer):
        self.writers, self.ended = [writer], False

    def end(self):
        self.ended = True
        for w in self.writers:
            w.close()


class Door:
    def __init__(self, port, hosts, front, https, host, inode):
        self.port, self.hosts, self.front, self.https = port, hosts, front, https
        self.host, self.inode = host, inode         # where it leads here, and the listener it was checked for
        self.at = time.time()                       # for the list in the state
        self.start = self.last = boottime()         # the clock that goes on while asleep
        self.bytes = self.conns = 0
        self.live = set()
        self.check = None                           # the look at a new listener on this port, while it runs
        self.over = None                            # why it was closed, in words, when it was not the user's stop


async def pump(d, a_read, a_write, b_read, b_write):
    """Bytes both ways until one side ends, and then the other with it. What was read is written at once, so the
    transport still has it when the connections close."""
    async def copy(src, dst):
        while data := await src.read(BUF):
            d.last = boottime()
            d.bytes += len(data)
            dst.write(data)
            await dst.drain()
    tasks = [asyncio.ensure_future(copy(a_read, b_write)), asyncio.ensure_future(copy(b_read, a_write))]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class Doors:
    def __init__(self, svc):
        self.svc = svc
        self.doors = {}                 # port -> Door, in the order they opened
        self.said = None                # the last word on `door PORT`, or on a door that closed: {n, port, ok, text}
        self.n = 0
        self.live = 0                   # connections through all doors
        self.timer = None
        self.presses = {}               # an event for each press that is not done yet -> its port; set: a stop came
        self.lost_at = None             # boottime when the bridge link went, for the 75 s door grace

    # ---------- what the service asks

    def able(self):
        return self.svc.link.bridge is not None and "doors" in self.svc.link.can["bridge"]

    def ports(self):
        return [{"port": p, "at": d.at} for p, d in self.doors.items()]

    def busy(self):
        return bool(self.doors)

    def has(self, port):
        return port in self.doors

    def door(self, port):
        return self.doors.get(port)

    def sentence(self, code, port):
        return TEXT["doors"][code].format(port=port)

    def locked(self):
        return self.svc.locked() is not False

    def locked_changed(self):
        if self.locked():
            self.halt()
        self.check()

    def woke(self):
        self.check()

    def away(self):
        """Why there are no doors. A phone that has just come says what it can do a moment later."""
        return "old" if self.svc.link.bridge and self.svc.link.can["bridge"] else "no_route"

    def message(self, side, m):
        """The phone closed a door by itself: the browser there is another now, or its listening failed."""
        port = m.get("port")
        if side == "bridge" and m.get("type") == "door-closed" and type(port) is int and port in self.doors:
            why = "browser" if m.get("why") == "browser" else "lost"
            self.close(port, "failed", self.sentence(why, port), tell=False)

    def halt(self, port=None):
        """A stop also ends the presses that are still on their way."""
        for event, p in self.presses.items():
            if port in (None, p):
                event.set()

    def connected(self, side):
        if side == "bridge":
            lost = self.lost_at
            self.lost_at = None
            for port in list(self.doors):
                if lost is not None and boottime() - lost > LINK_LOST:
                    self.close(port, "failed", self.sentence("lost", port), tell=False)
                else:
                    self.svc.spawn(self.again(port))

    def disconnected(self, side):
        if side == "bridge" and self.lost_at is None:
            self.lost_at = boottime()

    def command(self, cmd, said):
        match cmd:
            case ["door", "stop"]:
                self.halt()
                for port in list(self.doors):
                    self.close(port, "stop")
                return True, ""
            case ["door", "stop", port] if re.fullmatch("[0-9]{1,5}", port):
                self.halt(int(port))
                if int(port) in self.doors:
                    self.close(int(port), "stop")
                return True, ""
            case ["door", port] if re.fullmatch("[0-9]{1,5}", port):
                return self.want(int(port))
        return False, "That command wasn't understood."

    def want(self, port):
        """`door PORT`: answers at once; what came of it is `door_said`."""
        if self.locked():
            return False, TEXT["doors"]["locked"]
        if not self.able():
            return False, TEXT["doors"][self.away()]
        if not 1024 <= port <= 65535:
            return False, TEXT["doors"]["range"]
        self.svc.spawn(self.say_of(port))
        return True, ""

    async def say_of(self, port):
        code = await self.open(port, "localhost", None, False)
        if code:
            self.say(port, False, self.sentence(code, port))
        else:
            self.say(port, True, self.sentence("open", port))

    def say(self, port, ok, text):
        self.n += 1
        self.said = {"n": self.n, "port": port, "ok": ok, "text": text}
        self.svc.publish()

    # ---------- doors

    async def open(self, port, host, https, front):
        """A door on `port` for the phone: None when it stands, else the code of its sentence (TEXT). The press
        and `door PORT` come here. `https`: True, False, or None for a typed port (plain, then TLS).
        `front`: the press came from the browser in front, so a listener of the system may be the user's too."""
        halt = asyncio.Event()
        self.presses[halt] = port
        try:
            code = await self.try_open(port, host, https, front, halt)
        finally:
            del self.presses[halt]
        if code:
            log("option_note", "kit", "door", "refused")
        return code

    async def try_open(self, port, host, https, front, halt):
        if self.locked():
            return "locked"
        if not self.able():
            return self.away()
        if port in REFUSED or port == self.svc.setting("port"):
            return "remote"
        if port not in self.doors and len(self.doors) >= MOST_DOORS:
            return "many"
        hosts = hosts_for(host)
        where, inode, code = await self.find(port, hosts, front, https, HEAD_WAIT)
        if self.locked():
            return "locked"
        if halt.is_set():
            return "stopped"
        if code:
            if port in self.doors:
                self.close(port, "failed")
            return code
        if self.locked():
            return "locked"
        before = self.doors.get(port)           # the door as this press found it: only that one a no may close
        m = await self.svc.link.request("door-open", limit=OPEN_LIMIT, port=port)
        opened = isinstance(m, dict) and m.get("ok") is True
        if self.locked():
            if opened and self.svc.link.bridge and port not in self.doors:
                self.svc.spawn(self.svc.link.request("door-close", port=port))
            return "locked"
        if not opened:
            if before is not None and self.doors.get(port) is before:
                self.close(port, "failed")
            elif m is None and self.svc.link.bridge and port not in self.doors:
                self.svc.spawn(self.svc.link.request("door-close", port=port))      # it may have opened after all
            return "stopped" if halt.is_set() else phone_code(m, self.svc.link.bridge is not None)
        if halt.is_set():                       # stopped while the phone opened it
            if self.svc.link.bridge and port not in self.doors:
                self.svc.spawn(self.svc.link.request("door-close", port=port))
            return "stopped"
        d = self.doors.get(port)
        if d is None:
            d = self.doors[port] = Door(port, hosts, front, https, where, inode)
            log("option_note", "kit", "door", "open")
            if self.svc.link.bridge:
                self.svc.link.bridge.kick.set()      # the phone hears from us every 25 s while a door is open
        d.hosts, d.front, d.https, d.host, d.inode = hosts, front, https, where, inode
        self.arm()
        self.svc.publish()
        return None

    async def find(self, port, hosts, front, https, wait):
        """The listener that answers HTTP for `port` and belongs to the user: (where it leads here, its inode, None),
        or (None, None, code). A listener of another user passes only for the press from the browser in front, and
        only when it is the system's."""
        rows = read_listeners()
        worst, tried = "nothing", set()
        for host in hosts:
            for addr in CANDIDATES[host]:
                for row in rows:
                    if row.port != port or row.ip != addr or (host, row.inode) in tried:
                        continue
                    tried.add((host, row.inode))
                    if row.uid != os.getuid() and not (front and row.uid == 0):
                        worst = max(worst, "owner", key=RANK.get)
                        continue
                    why = await self.question(host, port, https, wait)
                    if why is None:
                        return host, row.inode, None
                    worst = max(worst, why, key=RANK.get)
        return None, None, worst

    async def question(self, host, port, https, wait):
        """Three questions: None when the port is a web page and no remote control, else "slow", "http" or "remote"."""
        tls = bool(https)
        why = await self.first(host, port, tls, wait)
        if https is None and why == "http":
            # typed: plain first and alone, for a small server that takes one connection at a time would hang on the
            # other. A server that speaks TLS ends a plain question at once; one that is silent is none of the two.
            tls = True
            why = await self.first(host, port, tls, wait)
        if why:
            return why
        version, listing = await asyncio.gather(probe(host, port, tls, VERSION, JSON_WAIT, 4096),
                                                probe(host, port, tls, LISTING, JSON_WAIT, 4096))
        return "remote" if is_remote(version, listing) else None

    async def first(self, host, port, tls, wait):
        """None when the port answers as a web server does; "slow" when it says nothing for all of `wait`; "http"."""
        began = time.monotonic()
        said = await probe(host, port, tls, HEAD, wait, 5)
        if said.startswith(b"HTTP/"):
            return None
        return "slow" if not said and time.monotonic() - began >= wait - 0.5 else "http"

    async def came(self, reader, writer, port):
        """A connection of the phone's browser to the door of `port`. The service hands over the stream; this part owns
        it and closes it. The port is whatever the phone sent: only a whole number of a door is taken."""
        d = self.doors.get(port) if type(port) is int else None
        conn = gone = None
        try:
            if d is None or self.live >= MOST_LIVE:
                return
            self.live += 1
            conn = Conn(writer)
            d.live.add(conn)
            d.conns += 1
            gone = asyncio.ensure_future(reader.read(1))        # the phone says nothing before the "+": this is its end
            gone.add_done_callback(lambda t: t.cancelled() or t.exception())
            site = await self.reach(d, gone)
            if site is None:
                return
            sr, sw = site
            conn.writers.append(sw)
            gone.cancel()
            await asyncio.wait({gone})
            if conn.ended or not gone.cancelled():
                return
            writer.write(b"+")                  # only now the phone sends bytes: the site is there
            await writer.drain()
            await pump(d, reader, writer, sr, sw)
        except OSError:
            pass
        finally:
            if gone is not None:
                gone.cancel()
            if conn is not None:
                self.live -= 1
                d.live.discard(conn)
                conn.end()
            writer.close()

    async def reach(self, d, gone):
        """The site's listener, looked at again before each connection: (reader, writer) to it, or None. Gone (a dev
        server that restarts): this connection only. Another listener than the door was checked for: the whole check
        again, one for all that wait for it; it goes on when the browser gives up (`gone`), so that the next try finds
        it done."""
        def mine():
            return [r.inode for r in read_listeners() if r.port == d.port]
        now = mine()
        if not now:
            return None
        if d.inode not in now:
            if d.check is None or d.check.done():
                d.check = self.svc.spawn(self.recheck(d))
            await asyncio.wait({d.check, gone}, return_when=asyncio.FIRST_COMPLETED)
            if not d.check.done() or self.doors.get(d.port) is not d or d.inode not in mine():
                return None
        try:
            return await asyncio.wait_for(asyncio.open_connection(d.host, d.port), CONNECT)
        except (OSError, asyncio.TimeoutError):
            return None

    async def recheck(self, d):
        """Another program listens on a door's port now, or the same one started again. No page: the door closes."""
        where, inode, code = await self.find(d.port, d.hosts, d.front, d.https, AGAIN_WAIT)
        if self.doors.get(d.port) is not d or code == "nothing":       # gone once more: the next connection looks
            return
        if code:
            self.close(d.port, "failed", self.sentence(code, d.port))
        else:
            d.host, d.inode = where, inode

    async def again(self, port):
        """The link is back: the phone is asked again for each door still due. An answer that is not ok closes it."""
        m = await self.svc.link.request("door-open", limit=OPEN_LIMIT, port=port)
        if m is None or port not in self.doors:
            return                              # no answer: still due, the next link asks again
        if isinstance(m, dict) and m.get("ok") is True:
            return
        self.close(port, "failed", self.sentence(phone_code(m), port))

    def close(self, port, reason, text=None, tell=True):
        d = self.doors.pop(port, None)
        if d is None:
            return
        d.over = text
        for c in list(d.live):
            c.end()
        log("option_note", "kit", "door", "closed")
        if tell and self.svc.link.bridge:
            self.svc.spawn(self.svc.link.request("door-close", port=port))
        if text:
            self.say(port, False, text)
        self.arm()
        self.svc.publish()

    def check(self):
        """Closes what is due now; the next moment is set. Looked at when a timer fires, on wake, and on a lock."""
        now, locked = boottime(), self.locked()
        for port, d in list(self.doors.items()):
            if now - d.start >= MOST:
                self.close(port, "old", self.sentence("long", port))
            elif now - d.last >= IDLE:
                self.close(port, "idle", self.sentence("idle", port))
            elif locked and now - d.last >= LOCKED:
                self.close(port, "locked", self.sentence("away", port))
        self.arm()

    def arm(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if not self.doors:
            return
        locked = self.locked()
        due = [min(d.start + MOST, d.last + IDLE, d.last + LOCKED if locked else d.start + MOST)
               for d in self.doors.values()]
        self.timer = asyncio.get_running_loop().call_later(max(0.5, min(due) - boottime()), self.check)

    async def stop(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.doors and self.svc.link.bridge:
            await self.svc.link.request("door-close", limit=2, port=0)
        for port in list(self.doors):
            self.close(port, "stop", tell=False)
