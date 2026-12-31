#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The runtime files of the options are named by own.RUNTIME: the two option memories and their temporary
names, the search previews, the calls guard socket, the internet folder and install file, and the local model copy
with NOTICE.txt and model.sums. The sweep takes all of them, removes the folders only when empty, and leaves a near
miss or an unknown file of the person."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
import own  # noqa: E402
import placed  # noqa: E402

roots = {name: Path(os.path.realpath(p)) for name, p in own._roots().items()}
PIN = [e["name"] for e in json.loads((SRC / "phone" / "model.json").read_text())]

VALID = [
    ("STATE", "calls.json"), ("STATE", ".calls.json.123"),
    ("STATE", "internet.json"), ("STATE", ".internet.json.7"),
    ("RUN", "search/img-12.jpg"), ("RUN", "search/doc-3.jpg"),
    ("RUN", "search/img-1.new"), ("RUN", "search/doc-7.new"),
    ("RUN", "guard.sock"),
    ("RUN", "internet/pid"), ("RUN", "internet/.out"), ("RUN", "internet/tmp.1"),
    ("RUN", "internet-install.conf"),
    ("DATA", "model/NOTICE.txt"), ("DATA", "model/model.sums"),
] + [("DATA", "model/" + name) for name in PIN]
PERSON = [
    ("STATE", "calls.json.bak"), ("STATE", "internet.json.old"),
    ("RUN", "search/sub/img-1.jpg"), ("RUN", "search/thumb-1.jpg"), ("RUN", "search/thumb-1.new"),
    ("DATA", "model/e2b.gguf.bak"), ("DATA", "model/run/pid"), ("DATA", "model/unknown.txt"),
]


def plant(entries):
    out = []
    for root, rel in entries:
        p = roots[root] / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"stage c leftover\n")
        out.append((root, rel, p))
    return out


# 1. the pinned names and every option place are in the table
missing = []
for root, rel in VALID:
    if not any(r == root and rx.fullmatch(rel) for r, rx, kind in own._RUNTIME):
        missing.append(f"{root}/{rel}")
S.check("every file is named by own.RUNTIME", not missing, missing)
S.check("all twelve names of phone/model.json are swept (and NOTICE.txt, model.sums)",
        len(PIN) == 12 and all(any(r == "DATA" and rx.fullmatch("model/" + n) for r, rx, _ in own._RUNTIME)
                               for n in PIN), PIN)
S.check("no model/run entry is in the table (that folder is on the phone)",
        not any(r == "DATA" and rel != "model" and "run" in rel.split("/") for r, rel, _ in own.RUNTIME))

# 2. the sweep takes them all and leaves the person's near misses and unknown files
paths = plant(VALID + PERSON)
out = placed.Record().take_back()
still = [f"{root}/{rel}" for root, rel, p in paths[:len(VALID)] if os.path.lexists(p)]
S.check("sweep: every file is gone, including the search .new temporaries", not still, still)
left = [f"{root}/{rel}" for root, rel, p in paths[len(VALID):] if p.exists()]
S.check("sweep: a near miss, an unknown file and model/run stay", len(left) == len(PERSON), left)
named = {o["what"]: o for o in out if o["status"] == "left" and o.get("kind") == "leftover"}
for suffix in ("search/thumb-1.jpg", "search/thumb-1.new", "search/sub",
               "model/e2b.gguf.bak", "model/run", "model/unknown.txt"):
    S.check(f"sweep: leftover {suffix} is left and named",
            any(k.endswith(suffix) and v["text"] == own.LEFT_AS_IS for k, v in named.items()),
            sorted(named))
S.check("sweep: an unknown file in the model folder stays out of the table",
        (roots["DATA"] / "model" / "unknown.txt").exists()
        and not any(r == "DATA" and rx.fullmatch("model/unknown.txt") for r, rx, _ in own._RUNTIME))

# 3. with nothing of the person inside, the folders the table names go too
box.reset()
paths = plant(VALID)
rec = placed.Record()
rec.take_back()
rec.drop_record()
still = [f"{root}/{rel}" for root, rel, p in paths if os.path.lexists(p)]
gone = [str(roots[k] / name) for k, name in (("RUN", "search"), ("RUN", "internet"), ("DATA", "model"))
        if (roots[k] / name).exists()]
left_files = [str(p) for p in Path(box.home).rglob("*") if p.is_file()]
S.check("sweep alone: all named files and the search, internet and model folders are gone",
        not still and not gone, (still, gone))
S.check("sweep alone: uninstall leaves no file of an option under CONFIG, DATA, STATE, RUN, CACHE",
        not left_files, left_files)
S.finish()
