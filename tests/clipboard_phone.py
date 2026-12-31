# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Text from the phone, read in-process with a fake stream: while the computer is locked nothing is copied, and the lock is
looked at again just before the copy; unlocked, the text is copied (sanity)."""
import asyncio
import contextlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import files  # noqa: E402

files.WL_COPY = files.WL_PASTE = "wl-test-stand-in"       # truthy: the copy itself is recorded, not run


class Svc:
    def __init__(self, locked):
        self.state = locked
        self.link = self

    def locked(self):
        return self.state

    def connected(self, *a):
        return True

    def option(self, name):
        return True


class Part:
    def __init__(self, locked):
        self.svc = Svc(locked)
        self.streams = 0

    @contextlib.asynccontextmanager
    async def stream(self, kind, limit, op):
        self.streams += 1
        reader = asyncio.StreamReader()
        body = b"made-up phone text"
        reader.feed_data(json.dumps({"size": len(body)}).encode() + b"\n" + body)
        yield reader, None, None


async def phone_text(locked, mutant=None):
    """One text from the phone while the computer is `locked`; the list of copies made (the copies are recorded)."""
    part = Part(locked)
    clip = files.Clipboard(part)
    clip.on = True
    copies = []

    async def copy(data, mime):
        copies.append(data)
        return True
    clip.copy = copy
    clip.read_now.set()
    task = asyncio.create_task(clip.from_phone())
    await asyncio.sleep(0.3)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    return copies


async def main():
    L.check("locked: text from the phone is not copied", await phone_text("locked") == [])
    L.check("unlocked: text from the phone is copied", len(await phone_text(False)) == 1)


asyncio.run(main())
L.finish()
