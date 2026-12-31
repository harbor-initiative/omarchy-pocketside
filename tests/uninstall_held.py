#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Held files of the phone that wait at an uninstall, and the index names only one of them: all three are found, the
two that the index does not name too. The person is asked once by name, and drop deletes them. Nothing of the held
files stays in held/, and the helper on the phone is stopped."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_held as H  # noqa: E402

box = W.world()
W.heavy()
FAILED = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


copy = H.setup_phone_and_service(box)
H.plant()
helper_pid = int((box.stand / "files" / "pid").read_text())
code, out, err = W.run_cmd("uninstall", copy, "-", {"answers": ["yes", "drop"]})
lines = W.sentences(out)
asked = [x for x in lines if x.startswith("These files from your phone are in held/ and wait for an answer:")]
names = asked[0].split(": ", 1)[1].split(". Type")[0] if asked else ""
check("the question names all three files, the index's name for the picture among them",
      names.count(",") == 2 and names.startswith("trip.png"), names)
check("the question says what save and drop do, and that Enter keeps them",
      len(asked) == 1 and "Type save to keep them in your From phone folder, or drop to delete them (Enter keeps them):"
      in asked[0], asked[:1])
check("drop: the three files are deleted, and the sentence says so",
      "3 files from your phone were deleted." in lines, [x for x in lines if "from your phone" in x])
check("nothing of the held files is left in held/", not any(p.name.endswith(".held") for p in H.held_dir().iterdir())
      if H.held_dir().exists() else True)
check("the index is gone too", not (H.held_dir() / "index.json").exists())
check("nothing was saved in the From phone folders", not H.from_phone("image").exists() or not any(H.from_phone("image").iterdir()))
check("nothing was saved in the From phone folders (files)", not H.from_phone("file").exists() or not any(H.from_phone("file").iterdir()))
check("the helper on the phone is stopped", not Path(f"/proc/{helper_pid}").exists() or
      Path(f"/proc/{helper_pid}/stat").read_text().split()[2] == "Z")
check("nothing printed names the phone's serial or this computer's key", W.S.SERIAL not in out + err and W.TEST_PUB not in out + err)
check("the uninstall ends with 0", code == 0, code if code == 0 else lines)

W.finish(box)
print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
sys.exit(1 if FAILED else 0)
