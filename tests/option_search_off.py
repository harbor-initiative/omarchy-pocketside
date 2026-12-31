#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The search option switched off: its option.json and words have the exact documented fields, its package is not
imported, its name is not ready, it has no state key, no timer and no command; switching on loads it; on an Android
14 or 15 phone it is impossible and switching it on is refused."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "search", "title": "Find a photo",
    "says": "Search your phone's photos for what is in them, in the Gallery. The word goes only to your phone and is not kept.",
    "phone": True, "app": False, "needs": [], "programs": [], "packages": [], "android": [36, 37], "root": False,
    "bar": ["PhotosHead", "Line"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "search" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)

words = json.loads((L.SRC / "options" / "search" / "i18n" / "en.json").read_text())
L.check("the option's words are exactly the documented keys and sentences",
        words == {
            "search.open": "Find a photo",
            "search.placeholder": "What's on it?",
            "search.close": "Close the search",
            "search.searching": "Searching...",
            "search.none": "Nothing found. Try one simple word, like receipt.",
            "search.count": "%1 of %2",
            "search.countMore": "%1 of %2+",
            "search.error": "Couldn't search your phone's photos. Try again.",
            "search.retry": "Retry",
        }, words)
for name in ("PhotosHead.qml", "Line.qml"):
    L.check(f"{name} is present", (L.SRC / "options" / "search" / name).is_file())

sys.path.insert(0, str(L.SERVICE))
import parts  # noqa: E402
folder = L.SRC / "options" / "search"
cls = parts.load_file("option_search_off_check", folder / "__init__.py", "Option", folder)
L.check("the option part is a Part with the search command",
        issubclass(cls, parts.Part) and cls.COMMANDS == ("search",), getattr(cls, "COMMANDS", None))

# 1. default off: no import, no ready name, no state key, no command
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: no option package is imported", ok and "option_search" not in mods, mods)
    L.check("off: search is not ready, has no state key, and the setting says off",
            bool(s) and "search" not in s["ready"] and "search" not in s and s["on"]["search"] is False,
            s and (s.get("ready"), sorted(s)))
    for cmd in (["search", "open"], ["search", "close"], ["search"]):
        ok, text = box.command(cmd, "receipt" if cmd == ["search"] else None)
        L.check(f"off: {cmd} is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: no option note for search is logged", "option search:" not in box.log(), box.log()[-300:])
    listing = box.cli("option")
    L.check("the option list names search with the documented sentence",
            "search" in listing.stdout and EXPECTED["says"] in listing.stdout, listing.stdout)
    r = box.cli("option", "search", "on")
    L.check("switching on: exit 0 and the service says it is restarting",
            r.returncode == 0 and "search is on" in r.stdout and "restarting" in r.stdout, r.stdout)
    L.check("switching on writes the setting", json.loads(
        (box.config / "settings.json").read_text())["on"]["search"] is True)
    L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))
    L.check("switching on asks systemd to restart the unit",
            ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"), box.calls("systemctl"))
finally:
    box.close()

# 2. on without a phone: loaded, not ready, no timer, state is an empty idle search
box2 = L.Box(settings={"on": {"search": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s2 = box2.wait_state(lambda s: s is not None and s.get("on", {}).get("search") is True
                         and "search" not in s.get("broken", []), 8)
    box2.cli("locked", "no")
    box2.wait_state(lambda s: s is not None and s.get("locked") is False, 5)
    L.check("on: search loads", bool(s2), s2 and s2.get("broken"))
    ok, mods = box2.command(["modules"])
    L.check("on: the option package is imported under option_search", ok and "option_search" in mods, mods)
    L.check("on without a phone: search is not ready and its state is idle with an empty list",
            bool(s2) and "search" not in s2["ready"] and s2.get("search") == {
                "open": False, "state": "idle", "items": [], "error": None, "total": None, "more": False},
            s2 and s2.get("search"))
    ok, text = box2.command(["search", "open"])
    L.check("on without a phone: search open says it cannot reach the phone",
            not ok and text == "Can't reach your phone. Check that it's on and nearby.", (ok, text))
finally:
    box2.close()

# 3. Android 14 or 15: search is impossible and switching it on is refused
class OldPhone(L.Peer):
    def answer(self, m):
        if m.get("do") == "hello":
            r = super().answer(m)
            r["sdk"] = 34
            r["can"] = ["screen"]
            return r
        return super().answer(m)


box3 = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
ph = None
try:
    box3.cli("locked", "no")
    ph = OldPhone(box3).dial()
    s3 = box3.wait_state(lambda s: s is not None and "search" in (s.get("impossible") or []), 8)
    L.check("on Android 14/15 search is listed impossible and never loaded",
            bool(s3) and "search" in s3["impossible"] and "search" not in s3["ready"]
            and "search" not in s3.get("broken", []), s3 and (s3.get("impossible"), s3.get("ready")))
    r = box3.cli("option", "search", "on")
    L.check("switching search on for Android 14/15 is refused with the documented sentence",
            r.returncode == 1 and r.stdout.strip() == "search isn't possible on this phone.",
            (r.returncode, r.stdout))
finally:
    if ph is not None:
        ph.close()
    box3.close()
L.finish()
