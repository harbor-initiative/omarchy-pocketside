# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""settings.json (quick): defaults without a file, wrong values as defaults, unknown keys kept, one write at a time."""
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="settings-test-"))
os.environ["XDG_CONFIG_HOME"] = str(tmp / "config")
os.environ["XDG_STATE_HOME"] = str(tmp / "state")
os.environ["XDG_RUNTIME_DIR"] = str(tmp / "run")
sys.path.insert(0, str(L.SERVICE))
import _trace  # noqa: E402
_trace.install()
import common  # noqa: E402
import settings  # noqa: E402

common.CONFIG = tmp / "config/pocketside"
settings.FILE = common.CONFIG / "settings.json"
settings.LOCK = common.CONFIG / "settings.lock"

d = settings.load()
L.check("no file: the defaults", d["port"] == 47561 and d["size"] == "auto" and d["quality"] == "medium"
        and d["link"] == "tailscale"
        and not any(d["on"].values()) and len(d["on"]) == 24, len(d["on"]))
L.check("the link setting accepts tailscale and lan, and refuses anything else",
        settings.check_set("link", "lan") == "lan" and settings.check_set("link", "tailscale") == "tailscale"
        and settings.check_set("link", "auto") is None and settings.check_set("link", "wifi") is None)
L.check("eight core switches and sixteen options", settings.CORE == tuple(settings.CORE) and len(settings.CORE) == 8
        and len(settings.OPTIONS) == 16)

common.CONFIG.mkdir(parents=True, mode=0o700)
settings.FILE.write_text(json.dumps({"port": 80, "size": "huge", "quality": 7, "link": "wifi",
                                     "folders": {"photos": "relative"},
                                     "on": {"clipboard": "yes", "dock": True}, "future": {"keep": 1}}))
d = settings.load()
L.check("wrong values count as the defaults",
        d["port"] == 47561 and d["size"] == "auto" and d["quality"] == "medium" and d["link"] == "tailscale"
        and d["folders"]["photos"] is None)
L.check("a switch is on only when it is true", d["on"]["dock"] is True and d["on"]["clipboard"] is False)
L.check("unknown keys are kept", d["future"] == {"keep": 1})

settings.update(lambda x: x["on"].__setitem__("codes", True))
d = settings.load()
L.check("a change is written and the unknown key stays", d["on"]["codes"] and d["on"]["dock"]
        and d["future"] == {"keep": 1})
settings.update(lambda x: x.__setitem__("link", "lan"))
L.check("link=lan is kept and the unknown key stays",
        settings.load()["link"] == "lan" and settings.load()["future"] == {"keep": 1})
settings.update(lambda x: x.__setitem__("link", "tailscale"))
mode = oct(settings.FILE.stat().st_mode & 0o777)
L.check("settings.json is 600", mode == "0o600", mode)
L.check("no temporary file is left", not [p for p in common.CONFIG.iterdir() if p.name.startswith(".")])

errors = []


def bump():
    try:
        for _ in range(20):                          # a counter kept as an unknown key: every write must count
            settings.update(lambda x: x.__setitem__("count", x.get("count", 0) + 1))
    except Exception as e:                           # a lost write is what this test looks for
        errors.append(e)


threads = [threading.Thread(target=bump) for _ in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()
L.check("four writers at once: no error", not errors, errors[:1])
L.check("four writers at once: 80 writes, none lost", settings.load().get("count") == 80,
        settings.load().get("count"))

settings.FILE.write_text("{not json")
L.check("a broken file gives the defaults", settings.load()["port"] == 47561)
L.check("the broken file is named in the log", "settings.json cannot be read" in (common.EVENTS.read_text()
        if common.EVENTS.exists() else ""))
L.check("set accepts a size and refuses a bad one", settings.check_set("size", "large") == "large"
        and settings.check_set("size", "huge") is None and settings.check_set("port", "1") is None)
L.check("picture: medium at home is 1344, 60, 8 M",
        settings.picture("medium", True) == (1344, 60, 8_000_000))
L.check("picture: low away is 960, 30, 1.5 M", settings.picture("low", False) == (960, 30, 1_500_000))
L.finish()
