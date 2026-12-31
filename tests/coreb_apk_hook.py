# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""After all paths are checked, an .apk (any case) is offered to parts.apk; True keeps it out of the files
queue; False queues it as any file; a folder among the paths offers nothing."""
import collections
import os
import shutil
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-apk-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import files  # noqa: E402

SRC = WORK / "files"
SRC.mkdir()
upper = SRC / "App.APk"
lower = SRC / "other.apk"
plain = SRC / "doc.txt"
folder = SRC / "folder"
folder.mkdir()
for p in (upper, lower, plain):
    p.write_bytes(b"made-up bytes")


class FakeParts:
    def __init__(self):
        self.calls = []
        self.take = {str(upper)}

    def apk(self, path):
        self.calls.append(path)
        return path in self.take


class Svc:
    def __init__(self):
        self.parts = FakeParts()
        self.link = type("Link", (), {"connected": lambda self: True})()

    def locked(self):
        return False


svc = Svc()
part = files.Part.__new__(files.Part)
part.svc = svc
part.queues = {"to_phone": collections.deque(), "from_phone": collections.deque()}
part.work = lambda direction, job: part.queues[direction].append(job)

ok, text = part.send([str(upper), str(lower), str(plain)])
L.check("send accepts the files", ok and text == "", (ok, text))
L.check("every .apk is offered to parts.apk, the other file is not",
        svc.parts.calls == [str(upper), str(lower)], svc.parts.calls)
L.check("an .apk that the kit takes is not queued here; the refused one and the other file are",
        list(part.queues["to_phone"]) == [str(lower), str(plain)], list(part.queues["to_phone"]))

svc.parts.calls.clear()
part.queues["to_phone"].clear()
ok, text = part.send([str(upper), str(folder)])
L.check("a folder among the paths refuses the send before any .apk is offered",
        not ok and text == files.TEXT["folder"] and svc.parts.calls == []
        and not part.queues["to_phone"], (ok, text, svc.parts.calls, part.queues))
ok, text = part.send([str(upper), str(SRC / "missing.apk")])
L.check("a missing path refuses the send before any .apk is offered",
        not ok and text == files.TEXT["missing"] and svc.parts.calls == []
        and not part.queues["to_phone"], (ok, text, svc.parts.calls, part.queues))
shutil.rmtree(WORK, ignore_errors=True)
L.finish()
