# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The app window slot: show_app opens it with the app flags, class and no sound; may_app runs before app-start
and a throwing check starts nothing; app_rid, app_newer, reask and leave_app; the control stream goes through the
guard and is closed on a missing or faulty guard; a part that covers gives " is back" to the phone window."""
import json
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

ROOT = Path(tempfile.mkdtemp(prefix="coreb-app-option-"))
APPS = ROOT / "apps"
APPS.mkdir(mode=0o700)
(APPS / "option.json").write_text(json.dumps({"name": "apps", "title": "Apps", "says": "App windows.",
                                              "phone": False, "app": True, "needs": [], "programs": [],
                                              "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(APPS / "__init__.py").write_text('''
import asyncio
import os
import time
from pathlib import Path
from parts import Part


def flag(name, default=""):
    folder = os.environ.get("FAKE_DIR")
    if not folder:
        return default
    try:
        return (Path(folder) / name).read_text().strip()
    except OSError:
        return default


class Guard:
    def __init__(self, writer):
        self.writer, self.broken = writer, False

    def write(self, data):
        if self.broken:
            raise ConnectionResetError("guard closed")
        self.broken = True
        if data:
            self.writer.write(data[:32])
        raise ValueError("guard broke")

    async def drain(self):
        if self.broken:
            raise ConnectionResetError("guard closed")
        await self.writer.drain()

    def close(self):
        self.broken = True
        self.writer.close()


class Option(Part):
    COMMANDS = ("app",)

    def names(self):
        return ["apps"]

    async def ok(self):
        mode = flag("apps_ok", "open")
        if mode == "throw":
            raise ValueError("made up fault")
        if mode == "sleep":
            await asyncio.sleep(10)
            return "open"
        if mode == "open":
            (Path(os.environ["FAKE_DIR"]) / "apps_ok_ran").write_text(str(time.monotonic_ns()))
        return mode

    def newer(self, wish):
        if flag("apps_newer", ""):
            return {"id": "b:2", "seen": "2.c2", "package": "com.example.other", "n": 2}
        return None

    def refused(self, error):
        folder = os.environ.get("FAKE_DIR")
        if folder:
            (Path(folder) / "apps_refused").write_text(str(error))

    def guard(self, writer):
        mode = flag("apps_guard", "pass")
        if mode == "none":
            return None
        if mode == "raise":
            raise ValueError("guard fault")
        if mode == "limit":
            return Guard(writer)
        return writer

    async def gate(self, why):
        folder = os.environ.get("FAKE_DIR")
        if folder:
            with open(Path(folder) / "gate.log", "a") as f:
                f.write(str(why) + "\\n")
        return True

    def command(self, cmd, said):
        screen = self.svc.part("screen")
        if cmd[:2] == ["app", "open"] and len(cmd) >= 3:
            screen.show_app({"id": cmd[2], "seen": cmd[3] if len(cmd) > 3 else "1.c1",
                             "package": "com.example.app", "n": 1})
            return True, ""
        if cmd == ["app", "rid"]:
            rid = screen.app_rid()
            return True, "none" if rid is None else "rid:" + rid
        if cmd == ["app", "reask"]:
            screen.reask()
            return True, ""
        if cmd == ["app", "leave"]:
            async def go():
                t = time.monotonic()
                await screen.leave_app()
                (Path(os.environ["FAKE_DIR"]) / "leave_done").write_text(str(time.monotonic() - t))
            self.svc.spawn(go())
            return True, ""
        return super().command(cmd, said)
''')


class AppPhone(W.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.marker_at_start = None
        self.app_starts = 0

    def answer(self, m):
        if m.get("do") == "app-start":
            return self.app_start(m)
        if m.get("do") == "app-open":
            return {"re": m["id"], "ok": True}
        return super().answer(m)

    def app_start(self, m):
        args, tickets = m.get("args"), m.get("tickets")
        self.marker_at_start = (self.box.fake_dir / "apps_ok_ran").exists()
        self.app_starts += 1
        if not isinstance(tickets, list) or len(tickets) != 2:
            return {"re": m["id"], "ok": False, "error": "bad_argument"}
        scid = next((a[5:] for a in args if isinstance(a, str) and a.startswith("scid=")), None)
        if not scid:
            return {"re": m["id"], "ok": False, "error": "bad_argument"}
        threading.Thread(target=self.serve, args=(m["id"], args, tickets, scid), daemon=True).start()
        return {"re": m["id"], "ok": True}


def new_box(files=None, env_extra=None):
    box = L.Box(settings={"on": {"apps": True}},
                stand_ins={"screen": str(L.FAKE / "screen_probe.py")},
                env={"FAKE_SCREEN": "1", **(env_extra or {})}, network="wifi",
                patch={"parts.OPTIONS_DIR": str(ROOT)})
    W.hypr_folder(box)
    for name, text in (files or {}).items():
        (box.fake_dir / name).write_text(text)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    return box


def start(box):
    phone = AppPhone(box, width=1080, height=2340, corner=108).dial()
    L.until(10, lambda: (box.state() or {}).get("phone", {}).get("bridge") is True
            and (box.state() or {}).get("phone", {}).get("name") == "Example phone", 0.05)
    return phone


def open_app(box):
    return box.command(["app", "open", "b:1", "1.c1"])


# normal app window: flags, class, no sound, may_app first, no wake/sleep, app_rid, app_newer, reask, leave
box = new_box({"apps_ok": "open", "apps_guard": "pass"})
phone = start(box)
try:
    ok, text = open_app(box)
    L.check("app open is accepted", ok and text == "", (ok, text))
    L.until(10, lambda: phone.app_starts >= 1, 0.05)
    win = W.window(box) or {}
    args = win.get("args", [])
    env = win.get("env", {})
    L.check("the app window is asked with its title and no sound",
            "--window-title=Example phone app" in args and "--no-audio" in args
            and not any(a.startswith("--audio-source") for a in args), args)
    L.check("the app window has its own display and scrcpy flags",
            all(a in args for a in ("--new-display=620x1344/270", "--no-vd-system-decorations",
                                    "--display-ime-policy=local", "--video-bit-rate=8000000", "--max-fps=60",
                                    "--no-cleanup", "--no-clipboard-autosync", "--no-mouse-hover",
                                    "--mouse-bind=b---:----", "--shortcut-mod=lalt", "--keyboard=sdk")), args)
    L.check("the app window's class is pocketside-app", env.get("SDL_APP_ID") == "pocketside-app", env)
    L.check("the app window starts with app-start and not the phone's screen-start",
            any(m.get("do") == "app-start" for m in phone.seen)
            and not any(m.get("do") == "screen-start" for m in phone.seen), [m.get("do") for m in phone.seen])
    L.check("may_app ok() ran before app-start", phone.marker_at_start is True, phone.marker_at_start)
    L.check("an app window sends no wake and no sleep",
            not any(m.get("do") in ("wake", "sleep") for m in phone.seen), [m.get("do") for m in phone.seen])
    L.check("the state's screen.state says closed while the app window is up",
            W.screen(box).get("state") == "closed", W.screen(box))
    ok, rid = box.command(["app", "rid"])
    L.check("app_rid is the running app-start id", ok and rid.startswith("rid:"), (ok, rid))

    (box.fake_dir / "apps_newer").write_text("1")
    (box.fake_dir / "window.close").write_text("")
    L.until(10, lambda: phone.app_starts >= 2, 0.05)
    ok, rid2 = box.command(["app", "rid"])
    L.until(10, lambda: ok and rid2.startswith("rid:") and rid2 != rid, 0.05)
    L.check("when an app window ends by itself with exit 0, app_newer opens the next wish",
            phone.app_starts >= 2 and rid2.startswith("rid:") and rid2 != rid, (phone.app_starts, rid, rid2))
    (box.fake_dir / "apps_newer").unlink(missing_ok=True)

    gate_before = len((box.fake_dir / "gate.log").read_text().splitlines()) if (box.fake_dir / "gate.log").exists() else 0
    box.command(["app", "reask"])
    L.until(10, lambda: phone.app_starts >= 3, 0.05)
    gate_after = len((box.fake_dir / "gate.log").read_text().splitlines()) if (box.fake_dir / "gate.log").exists() else 0
    L.check("reask ends the window with reason gate and asks the gates again",
            phone.app_starts >= 3 and gate_after > gate_before and "window ended (gate)" in box.log(),
            (phone.app_starts, gate_before, gate_after))

    box.command(["app", "leave"])
    done = L.until(10, lambda: (box.fake_dir / "leave_done").exists(), 0.05)
    ok, rid3 = box.command(["app", "rid"])
    L.check("leave_app closes the app window and returns when it has gone (at most 5 s)",
            bool(done) and float((box.fake_dir / "leave_done").read_text()) < 5
            and ok and rid3 == "none", (done, ok, rid3))

    box.command(["probe", "card", "on"])
    box.command(["screen", "open"])

    def phone_title():
        args = (W.window(box) or {}).get("args") or []
        if any(a.startswith("--new-display") for a in args):
            return None
        return next((a for a in args if a.startswith("--window-title=") and " is back" in a), None)

    title = L.until(10, phone_title, 0.05)
    L.check("a part that covers gives the phone window the title with ' is back'",
            title == "--window-title=Example phone is back", title)
    box.command(["screen", "close"])
finally:
    phone.close()
    box.close()

# may_app throws: nothing is started on the phone
box = new_box({"apps_ok": "throw"})
phone = start(box)
try:
    open_app(box)
    raised = L.until(8, lambda: "apps failed in ok (ValueError)" in box.log(), 0.05)
    time.sleep(0.5)
    L.check("a throwing may_app check starts nothing on the phone",
            not any(m.get("do") == "app-start" for m in phone.seen) and phone.app_starts == 0,
            [m.get("do") for m in phone.seen])
    L.check("a throwing may_app check is logged and leaves the window closed",
            bool(raised) and W.screen(box).get("state") == "closed", (raised, W.screen(box)))
finally:
    phone.close()
    box.close()

CONTROL = struct.pack(">BB", 2, 0) + b"\0" * 30 + struct.pack(">BB", 2, 1) + b"\0" * 30

# no guard: the control stream is closed, never the raw pump
box = new_box({"apps_ok": "open", "apps_guard": "none"}, env_extra={"FAKE_CONTROL": CONTROL.hex()})
phone = start(box)
try:
    open_app(box)
    L.until(10, lambda: phone.app_starts >= 1, 0.05)
    time.sleep(1.5)
    L.check("no guard closes the app window's control stream: no byte reaches the phone",
            phone.received == b"", phone.received[:40])
finally:
    phone.close()
    box.close()

# a guard that throws in the middle: what it passed before the fault arrives, nothing after it
box = new_box({"apps_ok": "open", "apps_guard": "limit"}, env_extra={"FAKE_CONTROL": CONTROL.hex()})
phone = start(box)
try:
    open_app(box)
    L.until(10, lambda: phone.app_starts >= 1, 0.05)
    got = L.until(8, lambda: len(phone.received) >= 32 and phone.received, 0.05)
    time.sleep(0.8)
    L.check("a guard that throws in the middle closes the control stream and no byte passes after it",
            phone.received == CONTROL[:32], (len(phone.received), phone.received[:40]))
finally:
    phone.close()
    box.close()
L.finish()
