#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Clearing the phone's folder takes `tries`, and in `kit/` only look.json, logcat.<digits>, <16 hex>.apk and *.part,
then `kit/` when empty. With look.json still there, the bridge is stopped and KitTool look-back runs with both dex
files before anything is deleted; an answer without `"ok":true` says the dark mode sentence and the clear goes on."""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
import lifecycle  # noqa: E402
import phone  # noqa: E402

BOX = box.root
APP_LOG = BOX / "app.log"


class FakePhone:
    """Runs the phone's shell lines on this computer with the phone folder in a temporary folder and an app_process
    stand-in that records its class path and whether look.json was still there."""

    def __init__(self, folder, answer='{"ok":true}'):
        self.folder = Path(folder)
        self.answer = answer
        self.stops = 0
        self.bin = BOX / "fakebin"
        self.bin.mkdir(exist_ok=True)
        tool = self.bin / "app_process"
        tool.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "cp = os.environ.get('CLASSPATH', '')\n"
            "parts = cp.split(':')\n"
            "folder = os.path.dirname(parts[0]) if parts else ''\n"
            "line = {'argv': sys.argv[1:], 'classpath': cp, 'dexes': [os.path.basename(x) for x in parts],\n"
            "        'look': os.path.exists(os.path.join(folder, 'kit', 'look.json'))}\n"
            "with Path(os.environ['PK_APP_LOG']).open('a') as f:\n"
            "    f.write(json.dumps(line) + '\\n')\n"
            "print(os.environ.get('PK_LOOK_ANSWER', '{\"ok\":true}'))\n")
        tool.chmod(0o755)

    def env(self):
        return dict(os.environ, PATH=f"{self.bin}:/usr/bin:/bin", PK_APP_LOG=str(APP_LOG),
                    PK_LOOK_ANSWER=self.answer)

    def sh(self, lines, timeout=15, limit=1 << 20):
        script = "\n".join(lines).replace(phone.PDIR, str(self.folder)) + "\n"
        done = subprocess.run(["sh"], input=script, capture_output=True, text=True,
                              env=self.env(), timeout=20, cwd=str(BOX))
        return done.returncode, done.stdout + done.stderr

    def stop_bridge(self):
        self.stops += 1
        with APP_LOG.open("a") as f:
            f.write(json.dumps({"stop": True}) + "\n")
        return True


def make_folder(files, symlinks=()):
    folder = BOX / "phone"
    if folder.exists():
        subprocess.run(["rm", "-rf", str(folder)], check=True)
    folder.mkdir(parents=True)
    for rel, data in files.items():
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if data is None:
            p.mkdir(parents=True, exist_ok=True)
        else:
            p.write_bytes(data)
    for rel, target in symlinks:
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.symlink_to(target)
    return folder


def log_lines():
    if not APP_LOG.exists():
        return []
    return [json.loads(x) for x in APP_LOG.read_text().splitlines() if x]


def fresh_log():
    if APP_LOG.exists():
        APP_LOG.unlink()


TOP = {"bridge.dex": b"x", "scrcpy-server.jar": b"x", "server-run.jar": b"x", "computer.crt": b"x",
       "bridge.key": b"x", "bridge.crt": b"x", "config": b"x", "pid": b"x", "started": b"x", "lock": b"x",
       "ids": b"x", "bridge.log": b"x", "bridge.log.old": b"x", "tries": b"4",
       "option-lock.dex": b"x", "option-kit.dex": b"x", "bridge.dex.new": b"x", "old.old": b"x"}

# 1. look.json there: stop the bridge, run look-back with both dex files while look.json is still there; kit files
# go and the person's unknown file stays and is named
fresh_log()
files = dict(TOP)
files.update({"kit/look.json": b'{"held":true}', "kit/logcat.123": b"log", "kit/0123456789abcdef.apk": b"apk",
              "kit/broken.part": b"part", "kit/keep.txt": b"person's"})
folder = make_folder(files)
p = FakePhone(folder, '{"ok":true}')
said = []
status, text = lifecycle.phone_folder_clear(p, False, say=said.append)
S.check("look.json: the bridge was stopped and KitTool look-back ran with bridge.dex:option-kit.dex, while "
        "look.json was still there",
        p.stops == 1 and len(log_lines()) == 2 and log_lines()[0] == {"stop": True}
        and log_lines()[1]["argv"] == ["/", "KitTool", "look-back"]
        and log_lines()[1]["dexes"] == ["bridge.dex", "option-kit.dex"]
        and log_lines()[1]["look"] is True, log_lines())
S.check("look.json with ok: no dark mode sentence", said == [], said)
gone = ["bridge.dex", "tries", "option-lock.dex", "bridge.dex.new", "old.old",
        "kit/look.json", "kit/logcat.123", "kit/0123456789abcdef.apk", "kit/broken.part"]
S.check("kit: the four kinds of our files and the top names including tries are gone",
        all(not (folder / rel).exists() for rel in gone), [rel for rel in gone if (folder / rel).exists()])
S.check("kit: the person's file in kit/ stays, and the folder is named as left",
        (folder / "kit/keep.txt").exists() and status == "left" and "kit" in text and "did not make" in text,
        (status, text))
(folder / "kit/keep.txt").unlink()
fresh_log()
status2, text2 = lifecycle.phone_folder_clear(p, False, say=said.append)
S.check("a second clear: no look-back without look.json, kit/ and the folder go",
        status2 == "gone" and text2 == "" and not folder.exists() and log_lines() == [], (status2, text2, log_lines()))

# 2. an answer without "ok":true says the sentence and the clear goes on
fresh_log()
folder = make_folder({"bridge.dex": b"x", "kit/look.json": b"{}"})
p = FakePhone(folder, '{"ok":false}')
said = []
status, text = lifecycle.phone_folder_clear(p, False, say=said.append)
S.check("look-back not ok: the dark mode sentence is said once, and the clear still removes the folder",
        said == [lifecycle.LOOK_LEFT] and status == "gone" and not folder.exists(), (said, status, text))
S.check("look-back not ok: it ran after stopping the bridge and while look.json was there",
        len(log_lines()) == 2 and log_lines()[0] == {"stop": True} and log_lines()[1]["look"] is True, log_lines())
fresh_log()
folder = make_folder({"bridge.dex": b"x", "kit/look.json": b"{}"})
p = FakePhone(folder, "not json")
said = []
lifecycle.phone_folder_clear(p, False, say=said.append)
S.check("look-back with an unrelated answer: also says the sentence",
        said == [lifecycle.LOOK_LEFT], said)

# 3. kit/ takes only its four kinds; near misses, folders and links stay
fresh_log()
near = {"look.json.bak": b"x", "logcat.12a": b"x", "logcat.": b"x", "0123456789abcde.apk": b"x",
        "0123456789abcdef.apk.bak": b"x", "0123456789abcdeg.apk": b"x", "foo.partx": b"x",
        "sub/inner.txt": b"x"}
files = {"kit/look.json": b"{}", "kit/logcat.7": b"x", "kit/0123456789abcdef.apk": b"x", "kit/a.part": b"x",
         "kit/unrelated.txt": b"x"}
for name in near:
    files["kit/" + name] = near[name]
folder = make_folder(files, symlinks=[("kit/link.json", "look.json")])
p = FakePhone(folder, '{"ok":true}')
status, text = lifecycle.phone_folder_clear(p, False, say=lambda x: None)
S.check("kit near misses: our four kinds are gone",
        all(not (folder / "kit" / name).exists()
            for name in ("look.json", "logcat.7", "0123456789abcdef.apk", "a.part")))
S.check("kit near misses: a near name, a folder inside kit/ and a link stay",
        all((folder / "kit" / name).exists() or (folder / "kit" / name).is_symlink() for name in near)
        and (folder / "kit/link.json").is_symlink() and (folder / "kit/unrelated.txt").exists()
        and status == "left" and "kit" in text, (status, text, sorted(x.name for x in (folder / "kit").iterdir())))

# 4. no look.json: no bridge stop and no app_process
fresh_log()
folder = make_folder({"bridge.dex": b"x", "tries": b"1"})
p = FakePhone(folder)
status, text = lifecycle.phone_folder_clear(p, False, say=lambda x: None)
S.check("no look.json: the bridge is not stopped and app_process is not called",
        status == "gone" and p.stops == 0 and log_lines() == [] and not folder.exists(), (status, p.stops, log_lines()))

S.finish()
