#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A small stand-in D-Bus server for the calls tests, using the service's own message format: it answers Hello and
AddMatch, hands method calls to a test's handler, and sends signals and errors back. It refuses an unknown service or
object with the D-Bus error the real bus gives. Its own checks run when it is started as a test."""
import os
import socket
import struct
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import bus as B  # noqa: E402


class FakeBus:
    """One Unix-socket D-Bus server. `handler(server, path, iface, member, sig, args)` returns (sig, args) or raises
    DBusError."""

    def __init__(self, handler, name="bus"):
        self.handler = handler
        self.dir = tempfile.mkdtemp(prefix="pk-callsbus-")
        self.sock_path = os.path.join(self.dir, name + ".sock")
        self.address = "unix:path=" + self.sock_path
        self.calls = []
        self.conns = []
        self.lock = threading.Lock()
        self.serial = 0
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(self.sock_path)
        self.sock.listen(8)
        self.closed = False
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def close(self):
        self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass
        with self.lock:
            for c in list(self.conns):
                try:
                    c.close()
                except OSError:
                    pass
            self.conns.clear()
        try:
            os.unlink(self.sock_path)
        except OSError:
            pass
        try:
            os.rmdir(self.dir)
        except OSError:
            pass

    def _accept(self):
        while not self.closed:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with self.lock:
                self.conns.append(conn)
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    @staticmethod
    def _line(conn):
        buf = b""
        while not buf.endswith(b"\r\n"):
            got = conn.recv(1)
            if not got:
                return None
            buf += got
        return buf

    def _auth(self, conn):
        line = self._line(conn)
        if line is None or not line.startswith(b"\0AUTH"):
            return False
        conn.sendall(b"OK 0123456789abcdef\r\n")
        line = self._line(conn)
        if line is None:
            return False
        if line.startswith(b"NEGOTIATE_UNIX_FD"):
            conn.sendall(b"AGREE_UNIX_FD\r\n")
            line = self._line(conn)
        return line == b"BEGIN\r\n"

    def _client(self, conn):
        try:
            if not self._auth(conn):
                return
            while not self.closed:
                head = self._read(conn, 16)
                if not head:
                    return
                end = "<" if head[0:1] == b"l" else ">"
                body_len, _, fields_len = struct.unpack_from(end + "III", head, 4)
                head_len = 16 + fields_len
                head_len += -head_len % 8
                rest = self._read(conn, head_len - 16 + body_len)
                if rest is None:
                    return
                m = head + rest
                fields = dict(B._unpack(m, 12, "a(yv)", end)[0])
                if m[1] != 1:
                    continue
                path, iface, member = fields.get(1, ""), fields.get(2, ""), fields.get(3, "")
                sig = fields.get(8, "")
                serial = struct.unpack_from(end + "I", m, 8)[0]
                args = []
                at = head_len
                for t in B._types(sig):
                    v, at = B._unpack(m, at, t, end)
                    args.append(v)
                with self.lock:
                    self.calls.append((path, iface, member, sig, args))
                if member == "Hello" and iface == "org.freedesktop.DBus":
                    self._reply(conn, serial, "s", [":1.1"])
                    continue
                if member == "AddMatch" and iface == "org.freedesktop.DBus":
                    self._reply(conn, serial, "", [])
                    continue
                try:
                    got = self.handler(self, path, iface, member, sig, args)
                except B.DBusError as e:
                    self._error(conn, serial, e.name, e.text)
                    continue
                if got is None:
                    got = ("", [])
                self._reply(conn, serial, got[0], list(got[1]))
        except (OSError, ValueError, IndexError, struct.error):
            pass
        finally:
            with self.lock:
                if conn in self.conns:
                    self.conns.remove(conn)
            try:
                conn.close()
            except OSError:
                pass

    @staticmethod
    def _read(conn, n):
        buf = b""
        while len(buf) < n:
            try:
                got = conn.recv(n - len(buf))
            except OSError:
                return None
            if not got:
                return None if buf == b"" else None
            buf += got
        return buf

    def _send(self, conn, kind, fields, sig, args):
        with self.lock:
            self.serial += 1
            serial = self.serial
        body = bytearray()
        for t, v in zip(B._types(sig), args):
            B._pack(body, t, v)
        if sig:
            fields = fields + [(8, B.Variant("g", sig))]
        msg = bytearray(struct.pack("<cBBBII", b"l", kind, 1, 1, len(body), serial))
        B._pack(msg, "a(yv)", fields)
        B._pad(msg, 8)
        data = bytes(msg + body)
        try:
            conn.sendall(data)
        except OSError:
            pass

    def _reply(self, conn, req_serial, sig, args):
        self._send(conn, 2, [(5, B.Variant("u", req_serial)), (6, B.Variant("s", ":1.0"))], sig, args)

    def _error(self, conn, req_serial, name, text):
        self._send(conn, 3, [(4, B.Variant("s", name)), (5, B.Variant("u", req_serial)),
                             (6, B.Variant("s", ":1.0"))], "s", [text or ""])

    def signal(self, path, iface, member, sig="", *args):
        fields = [(1, B.Variant("o", path)), (2, B.Variant("s", iface)), (3, B.Variant("s", member))]
        with self.lock:
            conns = list(self.conns)
        for conn in conns:
            self._send(conn, 4, fields, sig, list(args))


BOOT_SCRIPT = "/usr/local/lib/pocketside/boot-block.sh"
PHONE_BT = "/etc/pocketside/phone-bt"
BOOT_UNIT = "/etc/systemd/system/pocketside-boot-block.service"
SOUND_RULE = "/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf"


def root_tree(base, address, rule=None):
    """A stand-in root tree with the calls option's fixed files; `rule` replaces the device-scoped rule's text."""
    base = Path(base)
    for dest, data in (
            (BOOT_SCRIPT, "#!/bin/sh\nexit 0\n"),
            (PHONE_BT, address + "\n"),
            (BOOT_UNIT, "[Unit]\nDescription=Example\n[Service]\nExecStart=/bin/sh " + BOOT_SCRIPT + "\n"),
            (SOUND_RULE, rule if rule is not None else
             "# example\nmonitor.bluez.rules = [\n  {\n    matches = [ { device.name = \"bluez_card."
             + address.upper().replace(":", "_") + "\" } ]\n    actions = { update-props = {\n"
             "      bluez5.auto-connect = [ hfp_ag ]\n"
             "      bluez5.telephony.default-reject-sco = true\n    } }\n  }\n]\n")):
        p = base / dest.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data)
    return base


def write_calls_json(state_dir, address):
    path = Path(state_dir) / "calls.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"address": "' + address + '"}\n')
    os.chmod(path, 0o600)
    return path


def options_with_root(work, root):
    """A copy of options/calls with its ROOT pointed at a stand-in root tree, for a service test."""
    import shutil
    top = Path(work) / "options"
    shutil.copytree(HERE.parent / "options" / "calls", top / "calls")
    p = top / "calls" / "__init__.py"
    text = p.read_text()
    text = text.replace("ROOT = Path(\"/\")", "ROOT = Path(" + repr(str(root)) + ")")
    p.write_text(text)
    return top


if __name__ == "__main__":
    import asyncio
    import _lib as L  # noqa: E402
    from bus import Bus, DBusError, Variant  # noqa: E402

    state = {"Count": Variant("u", 7), "Name": Variant("s", "Example")}

    def handler(server, path, iface, member, sig, args):
        if path == "/thing" and member == "Get":
            prop = args[1]
            if prop not in state:
                raise DBusError("org.freedesktop.DBus.Error.UnknownProperty", "no such property")
            return ("v", [state[prop]])
        if path == "/thing" and member == "Set":
            state[args[1]] = Variant("b", args[2])
            return ("", [])
        if path == "/thing" and member == "GetAll":
            return ("a{sv}", [state])
        if path == "/obj" and member == "GetManagedObjects":
            return ("a{oa{sa{sv}}}", [{"/thing": {"org.example.Iface": state}}])
        if path == "/thing" and member == "Boom":
            raise DBusError("org.example.Failed", "refused")
        raise DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)

    server = FakeBus(handler)
    try:
        async def run():
            cli = await Bus(server.address).connect()
            try:
                got = await cli.call("org.example", "/obj", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
                L.check("GetManagedObjects returns the object's properties", got[0]["/thing"]["org.example.Iface"]["Count"] == 7, got)
                val = await cli.call("org.example", "/thing", "org.freedesktop.DBus.Properties", "Get", "ss",
                                     "org.example.Iface", "Name")
                L.check("Properties.Get returns the variant value", val == ["Example"], val)
                await cli.call("org.example", "/thing", "org.example.Iface", "Set", "ssv", "org.example.Iface",
                               "Flag", Variant("b", True))
                L.check("Properties.Set carries the value", state["Flag"].value is True, state)
                seen = []
                cli.handlers.append(lambda p, i, m, a: seen.append((p, i, m, a)))
                await cli.add_match("type='signal'")
                server.signal("/thing", "org.freedesktop.DBus.Properties", "PropertiesChanged", "sa{sv}",
                              "org.example.Iface", {"Name": Variant("s", "Changed")})
                for _ in range(60):
                    if seen:
                        break
                    await asyncio.sleep(0.05)
                L.check("a signal reaches the connected client", seen and seen[0][2] == "PropertiesChanged"
                        and seen[0][3][1]["Name"] == "Changed", seen)
                try:
                    await cli.call("org.example", "/thing", "org.example.Iface", "Boom")
                    refused = None
                except DBusError as e:
                    refused = e.name
                L.check("a handler refusing gives the D-Bus error back", refused == "org.example.Failed", refused)
            finally:
                cli.close()
        asyncio.run(run())
    finally:
        server.close()
    L.finish()
