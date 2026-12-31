#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""After a setup child outruns its limit it gets SIGTERM first, so setup can close its own adb server; one that
ignores SIGTERM is SIGKILLed after 5 s and setup_child ends Pocketside's own adb server (port 5041, HOME=<config>/adb,
no mDNS). A child that finishes by itself needs no cleanup."""
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-setup-adb-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
FAKE = WORK / "fake"
BIN = WORK / "bin"
APP = WORK / "app"
for d in (FAKE, BIN, APP):
    d.mkdir(mode=0o700, parents=True)
ADB = BIN / "adb"
ADB.write_text(
    "#!/usr/bin/env python3\n"
    "import json, os, sys\n"
    "row = {'argv': sys.argv[1:], 'home': os.environ.get('HOME'), 'port': os.environ.get('ANDROID_ADB_SERVER_PORT'),\n"
    "       'mdns': os.environ.get('ADB_MDNS_AUTO_CONNECT')}\n"
    "with open(" + repr(str(FAKE / "adb.log")) + ", 'a') as f:\n"
    "    f.write(json.dumps(row) + '\\n')\n")
ADB.chmod(0o755)
(APP / "pocketside").write_text(
    "#!/usr/bin/env python3\n"
    "import os, signal, sys, time\n"
    "from pathlib import Path\n"
    "folder = Path(os.environ['FAKE_DIR'])\n"
    "mode = (folder / 'mode').read_text().strip()\n"
    "if mode == 'normal':\n"
    "    print('Rights: Sentence from setup.')\n"
    "    print('code=')\n"
    "elif mode == 'term':\n"
    "    def stop(signum, frame):\n"
    "        (folder / 'term').write_text('1')\n"
    "        sys.exit(130)\n"
    "    signal.signal(signal.SIGTERM, stop)\n"
    "    (folder / 'running').write_text(str(os.getpid()))\n"
    "    time.sleep(600)\n"
    "elif mode == 'stubborn':\n"
    "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "    (folder / 'running').write_text(str(os.getpid()))\n"
    "    time.sleep(600)\n")
(APP / "pocketside").chmod(0o755)
os.environ["PATH"] = f"{BIN}:{os.environ.get('PATH', '/usr/bin:/bin')}"
os.environ["FAKE_DIR"] = str(FAKE)
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import common  # noqa: E402

common.APP = APP


def alive(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


(FAKE / "mode").write_text("normal")
code, sentence = asyncio.run(common.setup_child("bridge", "--auto", 30))
L.check("a setup child that finishes by itself succeeds", code == "" and sentence == "Sentence from setup.",
        (code, sentence))
L.check("a finished setup child runs no adb kill-server", not (FAKE / "adb.log").exists(), (FAKE / "adb.log").exists())

(FAKE / "mode").write_text("term")
start = time.monotonic()
code, sentence = asyncio.run(common.setup_child("bridge", "--auto", 1))
took = time.monotonic() - start
pid = int((FAKE / "running").read_text())
L.check("past its limit the child gets SIGTERM and can stop cleanly at once",
        code == "failed" and (FAKE / "term").exists() and took < 4.5 and not alive(pid),
        (code, round(took, 1), (FAKE / "term").exists()))
L.check("a child that stopped on SIGTERM needed no kill-server from setup_child",
        not (FAKE / "adb.log").exists(), (FAKE / "adb.log").exists())

(FAKE / "mode").write_text("stubborn")
start = time.monotonic()
code, sentence = asyncio.run(common.setup_child("bridge", "--auto", 1))
took = time.monotonic() - start
pid = int((FAKE / "running").read_text())
L.check("a child that ignores SIGTERM is SIGKILLed after the 5 s grace",
        code == "failed" and 5.5 <= took < 10 and not alive(pid), (code, round(took, 1), alive(pid)))
rows = [json.loads(x) for x in (FAKE / "adb.log").read_text().splitlines()] if (FAKE / "adb.log").exists() else []
want_home = str(common.CONFIG / "adb")
L.check("after the SIGKILL, adb kill-server runs on the own server",
        len(rows) == 1 and rows[0]["argv"] == ["kill-server"] and rows[0]["port"] == "5041"
        and rows[0]["home"] == want_home and rows[0]["mdns"] == "0", rows)
L.finish()
