#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Held files of the phone at an uninstall when held/index.json is broken: the files are still found by themselves,
kept as files from the phone go to Downloads (their type is unknown), and the index is removed with them."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_held as H  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
copy = H.setup_phone_and_service(box)
H.plant(index_text="{not json\n")
code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
lines = W.sentences(out)
files = H.from_phone("file")
pictures = H.from_phone("image")
saved = sorted(p.read_bytes() for p in files.iterdir() if p.is_file()) if files.exists() else []
check("the uninstall ends with 0", code == 0, code)
check("all three held files are saved in Downloads, none are lost",
      saved == sorted([H.DOCUMENT, H.DOCUMENT, H.PICTURE]), len(saved))
check("no file was guessed to be a picture without a readable index",
      not pictures.exists() or not any(pictures.iterdir()))
check("nothing of the held files is left in held/",
      not any(p.name.endswith(".held") for p in H.held_dir().iterdir()) if H.held_dir().exists() else True)
check("the broken index is gone too", not (H.held_dir() / "index.json").exists())
W.finish(box)
end()
