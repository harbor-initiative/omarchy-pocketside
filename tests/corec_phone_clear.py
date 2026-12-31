#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Phone-folder clearing: the model folder's payloads, model.sums, NOTICE.txt, run/* and *.new; the internet
folder's scripts, key, log and transient files; licence entries are not looked for; unknown files, subfolders and
symlinks stay and are named; folders go only when empty. A real uninstall with the phone in reach leaves none of
these and the folder empty; with the phone out of reach the folder stays listed and is named."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _stand as S  # noqa: E402

box = W.world()
W.heavy()
import lifecycle  # noqa: E402
import phone  # noqa: E402

BOX = box.root
MODEL_PAYLOAD = phone.model_payload_names()
LICENCES = ("LICENSE", "Apache-2.0.txt")
INTERNET_ALL = ("svc.sh", "h.sh", "hs.sh", "key", "log", "svc.pid", "keep", "stop", "stopping", "log.n", "version")


class FakePhone:
    """Runs the phone's shell lines on this computer with the phone folder in a temporary folder."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.stops = 0

    def sh(self, lines, timeout=15, limit=1 << 20):
        script = "\n".join(lines).replace(phone.PDIR, str(self.folder)) + "\n"
        done = subprocess.run(["sh"], input=script, capture_output=True, text=True,
                              env=dict(os.environ, PATH="/usr/bin:/bin"), timeout=20, cwd=str(BOX))
        return done.returncode, done.stdout + done.stderr

    def stop_bridge(self):
        self.stops += 1
        return True


def make_folder(files, symlinks=(), dirs=()):
    folder = BOX / "phone-case"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for rel in dirs:
        (folder / rel).mkdir(parents=True, exist_ok=True)
    for rel, data in files.items():
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for rel, target in symlinks:
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.symlink_to(target)
    return folder


# 1. the closed lists: model payloads, sums, NOTICE, run files, *.new, internet scripts/key/log/transients all go;
#    the folders and the phone folder go when empty; licence entries are not in the payload list
files = {"model/" + name: b"model\n" for name in MODEL_PAYLOAD}
files.update({"model/model.sums": b"sums stale\n", "model/NOTICE.txt": b"notice\n",
              "model/e2b.gguf.new": b"half\n", "model/run/pid": b"12\n", "model/run/key": b"secret\n",
              "known.new": b"x\n"})
for name in INTERNET_ALL:
    files["internet/" + name] = b"x\n"
folder = make_folder(files, dirs=["model/run"])
status, text = lifecycle.phone_folder_clear(FakePhone(folder), False, say=lambda x: None)
S.check("model payloads, model.sums, NOTICE.txt, run/*, *.new and all internet names are gone and the phone folder "
        "goes when empty", status == "gone" and text == "" and not folder.exists(), (status, text, folder.exists()))

# 2. licence entries are skipped: a planted licence name is not ours to take and is named as left
folder = make_folder({"model/" + LICENCES[0]: b"licence\n", "model/e2b.gguf": b"x\n"})
status, text = lifecycle.phone_folder_clear(FakePhone(folder), False, say=lambda x: None)
S.check("licence entries are not looked for: LICENSE stays and is named; a payload file goes",
        status == "left" and (folder / "model/LICENSE").exists() and not (folder / "model/e2b.gguf").exists()
        and "model/LICENSE" in text and "did not make" in text, (status, text))

# 3. unknown files, symlinks and subfolders in model/, internet/ and model/run/ stay and are named; known files go
files = {"model/unknown.txt": b"u\n", "model/e2b.gguf": b"x\n", "model/model.sums": b"s\n",
         "model/run/.hidden": b"h\n", "model/run/sub/inner.txt": b"i\n", "model/run/pid": b"1\n",
         "internet/unknown.bin": b"u\n", "internet/key": b"k\n", "internet/svc.sh": b"s\n"}
folder = make_folder(files, symlinks=[("internet/link", "key"), ("model/link.txt", "unknown.txt")],
                     dirs=["model/run/sub"])
status, text = lifecycle.phone_folder_clear(FakePhone(folder), False, say=lambda x: None)
named = ["model/unknown.txt", "model/run/.hidden", "model/run/sub", "internet/unknown.bin", "internet/link",
         "model/link.txt"]
S.check("unknown files, symlinks and subfolders in model/, internet/ and run/ stay and are named; known files go",
        status == "left" and all(x in text for x in named)
        and (folder / "model/unknown.txt").exists() and (folder / "model/run/.hidden").exists()
        and (folder / "model/run/sub/inner.txt").exists() and (folder / "internet/unknown.bin").exists()
        and (folder / "internet/link").is_symlink() and (folder / "model/link.txt").is_symlink()
        and not (folder / "model/e2b.gguf").exists() and not (folder / "model/model.sums").exists()
        and not (folder / "model/run/pid").exists() and not (folder / "internet/key").exists()
        and not (folder / "internet/svc.sh").exists(), (status, text))

# 4. a folder stays when it holds an unknown entry, and the folder itself is a symlink: left and named
target = BOX / "elsewhere-target"
target.mkdir(exist_ok=True)
(target / "inner.txt").write_bytes(b"x\n")
folder = make_folder({}, symlinks=[("internet", "../elsewhere-target")])
status, text = lifecycle.phone_folder_clear(FakePhone(folder), False, say=lambda x: None)
S.check("a symlink named internet stays, its target is untouched, and it is named",
        status == "left" and (folder / "internet").is_symlink() and "internet" in text
        and "elsewhere" not in text and (target / "inner.txt").exists(), (status, text))

# 5. uninstall with the phone in reach: none of the new files remain and the phone folder is empty/gone
copy = W.make_copy(box.root / "copy-uninstall")
(copy / "phone").mkdir(parents=True, exist_ok=True)
shutil.copyfile(W.REPO / "phone" / "model.json", copy / "phone" / "model.json")
W.install_copy(copy, "0.1.0")
(W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
(W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
W.fake_phone(box, pub_line=W.TEST_PUB)
stand_files = box.stand / "files"
for name in MODEL_PAYLOAD:
    (stand_files / "model").mkdir(parents=True, exist_ok=True)
    (stand_files / "model" / name).write_bytes(b"m\n")
(stand_files / "model/run").mkdir(parents=True, exist_ok=True)
(stand_files / "model" / "model.sums").write_bytes(b"s\n")
(stand_files / "model" / "NOTICE.txt").write_bytes(b"n\n")
(stand_files / "model" / "run" / "pid").write_bytes(b"9\n")
(stand_files / "model" / "e2b.gguf.new").write_bytes(b"half\n")
(stand_files / "internet").mkdir(parents=True, exist_ok=True)
for name in INTERNET_ALL:
    (stand_files / "internet" / name).write_bytes(b"x\n")
code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
left_files = sorted(str(p.relative_to(stand_files)) for p in stand_files.rglob("*") if p.is_file())
S.check("after uninstall with the phone in reach none of the model or internet files is left and the folders are gone",
        code == 0 and not left_files and not (stand_files / "model").exists()
        and not (stand_files / "internet").exists(), (code, left_files, err[-200:]))

# 6. uninstall with the phone out of reach keeps the folder item, names it, and touches nothing on the phone
W.systemctl(box, "stop", W.UNIT)
box.reset()
W.install_copy(copy, "0.1.0")
(W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
(W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
W.fake_phone(box, pub_line=W.TEST_PUB, reachable=[], announced=[])
stand_files = box.stand / "files"
(stand_files / "model").mkdir(parents=True, exist_ok=True)
(stand_files / "model" / "e2b.gguf").write_bytes(b"m\n")
(stand_files / "internet").mkdir(parents=True, exist_ok=True)
(stand_files / "internet" / "key").write_bytes(b"k\n")
code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
output = out + err
wait_line = next((line for line in output.splitlines()
                  if line.startswith("Still here, because the phone is not in reach:")), "")
S.check("with the phone out of reach the folder stays listed and named, and its files stay",
        code == 1 and phone.PDIR in wait_line
        and (stand_files / "model" / "e2b.gguf").exists()
        and (stand_files / "internet" / "key").exists(),
        (code, wait_line, (stand_files / "model" / "e2b.gguf").exists(),
         (stand_files / "internet" / "key").exists()))
S.finish()
