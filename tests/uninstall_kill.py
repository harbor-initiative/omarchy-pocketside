#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""SIGKILL at every step of an uninstall, then the same uninstall again, each case in its own sealed box. After the kill
and after the run again, the person's 30 entries are the same as before; after the run again, none of Pocketside's list
is left on this computer and the phone has no app, helper or folder of ours."""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402

COMMAND = "uninstall"
W.heavy()                                   # one heavy run at a time; the cases below are its sealed boxes
started = time.monotonic()


def case(n):
    p = subprocess.run([sys.executable, "-I", str(HERE / "_w8_kill_case.py"), COMMAND, str(n)], capture_output=True,
                       text=True, timeout=400, stdin=subprocess.DEVNULL)
    lines = [x for x in p.stdout.splitlines() if x.startswith("{")]
    if not lines:
        return {"n": n, "checks": [["the case ran", False, (p.stderr or p.stdout)[-300:]]]}
    return json.loads(lines[-1])


dry = case(0)
steps = dry.get("steps", [])
points = [n for n, _ in steps]                      # every step is a kill point
labels = sorted({label for _, label in steps})
print(f"{COMMAND}: {len(steps)} steps in {len(labels)} kinds ({', '.join(labels)}); killing at each of the "
      f"{len(points)} steps", flush=True)
for c in dry.get("checks", []):
    print(f"{'PASS' if c[1] else 'FAIL'}  dry run: {c[0]}", flush=True)
with ThreadPoolExecutor(max_workers=8) as ex:
    results = list(ex.map(case, points))
label_of = {n: label for n, label in steps}
for r in results:
    bad = [c for c in r.get("checks", []) if not c[1]]
    where = f"step {r['n']} ({label_of.get(r['n'], '?')})"
    extra = ""
    if COMMAND == "update":
        extra = f"; after the kill: {r.get('after_kill')}; run again: rc={r.get('rerun_code')}"
    print(f"{'PASS' if not bad else 'FAIL'}  kill at {where}{extra}", flush=True)
    for c in bad:
        print(f"        FAIL  {c[0]}  ({c[2]})", flush=True)
print(f"{len(results)} kill points, {sum(1 for r in results if all(c[1] for c in r.get('checks', [])))} with every check passed, "
      f"in {time.monotonic() - started:.0f} s", flush=True)
ok = all(all(c[1] for c in r.get("checks", [])) for r in results) and all(c[1] for c in dry.get("checks", []))
print("all passed" if ok else "FAILED", flush=True)
sys.exit(0 if ok else 1)
