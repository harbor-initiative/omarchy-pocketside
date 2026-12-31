#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Loads every QML file of bar/ and options/ in a hidden Quickshell on a headless sway. Each file is made as an object
with the properties the bar gives it, from one fixture state. A file that does not compile or cannot be made, and any
warning or error in the log that is not a named environment note, fails the test.
Usage: python3 -I tests/bar_load.py [REPO_ROOT]   (REPO_ROOT defaults to this repository)."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else quick.ROOT
files = quick.qml_files(root)
failed = []
if not files:
    failed.append("no QML files found under " + str(root))

fixture = quick.load_state("many-alerts")
sample = quick.parse_state(fixture["state"])
props = {f: quick.prop_values(f, sample, fixture["knobs"]) for f in files}

work = quick.scratch()
try:
    inputs = {}
    for key, value in (("files", files), ("props", props), ("sample", sample)):
        path = Path(work, "load-" + key + ".json")
        path.write_text(json.dumps(value), encoding="utf-8")
        inputs["PB_" + key.upper() + "_FILE"] = str(path)
    desktop = quick.start_desktop(work)
    try:
        rc, log = quick.run(work, "Load.qml", dict(inputs, **{
            "PB_PANEL": "file://" + str(root / "bar" / "PanelBody.qml"),
        }), desktop)
    finally:
        quick.stop_desktop(desktop)
    lines = log.splitlines()
    loaded = {l.split("LOAD ok ", 1)[1].strip() for l in lines if "LOAD ok " in l}
    for f in files:
        if f not in loaded:
            failed.append("not loaded: " + f)
    for l in lines:
        if "LOAD fail " in l:
            failed.append(l[l.index("LOAD fail "):])
    # killed at its time limit: a part that keeps Quickshell busy for ever never lets it quit
    if rc != 0:
        failed.append("Quickshell did not quit by itself (exit %d)" % rc)
    if not any("LOAD done" in l for l in lines):
        failed.append("the harness did not finish (exit %s)" % rc)
    failed += ["log: " + b for b in quick.problems(log)]
finally:
    shutil.rmtree(work, ignore_errors=True)

print("files: %d, loaded: %d" % (len(files), len(loaded)))
for f in failed:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "every QML file of bar/ and options/ loads without a warning or an error (%d files)" % len(files)))
