#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Records which lines of service/ run, for the coverage list. Off unless POCKETSIDE_COVER names a folder; then each
process writes its lines to <folder>/<random>.txt at its exit. Also runs a script (the command line) under the record:
`_trace.py SCRIPT ARGS...`."""
import atexit
import os
import runpy
import sys
import threading
import uuid
from pathlib import Path

SERVICE = Path(__file__).resolve().parent.parent / "service"


def install():
    folder = os.environ.get("POCKETSIDE_COVER")
    if not folder:
        return
    hits = set()

    def local(frame, event, arg):
        if event == "line":
            hits.add((frame.f_code.co_filename, frame.f_lineno))
        return local

    def trace(frame, event, arg):
        return local if frame.f_code.co_filename.startswith(str(SERVICE)) else None

    sys.settrace(trace)
    threading.settrace(trace)

    def dump():
        out = Path(folder) / f"{uuid.uuid4().hex}.txt"        # pids repeat across the boxes of the tests
        out.write_text("\n".join(f"{f}:{n}" for f, n in sorted(hits)) + "\n")
    atexit.register(dump)


if __name__ == "__main__":
    install()
    script, sys.argv = sys.argv[1], sys.argv[1:]
    runpy.run_path(script, run_name="__main__")
