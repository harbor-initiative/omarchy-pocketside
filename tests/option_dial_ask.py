#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dial behaviour table: a tel: link asks first and nothing goes to the phone before the press; the
question lives 60 s and a newer one replaces it; no or a late press does nothing and says "That has run out. Send it
again."; both cards are loud (omarchy-action) while quiet; a locked phone adds "Unlock your phone to see it."; the
screen's leave_app runs before the request and wake is false while the phone's window is open; lock during leave_app
or during the request sends nothing and shows no card; phone away, refused and an older phone part have their
sentences; and the number is in no log or state file."""
import asyncio
import json
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

SCREEN = '''import asyncio
import os
from pathlib import Path
import parts

FAKE = Path(os.environ.get("FAKE_DIR", "."))


class Part(parts.Part):
    def __init__(self, svc):
        self.svc = svc

    def names(self):
        return ["screen", "sound"]

    def state(self):
        opened = (FAKE / "screen_open").exists()
        return {"screen": {"state": "open" if opened else "closed", "error": None, "ratio": None, "corner": None},
                "sound": True}

    async def leave_app(self):
        with open(FAKE / "order.log", "a") as f:
            f.write("leave\\n")
        if (FAKE / "lock_on_leave").exists():
            self.svc.locked_file.write_text("yes")
        await asyncio.sleep(0)

    def start(self):
        pass

    async def stop(self):
        pass
'''

OLD = "Your phone's copy of Pocketside needs an update. Run pocketside update."
LATE = "That has run out. Send it again."
LOCKED = "Unlock this computer first."
AWAY = "Can't reach your phone."
FAILED = "That didn't work. Try again."
LOUD = "omarchy-action"


class Phone(L.Peer):
    def __init__(self, box, can=None, **kw):
        super().__init__(box, **kw)
        self.can = list(can or ["screen", "dial"])
        self.locked = False
        self.refuse = False
        self.hold = None
        self.reached = None
        self.reply_sent = None
        self.reply_watch = None
        self.dials = []
        self.order = None

    def send(self, m):
        super().send(m)
        if self.reply_sent is not None and isinstance(m, dict) and m.get("re") == self.reply_watch:
            self.reply_sent.set()

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["can"] = self.can
            return r
        if do == "dial":
            if self.order is not None:
                with open(self.order, "a") as f:
                    f.write("dial\n")
            if self.reached is not None:
                self.reached.set()
            if self.hold is not None:
                self.hold.wait(10)
            self.dials.append(m)
            if self.reply_sent is not None:
                self.reply_watch = m["id"]
            if self.refuse:
                return {"re": m["id"], "ok": False, "error": "failed"}
            return {"re": m["id"], "ok": True, "locked": self.locked}
        return super().answer(m)


def connect(box, **kw):
    p = Phone(box, **kw).dial()
    s = box.wait_state(lambda s: s["phone"]["bridge"] and s["phone"]["name"] == "Example phone", 8)
    if not s:
        raise AssertionError("the bridge did not connect")
    return p


def rows(box):
    p = box.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def question(box, body, wait=5):
    return L.until(wait, lambda: next((r for r in reversed(rows(box)) if r["body"] == body), None))


def new_question(box, number):
    r = box.cli("dial", "number", text=f"tel:{number}\n")
    row = question(box, f"Call {number} on your phone?")
    if r.returncode != 0 or not row:
        raise AssertionError((r.returncode, r.stdout, rows(box)[-2:]))
    argv = next(a[1][1:] for a in row["actions"] if a[0] == "Open dialler")
    n = argv[-1]
    return n, argv, row


def press(box, argv):
    return box.cli(*argv)


def before(box):
    return len(rows(box))


def said_after(box, mark, body):
    return L.until(5, lambda: next((r for r in rows(box)[mark:] if r["body"] == body), None))


def ping_count(peer):
    return sum(1 for m in peer.seen if m.get("do") == "ping")


def wait_pings(peer, n=1, limit=6):
    start = ping_count(peer)
    return L.until(limit, lambda: ping_count(peer) >= start + n)


box = L.Box(settings={"on": {"dial": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py")})
binp = box.dir / "dialbin"
binp.mkdir()
(binp / "xdg-mime").symlink_to(HERE / "_stand_xdg.py")
box.env["PATH"] = f"{binp}:{box.env['PATH']}"
(box.dir / "screen_stand.py").write_text(SCREEN)
box.stand_ins["screen"] = str(box.dir / "screen_stand.py")
box.start()
try:
    box.cli("locked", "no")
    L.check("on: the dial option loads",
            bool(box.wait_state(lambda s: s.get("on", {}).get("dial") is True and "dial" not in s.get("broken", []), 8)))
    p = connect(box)
    L.check("ready names dial once the bridge can dial",
            bool(box.wait_state(lambda s: "dial" in (s.get("ready") or []), 8)))
    L.check("the bridge greeting lists dial", any(m.get("do") == "hello" and m.get("options") == ["dial"]
                                                 for m in p.seen), [m for m in p.seen if m.get("do") == "hello"])

    # 1. question first, nothing sent before the press; No drops it; a late press says run out
    n, argv, qrow = new_question(box, "5550100")
    L.check("question card: Call NUMBER on your phone?, Open dialler and No, 60 s",
            [a[0] for a in qrow["actions"]] == ["Open dialler", "No"] and qrow["expire"] == 60000, qrow)
    no_argv = next(a[1][1:] for a in qrow["actions"] if a[0] == "No")
    L.check("nothing goes to the phone before the button",
            bool(wait_pings(p)) and p.dials == [], p.dials)
    r = press(box, no_argv)
    L.check("No dismisses the question and sends nothing", r.returncode == 0 and p.dials == [], (r.returncode, p.dials))
    mark = before(box)
    r = press(box, argv)
    fail = said_after(box, mark, LATE)
    L.check("a late Open dialler says That has run out. Send it again. and sends nothing",
            r.returncode == 1 and r.stdout.strip() == LATE and bool(fail) and p.dials == [],
            (r.returncode, r.stdout, fail, p.dials))

    # 2. the press sends the number and wake, then the ready card
    n, argv, _ = new_question(box, "5550111")
    r = press(box, argv)
    L.until(5, lambda: len(p.dials) == 1)
    ready = L.until(5, lambda: next((x for x in rows(box) if "Ready to call on your phone" in x["summary"]
                                     and x["body"] == "5550111"), None))
    L.check("Open dialler sends number and wake True to the bridge and shows Ready to call on your phone, NUMBER",
            r.returncode == 0 and p.dials[0].get("number") == "5550111" and p.dials[0].get("wake") is True
            and bool(ready), (r.returncode, p.dials, ready))

    # 3. both cards are loud (omarchy-action) while quiet
    quiet = box.home / ".local/state/omarchy/notifications/quiet.json"
    quiet.parent.mkdir(parents=True, exist_ok=True)
    quiet.write_text(json.dumps({"dnd": True}))
    n, argv, qrow = new_question(box, "5550122")
    r = press(box, argv)
    L.until(5, lambda: len(p.dials) == 2)
    ready = L.until(5, lambda: next((x for x in rows(box) if "Ready to call on your phone" in x["summary"]
                                     and x["body"] == "5550122"), None))
    L.check("while quiet, both the question and the ready card are loud (omarchy-action)",
            qrow.get("app") == LOUD and bool(ready) and ready.get("app") == LOUD,
            (qrow.get("app"), ready and ready.get("app"), rows(box)[-3:]))
    quiet.write_text(json.dumps({"dnd": False}))

    # 4. a locked phone adds one line to the ready card
    p.locked = True
    n, argv, _ = new_question(box, "5550133")
    r = press(box, argv)
    ready = L.until(5, lambda: next((x for x in rows(box) if "Ready to call on your phone" in x["summary"]
                                     and x["body"].startswith("5550133")), None))
    L.check("a locked phone: the ready card also says Unlock your phone to see it.",
            bool(ready) and "5550133" in ready["body"] and "Unlock your phone to see it." in ready["body"],
            ready)
    p.locked = False

    # 5. duplicate press of the same button: only one dial
    n, argv, _ = new_question(box, "5550144")
    before_count = len(p.dials)
    r1 = press(box, argv)
    r2 = press(box, argv)
    L.until(5, lambda: len(p.dials) == before_count + 1)
    L.check("a second press of the same button says run out and sends nothing more",
            r1.returncode == 0 and r2.returncode == 1 and r2.stdout.strip() == LATE
            and len(p.dials) == before_count + 1, (r1.returncode, r2.returncode, r2.stdout, len(p.dials)))

    # 6. phone away: the question still shows; the press says Can't reach your phone.
    p.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)
    mark = before(box)
    n, argv, _ = new_question(box, "5550155")
    r = press(box, argv)
    fail = said_after(box, mark, AWAY)
    L.check("phone away: Open dialler says Can't reach your phone. and sends nothing",
            r.returncode == 1 and r.stdout.strip() == AWAY and bool(fail), (r.returncode, r.stdout, fail))

    # 7. older phone part (can lacks dial): not ready, command says the core's phone_old sentence
    old = connect(box, can=["screen"])
    mark = before(box)
    r = box.cli("dial", "number", text="tel:5550166\n")
    fail = said_after(box, mark, OLD)
    L.check("older phone part: dial number says the core's update sentence and asks no question",
            r.returncode == 1 and r.stdout.strip() == OLD and bool(fail)
            and not any("Call 5550166" in x["body"] for x in rows(box)), (r.returncode, r.stdout, fail))
    old.close()
    box.wait_state(lambda s: not s["phone"]["bridge"], 8)

    # 8. a refused start says That didn't work. Try again.
    p = connect(box)
    p.refuse = True
    mark = before(box)
    n, argv, _ = new_question(box, "5550177")
    r = press(box, argv)
    fail = said_after(box, mark, FAILED)
    L.check("a refused start shows That didn't work. Try again.", r.returncode == 0 and bool(fail) and len(p.dials) == 1,
            (r.returncode, fail, p.dials))
    p.refuse = False

    # 9. leave_app first, and wake false while the phone window is open
    order = box.fake_dir / "order.log"
    if order.exists():
        order.unlink()
    p.order = str(order)
    n, argv, _ = new_question(box, "5550188")
    r = press(box, argv)
    L.until(5, lambda: len(p.dials) == 2)
    lines = order.read_text().splitlines() if order.exists() else []
    L.check("leave_app runs before the bridge request, and wake is True with no phone window",
            lines == ["leave", "dial"] and p.dials[-1].get("number") == "5550188" and p.dials[-1].get("wake") is True,
            (lines, p.dials[-1]))
    (box.fake_dir / "screen_open").write_text("")
    order.unlink()
    n, argv, _ = new_question(box, "5550199")
    r = press(box, argv)
    L.until(5, lambda: len(p.dials) == 3)
    L.check("with the phone window open (screen), wake is False",
            p.dials[-1].get("number") == "5550199" and p.dials[-1].get("wake") is False, p.dials[-1])
    (box.fake_dir / "screen_open").unlink()

    # 10. computer locks during leave_app: nothing is sent and no ready card shows
    (box.fake_dir / "lock_on_leave").write_text("")
    before_count = len(p.dials)
    mark = before(box)
    order_lines = len(order.read_text().splitlines()) if order.exists() else 0
    lock_file = box.pocketside_run / "locked"
    n, argv, _ = new_question(box, "5550200")
    r = press(box, argv)
    left = L.until(5, lambda: (len(order.read_text().splitlines()) if order.exists() else 0) > order_lines
                              and lock_file.exists() and lock_file.read_text() == "yes")
    L.check("lock during leave_app: nothing is sent and no ready card is shown",
            r.returncode == 0 and bool(left) and bool(wait_pings(p)) and len(p.dials) == before_count
            and not any("5550200" in x["body"] for x in rows(box)[mark:] if "Ready" in x["summary"]),
            (r.returncode, left, p.dials, rows(box)[mark:]))
    (box.fake_dir / "lock_on_leave").unlink()
    box.cli("locked", "no")
    L.check("after the unlock, no card that was refused by the lock appears later",
            bool(wait_pings(p))
            and not any("5550200" in x["body"] for x in rows(box)[mark:] if "Ready" in x["summary"]),
            rows(box)[mark:])

    # 11. computer locks during the bridge wait: no ready card after the answer
    hold, reached, sent = threading.Event(), threading.Event(), threading.Event()
    p.hold, p.reached, p.reply_sent = hold, reached, sent
    mark = before(box)
    n, argv, _ = new_question(box, "5550211")
    r = press(box, argv)
    L.check("the dial request reaches the bridge and is held there", reached.wait(5), p.seen[-2:])
    locked = box.cli("locked", "yes")
    L.check("the computer is locked before the bridge answers",
            locked.returncode == 0 and bool(L.until(5, lambda: (box.state() or {}).get("locked") is True)),
            (locked.returncode, (box.state() or {}).get("locked")))
    hold.set()
    L.check("the bridge sent its answer after the lock", sent.wait(5), p.seen[-2:])
    p.hold = p.reached = p.reply_sent = None
    # two heartbeats after the answer: the second proves the service read it and ran the press task
    ok = wait_pings(p, 2)
    L.check("lock during the bridge wait: no ready card after the answer",
            bool(ok) and not any("5550211" in x["body"] for x in rows(box)[mark:] if "Ready" in x["summary"]),
            (ok, rows(box)[mark:]))
    box.cli("locked", "no")

    # 12. lock with the question up: the question is dropped; yes while locked says locked; after unlock it is late
    n, argv, _ = new_question(box, "5550222")
    box.cli("locked", "yes")
    before_count = len(p.dials)
    r = press(box, argv)
    L.check("yes while locked says Unlock this computer first. and sends nothing",
            r.returncode == 1 and r.stdout.strip() == LOCKED and len(p.dials) == before_count,
            (r.returncode, r.stdout, len(p.dials)))
    box.cli("locked", "no")
    mark = before(box)
    r = press(box, argv)
    fail = said_after(box, mark, LATE)
    L.check("after the lock dropped the question, its late press says run out and sends nothing",
            r.returncode == 1 and r.stdout.strip() == LATE and bool(fail) and len(p.dials) == before_count,
            (r.returncode, r.stdout, fail, p.dials))

    # 13. a newer question replaces the older one; the older button is late
    n1, argv1, _ = new_question(box, "5550233")
    n2, argv2, _ = new_question(box, "5550244")
    L.check("a newer question has a new id", n1 != n2, (n1, n2))
    before_count = len(p.dials)
    mark = before(box)
    r = press(box, argv1)
    fail = said_after(box, mark, LATE)
    L.check("the replaced question's button says run out and sends nothing",
            r.returncode == 1 and r.stdout.strip() == LATE and bool(fail) and len(p.dials) == before_count,
            (r.returncode, r.stdout, fail))
    r = press(box, argv2)
    L.until(5, lambda: len(p.dials) == before_count + 1)
    L.check("the newer question's button sends only its own number",
            r.returncode == 0 and len(p.dials) == before_count + 1 and p.dials[-1].get("number") == "5550244",
            (r.returncode, p.dials))

    # 14. the number is in no event log, state or other file under state/config, and no card was refused by the bus
    logged = box.log() + (box.pocketside_run / "state.json").read_text()
    numbers = ["5550100", "5550111", "5550122", "5550133", "5550144", "5550155", "5550166", "5550177",
               "5550188", "5550199", "5550200", "5550211", "5550222", "5550233", "5550244"]
    files = [p for base in (box.dir / "state", box.dir / "config") for p in base.rglob("*") if p.is_file()]
    leaked = [n for n in numbers if n in logged or any(n in p.read_text(errors="ignore") for p in files)]
    refused = box.fake_dir / "notify.refused"
    L.check("no number is in the log, the state or a file under state/config, and no card was refused",
            not leaked and not refused.exists(), (leaked, refused.exists() and refused.read_text()[:200]))
finally:
    box.close()

# 15. the 60 s question expires: a late press answers run out; no task was started
sys.path.insert(0, str(L.SRC / "service"))
import parts  # noqa: E402
folder = L.SRC / "options" / "dial"
parts.load_file("option_dial_expire", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_dial_expire"]


class FakeAlerts:
    def __init__(self):
        self.cards = []

    def popup(self, key, body, buttons, app_name=None):
        self.cards.append((key, body, buttons, app_name))


class FakeSvc:
    def __init__(self):
        self.alerts = FakeAlerts()
        self.loud = lambda: None

        class Link:
            can = {"bridge": frozenset({"dial"})}

            def connected(self):
                return True

        self.link = Link()
        self.tasks = []

    def locked(self):
        return False

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def spawn(self, coro):
        coro.close()
        raise AssertionError("a task was started for an expired question")


async def expired():
    svc = FakeSvc()
    part = mod.Option(svc)
    ok, text = part.command(["dial", "number"], "5550255")
    n = str(part.question["n"])
    part.question["until"] = time.monotonic() - 1
    ok2, text2 = part.command(["dial", "yes", n], None)
    ok3, text3 = part.command(["dial", "no", n], None)
    return ok, text, ok2, text2, ok3, text3, len(svc.alerts.cards), svc.alerts.cards


res = asyncio.run(expired())
L.check("an expired question refuses both yes and no with run out and starts no task",
        res[0] is True and res[2] is False and res[3] == LATE and res[4] is False and res[5] == LATE,
        res)
L.finish()
