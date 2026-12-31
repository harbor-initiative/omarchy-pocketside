#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The local model copy under DATA/model at uninstall: the pinned files present are swept with their size said, and a
file or folder Pocketside did not make is left and named, with the exit code 1."""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_held as H  # noqa: E402
from _w8_check import check, end  # noqa: E402

MIB = 2 ** 20


def sparse(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(size)


box = W.world()
W.heavy()
copy = H.setup_phone_and_service(box)
(copy / "phone").mkdir(parents=True, exist_ok=True)
shutil.copyfile(W.REPO / "phone" / "model.json", copy / "phone" / "model.json")
names = [e["name"] for e in json.loads((W.REPO / "phone" / "model.json").read_text())]


def start_again():
    W.systemctl(box, "stop", W.UNIT)
    W.stop_helper(box)
    box.reset()
    W.install_copy(copy, "0.1.0")
    (W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
    (W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
    W.systemctl(box, "start", W.UNIT)
    W.fake_phone(box, pub_line=W.TEST_PUB)
    W.start_helper(box, "0.1.0")
    if not W.wait_for(lambda: W.running("0.1.0")):
        raise SystemExit("the service and its helper did not come up")


model = W.data() / "model"
model.mkdir(parents=True, exist_ok=True)
sparse(model / names[0], MIB)
sparse(model / names[1], 2 * MIB)
sparse(model / "NOTICE.txt", MIB)
sparse(model / "model.sums", MIB)
code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
lines = W.sentences(out)
check("with only pinned files the uninstall ends with 0", code == 0, f"{code} {err[-200:]}")
check("one sentence says the local model copy is removed with its size",
      "Removing the local model copy (5.0 MB)." in lines, [x for x in lines if "model" in x])
check("the pinned files are gone and the model folder too",
      not model.exists() and not any((model / n).exists() for n in names + ["NOTICE.txt", "model.sums"]),
      sorted(model.iterdir()) if model.exists() else "")
check("no leftover sentence is said when the folder is empty", not any("local model folder still holds" in x for x in lines))

start_again()
model = W.data() / "model"
model.mkdir(parents=True, exist_ok=True)
sparse(model / names[0], MIB)
sparse(model / "unknown.txt", 3 * MIB)
sparse(model / "extra" / "note.txt", MIB)
code2, out2, err2 = W.run_cmd("uninstall", copy, "-", {"yes": True})
lines2 = W.sentences(out2)
shown = ("Still here: ~/.local/share/pocketside/model. Your local model folder still holds extra, unknown.txt, which "
         "Pocketside did not make. Remove them yourself if you do not want them.")
check("with an unknown file and folder: the uninstall ends with 1", code2 == 1, code2)
check("the size sentence counts only the pinned file: the unknown file's 3 MB is not in it",
      "Removing the local model copy (1.0 MB)." in lines2, [x for x in lines2 if "model copy" in x])
check("the pinned file is gone, and the unknown file and folder stay",
      not (model / names[0]).exists() and (model / "unknown.txt").is_file() and (model / "extra" / "note.txt").is_file(),
      sorted(p.name for p in model.iterdir()) if model.exists() else "")
check("the leftover file and folder are named in one sentence", shown in lines2, [x for x in lines2 if "Still here" in x])
check("nothing printed names the phone's serial or this computer's key",
      W.S.SERIAL not in out + err + out2 + err2 and W.TEST_PUB not in out + err + out2 + err2)
W.finish(box)
end()
