#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's own panel for app windows: off darkens display 0 with power-off and on brings it back with power-reset,
and each answer is the command's own."""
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
TIMEOUT = 120
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")

BRIDGE = r'''import java.util.*;
final class Bridge {
    static final List<String> calls = new ArrayList<>();
    static boolean answer = true;
    static boolean call(String... c) {
        calls.add(String.join(" ", c));
        return answer;
    }
}
'''
CHECK = r'''final class PanelCheck {
    static int passed, failed;
    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }
    public static void main(String[] a) {
        Bridge.calls.clear();
        Bridge.answer = true;
        check("off calls cmd display power-off 0 and returns its answer",
                Panel.off() && Bridge.calls.equals(java.util.List.of("cmd display power-off 0")), Bridge.calls);
        Bridge.calls.clear();
        check("on calls cmd display power-reset 0 and returns its answer",
                Panel.on() && Bridge.calls.equals(java.util.List.of("cmd display power-reset 0")), Bridge.calls);
        Bridge.answer = false;
        check("a refused panel command says false", !Panel.off() && !Panel.on(), "true");
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
'''
scratch = J.scratch() / "option-apps-panel"
shutil.rmtree(scratch, ignore_errors=True)
src, out = scratch / "src", scratch / "classes"
src.mkdir(parents=True)
out.mkdir(parents=True)
(src / "Bridge.java").write_text(BRIDGE)
(src / "PanelCheck.java").write_text(CHECK)
shutil.copy(L.SRC / "options" / "apps" / "phone" / "Panel.java", src / "Panel.java")
sources = sorted(str(p) for p in src.glob("*.java"))
p = subprocess.run(["timeout", str(TIMEOUT), str(J.jdk_bin() / "javac"), "--release", "17", "-nowarn",
                    "-Xlint:-options", "-proc:none", "-encoding", "UTF-8", "-d", str(out), *sources],
                   stdin=subprocess.DEVNULL, capture_output=True, text=True)
L.check("the panel and its stand-in compile", p.returncode == 0, (p.stdout + p.stderr)[-600:].strip())
if p.returncode == 0:
    p = subprocess.run(["timeout", str(TIMEOUT), str(J.jdk_bin() / "java"), "-Xmx700m", "-cp", str(out),
                        "PanelCheck"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    lines = p.stdout.splitlines()
    summary = [x for x in lines if x.startswith("checks ")]
    for x in lines:
        if x.startswith("ok "):
            L.check(x[3:], True)
        elif x.startswith("FAIL "):
            name, _, note = x[5:].partition(": ")
            L.check(name, False, note)
    counted = CHECK_LINE.fullmatch(summary[-1]) if summary else None
    L.check("the checks run to their end", counted is not None and p.returncode == 0 and int(counted[2]) == 0
            and int(counted[1]) == 3, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-300:]))
L.finish()
