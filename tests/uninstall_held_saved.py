#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Held files of the phone at an uninstall with no index at all, and the person gives no answer: the files are found by
themselves and saved in the From phone folder, with a name that says where they came from, and the index-less state
is not an excuse to delete them. Each file that goes is one that was in held/; nothing else in the folder is touched."""
import os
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
H.plant(named=False)
(H.held_dir() / "index.json").unlink()
H.from_phone("file").mkdir(parents=True, exist_ok=True)
dangling = H.from_phone("file") / ("from-phone-" + H.HEX[1][:8])          # a link of the person's, to nothing
os.symlink(str(W.home() / "nowhere-w8"), dangling)
code, out, err = W.run_cmd("uninstall", copy, "-", {"answers": ["yes", None]})
lines = W.sentences(out)
pictures, files = H.from_phone("image"), H.from_phone("file")
check("the three files are found without an index, and saved (no answer means save)",
      any(x.startswith("3 files from your phone were saved in your From phone folder.") for x in lines), lines[-4:])
check("no file goes to Pictures: without an index their type is not known, so all go to Downloads",
      not pictures.exists() or not any(pictures.iterdir()))
saved = sorted(p.name for p in files.iterdir() if not p.is_symlink()) if files.exists() else []
check("the three files are saved in Downloads, each with its own name",
      len(saved) == 3 and len(set(saved)) == 3 and all(n.startswith("from-phone-") for n in saved), saved)
check("the saved files have the bytes that were held",
      sorted(p.read_bytes() for p in files.iterdir() if not p.is_symlink()) == sorted([H.DOCUMENT, H.DOCUMENT, H.PICTURE])
      if files.exists() else False)
check("nothing of the held files is left in held/", not any(p.name.endswith(".held") for p in H.held_dir().iterdir())
      if H.held_dir().exists() else True)
check("the person's dangling link is still there, as a link, and is not replaced",
      os.path.islink(dangling) and not os.path.exists(dangling))
check("the held file that had that name is saved beside it, under the next free name",
      (H.from_phone("file") / ("from-phone-" + H.HEX[1][:8] + " (2)")).exists())
check("the uninstall ends with 0", code == 0, code)
check("nothing printed names the phone's serial or this computer's key", W.S.SERIAL not in out + err and W.TEST_PUB not in out + err)

W.finish(box)
print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
sys.exit(1 if FAILED else 0)
