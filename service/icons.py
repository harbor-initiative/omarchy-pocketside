# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The apps' icons, as the alerts app draws them: asked for once per app and app version, when an alert of the
app arrives, and kept as files in the runtime folder for the panel and the pop-ups.

A picture from the phone is data. It is taken only as a plain 96 x 96 PNG of at most 64 KB, read here down to
its pixels and written again from those; anything else is refused. File names are made here. Nothing about
which apps they belong to is logged.
"""
import base64
import collections
import contextlib
import hashlib
import os
import secrets
import shutil
import struct
import time
import zlib

SIZE = 96
MAX_BYTES = 64 * 1024
MAX_FILES = 200
AT_ONCE = 4                  # requests on their way; the rest wait their turn
ASK_LIFE = 30                # an answer later than this is not waited for (looked at when there is more to ask)
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def pixels(data):
    """The RGBA bytes of a 96 x 96 PNG with 8 bits, RGB or RGBA, not interlaced and not animated."""
    if len(data) > MAX_BYTES or data[:8] != SIGNATURE:
        raise ValueError("not a small PNG")
    at, header, packed, ended = 8, None, bytearray(), False
    while not ended:
        if at + 12 > len(data):
            raise ValueError("cut short")
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if at + 12 + length > len(data) or zlib.crc32(kind + body) != struct.unpack_from(">I", data, at + 8 + length)[0]:
            raise ValueError("damaged")
        at += 12 + length
        if header is None:
            if kind != b"IHDR" or length != 13:
                raise ValueError("no header first")
            header = struct.unpack(">IIBBBBB", body)
            if header[:3] != (SIZE, SIZE, 8) or header[3] not in (2, 6) or header[4:] != (0, 0, 0):
                raise ValueError("not 96 x 96 in 8-bit colour")
        elif kind == b"IDAT":
            packed += body
        elif kind == b"IEND":
            ended = True
        elif kind in (b"acTL", b"fcTL", b"fdAT") or kind == b"IHDR" or not kind[0] & 0x20 and kind != b"PLTE":
            raise ValueError("animated, or a part we do not know")
    if at != len(data):
        raise ValueError("more after the end")
    step = 4 if header[3] == 6 else 3
    line = SIZE * step
    size = SIZE * (1 + line)
    unpack = zlib.decompressobj()
    try:
        raw = unpack.decompress(bytes(packed), size + 1)         # never more than one byte over
    except zlib.error:
        raise ValueError("damaged") from None
    if len(raw) != size or not unpack.eof or unpack.unused_data:
        raise ValueError("the wrong amount of picture")
    out, above = bytearray(), bytearray(line)
    for y in range(SIZE):
        how, row = raw[y * (line + 1)], bytearray(raw[y * (line + 1) + 1:(y + 1) * (line + 1)])
        if how == 1:
            for i in range(step, line):
                row[i] = (row[i] + row[i - step]) & 255
        elif how == 2:
            for i in range(line):
                row[i] = (row[i] + above[i]) & 255
        elif how == 3:
            for i in range(line):
                row[i] = (row[i] + ((row[i - step] if i >= step else 0) + above[i] >> 1)) & 255
        elif how == 4:
            for i in range(line):
                a, b, c = (row[i - step], above[i], above[i - step]) if i >= step else (0, above[i], 0)
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif how:
            raise ValueError("an unknown filter")
        above = row
        out += row
    if step == 3:
        rgba = bytearray(b"\xff" * (SIZE * SIZE * 4))
        for c in range(3):
            rgba[c::4] = out[c::3]
        return bytes(rgba)
    return bytes(out)


def png(rgba):
    """Our own PNG of those pixels: header, picture, end."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = b"".join(b"\0" + rgba[y * SIZE * 4:(y + 1) * SIZE * 4] for y in range(SIZE))
    return (SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


class Icons:
    def __init__(self, folder):
        self.folder = folder
        self.asked = {}                             # request id -> (app, its version's stamp, when)
        self.waiting = collections.OrderedDict()    # (app, stamp) still to ask for
        self.refused = set()                        # no usable picture: not asked again on this connection

    def file(self, pkg, stamp):
        return self.folder / (hashlib.sha256(f"{pkg}\0{stamp}".encode()).hexdigest()[:32] + ".png")

    def path(self, pkg, stamp):
        """Where this icon is, or None while we do not have it."""
        if not stamp:
            return None
        f = self.file(pkg, stamp)
        return str(f) if f.is_file() else None

    def want(self, pkg, stamp):
        """An alert of this app has arrived. Returns the requests to send now."""
        key = (pkg, stamp)
        if stamp and key not in self.refused and not self.path(pkg, stamp) \
                and not any(a[:2] == key for a in self.asked.values()) and len(self.waiting) < MAX_FILES:
            self.waiting[key] = None
        return self._ask()

    def _ask(self):
        now = time.monotonic()
        self.asked = {r: a for r, a in self.asked.items() if now - a[2] < ASK_LIFE}
        out = []
        while self.waiting and len(self.asked) < AT_ONCE:
            (pkg, stamp), _ = self.waiting.popitem(last=False)
            rid = secrets.token_hex(16)
            self.asked[rid] = (pkg, stamp, now)
            out.append({"id": rid, "do": "icon", "pkg": pkg})
        return out

    def answer(self, message):
        """(a new icon is there, requests to send now) for any line from the app."""
        rid = message.get("re")
        asked = self.asked.pop(rid, None) if isinstance(rid, str) else None
        if not asked:
            return False, []
        pkg, stamp, _ = asked
        try:
            text = message.get("png")
            if message.get("ok") is not True or not isinstance(text, str) or len(text) > MAX_BYTES * 2:
                raise ValueError("none")
            self._write(self.file(pkg, stamp), png(pixels(base64.b64decode(text, validate=True))))
            new = True
        except ValueError:
            if len(self.refused) < MAX_FILES:
                self.refused.add((pkg, stamp))
            new = False
        except OSError:                             # no room, or the folder went away: at the next alert
            new = False
        return new, self._ask()

    def _write(self, path, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        os.chmod(self.folder, 0o700)
        tmp = self.folder / f".new.{os.getpid()}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            os.fchmod(fd, 0o600)
            f.write(data)
        os.replace(tmp, path)
        kept = sorted(self.folder.glob("*.png"), key=lambda p: (p != path, -p.stat().st_mtime_ns))
        for old in kept[MAX_FILES:]:
            with contextlib.suppress(OSError):
                old.unlink()

    def lost(self):
        """The app's connection ended: what it never answered is asked again with the next one."""
        self.asked.clear()
        self.waiting.clear()
        self.refused.clear()

    def clear(self):
        self.lost()
        shutil.rmtree(self.folder, ignore_errors=True)
