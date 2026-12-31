# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The touch layer as the installed version feels: at the phone's own width of 1080 px it turns each recorded input
into exactly the recorded output. The record is six control streams of 400 steps each, with two-finger swipes,
mouse messages, keys, halves of messages and idle ticks; it was made with the installed layer's code."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "service"))
sys.path.insert(0, str(HERE))
import _trace  # noqa: E402
_trace.install()
import touch  # noqa: E402
import _lib as L  # noqa: E402

cases = json.loads((HERE / "touch_golden.json").read_text())
for n, case in enumerate(cases):
    f = touch.Fingers()
    bad = None
    for i, rec in enumerate(case):
        if rec[0] == "in":
            out, want = f.feed(bytes.fromhex(rec[1]), rec[2]).hex(), rec[3]
        elif rec[0] == "tick":
            out, want = f.tick(rec[1]).hex(), rec[2]
        else:
            out, want = f.leave().hex(), rec[1]
        if out != want:
            bad = (i, rec[0])
            break
    L.check(f"case {n}: the recorded output is reproduced ({len(case)} records)", bad is None,
        "" if bad is None else str(bad))
L.finish()
