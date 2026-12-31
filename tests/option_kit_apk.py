#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The install rows of the kit: an .apk is uploaded, its own label/package/signer are on the card before every
install, the install waits for the button, test-only files name the test build and send test true, normal files send
test false, Just send keeps the file in Downloads, the installer's refusals have their sentences, apk open/forget
work, and a card that ran out or no card at all installs nothing."""
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as FP  # noqa: E402

SIGNER = "00112233445566778899aabbccddeeff" * 2
OTHER = "ffeeddccbbaa99887766554433221100" * 2
GROUPS = "0011 2233 4455 6677"
RUN_OUT = "That has run out. Send it again."
KEPT = "{} is in your phone's Downloads. It wasn't installed."
LOCKED_PHONE = "Unlock your phone, then try again. {} is in its Downloads."


class KitPhone(FP.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.info = {"package": "com.example.app", "label": "Example App", "version": "2.1", "code": 21,
                     "signer": SIGNER, "test": False, "debug": True, "have": None}
        self.sha = None
        self.installs, self.keeps, self.drops, self.opens = [], [], [], []
        self.install_reply = {"ok": True}
        self.open_reply = {"ok": True}
        self.info_error = None
        self.have = None
        self.file_name = "0123456789abcdef"

    def answer(self, m):
        if self.silent:
            return None
        do = m.get("do")
        if do == "hello":
            r = L.Peer.answer(self, m)
            r["can"] = ["screen", "kit", "doors"]
            return r
        if do == "look":
            return {"re": m["id"], "ok": True, "dark": False, "held": False, "base": "light",
                    "mine": {"dark": None, "text": False}}
        if do == "apk-info":
            if self.info_error:
                return {"re": m["id"], "ok": False, "error": self.info_error}
            d = {"re": m["id"], "ok": True, "sha": self.sha, **self.info}
            d["have"] = self.have
            return d
        if do == "apk-install":
            self.installs.append(m)
            return {"re": m["id"], **self.install_reply}
        if do == "apk-keep":
            self.keeps.append(m)
            return {"re": m["id"], "ok": True, "listed": True}
        if do == "apk-drop":
            self.drops.append(m)
            return {"re": m["id"], "ok": True}
        if do == "kit-open":
            self.opens.append(m)
            return {"re": m["id"], **self.open_reply}
        return super().answer(m)

    def verb_put(self, m):
        sock = self.dial_data(m["ticket"])
        try:
            body = FP.read_exact(sock, m["size"])
            digest = FP.read_exact(sock, 32)
        finally:
            sock.close()
        if digest != hashlib.sha256(body).digest():
            return {"ok": False, "error": "checksum"}
        self.sha = hashlib.sha256(body).hexdigest()
        if m.get("to") == "kit":
            return {"ok": True, "file": self.file_name}
        return {"ok": True, "name": m["name"], "listed": True}


def rows(box):
    p = box.fake_dir / "notify.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def card(box, pred, wait=6):
    return L.until(wait, lambda: next((r for r in reversed(rows(box)) if pred(r)), None))


def question(box, title, wait=6):
    return card(box, lambda r: r.get("summary") == title, wait)


def connect(box):
    p = KitPhone(box).dial()
    box.wait_state(lambda s: s["phone"]["bridge"] and "kit" in s.get("ready", []), 8)
    return p


def send_file(box, path, phone):
    path.write_bytes(b"PK\x03\x04" + b"x" * 100)
    n = len(phone.installs) + len(phone.keeps) + len(phone.drops)
    r = box.cli("send", str(path))
    if r.returncode != 0:
        raise AssertionError((r.returncode, r.stdout, r.stderr))
    return n


def press(box, argv):
    return box.cli(*argv[1:])


SCREEN = '''import parts
class Part(parts.Part):
    def __init__(self, svc):
        super().__init__(svc)
    def names(self):
        return ["screen", "sound"]
    def state(self):
        return {"screen": {"state": "closed", "error": None, "ratio": None, "corner": None}, "sound": True}
    async def leave_app(self):
        pass
'''
box = L.Box(settings={"on": {"kit": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py")})
(box.dir / "screen_stand.py").write_text(SCREEN)
box.stand_ins["screen"] = str(box.dir / "screen_stand.py")
box.start()
try:
    box.command(["locked", "no"])
    phone = connect(box)
    apk = box.dir / "my-file.apk"
    send_file(box, apk, phone)
    q = question(box, "Install Example App 2.1 on your phone?")
    L.check("normal file: card names the app's own label and version, not the file name",
            bool(q) and "my-file" not in q["summary"], q)
    L.check("card body: package, signer as four groups of four hex, and new on your phone",
            bool(q) and q["body"] == f"com.example.app · signed by {GROUPS} · new on your phone", q and q["body"])
    L.check("card buttons Install and Just send, click does nothing, lives 30 s, loud",
            bool(q) and [a[0] for a in q["actions"]] == ["Install", "Just send"]
            and q["click"] is False and q["expire"] == 30000 and q["app"] == "omarchy-action", q)
    L.check("break: no card shown means no install: nothing reached apk-install before the press",
            phone.installs == [] and phone.keeps == [] and phone.drops == [], phone.installs)
    L.check("the log says kit: apk asked once", box.log().count("option kit: apk asked") == 1, box.log()[-300:])
    install_argv = next(a[1] for a in q["actions"] if a[0] == "Install")
    r = press(box, install_argv)
    L.check("pressing Install is accepted", r.returncode == 0, (r.returncode, r.stdout))
    L.check("apk-install follows with file, sha, test false and no first field",
            bool(L.until(6, lambda: len(phone.installs) == 1))
            and set(phone.installs[0]) == {"id", "do", "file", "sha", "test"}
            and phone.installs[0]["file"] == phone.file_name and phone.installs[0]["sha"] == phone.sha
            and phone.installs[0]["test"] is False, phone.installs)
    L.check("break: -t for a normal file: test is false for a normal build",
            phone.installs and phone.installs[0]["test"] is False, phone.installs)
    ok_card = card(box, lambda r: r.get("summary") == "Example App 2.1 is on your phone")
    L.check("install success card with Open", bool(ok_card)
            and [a[0] for a in ok_card["actions"]] == ["Open"]
            and ok_card["actions"][0][1][1:] == ["apk", "open", "com.example.app"], ok_card)
    s = box.wait_state(lambda s: s.get("kit", {}).get("apps") == [{"package": "com.example.app", "name": "Example App"}], 5)
    L.check("state names the app from here", bool(s), s and s.get("kit"))
    box.command(["locked", "yes"])
    locked_state = box.wait_state(lambda s: s.get("kit", {}).get("apps") == []
                                  and s.get("kit", {}).get("said") is None, 5)
    L.check("while locked the state shows no apps and no said", bool(locked_state),
            locked_state and locked_state.get("kit"))
    box.command(["locked", "no"])
    box.wait_state(lambda s: len(s.get("kit", {}).get("apps") or []) == 1, 5)
    saved = json.loads((box.state_dir / "kit.json").read_text())
    L.check("memory keeps signer, name and time",
            saved["apps"]["com.example.app"]["signer"] == SIGNER
            and saved["apps"]["com.example.app"]["name"] == "Example App", saved)
    L.check("the log says kit: apk installed", box.log().count("option kit: apk installed") == 1, box.log()[-300:])

    # same signer already installed: the card says so
    phone.have = {"code": 20, "signer": SIGNER}
    before = len(rows(box))
    send_file(box, box.dir / "second.apk", phone)
    same = L.until(6, lambda: next((r for r in rows(box)[before:]
                                    if r.get("summary") == "Install Example App 2.1 on your phone?"), None))
    L.check("an installed app with the same signer says same signer as the one installed",
            bool(same) and same["body"].endswith("same signer as the one installed"), same and same["body"])
    no_argv = next(a[1] for a in same["actions"] if a[0] == "Just send")
    mark = len(rows(box))
    r = press(box, no_argv)
    L.check("Just send keeps the file: apk-keep gets file and name",
            r.returncode == 0 and bool(L.until(6, lambda: len(phone.keeps) == 1))
            and phone.keeps[0]["file"] == phone.file_name and phone.keeps[0]["name"] == "second.apk",
            (r.returncode, phone.keeps))
    kept = L.until(6, lambda: next((r for r in rows(box)[mark:]
                                    if r.get("body") == KEPT.format("second.apk")), None))
    L.check("kept sentence names the file and says it was not installed", bool(kept), kept)
    L.check("the log says kit: apk kept", box.log().count("option kit: apk kept") == 1, box.log()[-300:])

    # different signer
    phone.have = {"code": 20, "signer": OTHER}
    before = len(rows(box))
    send_file(box, box.dir / "third.apk", phone)
    diff = L.until(6, lambda: next((r for r in rows(box)[before:]
                                    if r.get("summary") == "Install Example App 2.1 on your phone?"), None))
    L.check("an installed app with another signer says NOT the signer of the one installed",
            bool(diff) and diff["body"].endswith("NOT the signer of the one installed"), diff and diff["body"])
    press(box, next(a[1] for a in diff["actions"] if a[0] == "Just send"))
    L.until(6, lambda: len(phone.keeps) == 2)

    # test-only file: title says test build, install sends test true
    phone.have = None
    phone.info = {"package": "com.example.test", "label": "Test App", "version": "2.3", "code": 23,
                  "signer": SIGNER, "test": True, "debug": True, "have": None}
    before = len(rows(box))
    send_file(box, box.dir / "test.apk", phone)
    tq = L.until(6, lambda: next((r for r in rows(box)[before:]
                                  if r.get("summary") == "Install the test build Test App 2.3 on your phone?"), None))
    L.check("a test-only file names the test build in the card title and body stays the same",
            bool(tq) and tq["body"] == f"com.example.test · signed by {GROUPS} · new on your phone", tq)
    press(box, next(a[1] for a in tq["actions"] if a[0] == "Install"))
    L.check("break: -t only for the test build: apk-install of the test file has test true",
            bool(L.until(6, lambda: len(phone.installs) == 2)) and phone.installs[1]["test"] is True,
            phone.installs)

    # installer refuses
    phone.info = {"package": "com.example.app", "label": "Example App", "version": "2.1", "code": 21,
                  "signer": SIGNER, "test": False, "debug": True, "have": None}
    phone.install_reply = {"ok": False, "error": "INSTALL_FAILED_UPDATE_INCOMPATIBLE"}
    before = len(rows(box))
    send_file(box, box.dir / "refuse.apk", phone)
    rq = L.until(6, lambda: next((r for r in rows(box)[before:]
                                  if r.get("summary") == "Install Example App 2.1 on your phone?"), None))
    press(box, next(a[1] for a in rq["actions"] if a[0] == "Install"))
    refused = card(box, lambda r: r.get("body") ==
                   "Example App is signed by someone else. Remove the old one on your phone first.")
    L.check("installer refusal has its own sentence and the file is dropped",
            bool(refused) and bool(L.until(5, lambda: len(phone.drops) == 1)), (refused, phone.drops))
    L.check("the log says kit: apk refused", box.log().count("option kit: apk refused") == 1, box.log()[-400:])

    # phone locked at install: file kept
    phone.install_reply = {"ok": False, "error": "locked"}
    before = len(rows(box))
    send_file(box, box.dir / "locked.apk", phone)
    rq = L.until(6, lambda: next((r for r in rows(box)[before:]
                                  if r.get("summary") == "Install Example App 2.1 on your phone?"), None))
    press(box, next(a[1] for a in rq["actions"] if a[0] == "Install"))
    lock_card = card(box, lambda r: r.get("body") == LOCKED_PHONE.format("locked.apk"))
    L.check("a locked phone at install keeps the file and says so",
            bool(lock_card) and bool(L.until(5, lambda: len(phone.keeps) == 3)), (lock_card, phone.keeps))
    phone.install_reply = {"ok": True}

    # apk open
    phone.opens.clear()
    r = box.cli("apk", "open", "com.example.app")
    L.check("apk open asks kit-open for the package",
            r.returncode == 0 and bool(L.until(5, lambda: phone.opens))
            and phone.opens[-1].get("package") == "com.example.app", (r.returncode, phone.opens))
    phone.open_reply = {"ok": False, "error": "gone"}
    mark = len(rows(box))
    r = box.cli("apk", "open", "com.example.app")
    gone = L.until(5, lambda: next((x for x in rows(box)[mark:]
                                    if x.get("body") == "That app isn't on your phone."), None))
    L.check("apk open for a gone app says That app isn't on your phone.",
            r.returncode == 0 and bool(gone), (r.returncode, r.stdout, gone))
    phone.open_reply = {"ok": False, "error": "failed"}
    mark = len(rows(box))
    r = box.cli("apk", "open", "com.example.app")
    failed = L.until(5, lambda: next((x for x in rows(box)[mark:]
                                      if x.get("body") == "That didn't work. Try again."), None))
    L.check("apk open that failed says That didn't work. Try again.",
            r.returncode == 0 and bool(failed), (r.returncode, r.stdout, failed))

    # apk forget
    r = box.cli("apk", "forget", "com.example.app")
    s = box.wait_state(lambda s: all(a["package"] != "com.example.app" for a in s.get("kit", {}).get("apps", [])), 5)
    L.check("apk forget takes the app off the list and says so",
            r.returncode == 0 and r.stdout.strip() == "Example App is off the list." and bool(s),
            (r.returncode, r.stdout, s and s.get("kit")))

    # a card that ran out is pressed
    mark = len(rows(box))
    r = box.cli("apk", "yes", "0" * 32)
    late = L.until(5, lambda: next((x for x in rows(box)[mark:] if x.get("body") == RUN_OUT), None))
    L.check("a card that ran out is answered with That has run out. Send it again.",
            r.returncode == 1 and r.stdout.strip() == RUN_OUT and bool(late), (r.returncode, r.stdout, late))
finally:
    box.close()

# no card can be shown: no bus stand-in and no session bus: the file goes to Downloads at once
box2 = L.Box(settings={"on": {"kit": True}})
(box2.dir / "screen_stand.py").write_text(SCREEN)
box2.stand_ins["screen"] = str(box2.dir / "screen_stand.py")
box2.start()
try:
    box2.command(["locked", "no"])
    phone2 = connect(box2)
    f = box2.dir / "nocard.apk"
    f.write_bytes(b"PK\x03\x04" + b"y" * 50)
    r = box2.cli("send", str(f))
    L.check("no card can be shown: the file is kept, nothing is installed",
            r.returncode == 0 and bool(L.until(6, lambda: len(phone2.keeps) == 1))
            and phone2.installs == [] and phone2.keeps[0]["name"] == "nocard.apk"
            and not (box2.fake_dir / "notify.log").exists(),
            (r.returncode, phone2.keeps, phone2.installs))
    L.check("the log says kit: apk kept", box2.log().count("option kit: apk kept") == 1, box2.log()[-300:])
finally:
    box2.close()
L.finish()
