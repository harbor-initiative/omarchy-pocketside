#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping search: switched off while a search runs and while a list is shown, and the service stopped in both
states. The search is cancelled, its previews are gone, no timer or list comes back by itself, and after switching
off and restarting the option is not loaded and its commands are gone."""
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _files_phone as FP  # noqa: E402


class FindPhone(FP.Phone):
    def __init__(self, box, **kw):
        super().__init__(box, **kw)
        self.mode = "ok"
        self.find_words = []
        self.items = [("img:1", "image", "Found.jpg")]
        self.total, self.more = 1, False
        self.hold_for = None
        self.hold = threading.Event()
        self.started = threading.Event()
        self.first_sent = threading.Event()

    def answer(self, m):
        if self.silent:
            return None
        if m.get("do") == "hello":
            r = FP.Phone.answer(self, m)
            r["sdk"] = 36
            r["can"] = ["open-link", "photos", "get", "search"]
            return r
        if m.get("do") == "find":
            self.find_words.append(m.get("word"))
            threading.Thread(target=self.work_find, args=(m,), daemon=True).start()
            return {"re": m["id"], "ok": True, "count": len(self.items), "total": self.total}
        return super().answer(m)

    def work_find(self, m):
        try:
            self.started.set()
            if self.hold_for == m.get("word"):
                self.hold.wait(10)
            sock = self.dial_data(m["ticket"])
            try:
                for item, kind, name in self.items:
                    thumb = b"\xff\xd8\xff\xd9"
                    sock.sendall(json.dumps({"id": item, "kind": kind, "name": name, "when": 1700000000,
                                             "thumb": len(thumb)}).encode() + b"\n" + thumb)
                sock.sendall(json.dumps({"end": True, "total": self.total, "more": self.more}).encode() + b"\n")
            finally:
                sock.close()
        except OSError:
            pass


def previews(box):
    folder = box.run_dir / "pocketside" / "search"
    return folder.exists() and any(folder.iterdir())


box = L.Box(settings={"on": {"search": True, "photos": True}}).start()
ph = None
try:
    box.cli("locked", "no")
    ph = FindPhone(box).dial()
    box.wait_state(lambda s: "search" in (s.get("ready") or []), 8)

    # 1. a list shown, then the service stops: previews go and no list comes back
    ph.items = [("img:1", "image", "Found.jpg"), ("doc:2", "pdf", "Paper.pdf")]
    ph.total, ph.more = 2, True
    box.command(["search"], "shownword")
    L.check("a search list stands before the service stop",
            bool(box.wait_state(lambda s: (s.get("search") or {}).get("state") == "ready", 8))
            and previews(box), box.state() and box.state().get("search"))
    t0 = time.monotonic()
    box.stop()
    L.check("the service stops within 5 s with a search list shown", time.monotonic() - t0 < 5,
            round(time.monotonic() - t0, 2))
    L.check("break: a preview is gone after the service stops", not previews(box))
    ph.close()
    box.start()
    box.cli("locked", "no")
    ph = FindPhone(box).dial()
    box.wait_state(lambda s: "search" in (s.get("ready") or []), 8)
    time.sleep(0.3)
    s = box.state() or {}
    L.check("break: after a service stop no list is back and nothing is searched again",
            (s.get("search") or {}).get("state") == "idle" and (s.get("search") or {}).get("items") == []
            and not previews(box) and ph.find_words == [], (s.get("search"), ph.find_words))

    # 2. the service stopped while a search runs: the task ends, previews go, no list back
    ph.hold_for = "runword"
    ph.hold.clear()
    ph.started.clear()
    box.command(["search"], "runword")
    L.check("a search runs before the service stop", ph.started.wait(5))
    t0 = time.monotonic()
    box.stop()
    L.check("the service stops within 5 s during a search", time.monotonic() - t0 < 5,
            round(time.monotonic() - t0, 2))
    L.check("break: a preview is gone after stopping during a search", not previews(box))
    ph.hold.set()
    ph.close()
    box.start()
    box.cli("locked", "no")
    ph = FindPhone(box).dial()
    box.wait_state(lambda s: "search" in (s.get("ready") or []), 8)
    time.sleep(0.3)
    s = box.state() or {}
    L.check("break: after stopping during a search the list is idle and nothing runs again",
            (s.get("search") or {}).get("state") == "idle" and (s.get("search") or {}).get("items") == []
            and ph.find_words == [], (s.get("search"), ph.find_words))

    # 3. switching off while a search runs: accepted, then not loaded and no commands
    ph.hold_for = "offword"
    ph.hold.clear()
    ph.started.clear()
    box.command(["search"], "offword")
    L.check("a search runs before switching off", ph.started.wait(5))
    r = box.cli("option", "search", "off")
    L.check("switching search off while it runs is accepted and says it restarts",
            r.returncode == 0 and "search is off" in r.stdout and "restarting" in r.stdout, (r.returncode, r.stdout))
    L.check("switching off writes the setting off",
            json.loads((box.config / "settings.json").read_text())["on"]["search"] is False)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching off asks systemd to restart the unit",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
    box.stop()
    ph.hold.set()
    ph.close()
    box.start()
    box.cli("locked", "no")
    s = box.wait_state(lambda s: s is not None and s.get("ready") is not None, 8)
    ok, mods = box.command(["modules"])
    L.check("break: after switching off and restarting search is not loaded, not ready, no state key",
            bool(s) and "option_search" not in mods and "search" not in s["ready"]
            and "search" not in s and s["on"]["search"] is False,
            (mods, s and s.get("ready"), s and sorted(s)))
    ok, text = box.command(["search", "open"])
    L.check("break: after switching off the search command is not understood",
            not ok and text == "That command wasn't understood.", (ok, text))
    L.check("after switching off no preview is left", not previews(box))
finally:
    if ph is not None:
        ph.close()
    box.close()
L.finish()
