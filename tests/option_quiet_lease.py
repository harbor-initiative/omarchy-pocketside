#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The quiet option's phone side: a lease, the exact alarm (and the inexact fallback), the listener's hidden mode,
the user's own off on the phone, the boot count, process start, forget/reset and the hello without quiet. Stand-ins
for Android's AlarmManager, NotificationManager, NotificationListenerService, Settings and SystemClock; breaks checked:
quiet after the lease, quiet after the option is off."""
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
import app_link as K  # noqa: E402

TIMEOUT = 120
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")
REPLACED = {
    "app/NotificationManager.java", "app/PendingIntent.java", "content/ContentResolver.java",
    "content/SharedPreferences.java", "os/SystemClock.java", "provider/Settings.java",
    "service/notification/NotificationListenerService.java",
}


def timed(cmd):
    p = subprocess.run(["timeout", str(TIMEOUT), *map(str, cmd)], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    return None if p.returncode == 124 else p


def step(what, cmd):
    p = timed(cmd)
    if p is None:
        L.check(what, False, f"stopped after {TIMEOUT} s")
        L.finish()
    if p.returncode != 0:
        L.check(what, False, (p.stdout + p.stderr)[-800:].strip())
        L.finish()
    return p


def main():
    scratch = J.scratch() / "option-quiet-lease"
    shutil.rmtree(scratch, ignore_errors=True)
    gen, out = scratch / "gen", scratch / "classes"
    gen.mkdir(parents=True)
    plat = K.platform_jar()
    K.write_r(gen / "R.java")
    K.write_texts(gen / "Texts.java")
    fixture = HERE / "_java" / "quiet"
    javac = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-encoding", "UTF-8",
             "-d"]
    step("the made-up library compiles", [*javac, out / "org", *sorted((HERE / "_java/org").rglob("*.java"))])
    step("the app's classes compile", [*javac, out / "main", *sorted(K.SRC.glob("*.java")), gen / "R.java",
                                      gen / "Texts.java", "-cp", f"{out / 'org'}:{plat}"])
    android = [p for p in sorted((HERE / "_java/app/android").rglob("*.java"))
               if p.relative_to(HERE / "_java/app/android").as_posix() not in REPLACED]
    standins = android + sorted((fixture / "android").rglob("*.java"))
    step("the stand-ins compile", [*javac, out / "standin", *standins, "-cp", out / "org"])
    step("the context and check compile", [*javac, out / "test", fixture / "QuietContext.java",
                                          fixture / "QuietCheck.java",
                                          "-cp", f"{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"])
    path = f"{out / 'test'}:{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"
    p = timed([J.jdk_bin() / "java", "-Xmx700m", "-cp", path,
               "io.github.harbor_initiative.pocketside.QuietCheck"])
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
            and int(counted[1]) >= 18, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-400:]))


if __name__ == "__main__":
    main()
    L.finish()
