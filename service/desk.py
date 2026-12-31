# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop part of the service: when the `keys` or the `dock` switch changes, `pocketside setup desktop --auto`
runs once as the service's own child. One run at a time: a change during a run leads to one more run after it. A run
that fails is one line in the log and one pop-up. A run that works shows what it printed for the person as one pop-up,
and nothing when it printed nothing."""
import asyncio
import sys

import alerts
import common
import parts

WATCHED = ("keys", "dock", "dial", "folio")
LIMIT = 120                                  # s a run may take before it is ended
READ_GRACE = 2                               # s the output may still take to reach us after the run has ended
CHARS = 4096                                 # bytes of the run's output that are kept; the rest is read and dropped
LABEL = "Window and keys: "                  # the step's label, which setup puts in front of each line it prints
FAILED = "Window rules and keys could not be set up. Run: pocketside setup desktop"


class Part(parts.Part):
    def __init__(self, svc):
        super().__init__(svc)
        self.running = False
        self.again = False

    def option_changed(self, name):
        if name not in WATCHED:
            return
        if self.running:
            self.again = True
        else:
            self.running = True
            self.svc.spawn(self.run())

    async def run(self):
        try:
            while True:
                self.again = False
                ok, text = await self.once()
                if not ok:
                    common.log("part_fault", "desk", "setup", "setup desktop --auto did not finish")
                    self.svc.tell(FAILED, True)         # the answer to the switch that was just pressed, and alone
                elif text:
                    self.svc.tell(text, True)           # what the run printed for the person, as one pop-up
                if not self.again:
                    break
        finally:
            self.running = False

    async def once(self):
        """(True, text) when the run ended with 0 within LIMIT, else (False, ""). The text is what the run printed for
        the person: its lines with the label taken off, cleaned, and joined; "" when it printed nothing."""
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, "-B", "-I", str(common.APP / "pocketside"), "setup", "desktop", "--auto",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        except OSError:
            return False, ""
        kept = bytearray()
        reader = asyncio.ensure_future(read_kept(proc.stdout, kept))
        try:
            await asyncio.wait_for(proc.wait(), LIMIT)
        except asyncio.TimeoutError:
            common.end_group(proc)
            await proc.wait()
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            return False, ""
        # The run has ended. Its last lines may still be in the pipe: they are read to the end, or for READ_GRACE s, so
        # a process of the run that still holds the pipe does not hold the service up.
        try:
            await asyncio.wait_for(reader, READ_GRACE)
        except asyncio.TimeoutError:
            pass
        return proc.returncode == 0, said(bytes(kept))


async def read_kept(stream, kept):
    """Reads the run's output to its end. The first CHARS bytes go into `kept`; the rest is read and dropped, so a run
    that writes more than that never waits on a full pipe."""
    while True:
        chunk = await stream.read(65536)
        if not chunk:
            return
        if len(kept) < CHARS:
            kept.extend(chunk[:CHARS - len(kept)])


def said(raw):
    """The lines of the run's output as one text for the person: the label taken off each line, each line cleaned as
    foreign text (no control characters, no direction overrides), empty lines dropped, the whole cut to CHARS."""
    lines = []
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.startswith(LABEL):
            line = line[len(LABEL):]
        line = alerts.clean(line, CHARS)
        if line:
            lines.append(line)
    return " ".join(lines)[:CHARS]
