#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shutdown of the files part with a photo-list timer and a worker running: the timer is cancelled, not awaited in
gather, so stop ends without a TypeError and every task is cancelled."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-files-stop-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import files  # noqa: E402


class Link:
    def connected(self):
        return True


class Svc:
    def __init__(self):
        self.link = Link()

    def locked(self):
        return False

    def option(self, name):
        return False

    def publish(self):
        pass


async def case():
    loop = asyncio.get_running_loop()
    part = files.Part(Svc())
    part.idle = loop.call_later(100, lambda: None)
    part.listing = asyncio.create_task(asyncio.sleep(100))
    part.workers["to_phone"] = asyncio.create_task(asyncio.sleep(100))
    listing, worker = part.listing, part.workers["to_phone"]
    timer = part.idle
    error = None
    try:
        await part.stop()
    except Exception as e:
        error = e
    return error, timer.cancelled(), listing.cancelled(), worker.cancelled(), part


error, timer_cancelled, listing_cancelled, worker_cancelled, part = asyncio.run(case())
L.check("files.stop with a photo-list timer does not raise", error is None, repr(error))
L.check("files.stop cancels the photo-list timer", timer_cancelled)
L.check("files.stop cancels the photo listing and worker tasks", listing_cancelled and worker_cancelled)
L.check("files.stop leaves no workers or listing behind", part.workers == {} and part.listing is None)
L.finish()
