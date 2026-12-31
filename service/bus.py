# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""D-Bus, as little as needed: method calls, signals and one received descriptor, over the standard library,
with no helper process. Used for every pop-up, and by the options that talk to the system's services (BlueZ,
telephony, logind); `serve` lets a part answer calls on the bus (calls in, answers and signals out, unknown calls
answered with an error).

A pop-up goes over the session bus from here, never through a program: a program's arguments can be read
by every account on the computer, and a pop-up holds an alert's text, its sender or a login code.
"""
import array
import asyncio
import collections
import contextlib
import json
import os
import socket
import struct

NOTIFICATIONS = "org.freedesktop.Notifications"


def log(form, *values):
    import common                   # here, so that a test can load this file by itself
    common.log(form, *values)


class DBusError(Exception):
    def __init__(self, name, text=""):
        super().__init__(name)
        self.name, self.text = name, text


class Variant:
    def __init__(self, signature, value):
        self.signature, self.value = signature, value


# A method call that came to us, as a server gets it. `args` is None when they cannot be read; `wanted` is False
# when the caller said it wants no answer.
Incoming = collections.namedtuple("Incoming", "serial wanted sender path iface member sig args")
OUTBOX_LIMIT = 4 << 20                  # a caller that never reads its answers is dropped, not kept forever


_FIXED = {"y": "B", "b": "I", "n": "h", "q": "H", "i": "i", "u": "I", "x": "q", "t": "Q", "d": "d", "h": "I"}
_ALIGN = {"y": 1, "g": 1, "v": 1, "n": 2, "q": 2, "b": 4, "i": 4, "u": 4, "h": 4, "s": 4, "o": 4, "a": 4,
          "x": 8, "t": 8, "d": 8, "(": 8, "{": 8}


def _one(sig, i):
    """The end of the one complete type that starts at sig[i]."""
    if sig[i] == "a":
        return _one(sig, i + 1)
    if sig[i] in "({":
        depth = 0
        for j in range(i, len(sig)):
            depth += sig[j] in "({"
            depth -= sig[j] in ")}"
            if not depth:
                return j + 1
        raise ValueError("signature")
    return i + 1


def _fd_count(fields):
    """How many descriptors a message says it carries (field 9); anything else says none."""
    n = fields.get(9, 0)
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0


def _types(sig):
    i = 0
    while i < len(sig):
        j = _one(sig, i)
        yield sig[i:j]
        i = j


def _pad(buf, n):
    buf.extend(b"\0" * (-len(buf) % n))


def _pack(buf, sig, value):
    c = sig[0]
    _pad(buf, _ALIGN[c])
    if c in _FIXED:
        buf.extend(struct.pack("<" + _FIXED[c], value))
    elif c in "so":
        raw = value.encode()
        buf.extend(struct.pack("<I", len(raw)) + raw + b"\0")
    elif c == "g":
        raw = value.encode()
        buf.extend(bytes([len(raw)]) + raw + b"\0")
    elif c == "v":
        _pack(buf, "g", value.signature)
        _pack(buf, value.signature, value.value)
    elif c == "a":
        at = len(buf)
        buf.extend(b"\0\0\0\0")
        _pad(buf, _ALIGN[sig[1]])
        start = len(buf)
        for item in (value.items() if sig[1] == "{" else value):
            _pack(buf, sig[1:], item)
        buf[at:at + 4] = struct.pack("<I", len(buf) - start)
    else:
        for t, v in zip(_types(sig[1:-1]), value):
            _pack(buf, t, v)


def _unpack(data, at, sig, end):
    c = sig[0]
    at += -at % _ALIGN[c]
    if c in _FIXED:
        size = struct.calcsize(_FIXED[c])
        v = struct.unpack_from(end + _FIXED[c], data, at)[0]
        return (bool(v) if c == "b" else v), at + size
    if c in "so":
        n = struct.unpack_from(end + "I", data, at)[0]
        return data[at + 4:at + 4 + n].decode("utf-8", "replace"), at + 5 + n
    if c == "g":
        n = data[at]
        return data[at + 1:at + 1 + n].decode("ascii", "replace"), at + 2 + n
    if c == "v":
        inner, at = _unpack(data, at, "g", end)
        return _unpack(data, at, inner, end)
    if c == "a":
        n = struct.unpack_from(end + "I", data, at)[0]
        at += 4
        at += -at % _ALIGN[sig[1]]
        if n > len(data) - at:                  # a length that runs past the message: not read at all
            raise ValueError("array")
        stop, out = at + n, []
        while at < stop:
            v, at = _unpack(data, at, sig[1:], end)
            out.append(v)
        return (dict(out) if sig[1] == "{" else out), at
    out = []
    for t in _types(sig[1:-1]):
        v, at = _unpack(data, at, t, end)
        out.append(v)
    return out, at


def session_address():
    """The session bus of this login, or None when there is none: no socket, so no pop-up can be sent."""
    given = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
    if given:
        return given
    path = f"{os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'}/bus"
    return f"unix:path={path}" if os.path.exists(path) else None


def system_address():
    return os.environ.get("DBUS_SYSTEM_BUS_ADDRESS") or "unix:path=/run/dbus/system_bus_socket"


class Bus:
    """One connection. Method calls, signals, and a received file descriptor (the sleep inhibitor)."""

    def __init__(self, address):
        self.address = address
        self.sock = None
        self.serial = 0
        self.waiting = {}                   # serial -> future
        self.handlers = []                  # fn(path, interface, member, args)
        self.on_lost = None
        self.data = bytearray()
        self.fds = []
        self.claimed = 0                    # descriptors the messages of this read named
        self.writing = None
        self.serve = None                   # fn(bus, Incoming): set by a part that answers calls on this bus
        self.outbox = bytearray()
        self.flushing = None

    async def connect(self):
        loop = asyncio.get_running_loop()
        err = OSError("no usable bus address")
        for entry in self.address.split(";"):
            kind, _, rest = entry.partition(":")
            keys = dict(x.split("=", 1) for x in rest.split(",") if "=" in x)
            where = keys.get("path") or ("\0" + keys["abstract"] if "abstract" in keys else None)
            if kind != "unix" or not where:
                continue
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_NONBLOCK)
            try:
                await loop.sock_connect(s, where)
                self.sock = s
                break
            except OSError as e:
                s.close()
                err = e
        if not self.sock:
            raise err
        await loop.sock_sendall(self.sock, b"\0AUTH EXTERNAL " + str(os.getuid()).encode().hex().encode() + b"\r\n")
        if not (await self._line()).startswith(b"OK "):
            raise OSError("the bus refused us")
        await loop.sock_sendall(self.sock, b"NEGOTIATE_UNIX_FD\r\n")
        await self._line()
        await loop.sock_sendall(self.sock, b"BEGIN\r\n")
        self.writing = asyncio.Lock()
        loop.add_reader(self.sock.fileno(), self._read)
        await self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "Hello")
        return self

    async def _line(self):
        buf = b""
        while not buf.endswith(b"\r\n"):
            got = await asyncio.wait_for(asyncio.get_running_loop().sock_recv(self.sock, 1), 5)
            if not got:
                raise OSError("the bus closed")
            buf += got
        return buf

    def close(self):
        if self.sock:
            with contextlib.suppress(Exception):
                asyncio.get_running_loop().remove_reader(self.sock.fileno())
            self.sock.close()
            self.sock = None
        for f in self.waiting.values():
            if not f.done():
                f.set_exception(DBusError("closed"))
        self.waiting.clear()
        for fd in self.fds:
            os.close(fd)
        self.fds = []
        self.outbox.clear()

    def _lost(self):
        self.close()
        if self.on_lost:
            self.on_lost()

    def _read(self):
        try:
            data, ancillary, _, _ = self.sock.recvmsg(65536, socket.CMSG_SPACE(16 * 4), socket.MSG_CMSG_CLOEXEC)
        except BlockingIOError:
            return
        except OSError:
            data, ancillary = b"", []
        fresh = 0
        self.claimed = 0
        for level, kind, raw in ancillary:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                got = array.array("i")
                got.frombytes(raw[:len(raw) - len(raw) % 4])
                self.fds.extend(got)
                fresh += len(got)
        if not data:
            return self._lost()
        self.data += data
        while len(self.data) >= 16:
            end = "<" if self.data[0:1] == b"l" else ">"
            body_len, _, fields_len = struct.unpack_from(end + "III", self.data, 4)
            head = 16 + fields_len
            head += -head % 8
            if head + body_len > 32_000_000:
                return self._lost()
            if len(self.data) < head + body_len:
                break
            message = bytes(self.data[:head + body_len])
            del self.data[:head + body_len]
            try:
                self._message(message, end, head)
            except (ValueError, KeyError, IndexError, TypeError, struct.error, RecursionError):
                log("dbus_unread")
        # descriptors that came with this read beyond the ones its messages named: none is coming for them
        for _ in range(min(max(fresh - self.claimed, 0), len(self.fds))):
            os.close(self.fds.pop())

    def _message(self, m, end, head):
        kind = m[1]
        fields = dict(_unpack(m, 12, "a(yv)", end)[0])
        if kind == 1 and self.serve:
            return self._incoming(m, end, head, fields)
        args, at, sig = [], head, fields.get(8, "")
        for t in _types(sig):
            v, at = _unpack(m, at, t, end)
            args.append(v)
        # descriptors belong to the message that names how many it has
        fds = [self.fds.pop(0) for _ in range(min(_fd_count(fields), len(self.fds)))]
        self.claimed += len(fds)
        if "h" in sig:
            args = [fds[a] if t == "h" and a < len(fds) else a for a, t in zip(args, _types(sig))]
        if kind in (2, 3):
            f = self.waiting.pop(fields.get(5), None)
            if f is None or f.done():
                for fd in fds:
                    os.close(fd)
            elif kind == 2:
                f.set_result(args)
            else:
                f.set_exception(DBusError(fields.get(4, "error"), args[0] if args and isinstance(args[0], str) else ""))
        elif kind == 4:
            for fn in list(self.handlers):
                try:
                    fn(fields.get(1, ""), fields.get(2, ""), fields.get(3, ""), args)
                except Exception as e:                      # a handler's fault stays its own
                    log("dbus_handler", type(e).__name__)
        for fd in fds:
            if "h" not in sig:
                os.close(fd)

    # ---- serving: calls that come to us, and the answers and signals we send ------------------

    def _incoming(self, m, end, head, fields):
        for _ in range(min(_fd_count(fields), len(self.fds))):       # no call takes a descriptor
            self.claimed += 1
            os.close(self.fds.pop(0))
        sig, args, at = fields.get(8, ""), [], head
        try:
            for t in _types(sig):
                v, at = _unpack(m, at, t, end)
                args.append(v)
        except (ValueError, KeyError, IndexError, struct.error, RecursionError):
            args = None
        call = Incoming(struct.unpack_from(end + "I", m, 8)[0], not m[2] & 1, fields.get(7, ""),
                        fields.get(1, ""), fields.get(2, ""), fields.get(3, ""), sig, args)
        try:
            self.serve(self, call)
        except Exception as e:                  # a part's fault stays its own; the caller still gets an answer
            log("dbus_call", type(e).__name__)
            self.error(call, "org.freedesktop.DBus.Error.Failed", "")

    def reply(self, call, sig="", *args):
        if call.wanted:
            self._send(2, [(5, Variant("u", call.serial)), (6, Variant("s", call.sender))], sig, args)

    def error(self, call, name, text=""):
        if call.wanted:
            self._send(3, [(4, Variant("s", name)), (5, Variant("u", call.serial)),
                           (6, Variant("s", call.sender))], "s", [text])

    def signal(self, path, iface, member, sig="", *args):
        self._send(4, [(1, Variant("o", path)), (2, Variant("s", iface)), (3, Variant("s", member))], sig, args)

    def _send(self, kind, fields, sig, args):
        self.serial += 1
        body = bytearray()
        for t, v in zip(_types(sig), args):
            _pack(body, t, v)
        if sig:
            fields = fields + [(8, Variant("g", sig))]
        msg = bytearray(struct.pack("<cBBBII", b"l", kind, 1, 1, len(body), self.serial))   # 1: no answer wanted
        _pack(msg, "a(yv)", fields)
        _pad(msg, 8)
        self._post(bytes(msg + body))

    def _post(self, data):
        """Out in order, by one task at a time: an answer made inside a handler cannot wait for the bus."""
        if not self.sock:
            return
        self.outbox += data
        if len(self.outbox) > OUTBOX_LIMIT:
            return self._lost()
        if not self.flushing:
            self.flushing = asyncio.get_running_loop().create_task(self._flush())

    async def _flush(self):
        try:
            async with self.writing:
                while self.outbox and self.sock:
                    data = bytes(self.outbox)
                    self.outbox.clear()
                    await asyncio.get_running_loop().sock_sendall(self.sock, data)
        except (OSError, AttributeError):
            pass                                # the read side sees the bus go and says so
        finally:
            self.flushing = None

    async def call(self, dest, path, interface, member, signature="", *args, timeout=5):
        if not self.sock:
            raise DBusError("closed")
        self.serial += 1
        serial = self.serial
        body = bytearray()
        for t, v in zip(_types(signature), args):
            _pack(body, t, v)
        fields = [(1, Variant("o", path)), (2, Variant("s", interface)), (3, Variant("s", member)),
                  (6, Variant("s", dest))]
        if signature:
            fields.append((8, Variant("g", signature)))
        msg = bytearray(struct.pack("<cBBBII", b"l", 1, 0, 1, len(body), serial))
        _pack(msg, "a(yv)", fields)
        _pad(msg, 8)
        msg += body
        f = self.waiting[serial] = asyncio.get_running_loop().create_future()
        try:
            async with self.writing:
                try:
                    await asyncio.get_running_loop().sock_sendall(self.sock, bytes(msg))
                except (OSError, AttributeError):
                    raise DBusError("unsent") from None
            return await asyncio.wait_for(f, timeout)
        except asyncio.TimeoutError:
            raise DBusError("timeout") from None
        finally:
            self.waiting.pop(serial, None)

    async def add_match(self, rule):
        await self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "AddMatch", "s", rule)


# ------------------------------------------------------------------------------------------------ pop-ups

_kept = None                        # (address, connection): pop-ups share one, opened by the first
_opening = asyncio.Lock()


async def _notifier(address):
    global _kept
    async with _opening:
        if _kept and _kept[0] == address and _kept[1].sock:
            return _kept[1], False
        bus = Bus(address)
        try:
            await bus.connect()
        except BaseException:
            bus.close()
            raise
        _kept = address, bus
        return bus, True


def _string(s):
    """Valid for the bus, which drops a client that sends it anything else."""
    return str(s).replace("\0", "").encode("utf-8", "replace").decode("utf-8")


ICON = "pocketside"            # the dock's, by its name in the icon set: for a pop-up without a picture of its own
REPLY_LATE = 30                 # s the notification service may take to answer Notify: a slow answer still names its card


async def notify(address, summary, body="", app="", expire=-1, replaces=0, transient=False, actions=(), image=None,
                 click=True):
    """One pop-up; its id, or None. `actions` are (label, argv): the shell runs argv on a click, and the
    first is also what a click on the card does (the hints omarchy-notification-send would have set), unless
    `click` is False: then only the buttons do anything; or an argv of its own."""
    hints = {"urgency": Variant("y", 1)}                              # normal
    if image:
        hints["image-path"] = Variant("s", image)                     # a file of ours; the shell draws it
    if transient:
        hints["transient"] = Variant("b", True)                       # kept out of history
    if actions:
        rows = [{"label": label, "argv": list(argv)} for label, argv in actions]
        hints["omarchy-actions"] = Variant("s", json.dumps(rows))
        if click is True:
            click = rows[0]["argv"]
    if isinstance(click, (list, tuple)) and click:
        hints["omarchy-exec-argv"] = Variant("s", json.dumps(list(click)))
    while True:
        fresh = True
        try:
            bus, fresh = await _notifier(address)
            out = await bus.call(NOTIFICATIONS, "/org/freedesktop/Notifications", NOTIFICATIONS, "Notify",
                                 "susssasa{sv}i", _string(app), int(replaces), ICON, _string(summary), _string(body),
                                 [], hints, int(expire), timeout=REPLY_LATE)
            return out[0]
        except DBusError as e:
            if fresh or e.name != "unsent":     # a kept connection that took no bytes: once more; a reply lost is not
                return None
            bus.close()
        except (OSError, ValueError, IndexError, asyncio.TimeoutError):
            return None


async def close_notification(address, note_id):
    """Take one of our cards down by the id its Notify gave: True when the bus took the call."""
    try:
        bus, _ = await _notifier(address)
        await bus.call(NOTIFICATIONS, "/org/freedesktop/Notifications", NOTIFICATIONS, "CloseNotification", "u",
                       int(note_id))
        return True
    except (DBusError, OSError, ValueError, asyncio.TimeoutError):
        return False
