# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A stand-in part, put in place of the core's `screen` module by the tests (through _service.py). It takes the
commands the tests need: `ticket` (a ticket for a data stream, whose bytes are echoed back), `modules` (the
option packages in sys.modules), and `echo` (what it was given, written to FAKE_DIR/echo.log: the command words
and the typed words, apart). The words of the other core commands are recorded the same way. Its state key
"huge" is as long as FAKE_DIR/huge.size says. The files raise_start and raise_command make start and the echo command
fail, and the file hold makes the service refuse a change of option, as a file being sent does."""
import json
import os
import sys

sys.path.insert(0, os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "service")))
from parts import Part as Base  # noqa: E402

TAKES = ("ticket", "modules", "echo", "screen", "sound", "page", "alert", "alerts", "send", "cancel", "photos",
         "photo", "ask", "share", "silence")


class Part(Base):
    COMMANDS = TAKES

    def __init__(self, svc):
        self.svc = svc

    def names(self):
        return ["screen", "sound"]

    def flag(self, name):
        """Whether the test has made FAKE_DIR/NAME: the stand-in then fails in that place, or holds the restart."""
        folder = os.environ.get("FAKE_DIR")
        return bool(folder) and os.path.exists(os.path.join(folder, name))

    def start(self):
        if self.flag("raise_start"):
            raise ValueError("made to fail")

    def hold(self):
        return "A file is being sent: wait for it to finish." if self.flag("hold") else None

    def phone(self):
        return {"unwritable": {"x"}} if self.flag("bad_phone") else {}

    def state(self):
        """A key of the state as big as FAKE_DIR/huge.size says, when that file is there."""
        if self.flag("bad_state"):
            return {"unwritable": {"x"}}           # a value JSON cannot write
        folder = os.environ.get("FAKE_DIR")
        size = os.path.join(folder, "huge.size") if folder else ""
        if size and os.path.exists(size):
            with open(size) as f:
                return {"huge": "x" * int(f.read())}
        return {}

    def command(self, cmd, said):
        if cmd[0] == "echo" and self.flag("raise_command"):
            raise ValueError("made to fail")
        if cmd[0] == "ticket":
            t, fut = self.svc.link.ticket("bridge")
            self.svc.spawn(self.echo_stream(fut))
            return True, t
        if cmd[0] == "modules":
            return True, " ".join(sorted(m for m in sys.modules if m.startswith("option_")))
        folder = os.environ.get("FAKE_DIR")
        if folder:
            with open(os.path.join(folder, "echo.log"), "a") as f:
                f.write(json.dumps({"cmd": cmd, "said": said}) + "\n")
        return True, "ok"

    async def echo_stream(self, fut):
        try:
            reader, writer = await fut
        except Exception:
            return
        while data := await reader.read(4096):
            writer.write(data)
            await writer.drain()
        writer.close()
