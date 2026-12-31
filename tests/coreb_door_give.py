#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Alerts.door gives the notification's contentIntent and package, or gone/changed/no_open, with the same checks
as open, on the link's thread, callable from a binder thread and waiting at most 1 s."""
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
        L.check(what, False, (p.stdout + p.stderr)[-600:].strip())
        L.finish()
    return p


def make_keys(folder):
    keytool = J.jdk_bin() / "keytool"
    for name in ("phone", "computer", "other"):
        step(f"the key {name} is made", [keytool, "-genkeypair", "-alias", "link" if name == "phone" else name,
                                         "-keyalg", "EC", "-groupname", "secp256r1", "-sigalg", "SHA256withECDSA",
                                         "-dname", "CN=pocketside-test", "-validity", "30",
                                         "-keystore", folder / f"{name}.p12", "-storetype", "PKCS12",
                                         "-storepass", "pocketside-test", "-keypass", "pocketside-test",
                                         "-noprompt"])


def main():
    scratch = J.scratch() / "coreb-door-give"
    shutil.rmtree(scratch, ignore_errors=True)
    keys, gen, out = scratch / "keys", scratch / "gen", scratch / "classes"
    keys.mkdir(parents=True)
    gen.mkdir(parents=True)
    plat = K.platform_jar()
    make_keys(keys)
    K.write_r(gen / "R.java")
    K.write_texts(gen / "Texts.java")
    javac = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-encoding", "UTF-8",
             "-d"]
    step("the made-up library compiles", [*javac, out / "org", *sorted((HERE / "_java/org").rglob("*.java"))])
    step("the app's classes compile", [*javac, out / "main", *sorted(K.SRC.glob("*.java")), gen / "R.java",
                                      gen / "Texts.java", "-cp", f"{out / 'org'}:{plat}"])
    step("the stand-ins compile", [*javac, out / "standin", *sorted((HERE / "_java/app/android").rglob("*.java")),
                                  "-cp", out / "org"])
    step("the check and the made-up computer compile", [*javac, out / "test",
          HERE / "_java/app/link/Computer.java", HERE / "_java/app/link/FakeContext.java",
          HERE / "_java/app/link/FakeKeyStore.java", HERE / "_java/app/coreb/GiveCheck.java",
          "-cp", f"{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"])
    path = f"{out / 'test'}:{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"
    p = timed([J.jdk_bin() / "java", "-Xmx700m", "-cp", path,
               "io.github.harbor_initiative.pocketside.GiveCheck", keys])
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
            and int(counted[1]) >= 11, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-300:]))


if __name__ == "__main__":
    main()
    L.finish()
