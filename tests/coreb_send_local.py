# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Where check_address says local, page asks parts.send_local(text, front); when it gives None the old
sentence stands; a refusal from the part is said in one sentence."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="coreb-send-local-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import page  # noqa: E402

LOGS = []
page.log = lambda *args: LOGS.append(args)


class Parts:
    def __init__(self):
        self.calls = []
        self.answer = None

    def send_local(self, text, front):
        self.calls.append((text, front))
        return self.answer


class Link:
    def __init__(self):
        self.can = {"bridge": frozenset({"open-link"})}
        self.requests = []

    def connected(self):
        return True

    async def request(self, verb, **kw):
        self.requests.append((verb, kw))
        return {"ok": True}


class Svc:
    def __init__(self):
        self.parts = Parts()
        self.link = Link()
        self.tells = []
        self.tasks = []

    def locked(self):
        return False

    def spawn(self, coro):
        t = asyncio.ensure_future(coro)
        self.tasks.append(t)
        return t

    def tell(self, text, pressed=False):
        self.tells.append((text, pressed))

    def part(self, name):
        return None


svc = Svc()
part = page.Part(svc)
url = "http://localhost:8080/page"

svc.parts.answer = (True, "accepted")
ok, text = part.command(["page"], said=url)
L.check("a local address on standard input is handed to send_local with front False",
        (ok, text) == (True, "accepted") and svc.parts.calls == [(url, False)], (ok, text, svc.parts.calls))

svc.parts.calls.clear()
svc.parts.answer = None
ok, text = part.command(["page"], said=url)
L.check("send_local None gives the old local sentence",
        (ok, text) == (False, page.TEXT["local"]) and svc.parts.calls == [(url, False)], (ok, text, svc.parts.calls))
L.check("the old local sentence is unchanged", page.TEXT["local"] == "That page lives only on this computer.")

svc.parts.calls.clear()
ok, text = part.command(["page"], said="javascript:alert(1)")
L.check("a non-local bad address never asks send_local",
        (ok, text) == (False, page.TEXT["not_web"]) and svc.parts.calls == [], (ok, text, svc.parts.calls))

svc.parts.calls.clear()
svc.parts.answer = (True, "")
asyncio.run(part.send_page(url, front=True))
L.check("a local address from the browser in front asks send_local with front True",
        svc.parts.calls == [(url, True)], svc.parts.calls)
L.check("a local page does not use open-link or the phone's window", svc.link.requests == [], svc.link.requests)

svc.parts.calls.clear()
svc.tells.clear()
svc.parts.answer = (False, "That port controls a browser or a program, so it stays here.")
asyncio.run(part.press(url))
L.check("a send_local refusal is said in the part's own sentence",
        svc.tells == [("That port controls a browser or a program, so it stays here.", True)], svc.tells)

svc.parts.answer = None
svc.tells.clear()
asyncio.run(part.press(url))
L.check("send_local None on a press gives the old local sentence",
        svc.tells == [(page.TEXT["local"], True)], svc.tells)
L.finish()
