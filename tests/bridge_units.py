# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Single functions of the phone program, on a computer, each called directly: the rounded corner from the display's
text (the largest radius, or null), the owner check of an option's file, the reconnect and silence limits, the
stall limit of a data stream, and the plain text of a phone name. Only the core is built; no phone runs here."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()


def main():
    out = J.scratch() / "units"
    core, _ = J.build(out)
    units = out / "units"
    units.mkdir(exist_ok=True)
    J.run([J.jdk_bin() / "javac", "--release", "8", "-nowarn", "-Xlint:-options", "-proc:none", "-cp", core,
           "-d", units, HERE / "_java/unit/Units.java"])
    p = subprocess.run([str(J.jdk_bin() / "java"), "-Xshare:off", "-cp", f"{core}:{units}", "Units"],
                       capture_output=True, text=True, timeout=120)
    lines = [x.split("\t", 2) for x in p.stdout.splitlines() if x[:5] in ("PASS\t", "FAIL\t")]
    for status, what, note in lines:
        L.check(what, status == "PASS", note)
    if not lines:
        L.check("the unit checks ran", False, (p.stdout + p.stderr)[-400:])
    L.finish()


main()
