# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's alerts (phone/app: Alerts, Listener, Rules, and their part of Link) run on this computer against the
made-up computer of the link's test. Notifications go in through the listener's own calls, and the lines the phone
sends back are checked: new, changed, repeated and removed notifications; groups with and without a summary; two of
one app; silent updates; long text, line breaks, emoji and Arabic; a clear and an open that act only on what the
computer was shown; a lost connection without doubles; the right taken away and given again; login codes hidden;
the icon; and nothing of a notification's words in the log. The app's Android classes are stood in
(tests/_java/app/alerts/android and the link's stand-ins). Skipped, and said so, without a JDK or an Android SDK.
Every program here runs with its input closed and at most two minutes; the programs under the heavy-work lock wait
for it without counting that wait, and a timeout is a FAIL line. PK_APP names another copy of phone/app to test
instead, for the check that the test notices a change; PK_SCRATCH names the folder the run writes in."""
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()
import app_link as K  # noqa: E402  # the app's paths, R.java and the platform jar, as the link's test has them

TIMEOUT = 120                     # seconds: no program of this test runs longer than this
# the repository's own files the alerts' test compiles: the link's connection and the share's Outbox and Send, and
# the alerts' parts
SOURCES = ["Json.java", "Link.java", "Keys.java", "Outbox.java", "Wire.java", "Send.java", "Alerts.java", "Listener.java",
           "Rules.java"]
# the link's stand-in for the package manager is left out: the alerts' one has the labels and the pictures too
MIN_CHECKS = 75
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")


def scratch_root():
    """The folder this run writes in: PK_SCRATCH, else a folder of this test's own."""
    return Path(os.environ.get("PK_SCRATCH") or Path.home() / ".cache/pk-w5c")


def timed(cmd, gently=True):
    """The program with its input closed and at most TIMEOUT seconds; None when it hit the timeout. javalib holds the
    heavy-work lock for the whole test: taking it again here would wait for ever."""
    full = ["timeout", str(TIMEOUT), *map(str, cmd)]
    if gently:
        full = ["nice", "-n", "15", *full]
    p = subprocess.run(full, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return None if p.returncode == 124 else p


def step(what, cmd):
    """A step that has to work: a failure or a timeout is a FAIL line, and the run ends there."""
    p = timed(cmd)
    if p is None:
        L.check(what, False, f"stopped after {TIMEOUT} s")
        L.finish()
    if p.returncode != 0:
        L.check(what, False, (p.stdout + p.stderr)[-600:].strip())
        L.finish()
    return p


def make_keys(folder):
    """Three keys, each in its own PKCS12 file: the phone's, the paired computer's and another. Every answer is an
    argument, so keytool never waits for one."""
    keytool = J.jdk_bin() / "keytool"
    for name in ("phone", "computer", "other"):
        step(f"the key {name} is made", [keytool, "-genkeypair", "-alias", "link" if name == "phone" else name,
                                         "-keyalg", "EC", "-groupname", "secp256r1", "-sigalg", "SHA256withECDSA",
                                         "-dname", "CN=pocketside-test", "-validity", "30",
                                         "-keystore", folder / f"{name}.p12", "-storetype", "PKCS12",
                                         "-storepass", "pocketside-test", "-keypass", "pocketside-test", "-noprompt"])


def javac(what, out, sources, classpath=()):
    out.mkdir(parents=True, exist_ok=True)
    cmd = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-encoding", "UTF-8",
           "-d", out]
    if classpath:
        cmd += ["-cp", os.pathsep.join(str(c) for c in classpath)]
    step(what, [*cmd, *sources])


def main():
    scratch = scratch_root() / "app-alerts"
    shutil.rmtree(scratch, ignore_errors=True)       # this run's own folder, made again below
    keys, gen, out = scratch / "keys", scratch / "gen", scratch / "classes"
    keys.mkdir(parents=True)
    gen.mkdir()
    plat = K.platform_jar()
    make_keys(keys)
    K.write_r(gen / "R.java")
    K.write_texts(gen / "Texts.java")
    stand = sorted((HERE / "_java/app/android").rglob("*.java"))
    link = HERE / "_java/app/link"
    javac("the made-up library compiles", out / "org", sorted((HERE / "_java/org").rglob("*.java")))
    javac("the app's classes compile", out / "main", [K.SRC / n for n in SOURCES] + [gen / "R.java", gen / "Texts.java"],
          [out / "org", plat])
    javac("the stand-ins compile", out / "standin", stand, [out / "org"])
    javac("the alerts' test and the made-up computer compile", out / "test",
          [link / "Computer.java", link / "FakeContext.java", link / "FakeKeyStore.java",
           *sorted((HERE / "_java/app/alerts").glob("*.java"))],
          [out / "standin", out / "main", out / "org", plat])
    L.check("the keys, the classes and the made-up computer are ready", True)
    path = [out / "test", out / "standin", out / "main", out / "org", plat]     # the stand-ins first
    p = timed([J.jdk_bin() / "java", "-Xmx700m", "-cp", os.pathsep.join(str(x) for x in path),
               "io.github.harbor_initiative.pocketside.AlertsCheck", keys])
    if p is None:
        L.check("the checks run to their end", False, f"stopped after {TIMEOUT} s")
        L.finish()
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
            and int(counted[1]) >= MIN_CHECKS, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-300:]))


if __name__ == "__main__":
    main()
    L.finish()
