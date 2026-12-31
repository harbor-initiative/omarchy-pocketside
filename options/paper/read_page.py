#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""page.py KIND | page.py turn DEGREES NAME: one page of a photograph, for paper.py. Run in the page's own folder with the file `in`, inside the
box (bwrap) that paper.py builds. KIND is jpeg, png or webp, from the first bytes of the file; it stands before every
name given to magick, so no other reader is ever used.

Writes whole.jpg (the picture made smaller, 2600 x 3500 at most) and, when it finds a light page on its darker ground,
cut.jpg: that page cut out straight, its light evened out. Turns both by 90, 180 or 270 degrees when tesseract's own
test says the text is upside down or sideways and is sure of it. Leaves one line in the file `said`: "page" or "whole",
the turn made, and the turn it would have made had it been sure (paper.py then reads the page both ways). `turn` writes
turned.jpg: NAME.jpg, turned.
A file that is no picture makes it exit 1 with nothing written: that is the picture's fault, not a fault of the page.
Exit 3: the picture took too long, which says nothing about the picture. Every file is written under another name first
and gets its own when it is whole."""
import os
import re
import subprocess
import sys

KINDS = ("jpeg", "png", "webp")
FIND_SIDE = 240            # the copy the page is found on
WHOLE_BOX = "2600x3500"    # whole.jpg fits this, shrinking only: print of 5 points on a sheet is still read
DECODE = 3200              # the copy all is made from: JPEG is decoded about this big, so 50 megapixels stay small
CUT_OUT = 2700             # the longer side of the cut, at most
GROW = 1.02                # the four corners move out a little, so that no edge of a letter is lost
TURN_SURE = 15             # tesseract's orientation confidence needed to turn a page
TIMEOUT = 150              # seconds for each program; the service allows 300 s for a page (PAGE_LIMIT)
TURNS = (90, 180, 270)
SLOW = 3                   # the exit code for "took too long"


def fail(why, code=1):
    print(why, file=sys.stderr)
    sys.exit(code)


def magick(*args, out=None):
    """Runs magick, its result as the file `out`, whole or not at all. Its exit code; None: it took too long."""
    name = [f"jpeg:{out}.part"] if out else []
    try:
        p = subprocess.run(["magick", *args, *name], capture_output=True, timeout=TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return None, b""
    if out and p.returncode == 0:
        os.replace(f"{out}.part", out)
    return p.returncode, p.stdout


def grey(path):
    """The small grey copy of the whole picture, as (width, height, bytes), or None. Checked: its size and no more."""
    rc, data = magick(f"jpeg:{path}", "-resize", f"{FIND_SIDE}x{FIND_SIDE}", "-blur", "0x1", "-colorspace", "Gray",
                      "-depth", "8", "pgm:-")
    m = re.match(rb"P5\s+([0-9]{1,4})\s+([0-9]{1,4})\s+255\s", data)
    if rc != 0 or not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    px = data[m.end():]
    return (w, h, px) if 0 < w <= FIND_SIDE and 0 < h <= FIND_SIDE and len(px) == w * h else None


def threshold(px):
    """Otsu's threshold: the grey level that splits the copy into the two groups that differ most."""
    n = [0] * 256
    for v in px:
        n[v] += 1
    total = len(px)
    all_ = sum(i * c for i, c in enumerate(n))
    low = seen = 0
    best, at = -1.0, 0
    for i, c in enumerate(n):
        seen += c
        low += i * c
        if 0 < seen < total:
            d = seen * (total - seen) * (low / seen - (all_ - low) / (total - seen)) ** 2
            if d > best:
                best, at = d, i
    return at


def largest(w, h, light):
    """The biggest group of light points that touch each other (four ways)."""
    seen, best = bytearray(w * h), []
    for s in range(w * h):
        if light[s] and not seen[s]:
            seen[s] = 1
            area = [s]
            for i in area:
                x = i % w
                for j in (i - 1 if x else -1, i + 1 if x < w - 1 else -1, i - w, i + w):
                    if 0 <= j < w * h and light[j] and not seen[j]:
                        seen[j] = 1
                        area.append(j)
            if len(area) > len(best):
                best = area
    return best


def area4(q):
    return abs(sum(q[i][0] * q[(i + 1) % 4][1] - q[(i + 1) % 4][0] * q[i][1] for i in range(4))) / 2


def corners(w, h, area):
    """The four corners of the light group: the outermost points, for a page turned in any way."""
    pts = [(i % w, i // w) for i in area]
    diag = [min(pts, key=lambda p: p[0] + p[1]), max(pts, key=lambda p: p[0] - p[1]),
            max(pts, key=lambda p: p[0] + p[1]), min(pts, key=lambda p: p[0] - p[1])]
    side = [min(pts, key=lambda p: p[1]), max(pts), max(pts, key=lambda p: p[1]), min(pts)]
    q = max((diag, side), key=area4)
    first = min(range(4), key=lambda i: q[i][0] + q[i][1])          # from the corner nearest the top left: a page that
    return q[first:] + q[:first]                                    # leans a little is not turned by a quarter


def find(w, h, px):
    """The page's four corners on the small copy, grown a little, or None when the light part is no page."""
    t = threshold(px)
    light = bytes(v > t for v in px)
    area = largest(w, h, light)
    if len(area) < 0.12 * w * h:
        return None
    q = corners(w, h, area)
    # letters are holes in the light area: the page is what lies inside its outline, row by row
    rows = {}
    for i in area:
        lo, hi = rows.get(i // w, (w, -1))
        rows[i // w] = (min(lo, i % w), max(hi, i % w))
    full = sum(hi - lo + 1 for lo, hi in rows.values())
    if not 0.88 < area4(q) / full < 1.06:              # the four sides must hold the whole light part
        return None
    cx, cy = sum(p[0] for p in q) / 4, sum(p[1] for p in q) / 4
    grown = [(min(max(cx + (x - cx) * GROW, 0), w - 1), min(max(cy + (y - cy) * GROW, 0), h - 1)) for x, y in q]
    return [(x / (w - 1), y / (h - 1)) for x, y in grown]


def canvas(w, h):
    """The size of the copy the cut is made from: the picture's shape, its longer side DECODE."""
    if w >= h:
        return DECODE, max(1, round(DECODE * h / w))
    return max(1, round(DECODE * w / h)), DECODE


def cut(path, kind, out, quad, size):
    """Whether it was made. When not, the whole picture is read instead."""
    cw, ch = size
    p = [(x * (cw - 1), y * (ch - 1)) for x, y in quad]
    d = lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5  # noqa: E731
    w = round(max(d(p[0], p[1]), d(p[3], p[2])))
    h = round(max(d(p[0], p[3]), d(p[1], p[2])))
    k = CUT_OUT / max(w, h, 1)
    if k < 1:
        w, h = round(w * k), round(h * k)
    w, h = max(w, 1), max(h, 1)
    to = [(0, 0), (w, 0), (w, h), (0, h)]
    distort = "  ".join(f"{a[0]:.1f},{a[1]:.1f} {b[0]},{b[1]}" for a, b in zip(p, to))
    rc, _ = magick("-define", f"jpeg:size={DECODE}x{DECODE}", f"{kind}:{path}", "-auto-orient",
                   "-resize", f"{cw}x{ch}!", "-set", "option:distort:viewport", f"{w}x{h}+0+0",
                   # (a plain filter: the picture has its size already, and the careful one takes twice as long)
                   "-filter", "point", "-interpolate", "catrom", "-distort", "Perspective", distort, "+repage",
                   # even light: the page divided by a very blurred copy of itself, made small so that it costs little
                   "(", "+clone", "-resize", "5%", "-statistic", "Maximum", "5x5", "-blur", "0x4", "-resize", "2000%", ")",
                   "-compose", "Divide_Src", "-composite", "-quality", "85", out=out)
    return rc == 0


def turn(path):
    """(degrees to turn the picture to read it upright, the same when tesseract is not sure of it); 0: none."""
    try:
        p = subprocess.run(["tesseract", path, "stdout", "--psm", "0"], capture_output=True, text=True,
                           timeout=TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 0, 0
    if p.returncode != 0:                       # "Too few characters": nothing to turn by
        return 0, 0
    got = {}
    for line in p.stdout.splitlines():
        key, _, value = line.partition(":")
        got[key.strip()] = value.strip()
    try:
        degrees = int(got["Rotate"])
        sure = float(got["Orientation confidence"])
    except (KeyError, ValueError):
        return 0, 0
    if degrees not in TURNS:
        return 0, 0
    return (degrees, 0) if sure >= TURN_SURE else (0, degrees)


def rotate(name, degrees, out):
    return magick(f"jpeg:{name}", "-rotate", str(degrees), "-quality", "85", out=out)[0] == 0


def main(kind, *more):
    if kind == "turn" and len(more) == 2 and more[0] in map(str, TURNS) and more[1] in ("cut", "whole"):
        sys.exit(0 if rotate(f"{more[1]}.jpg", more[0], "turned.jpg") else 1)
    if kind not in KINDS:
        fail("unknown kind")
    # the whole picture: decoded once, small enough to keep
    rc, _ = magick("-define", f"jpeg:size={DECODE}x{DECODE}", f"{kind}:in", "-auto-orient",
                   "-resize", f"{WHOLE_BOX}>", "-quality", "85", out="whole.jpg")
    if rc != 0:
        fail("not a picture" if rc else "slow", 1 if rc else SLOW)
    small = grey("whole.jpg")
    quad = find(*small) if small else None
    quad = quad and cut("in", kind, "cut.jpg", quad, canvas(*small[:2]))
    # the text is read from the cut when there is one, else from the whole picture; both turn alike
    degrees, maybe = turn("cut.jpg" if quad else "whole.jpg")
    for name in (["cut.jpg", "whole.jpg"] if quad else ["whole.jpg"]) if degrees else []:
        rotate(name, degrees, name)                         # not done: it stays as it was
    with open("said", "w", encoding="ascii") as f:
        print("page" if quad else "whole", degrees, maybe, file=f)


if __name__ == "__main__":
    main(*sys.argv[1:])
