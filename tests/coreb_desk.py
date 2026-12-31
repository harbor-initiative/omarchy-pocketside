# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""WATCHED includes dial and folio; switch calls option_changed(name) for them before asking for the restart, and
the desktop part starts a run for them."""
import json
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-desk-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import parts  # noqa: E402
import service  # noqa: E402
import desk  # noqa: E402

L.check("desk.WATCHED is keys, dock, dial and folio", desk.WATCHED == ("keys", "dock", "dial", "folio"), desk.WATCHED)

ROOT = WORK / "options"
ROOT.mkdir()
for name in ("dial", "folio", "lock"):
    folder = ROOT / name
    folder.mkdir(mode=0o700)
    (folder / "option.json").write_text(json.dumps({"name": name, "title": name, "says": f"The {name} option.",
                                                     "needs": [], "programs": [], "packages": [], "android": [34, 37],
                                                     "root": False, "tested": ""}))
parts.OPTIONS_DIR = ROOT

events = []
svc = service.Service.__new__(service.Service)
svc.settings = {"alerts": True, "on": {"dial": False, "folio": False, "lock": False}}
svc.restart_for = None


class FakeParts:
    impossible = set()

    def option_names(self):
        return ["dial", "folio", "lock"]

    def hold(self):
        return None

    def each(self, hook, *args):
        events.append((hook, args, svc.restart_for))

    def missing_programs(self, name):
        return [], ""


svc.parts = FakeParts()
svc.needs_of = lambda name: []


def save(change):
    events.append(("save",))
    change(svc.settings)
    return True


svc.save = save
service.log = lambda form, *values: events.append(("log", form, values))

for name in ("dial", "folio"):
    events.clear()
    svc.restart_for = None
    ok, text = svc.switch(name, True)
    changes = [e for e in events if e[0] == "option_changed"]
    L.check(f"switching {name} on records option_changed({name}) before the restart is asked",
            ok and changes == [("option_changed", (name,), None)] and svc.restart_for == name,
            (ok, text, events, svc.restart_for))
    events.clear()
    svc.restart_for = None
    ok, text = svc.switch(name, False)
    changes = [e for e in events if e[0] == "option_changed"]
    L.check(f"switching {name} off records option_changed({name}) before the restart is asked",
            ok and changes == [("option_changed", (name,), None)] and svc.restart_for == name,
            (ok, text, events, svc.restart_for))

events.clear()
svc.restart_for = None
ok, text = svc.switch("lock", True)
L.check("switching another option does not call option_changed for the desktop part",
        ok and not any(e[0] == "option_changed" for e in events), (ok, text, events))


class DSvc:
    def __init__(self):
        self.tasks = []
        self.told = []

    def spawn(self, coro):
        self.tasks.append(coro)
        coro.close()

    def tell(self, text, pressed=False):
        self.told.append(text)


for name in ("dial", "folio"):
    dsvc = DSvc()
    part = desk.Part(dsvc)
    part.option_changed(name)
    L.check(f"the desktop part starts a run for {name}", part.running and len(dsvc.tasks) == 1, part.running)
dsvc = DSvc()
part = desk.Part(dsvc)
part.option_changed("screen")
L.check("the desktop part ignores another name", not part.running and dsvc.tasks == [], dsvc.tasks)
L.finish()
