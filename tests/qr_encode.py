#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The in-process QR encoder: a known ISO/IEC 18004 matrix vector, byte-mode version/ECC selection and capacity
boundaries, quiet zone, half-block terminal rendering, too-long refusal, and independent decoding with zbarimg when
present. No external encoder is called."""
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "setup"))
import _stand as S  # noqa: E402
import qr  # noqa: E402

# "hello" in byte mode, ECC L, version 1, border 0. This matrix was checked against an independent QR implementation
# and decodes back to "hello".
HELLO_L = [
    "111111100101101111111",
    "100000101101001000001",
    "101110101100101011101",
    "101110100101001011101",
    "101110101000101011101",
    "100000101001101000001",
    "111111101010101111111",
    "000000001111100000000",
    "110100110110001110110",
    "011111011100001000011",
    "001101111010110001101",
    "000101001001000001011",
    "000010110110101010000",
    "000000001111000110101",
    "111111101110010101110",
    "100000100111110110000",
    "101110100101001110001",
    "101110101011000101111",
    "101110100110100010101",
    "100000101110011000000",
    "111111101011100101010",
]

# Maximum byte-mode payload for versions 1-10 and 40, ISO/IEC 18004 capacities (L, M, Q, H).
CAPACITIES = {
    "L": [17, 32, 53, 78, 106, 134, 154, 192, 230, 271, 2953],
    "M": [14, 26, 42, 62, 84, 106, 122, 152, 180, 213, 2331],
    "Q": [11, 20, 32, 46, 60, 74, 86, 108, 130, 151, 1663],
    "H": [7, 14, 24, 34, 44, 58, 64, 84, 98, 119, 1273],
}
VERSIONS = list(range(1, 11)) + [40]


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


def strip_ansi(text):
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def png(rows, scale=5):
    """A greyscale-free RGB PNG of the "0"/"1" rows, using only the standard library."""
    size = len(rows)
    width = size * scale
    raw = bytearray()
    for row in rows:
        line = bytearray(b"\x00")
        for c in row:
            line += (b"\x00\x00\x00" if c == "1" else b"\xff\xff\xff") * scale
        raw += line * scale

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw)))
            + chunk(b"IEND", b""))


rows = qr.encode("hello", "L", 0)
S.check("known 'hello' ECC-L version-1 matrix matches the expected 21x21 vector",
        rows == HELLO_L and qr.matrix("hello", "L") == [[c == "1" for c in row] for row in HELLO_L],
        rows)
m = qr.encode("hello", "L")
S.check("default encode adds the 4-module quiet zone around the same matrix",
        len(m) == 29 and all(r == "0" * 29 for r in m[:4] + m[-4:])
        and all(r.startswith("0000") and r.endswith("0000") for r in m[4:-4])
        and [r[4:-4] for r in m[4:-4]] == HELLO_L, m[:5])
S.check("encode rejects a negative border and an unknown error correction level",
        raises(ValueError, lambda: qr.encode("x", "L", -1)) and raises(ValueError, lambda: qr.encode("x", "Z")))
# Version selection: each version's exact capacity gets that version, one byte more moves to the next (or refuses
# for version 40). Module count is 4*version + 17 before the border.
sizes_ok = True
boundaries_ok = True
for ecc, caps in CAPACITIES.items():
    for v, cap in zip(VERSIONS, caps):
        expected_size = v * 4 + 17
        if len(qr.encode("A" * cap, ecc, 0)) != expected_size:
            sizes_ok = False
        if v < 40:
            bigger = len(qr.encode("A" * (cap + 1), ecc, 0))
            expected_bigger = (v + 1) * 4 + 17 if v < 10 else 61
            if bigger != expected_bigger:
                boundaries_ok = False
        else:
            if not raises(ValueError, lambda cap=cap, ecc=ecc: qr.encode("A" * (cap + 1), ecc, 0)):
                boundaries_ok = False
S.check("byte-mode capacity boundaries pick versions 1-10 and 40 with the right module count",
        sizes_ok and boundaries_ok, (sizes_ok, boundaries_ok))
S.check("maximum capacities for every level are refused one byte past the limit",
        all(raises(ValueError, lambda cap=cap, ecc=ecc: qr.encode("A" * (cap + 1), ecc, 0))
            for ecc, cap in (("L", 2953), ("M", 2331), ("Q", 1663), ("H", 1273))))
S.check("text is encoded as UTF-8 bytes: 7 two-byte characters fill version 1 M, 8 spill to version 2",
        len(qr.encode("é" * 7, "M", 0)) == 21 and len(qr.encode("é" * 8, "M", 0)) == 25)
S.check("the pairing URI and ADB payload select expected versions (M): ~183 bytes v10, 47 bytes v4",
        len(qr.encode("pocketside://pair?v=1&id=" + "0" * 16 + "&fp=" + "a" * 64
                      + "&ep=192.0.2.2:1234&token=" + "b" * 32 + "&exp=1234567890", "M", 0)) == 57
        and len(qr.encode("WIFI:T:ADB;S:studio-ABCDEFGHIJ;P:abcdef123456;;", "M", 0)) == 33)

# Terminal rendering: two module rows per character line, one column per module, half blocks recover the matrix.
qr_rows = qr.encode("hello", "M")
ansi = qr.ansi(qr_rows)
plain = strip_ansi(ansi).splitlines()
S.check("ansi renders two module rows per line with one character per module and plain block glyphs",
        len(plain) == (len(qr_rows) + 1) // 2 and all(len(line) == len(qr_rows) for line in plain)
        and all(set(line) <= set(" █▀▄") for line in plain) and "█" in "".join(plain),
        plain[:3])
recovered = []
for line in plain:
    top = "".join("1" if c in "█▀" else "0" for c in line)
    bottom = "".join("1" if c in "█▄" else "0" for c in line)
    recovered.extend([top, bottom])
recovered = recovered[:len(qr_rows)]
S.check("ansi half blocks reconstruct every module of the source matrix",
        recovered == qr_rows and qr.ansi([]) == "")

# Validator and stdlib-only source.
S.check("validate_matrix accepts square 0/1 matrices and rejects ragged or non-binary rows",
        qr.validate_matrix(qr_rows, len(qr_rows)) and qr.validate_matrix(HELLO_L)
        and not qr.validate_matrix(["010", "01"], 3) and not qr.validate_matrix(["01x"])
        and not qr.validate_matrix([]))
source = (Path(__file__).resolve().parent.parent / "setup" / "qr.py").read_text()
S.check("qr.py imports no subprocess or external encoder and never spawns a process",
        "subprocess" not in source and "qrencode" not in source and "os.system" not in source)

# Independent decoder: generate a PNG with stdlib, decode with zbarimg when that tool is installed.
if shutil.which("zbarimg"):
    payloads = [
        "hello",
        "https://example.org/",
        "WIFI:T:ADB;S:studio-ABCDEFGHIJ;P:abcdef123456;;",
        "pocketside://pair?v=1&id=0123456789abcdef&fp=" + "a" * 64
        + "&ep=192.0.2.2:1234&token=" + "b" * 32 + "&exp=1234567890",
    ]
    decoded = []
    with tempfile.TemporaryDirectory() as folder:
        for i, payload in enumerate(payloads):
            for ecc in "LMQH":
                path = Path(folder) / f"{i}-{ecc}.png"
                path.write_bytes(png(qr.encode(payload, ecc, 4), 4))
                done = subprocess.run(["zbarimg", "-q", "--raw", str(path)], capture_output=True, text=True)
                decoded.append((payload, ecc, done.stdout.rstrip("\n") == payload))
    S.check("zbarimg independently decodes every payload at each error correction level",
            all(ok for _, _, ok in decoded), [x for x in decoded if not x[2]])
else:
    print("note: zbarimg is not installed; known vectors and structure checks ran without it")
S.finish()
