# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Phone.locked and phone.secure are None on every new bridge connection and after a loss, until the phone's
lock line says otherwise."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

WORK = Path(tempfile.mkdtemp(prefix="coreb-lock-stale-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import link  # noqa: E402


class Writer:
    def __init__(self):
        self.closed = False

    def write(self, data):
        pass

    def close(self):
        self.closed = True

    def abort(self):
        self.closed = True

    async def drain(self):
        pass


class Parts:
    def each(self, hook, *args):
        return []


class Svc:
    def __init__(self):
        self.parts = Parts()
        self.tasks = set()

    def spawn(self, coro):
        t = asyncio.ensure_future(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    def publish(self):
        pass


async def scenario():
    svc = Svc()
    phone = link.Link(svc)

    def conn():
        w = Writer()
        reader = asyncio.StreamReader()
        return SimpleNamespace(reader=reader, writer=w, proto=1, version="0.1.0", kick=asyncio.Event(),
                               abort=w.abort)

    phone.phone["locked"], phone.phone["secure"] = True, True
    c1 = conn()
    task = asyncio.ensure_future(phone.serve_bridge(c1))
    await asyncio.sleep(0)
    L.check("a new bridge connection starts with phone.locked and phone.secure None",
            phone.phone["locked"] is None and phone.phone["secure"] is None,
            (phone.phone["locked"], phone.phone["secure"]))
    c1.reader.feed_data(json.dumps({"type": "lock", "locked": True, "secure": True}).encode() + b"\n")
    for _ in range(50):
        if phone.phone["locked"] is True:
            break
        await asyncio.sleep(0.02)
    L.check("the phone's lock line sets locked and secure",
            phone.phone["locked"] is True and phone.phone["secure"] is True,
            (phone.phone["locked"], phone.phone["secure"]))
    c1.reader.feed_eof()
    await asyncio.wait_for(task, 5)
    L.check("after a loss phone.locked and phone.secure are None",
            phone.phone["locked"] is None and phone.phone["secure"] is None,
            (phone.phone["locked"], phone.phone["secure"]))

    phone.phone["locked"], phone.phone["secure"] = True, True     # as if the old value had stayed
    c2 = conn()
    task = asyncio.ensure_future(phone.serve_bridge(c2))
    await asyncio.sleep(0)
    L.check("a second bridge connection clears a stale lock value again",
            phone.phone["locked"] is None and phone.phone["secure"] is None,
            (phone.phone["locked"], phone.phone["secure"]))
    c2.reader.feed_eof()
    await asyncio.wait_for(task, 5)


asyncio.run(scenario())
L.finish()
