#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A real run of the service, inside the sealed box: everything it leaves in the home folder and the runtime folder,
while it runs and after it stops, is either a folder above one of Pocketside's top folders or named by the closed
table own.RUNTIME. The service is started by this test and stopped by this test."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
SERVICE = HERE.parent / "service" / "pocketside"
sys.path.insert(0, str(HERE.parent / "setup"))
import own  # noqa: E402
import placed  # noqa: E402

home = box.home
run_dir = box.run / "pocketside"
env = dict(os.environ)
env.update({"XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
            "XDG_STATE_HOME": str(home / ".local/state"), "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(box.run), "PYTHONDONTWRITEBYTECODE": "1"})
roots = own._roots()


def walk(top):
    """Every entry under `top` as (absolute path, is folder, is link); nothing is followed."""
    found = []
    for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
        for name in dirnames + filenames:
            p = os.path.join(dirpath, name)
            found.append((p, os.path.isdir(p) and not os.path.islink(p), os.path.islink(p)))
    return found


def covered(p, is_dir):
    """(True, why) when the entry is above a top folder or named by the table for its top folder."""
    for name, base in roots.items():
        if base == p or base.startswith(p.rstrip("/") + "/"):
            return True, "folder above " + name if is_dir else (False, "a file above " + name)
        if p.startswith(base + "/"):
            rel = os.path.relpath(p, base).replace(os.sep, "/")
            kinds = {k for r, rx, k in own._RUNTIME if r == name and rx.fullmatch(rel)}
            if "dir" in kinds and is_dir or "file" in kinds and not is_dir:
                return True, f"{name}/{rel}"
            return False, f"{name}/{rel} is not in the table"
    return False, "outside the top folders"


def report(label, entries):
    bad = []
    seen = []
    for p, is_dir, is_link in entries:
        ok, why = covered(p, is_dir)
        if is_link:
            ok, why = False, "a link"
        if ok:
            seen.append(why)
        else:
            bad.append(f"{label}: {os.path.relpath(p, home) if p.startswith(str(home)) else p}: {why}")
    for b in bad[:6]:
        S.check(f"table covers it: {b}", False)
    return seen, bad


proc = subprocess.Popen([sys.executable, "-B", str(SERVICE), "serve"], env=env, stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
try:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not (run_dir / "ctl.sock").exists() and proc.poll() is None:
        time.sleep(0.2)
    time.sleep(1.5)
    running = walk(str(home)) + walk(str(box.run))
    seen_running, bad_running = report("while running", running)
    S.check("the service is running for the walk", proc.poll() is None and (run_dir / "ctl.sock").exists())
finally:
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
    try:
        out, _ = proc.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()

stopped_entries = walk(str(home)) + walk(str(box.run))
seen_stopped, bad_stopped = report("after it stopped", stopped_entries)
S.check("the service stopped by SIGTERM with exit 0", proc.returncode == 0, proc.returncode)
S.check("the walk saw the program's own entries (not an empty walk)",
        len([x for x in seen_running + seen_stopped if "/" in x]) >= 4,
        sorted(set(seen_running + seen_stopped)))
S.check("the table names the files the service made while running", any("ctl.sock" in x for x in seen_running),
        sorted(set(seen_running)))
S.check("no entry of the service is outside the table, while it runs or after", not bad_running and not bad_stopped)
print("entries while running:", len(running), "after stopping:", len(stopped_entries))
S.finish()
