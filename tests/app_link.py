# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's connection (phone/app: Link, Keys and Setup's answer about a lost key, and the share through Send's
Outbox) run on this computer against a made-up computer over TLS 1.3 with pinned certificates: the first line and the
greeting, ping, the waits between tries, kept lines sent again until acknowledged, a line of more than 64 KB, a network
change, another protocol number, a computer with another certificate, a text and two files through Outbox, forget, and
no dial with the key gone. The app's Android classes are stood in (tests/_java/app/link/android); keytool makes the
keys. Skipped, and said so, without a JDK or an Android SDK. PK_APP names another copy of phone/app to test instead."""
import os
import json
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

REPO = HERE.parent
APP = Path(os.environ.get("PK_APP") or REPO / "phone/app")
SRC = APP / "src/io/github/harbor_initiative/pocketside"
SDK = Path(os.environ.get("ANDROID_SDK", ""))
# the repository's own files the link's test compiles: the connection, its keys, the share's Outbox and Send
# every class of the app's package: the link's checks reach Setup, App and the alerts through the link
SOURCES = sorted(p.name for p in SRC.glob("*.java"))
MIN_CHECKS = {"LinkCheck": 30, "SetupCheck": 18, "ShareSendCheck": 8, "RestCheck": 13}
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")


def heavy(cmd):
    """The command at a low priority. javalib holds the heavy-work lock for the whole test: taking it again here would
    wait for ever."""
    return ["nice", "-n", "15", *map(str, cmd)]


def platform_jar():
    line = next(x for x in (REPO / "phone/versions").read_text(encoding="utf-8").splitlines()
                if x.startswith("platform: "))
    return SDK / "platforms" / line.split(": ", 1)[1].split(" revision ")[0] / "android.jar"


if not (SDK / "platforms").is_dir():
    print("skipped: no Android SDK (ANDROID_SDK names no SDK here)", flush=True)
    sys.exit(0)


def make_keys(folder):
    """Three keys made by keytool, each in its own PKCS12 file: the phone's, the paired computer's and another."""
    keytool = J.jdk_bin() / "keytool"
    for name in ("phone", "computer", "other"):
        J.run(heavy([keytool, "-genkeypair", "-alias", "link" if name == "phone" else name, "-keyalg", "EC",
                     "-groupname", "secp256r1", "-sigalg", "SHA256withECDSA", "-dname", "CN=pocketside-test",
                     "-validity", "30", "-keystore", folder / f"{name}.p12", "-storetype", "PKCS12",
                     "-storepass", "pocketside-test", "-noprompt"]))


def write_r(path):
    """R.java for the names the code uses: the strings of res/values and the drawables of res/drawable."""
    strings = re.findall(r'<string name="(\w+)"', (APP / "res/values/strings.xml").read_text(encoding="utf-8"))
    drawables = sorted(p.stem for p in (APP / "res/drawable").glob("*.xml"))
    lines = ["package io.github.harbor_initiative.pocketside;", "", "final class R {"]
    number = 0x7f000000
    for kind, names in (("string", strings), ("drawable", drawables)):
        lines.append(f"    static final class {kind} {{")
        for name in names:
            number += 1
            lines.append(f"        static final int {name} = {number:#x};")
        lines.append("    }")
    lines.append("}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_texts(path):
    """Texts.java: the words of res/values/strings.xml by their R ids, with the escapes Android reads. The alerts and the
    share checks read their words from it."""
    root = ET.parse(APP / "res/values/strings.xml").getroot()
    lines = ["package io.github.harbor_initiative.pocketside;", "", "import java.util.HashMap;", "import java.util.Map;",
             "", "/** The words of res/values/strings.xml by their R ids, for the alerts test. Written for each run. */",
             "final class Texts {", "    private static final Map<Integer, String> WORDS = new HashMap<>();", "",
             "    static {"]
    for s in root.iter("string"):
        text = (s.text or "").replace("\\'", "'").replace('\\"', '"')
        lines.append(f"        WORDS.put(R.string.{s.get('name')}, {json.dumps(text)});")
    lines += ["    }", "", "    static String of(int id) { return WORDS.get(id); }", "}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")



def javac(out, sources, classpath=()):
    out.mkdir(parents=True, exist_ok=True)
    cmd = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-encoding", "UTF-8",
           "-d", out]
    if classpath:
        cmd += ["-cp", os.pathsep.join(str(c) for c in classpath)]
    J.run(heavy([*cmd, *sources]))


def main():
    scratch = J.scratch() / "app-link"
    shutil.rmtree(scratch, ignore_errors=True)
    keys, gen, out = scratch / "keys", scratch / "gen", scratch / "classes"
    keys.mkdir(parents=True)
    gen.mkdir()
    plat = platform_jar()
    make_keys(keys)
    write_r(gen / "R.java")
    write_texts(gen / "Texts.java")
    try:
        javac(out / "org", sorted((HERE / "_java/org").rglob("*.java")))
        javac(out / "main", [SRC / n for n in SOURCES] + [gen / "R.java", gen / "Texts.java"], [out / "org", plat])
        javac(out / "standin", sorted((HERE / "_java/app/android").rglob("*.java")), [out / "org"])
        javac(out / "test", sorted((HERE / "_java/app/link").glob("*.java")), [out / "standin", out / "main", out / "org"])
    except RuntimeError as e:
        L.check("the link's classes and the made-up computer compile", False, str(e)[-600:])
        L.finish()
    L.check("the link's classes and the made-up computer compile", True)
    # the stand-ins first, so that the app's Android classes are theirs; the platform jar only behind them
    path = [out / "test", out / "standin", out / "main", out / "org", plat]
    only = set(filter(None, os.environ.get("PK_ONLY", "").split(",")))      # a mutant run names its own check classes
    for name in ("LinkCheck", "SetupCheck", "ShareSendCheck", "RestCheck"):
        if not only or name in only:
            run_main(name, path, keys)


def run_main(name, path, keys):
    """One check program of the link's folder: its ok and FAIL lines become checks, and its count must end the run."""
    try:
        p = subprocess.run(heavy([J.jdk_bin() / "java", "-Xmx700m", "-cp", os.pathsep.join(str(x) for x in path),
                                  f"io.github.harbor_initiative.pocketside.{name}", keys]),
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        L.check(f"{name} finishes in time", False, "more than 120 s")
        return
    lines = p.stdout.splitlines()
    summary = [x for x in lines if x.startswith("checks ")]
    for x in lines:
        if x.startswith("ok "):
            L.check(x[3:], True)
        elif x.startswith("FAIL "):
            name_, _, note = x[5:].partition(": ")
            L.check(name_, False, note)
    counted = CHECK_LINE.fullmatch(summary[-1]) if summary else None
    L.check(f"{name} runs to its end", counted is not None and p.returncode == 0 and int(counted[2]) == 0
            and int(counted[1]) >= MIN_CHECKS.get(name, 1), f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-300:]))

if __name__ == "__main__":
    main()
    L.finish()
