# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Pack files into a canonical zip: sorted names, fixed times, stored entries.

Usage: pack.py OUT.apk SOURCE...
A SOURCE is a folder (every file under it) or a zip (every entry in it).
Entries are stored, not deflated, so the output does not depend on the
zlib version. sign.py adds the alignment that Android needs.
"""

import os
import struct
import sys
import zipfile
import zlib
from pathlib import Path

ZIP_LOCAL = 0x04034B50
ZIP_CENTRAL = 0x02014B50
ZIP_EOCD = 0x06054B50
DOS_TIME = 0  # 00:00:00
DOS_DATE = (0 << 9) | (1 << 5) | 1  # 1980-01-01
CREATED_BY = (3 << 8) | 20  # Unix, zip format 2.0
EXTERNAL_ATTR = 0o100644 << 16  # regular file, rw-r--r--
VERSION_NEEDED = 20


class Refusal(Exception):
    """Stops the tool with one plain sentence; nothing is written."""


def add_file(files, name, data):
    if (name.startswith("/") or name.startswith("./") or "/./" in name or "\\" in name
            or ".." in name.split("/") or not name.isascii() or name == ""):
        raise Refusal("The entry name %r is not a plain ASCII path inside the APK." % name)
    if name in files:
        raise Refusal("Two sources both contain %s. Keep only one of them." % name)
    files[name] = data


def collect(sources):
    files = {}
    for source in sources:
        path = Path(source)
        if path.is_dir():
            for item in path.rglob("*"):
                if item.is_symlink():
                    raise Refusal("%s is a symbolic link. Copy the file itself instead." % item.name)
                if item.is_file():
                    add_file(files, item.relative_to(path).as_posix(), item.read_bytes())
        elif zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    if not info.is_dir():
                        add_file(files, info.filename, archive.read(info))
        else:
            raise Refusal("%s is neither a folder nor a zip file." % path.name)
    return files


def write_zip(out, files):
    body, central = bytearray(), bytearray()
    names = sorted(files, key=lambda name: name.encode("ascii"))
    for name in names:
        data = files[name]
        encoded = name.encode("ascii")
        crc = zlib.crc32(data)
        offset = len(body)
        body += struct.pack("<IHHHHHIIIHH", ZIP_LOCAL, VERSION_NEEDED, 0, 0, DOS_TIME, DOS_DATE,
                            crc, len(data), len(data), len(encoded), 0)
        body += encoded + data
        central += struct.pack("<IHHHHHHIIIHHHHHII", ZIP_CENTRAL, CREATED_BY, VERSION_NEEDED, 0, 0,
                               DOS_TIME, DOS_DATE, crc, len(data), len(data), len(encoded),
                               0, 0, 0, 0, EXTERNAL_ATTR, offset)
        central += encoded
    central_offset = len(body)
    body += central
    body += struct.pack("<IHHHHIIH", ZIP_EOCD, 0, 0, len(names), len(names),
                        len(central), central_offset, 0)
    with open(out, "wb") as f:
        f.write(body)


def main(argv):
    if len(argv) < 2:
        print("Usage: pack.py OUT.apk SOURCE...", file=sys.stderr)
        return 2
    try:
        write_zip(argv[0], collect(argv[1:]))
    except Refusal as refusal:
        print(refusal, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
