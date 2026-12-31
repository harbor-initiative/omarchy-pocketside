# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Switched off, and the service stopped, while a job runs: the page program is gone, no half PDF is left, and the
scratch of an earlier killed job and its part in Documents/Scans go at the next start."""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

JPEG = (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 8
        + b"\xff\xc0\x00\x0b\x08\x00\x64\x00\x64\x01\x01\x11\x00\xff\xd9")
WORK = Path(tempfile.mkdtemp(prefix="pk-paper-stop-"))
BIN = WORK / "bin"
BIN.mkdir()
SCEN = WORK / "scenario.json"
PLOG = WORK / "prog.log"
PID = WORK / "bwrap.pid"
SCEN.write_text(json.dumps({"sleep": 10, "jpeg": JPEG.decode("latin1")}))
(BIN / "xdg-user-dir").write_text('#!/bin/sh\nif [ "$1" = "DOCUMENTS" ]; then echo "$HOME/Documents"; else exit 1; fi\n')
for name, body in (("xdg-user-dir", '#!/bin/sh\nif [ "$1" = "DOCUMENTS" ]; then echo "$HOME/Documents"; else exit 1; fi\n'),
                   ("magick", "#!/bin/sh\nexit 0\n"), ("tesseract", "#!/bin/sh\nexit 0\n"),
                   ("pdfunite", "#!/bin/sh\nexit 0\n")):
    (BIN / name).write_text(body)
    (BIN / name).chmod(0o755)
(BIN / "bwrap").write_text('''#!/usr/bin/env python3
import json, os, sys, time
args = sys.argv[1:]
pairs = {"--ro-bind": 2, "--bind": 2, "--symlink": 2, "--size": 1, "--proc": 1, "--dev": 1, "--tmpfs": 1,
         "--chdir": 1, "--setenv": 2}
i = 0
while i < len(args):
    a = args[i]
    if a in pairs:
        i += 1 + pairs[a]
    elif a.startswith("--"):
        i += 1
    else:
        break
with open(os.environ["PK_PAPER_PID"], "w") as f:
    f.write(str(os.getpid()))
time.sleep(json.loads(open(os.environ["PK_PAPER_SCENARIO"]).read())["sleep"])
sys.exit(0)
''')
(BIN / "bwrap").chmod(0o755)
PATH = f"{BIN}:{P.FILES_FAKE}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}"
ENV = {"PATH": PATH, "PK_PAPER_SCENARIO": str(SCEN), "PK_PAPER_PID": str(PID), "PK_PAPER_LOG": str(PLOG)}
SETTINGS = {"on": {"paper": True, "photos": True}}


def start_box():
    b = P.box(settings=SETTINGS, env=ENV)
    p = P.connect(b)
    p.stock = {"img:1": ("one.jpg", "image/jpeg", JPEG)}
    b.command(["photos", "refresh"])
    b.wait_state(lambda s: len(s["photos"]["items"]) >= 1 and "paper" in s["ready"], 8)
    return b, p


def begin_job(b):
    b.command(["paper", "pick", "img:1"])
    b.wait_state(lambda s: s["paper"]["pick"] == ["img:1"], 5)
    PID.unlink(missing_ok=True)
    ok, text = b.command(["paper", "make"])
    L.until(5, lambda: b.state() and b.state()["paper"]["step"] is not None)
    L.until(5, lambda: PID.exists())
    return int(PID.read_text()) if PID.exists() else 0


def gone(pid):
    if not pid:
        return False
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if not Path(f"/proc/{pid}").exists():
            return True
        time.sleep(0.05)
    return False


def scans(b):
    d = b.home / "Documents" / "Scans"
    return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


try:
    # switched off while the job runs
    box, p = start_box()
    try:
        pid = begin_job(box)
        r = box.cli("option", "paper", "off")
        L.check("switching paper off while it runs is accepted and asks for a restart",
                r.returncode == 0 and "restarting" in r.stdout, (r.returncode, r.stdout))
        t0 = time.monotonic()
        box.stop()
        box.proc = None
        took = time.monotonic() - t0
        L.check("stopping the service ends the page program within 5 s", gone(pid) and took < 5, (pid, took))
        L.check("switched off while running: no PDF and no .part are left",
                scans(box) == [], scans(box))
        scratch = box.dir / "cache" / "pocketside" / "paper"
        left = list(scratch.iterdir()) if scratch.exists() else []
        L.check("switched off while running: the job folder is gone", left == [], left)
        box.start()
        s = box.wait_state(lambda s: "paper" not in s["ready"], 8)
        L.check("after the restart paper is off, with no state key",
                bool(s) and "paper" not in s and "paper" not in s["ready"], (s and s.get("ready"), s and "paper" in s))
    finally:
        box.close()

    # the service is stopped while the job runs
    box, p = start_box()
    try:
        pid = begin_job(box)
        t0 = time.monotonic()
        box.stop()
        box.proc = None
        took = time.monotonic() - t0
        L.check("stopped while running: the page program is gone within 5 s", gone(pid) and took < 5, (pid, took))
        L.check("stopped while running: no PDF and no .part are left", scans(box) == [], scans(box))
        scratch = box.dir / "cache" / "pocketside" / "paper"
        left = list(scratch.iterdir()) if scratch.exists() else []
        L.check("stopped while running: the job folder is gone", left == [], left)
        # an earlier killed job's scratch and a half PDF in Documents/Scans are removed at the next start
        old = scratch / ("a" * 32)
        (old / "1").mkdir(parents=True)
        (old / "1" / "in").write_bytes(JPEG)
        scans_dir = box.home / "Documents" / "Scans"
        scans_dir.mkdir(parents=True, exist_ok=True)
        half = scans_dir / (".pocketside-" + "b" * 32 + ".part")
        half.write_bytes(b"%PDF-1.4 half")
        box.start()
        L.until(8, lambda: not old.exists() and not half.exists())
        s = box.wait_state(lambda s: s is not None and "ready" in s, 8)
        L.check("the next start removes the old scratch folder and the half PDF",
                bool(s) and not old.exists() and not half.exists(), (old.exists(), half.exists()))
        L.check("the next start leaves the user's PDFs in Documents/Scans alone",
                scans(box) == [], scans(box))
    finally:
        box.close()
finally:
    shutil.rmtree(WORK, ignore_errors=True)
L.finish()
