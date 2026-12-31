# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The command socket hands `applog` (other than `applog open`) to parts.applog before do(): one answer line
and then the log until one side closes; a False answer is the not-understood sentence; other commands keep being
answered while the log streams."""
import json
import socket
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-applog-option-"))
KIT = ROOT / "kit"
KIT.mkdir(mode=0o700)
(KIT / "option.json").write_text(json.dumps({"name": "kit", "title": "Kit", "says": "The kit option.",
                                             "phone": False, "app": False, "needs": [], "programs": [],
                                             "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(KIT / "__init__.py").write_text(
    "import asyncio\n"
    "import json\n"
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    COMMANDS = ('applog',)\n\n"
    "    async def applog(self, args, reader, writer):\n"
    "        if args == ['nope']:\n"
    "            return False\n"
    "        writer.write(json.dumps({'ok': True, 'text': 'Log of Example (com.example.app). Ctrl + C ends it.'}).encode() + b'\\n')\n"
    "        await writer.drain()\n"
    "        closed = asyncio.ensure_future(self.closed(reader))\n"
    "        try:\n"
    "            i = 0\n"
    "            while not closed.done():\n"
    "                writer.write(f'line {i}\\n'.encode())\n"
    "                await writer.drain()\n"
    "                i += 1\n"
    "                await asyncio.sleep(0.02)\n"
    "        except (OSError, ConnectionError):\n"
    "            pass\n"
    "        finally:\n"
    "            closed.cancel()\n"
    "        return True\n\n"
    "    async def closed(self, reader):\n"
    "        try:\n"
    "            while await reader.read(1024):\n"
    "                pass\n"
    "        except OSError:\n"
    "            pass\n\n"
    "    def command(self, cmd, said):\n"
    "        if cmd[0] == 'applog':\n"
    "            return True, 'DO RAN'\n"
    "        return super().command(cmd, said)\n")

box = L.Box(settings={"on": {"kit": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)}).start()


def connect():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(str(box.pocketside_run / "ctl.sock"))
    return s


try:
    s = connect()
    s.sendall(json.dumps({"cmd": ["applog"]}).encode() + b"\n")
    f = s.makefile("rb")
    head = json.loads(f.readline(65536))
    L.check("the first line is one {ok,text} answer",
            head == {"ok": True, "text": "Log of Example (com.example.app). Ctrl + C ends it."}, head)
    line = f.readline(65536)
    L.check("the log follows the answer line and keeps streaming",
            line.startswith(b"line 0"), line[:40])
    started = time.monotonic()
    ok, text = box.command(["status"])
    took = time.monotonic() - started
    L.check("a long log does not block other commands", ok and text == "Running." and took < 1.5,
            (ok, text, round(took, 2)))
    line2 = f.readline(65536)
    L.check("the log continues after the other command", line2.startswith(b"line "), line2[:40])
    s.close()

    before = time.monotonic()
    s = connect()
    s.sendall(json.dumps({"cmd": ["applog", "nope"]}).encode() + b"\n")
    f = s.makefile("rb")
    ans = json.loads(f.readline(65536))
    L.check("False answers That command wasn't understood.",
            ans == {"ok": False, "text": "That command wasn't understood."}, ans)
    L.check("the answer line is closed after a False", f.readline(65536) == b"")
    s.close()

    s = connect()
    s.sendall(json.dumps({"cmd": ["applog", "open"]}).encode() + b"\n")
    f = s.makefile("rb")
    ans = json.loads(f.readline(65536))
    L.check("applog open is left to do() and the part's command",
            ans == {"ok": True, "text": "DO RAN"}, ans)
    s.close()
    L.check("the service is still up and answering", box.command(["status"]) == (True, "Running."))
finally:
    box.close()
L.finish()
