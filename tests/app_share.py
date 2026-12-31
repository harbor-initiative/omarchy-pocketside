# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's share (phone/app, Outbox and Wire): run on this computer against a made-up computer, with the
limits on number, size and length, the order of the items, one receipt for each item, what is said for each result,
and the default locales Turkish, German and Arabic (the numbers and the case of the words the computer gets). Then
the texts: every result has its words in res/values/strings.xml, every string is used, and the code carries
no text of its own. Skipped, and said so, without a JDK. PK_APP names another copy of phone/app to test instead."""
import os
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



def heavy(cmd):
    """The command at a low priority. javalib holds the heavy-work lock for the whole test: taking it again here would
    wait for ever."""
    return ["nice", "-n", "15", *map(str, cmd)]

REPO = HERE.parent
APP = Path(os.environ.get("PK_APP") or REPO / "phone/app")
SRC = APP / "src/io/github/harbor_initiative/pocketside"
MIN_CHECKS = 64
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
# the names that are not sentences: the app's name, the menu's name and the channels' names
NOT_SENTENCES = {"app_name", "share_target", "channel_sending", "channel_failed",
                 "pair_title", "pair_paste_hint", "pair_button", "pair_allow", "pair_settings",
                 "pair_permission_granted", "pair_permission_needed",
                 "pair_replace_title", "pair_replace_message", "pair_replace_yes", "pair_replace_no"}
# pieces put around a person's own words in the alerts (Alerts.java), not sentences of their own
PIECES = {"you_wrote", "from_person", "other_profile"}
ARGUMENTS = {"too_many": 1, "sending_count": 2}  # the %1$d placeholders, and the numbers the code gives them


def compile_and_run():
    """The share's classes, the made-up computer and the checks, compiled and run in one folder of scratch."""
    scratch = J.scratch() / "app-share"
    shutil.rmtree(scratch, ignore_errors=True)
    classes = scratch / "classes"
    classes.mkdir(parents=True)
    sources = [SRC / "Json.java", SRC / "Outbox.java", SRC / "Wire.java", *sorted((HERE / "_java/org").rglob("*.java")),
               *sorted((HERE / "_java/app").glob("*.java"))]
    try:
        J.run(heavy([J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-d",
                     classes, *sources]))
    except RuntimeError as e:
        L.check("the share's classes and the made-up computer compile", False, str(e)[-600:])
        L.finish()
    L.check("the share's classes and the made-up computer compile", True)
    try:
        p = subprocess.run(heavy([J.jdk_bin() / "java", "-Xmx700m", "-cp", classes,
                                  "io.github.harbor_initiative.pocketside.ShareCheck"]),
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        L.check("the checks finish in time", False, "more than 120 s")
        L.finish()
    lines = p.stdout.splitlines()
    summary = [x for x in lines if x.startswith("checks ")]
    for x in lines:
        if x.startswith("ok "):
            L.check(x[3:], True)
        elif x.startswith("FAIL "):
            name, _, note = x[5:].partition(": ")
            L.check(name, False, note)
    counted = re.fullmatch(r"checks (\d+) passed, (\d+) failed", summary[-1]) if summary else None
    L.check("the checks run to their end", counted is not None and p.returncode == 0 and int(counted[2]) == 0
            and int(counted[1]) >= MIN_CHECKS, (p.returncode, summary[-1:] or p.stderr[-300:]))


def read(path):
    return path.read_text(encoding="utf-8")


def texts():
    """Every result has its words, one or two short sentences, every string is used, and the code has no
    words of its own for the user."""
    outbox, send, share = read(SRC / "Outbox.java"), read(SRC / "Send.java"), read(SRC / "Share.java")
    strings = read(APP / "res/values/strings.xml")
    manifest = read(APP / "AndroidManifest.xml")
    keys = dict(re.findall(r'<string name="(\w+)">([^<]*)</string>', strings))

    enum = re.search(r"enum Result \{([^}]*)\}", outbox)
    results = [n.strip() for n in enum.group(1).split(",") if n.strip()] if enum else []
    words = send[send.index("private String words("):]
    words = words[:words.index("throw new AssertionError")]
    cases = re.findall(r"case (\w+):", words)
    L.check("each result has one case in the sentences, and no case is left out",
            results and sorted(cases) == sorted(results), (sorted(results), sorted(cases)))

    java = "".join(read(p) for p in sorted(SRC.glob("*.java")))     # every class of the app uses the strings
    used = set(re.findall(r"R\.string\.(\w+)", java))
    L.check("every R.string the code uses is in strings.xml", used <= set(keys), sorted(used - set(keys)))
    L.check("every string in strings.xml is used by the code or the manifest",
            set(keys) <= used | set(re.findall(r"@string/(\w+)", manifest)),
            sorted(set(keys) - used - set(re.findall(r"@string/(\w+)", manifest))))
    for key, value in sorted(keys.items()):
        if key in NOT_SENTENCES:
            continue
        if key not in PIECES:
            parts = value.split(". ")
            short = value.endswith(".") and len(parts) <= 2 and all(x[:1].isupper() for x in parts) and len(value) <= 80
            L.check(f"string {key} is one or two short sentences", short and "!" not in value, value)
        L.check(f"string {key} has no unescaped apostrophe", not re.search(r"(?<!\\)'", value), value)
        found = len(re.findall(r"%\d\$d", value))
        L.check(f"string {key} takes {ARGUMENTS.get(key, 0)} number(s)", found == ARGUMENTS.get(key, 0), found)
    L.check("too_many is given the number of items", "getString(R.string.too_many, Outbox.ITEMS)" in send)
    L.check("sending_count is given the item and the count",
            "getString(R.string.sending_count, Math.max(1, item), count)" in send)
    L.check("the icons are our own, not the system's", "android.R.drawable" not in java
            and "@android:drawable" not in manifest)

    offenders = []
    for path in (SRC / "Share.java", SRC / "Send.java", SRC / "Outbox.java"):
        for n, line in enumerate(read(path).splitlines(), 1):
            code = line.strip()
            if code.startswith(("*", "/*", "//")) or "Log." in code:
                continue
            code = code.split("//")[0]
            for lit in LITERAL.findall(code):
                if " " in lit and lit != "share item":
                    offenders.append(f"{path.name}:{n}")
    L.check("no sentence is written in the code: a log line or a thread's name is the only text", not offenders,
            offenders)


if __name__ == "__main__":
    compile_and_run()
    texts()
    L.finish()
