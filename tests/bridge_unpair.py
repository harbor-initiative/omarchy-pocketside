# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Unpair takes this computer out of the phone's list of paired devices, and only when exactly one entry matches: with 0,
1 or 2 matches, with a key that is only the start of another, with odd characters in the names, and when the list names
the computer by its MD5 form. The stand-in list is a file; the words the setup reads are checked as they are printed."""
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()

KEY = "AAAAB3NzaC1yc2EAAAADAQAB+/Kx7=PqZ9w"          # the odd letters of a base64 key: + / =
OTHER = KEY[:-1] + "x"                                # the same start, not the same key
MD5 = ":".join(f"{b:02X}" for b in hashlib.md5(KEY.encode()).digest())
OTHER_MD5 = ":".join(f"{b:02X}" for b in hashlib.md5(OTHER.encode()).digest())
NAME = "Example's $HOME; \"PC\" 2"
SCRATCH = J.scratch() / "unpair"
ORIGINAL = [(MD5, f"{KEY} {NAME}"), (OTHER_MD5, f"{OTHER} Example PC")]


def build():
    out = SCRATCH / "classes"
    shutil.rmtree(SCRATCH, ignore_errors=True)
    out.mkdir(parents=True)
    host = sorted((HERE / "_java" / "unpair").rglob("*.java"))
    javac = J.jdk_bin() / "javac"
    J.run([javac, "-nowarn", "-d", out, *host, HERE.parent / "phone" / "bridge" / "Unpair.java"])
    return out


def run(classes, entries, *args):
    listing = SCRATCH / "list.txt"
    listing.write_text("".join(f"{m}\t{k}\n" for m, k in entries), encoding="utf-8")
    java = J.jdk_bin() / "java"
    p = subprocess.run([str(java), "-cp", str(classes), "Unpair", *args], capture_output=True, text=True,
                       env={"PK_UNPAIR_LIST": str(listing), "PATH": "/usr/bin:/bin"}, timeout=60)
    left = [tuple(x.split("\t", 1)) for x in listing.read_text(encoding="utf-8").splitlines() if x]
    return p.returncode, p.stdout, left


def counts(text):
    return re.findall(r"listed (\d+), matching (\d+)", text)


def main():
    classes = build()
    full = [(m, k) for m, k in ORIGINAL]

    code, out, left = run(classes, full, KEY, MD5)
    L.check("without go it only counts: one line, and nothing is removed",
            code == 0 and out.strip() == "listed 2, matching 1" and left == full, (code, out, left))

    code, out, left = run(classes, full, KEY, MD5, "go")
    L.check("exactly one match with go: that entry is removed, and the look-alike key stays",
            code == 0 and counts(out)[-1] == ("1", "0") and left == [full[1]], (code, out, left))
    L.check("the first word is compared exactly: a key with the same start is not taken",
            (OTHER_MD5, f"{OTHER} Example PC") in left, left)

    none = [(OTHER_MD5, f"{OTHER} Example PC")]
    code, out, left = run(classes, none, KEY, MD5, "go")
    L.check("no match with go: nothing is removed, and the count says 0",
            code == 0 and out.strip() == "listed 1, matching 0" and left == none, (code, out, left))

    two = [(MD5, f"{KEY} {NAME}"), (MD5, f"{KEY} second entry")]
    code, out, left = run(classes, two, KEY, MD5, "go")
    L.check("two matches with go: none is removed (the setup says so)",
            code == 0 and out.strip() == "listed 2, matching 2" and left == two, (code, out, left))

    code, out, left = run(classes, full, KEY, MD5, "Go")
    L.check("a word other than go is not go", left == full and counts(out) == [("2", "1")], (code, out, left))

    by_md5 = [(MD5, MD5), (OTHER_MD5, f"{OTHER} Example PC")]
    code, out, left = run(classes, by_md5, KEY, MD5, "go")
    L.check("an entry that lists only the MD5 is found, and removed by its MD5 form",
            code == 0 and counts(out)[-1] == ("1", "0") and [m for m, _ in left] == [OTHER_MD5], (code, out, left))

    code, out, left = run(classes, full, OTHER, OTHER_MD5, "go")
    L.check("the other key matches only its own entry, and is removed",
            code == 0 and counts(out)[-1] == ("1", "0") and left == [full[0]], (code, out, left))

    code, out, left = run(classes, full)
    L.check("without any words it says so and changes nothing", code == 0 and "usage" in out and left == full,
            (code, out, left))
    shutil.rmtree(SCRATCH, ignore_errors=True)


main()
L.finish()
