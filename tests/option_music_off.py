# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Off costs nothing: option.json is as documented, the words and Line are there, music is not loaded, its name is
not ready, it holds no state key, its command is not taken, nothing is written and no session bus is opened."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

EXPECTED = {
    "name": "music", "title": "Phone music here",
    "says": "What the phone plays shows in this computer's media controls, and the media keys steer it. Song titles "
            "can be seen on a shared screen.",
    "phone": False, "app": True, "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False,
    "bar": ["Line"], "tested": "",
}
spec = json.loads((L.SRC / "options" / "music" / "option.json").read_text())
L.check("option.json has exactly the documented fields and values", spec == EXPECTED, spec)
words = json.loads((L.SRC / "options" / "music" / "i18n" / "en.json").read_text())
L.check("the option's words are present, plain and start with its name",
        bool(words) and all(k.startswith("music.") for k in words)
        and words.get("music.title") == "Phone music"
        and all(words.get(k) for k in ("music.play", "music.pause", "music.next", "music.previous")), words)
L.check("Line.qml is the option's line part",
        (L.SRC / "options" / "music" / "Line.qml").is_file()
        and 'strings.t("music.title")' in (L.SRC / "options" / "music" / "Line.qml").read_text(), "")

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s["ready"] is not None, 8)
    L.check("off: the service is up", bool(s))
    ok, mods = box.command(["modules"])
    L.check("off: music's package is not loaded", ok and "option_music" not in mods, mods)
    L.check("off: music is not in ready", bool(s) and "music" not in s["ready"], s and s["ready"])
    L.check("off: the state has no music key", bool(s) and "music" not in s, s and sorted(s))
    L.check("off: the setting says off", bool(s) and s["on"]["music"] is False, s and s["on"].get("music"))
    ok, text = box.command(["media", "play"])
    L.check("off: media's command is not taken", not ok and text == "That command wasn't understood.", text)
    L.check("off: the log has no music note", "option music:" not in box.log(), box.log()[-300:])
    L.check("off: no music memory or scratch is made",
            not (box.state_dir / "music.json").exists()
            and not (box.dir / "cache" / "pocketside" / "music").exists())
finally:
    box.close()
L.finish()
