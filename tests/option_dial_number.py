#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The dial command and number table end to end: a good tel: link asks its question card with the normalised number,
a bad one answers "That isn't a phone number." and shows no question; dial link URL is the same as dial number with
the address on standard input; the number reaches the bridge only after "Open dialler", and is in no log or state."""
import json
import sys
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
        await asyncio.sleep(0)

    def start(self):
        pass

    async def stop(self):
        pass
'''


class Phone(L.Peer):
    def __init__(self, box, can=None, **kw):
        super().__init__(box, **kw)
        self.can = list(can or ["screen", "dial"])
        self.locked = False
        self.refuse = False
        self.delay = 0.0
        self.dials = []

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = super().answer(m)
            r["can"] = self.can
            return r
        if do == "dial":
            if self.delay:
                time.sleep(self.delay)
            self.dials.append(m)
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

    good = [
        ("tel:5550100", "5550100"),
        ("tel:+44%20(0)20%207946%200123", "+442079460123"),
        ("tel:1%2A%2306%23", "1*#06#"),
        ("555*12#", "555*12#"),
    ]
    for text, want in good:
        before = len([r for r in rows(box) if r["body"].startswith("Call ")])
        r = box.cli("dial", "number", text=text + "\n")
        L.until(4, lambda: any(x["body"] == f"Call {want} on your phone?" for x in rows(box)))
        latest = [x for x in rows(box) if x["body"] == f"Call {want} on your phone?"]
        L.check(f"dial number {text!r}: accepted and asks with the normalised number {want}",
                r.returncode == 0 and bool(latest),
                (r.returncode, r.stdout, latest[-1:] if latest else rows(box)[-2:]))
        card = latest[-1] if latest else {}
        labels = [a[0] for a in card.get("actions", [])]
        cmds = [a[1][1:] for a in card.get("actions", [])]
        L.check(f"{text!r}: the question has Open dialler and No, a 60 s expiry",
                labels == ["Open dialler", "No"] and cmds[0][:2] == ["dial", "yes"] and cmds[1][:2] == ["dial", "no"]
                and card.get("expire") == 60000, card)
    L.check("nothing went to the phone before the press", p.dials == [], p.dials)

    bads = ["tel:abc", "tel:*#06#", "tel:" + "1" * 21, "12+34", "", None]
    for bad in bads:
        before_q = len([r for r in rows(box) if r["body"].startswith("Call ")])
        before_n = len(rows(box))
        r = box.cli("dial", "number", text=("" if bad is None else bad) + "\n")
        said = L.until(4, lambda: any(x["body"] == "That isn't a phone number." for x in rows(box)[before_n:]))
        L.check(f"bad number {bad!r}: says That isn't a phone number. and makes no question",
                r.returncode == 1 and r.stdout.strip() == "That isn't a phone number." and bool(said)
                and len([x for x in rows(box) if x["body"].startswith("Call ")]) == before_q,
                (r.returncode, r.stdout, rows(box)[before_n:]))
    L.check("bad numbers never reached the bridge", p.dials == [], p.dials)

    before_n = len(rows(box))
    r = box.cli("dial", "number", text="5" * 201 + "\n")
    L.check("more than 200 characters on standard input is refused by the command", r.returncode == 1
            and r.stdout.strip() == "That is too long." and len(rows(box)) == before_n, (r.returncode, r.stdout))

    r = box.cli("dial", "link", "tel:+15550100")
    last = rows(box)[-1]
    L.check("dial link URL asks the question with the address as dial number input",
            r.returncode == 0 and last["body"] == "Call +15550100 on your phone?", (r.returncode, last))
    yes = [a[1][1:] for a in last["actions"] if a[0] == "Open dialler"][0]
    r = box.cli(*yes)
    L.until(5, lambda: len(p.dials) >= 1)
    L.check("pressing Open dialler sends the normalised number to the bridge with wake",
            r.returncode == 0 and len(p.dials) == 1 and p.dials[0].get("number") == "+15550100"
            and p.dials[0].get("wake") is True, (r.returncode, p.dials))
    ready = L.until(5, lambda: next((x for x in rows(box) if "Ready to call on your phone" in x["summary"]), None))
    L.check("the ready card names the number and the phone", bool(ready) and ready["body"].splitlines()[0] == "+15550100",
            ready or rows(box)[-2:])
    text = box.log() + (box.pocketside_run / "state.json").read_text()
    L.check("the number is in no event log line and not in the state file",
            "+15550100" not in text and "+442079460123" not in text and "5550100" not in text, text[-200:])
finally:
    box.close()
L.finish()
