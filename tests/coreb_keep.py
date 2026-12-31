#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Transfers.keep copies an option's file into Downloads under a safe name, indexes it, deletes the source and
answers true only when the phone's media list has it; a free name is found for a second file of the same name."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def keep(h, source, name):
    return h.ask("keepx", **{"from": str(source), "name": name})


def main():
    h = hub.Hub().start(options=["keepx"])
    try:
        r = h.ask("hello", options=["keepx"])
        L.check("the keep test option loads", r and r.get("ok") is True and r.get("failed") == [], r)
        dl = h.phone / "Download"
        folder = h.bridge / "kitx"
        folder.mkdir(exist_ok=True)
        src = folder / "chosen.bin"
        src.write_bytes(b"file from an option\n")
        r = keep(h, src, "bidi\u202e.txt")
        target = dl / "bidi.txt"
        L.check("keep copies the file into Downloads under a safe name, deletes the source and answers listed true",
                r and r.get("ok") is True and r.get("listed") is True and r.get("source") is False
                and target.is_file() and target.read_bytes() == b"file from an option\n"
                and not src.exists(), (r, [p.name for p in dl.iterdir()]))
        L.check("keep asks the phone to list the file it placed",
                target.name in (h.phone / "indexed.txt").read_text().splitlines(),
                (h.phone / "indexed.txt").read_text())

        src2 = folder / "second.bin"
        src2.write_bytes(b"another file\n")
        r = keep(h, src2, "bidi\u202e.txt")
        target2 = dl / "bidi (2).txt"
        L.check("a second file of the same name gets a free name and is listed too",
                r and r.get("ok") is True and r.get("listed") is True and target2.is_file()
                and target2.read_bytes() == b"another file\n", (r, [p.name for p in dl.iterdir()]))

        (h.phone / "index-refused.txt").write_text("no\n")
        src3 = folder / "third.bin"
        src3.write_bytes(b"not listed\n")
        r = keep(h, src3, "name/with\\slash.txt")
        moved = sorted(p.name for p in dl.iterdir() if p.name.startswith("name"))
        L.check("keep answers false when the phone does not list the file, and still uses one plain safe name",
                r and r.get("ok") is True and r.get("listed") is False and len(moved) == 1
                and "/" not in moved[0] and "\\" not in moved[0] and not src3.exists(), (r, moved))

        leftover = [p.name for p in dl.iterdir() if ".part" in p.name]
        L.check("keep leaves no part file in Downloads", not leftover, leftover)
    finally:
        h.close()


main()
L.finish()
