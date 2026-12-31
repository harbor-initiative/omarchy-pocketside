# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The helpers that moved into common.py, read from fixture files, in process (quick): the default route and the
network kind, the tailnet's status, phone.json, the plugin's place in placed.json, the one setup at a time, and the
size of the state (alerts first, then the largest keys, with one log line while it is over)."""
import ipaddress
import json
import os
import sys
import tempfile
import types
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="pocketside-helpers-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[var] = str(WORK / sub)
HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _trace  # noqa: E402
_trace.install()
import common  # noqa: E402
import service  # noqa: E402
import settings  # noqa: E402
import time  # noqa: E402
import _lib as L  # noqa: E402

HEAD = "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"


def route(dev):
    return HEAD + f"{dev}\t00000000\t0102A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0\n"


# the default route and the network kind
table = WORK / "route"
common.ROUTES = table
table.write_text(HEAD + "lo\t0000FEA9\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n" + route("wlan0")[len(HEAD):])
L.check("the default route's device is read from the table", common.default_route_device() == "wlan0")
table.write_text(HEAD + "lo\t0000FEA9\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n")
L.check("no default route: no device", common.default_route_device() is None)
table.write_text("x\n" + route("eth9")[len(HEAD):])
L.check("a line too short to tell is skipped", common.default_route_device() == "eth9")
common.ROUTES = WORK / "missing-table"
L.check("no table: no device", common.default_route_device() is None)

sysnet = WORK / "sys"
for dev, files in (("wlan0", {"wireless": None}), ("eth9", {"type": "1\n"}), ("tun0", {"type": "65534\n"}),
                   ("bare", {})):
    (sysnet / dev).mkdir(parents=True)
    for name, text in files.items():
        if text is None:
            (sysnet / dev / name).mkdir()
        else:
            (sysnet / dev / name).write_text(text)
common.SYS_NET = sysnet
common.ROUTES = table
for dev, want in (("wlan0", "wifi"), ("eth9", "cable"), ("tun0", "other"), ("bare", "other")):
    table.write_text(HEAD + route(dev)[len(HEAD):])
    L.check(f"a default route over {dev}: the network is {want}", common.network_kind() == want, common.network_kind())
table.write_text(HEAD)
L.check("no default route at all: the network is unknown", common.network_kind() is None)

# the tailnet's status, and an address in the nets
running = json.dumps({"BackendState": "Running", "Self": {"TailscaleIPs": ["100.64.0.9", "fd7a::1", "192.0.2.5"]}})
L.check("tailnet: running, with the address in the tailnet kept", common.tailnet_status(running) == (True, ["100.64.0.9"]))
L.check("tailnet: stopped is not running",
        common.tailnet_status(json.dumps({"BackendState": "Stopped", "Self": {"TailscaleIPs": []}})) == (False, []))
L.check("tailnet: a status that is not JSON is not running", common.tailnet_status("{ no") == (False, []))
L.check("tailnet: a status without the addresses is not running",
        common.tailnet_status(json.dumps({"BackendState": "Running"})) == (False, []))
L.check("an address that is not one is in no net", common.tailnet_status(json.dumps(
    {"BackendState": "Running", "Self": {"TailscaleIPs": ["not an address"]}})) == (True, []))

# phone.json, and the plugin's place in placed.json
common.CONFIG = WORK / "cfg"
common.CONFIG.mkdir()
phone = common.CONFIG / "phone.json"
L.check("phone.json missing: none", common.phone_json() is None)
phone.write_text("[1]")
L.check("phone.json that is a list: none", common.phone_json() is None)
phone.write_text(json.dumps({"sdk": 35}))
L.check("phone.json: its keys", common.phone_json() == {"sdk": 35})
common.PLACED = WORK / "placed.json"
L.check("placed.json missing: no plugin", common.plugin_place() is None)
for text, why in (("{ no", "not JSON"), (json.dumps({"items": [{"kind": "folder", "what": "/x.pocketside"}]}),
                                          "an item of kind folder, with no plugin key"),
                  (json.dumps({"plugin": ""}), "an empty plugin"), (json.dumps({"plugin": 7}), "a plugin that is not text"),
                  (json.dumps(["plugin"]), "a list, not an object")):
    common.PLACED.write_text(text)
    L.check(f"placed.json with {why}: no plugin", common.plugin_place() is None)
common.PLACED.write_text(json.dumps({"plugin": "~/plugins/example.pocketside"}))
L.check("placed.json's plugin key, with ~ expanded", common.plugin_place() == Path(os.path.expanduser(
    "~/plugins/example.pocketside")))

# the log's words, a version's text, and the log's own rotation
L.check("a word that is not a plain word is written as ?", common.word(["x"]) == "?" and common.word("a b") == "?",
        common.word("a b"))
L.check("a flag is written as yes or no, a number as itself", common.word(True) == "yes" and common.word(False) == "no"
        and common.word(3) == "3")
L.check("a version that is not text has no tuple", common.version_tuple(7) is None)
events = common.EVENTS
events.parent.mkdir(parents=True, exist_ok=True)
stamp = time.strftime("%Y-%m-%d %H:%M:%S")
events.write_text("".join("2000-01-01 00:00:00 an old line that the week no longer keeps\n" for _ in range(5000))
                  + "".join(f"{stamp} a recent line\n" for _ in range(1000)))
common.log("started")
kept = events.read_text()
L.check("a log over its size keeps the week, and the new line", "2000-01-01" not in kept
        and kept.count("a recent line") == 1000 and "service started" in kept and len(kept) < 300000, len(kept))

# the settings file that cannot be read: the defaults, and one line in the log
settings.FILE = WORK / "settings-broken.json"
settings.FILE.write_text("{ not json")
L.check("a settings file that cannot be read gives the defaults", settings.load() == settings.clean({}))
L.check("and the log says so", "settings.json cannot be read, the defaults are used" in events.read_text())


# the state's size
events = common.EVENTS
ns = types.SimpleNamespace(over_logged=False)
alerts = [{"when": t, "text": "a" * 30000} for t in range(8)]
text = service.Service.shrink(ns, {"v": 1, "alerts": alerts})
kept = json.loads(text)["alerts"]
L.check("alerts over the size: the oldest go first, and the text fits", len(text) <= service.STATE_MAX
        and min(a["when"] for a in kept) > 0 and max(a["when"] for a in kept) == 7, len(text))
L.check("no keys were left out, so nothing is logged", not ns.over_logged)
text = service.Service.shrink(ns, {"v": 1, "alerts": [], "huge": "x" * 200000, "needs": None})
L.check("a key too big with no alerts left: the text is never longer than the limit, and the key is left out",
        len(text) <= service.STATE_MAX and "huge" not in json.loads(text) and json.loads(text)["needs"] is None)
count = events.read_text().count("state over its size, 1 keys left out") if events.exists() else 0
L.check("the log says one key was left out", count == 1, count)
service.Service.shrink(ns, {"v": 1, "alerts": [], "huge": "x" * 200000})
count = events.read_text().count("state over its size") if events.exists() else 0
L.check("while it stays over, the log says so once", count == 1, count)
service.Service.shrink(ns, {"v": 1, "alerts": []})
L.check("back under the size: the next time over is logged again", not ns.over_logged)
text = service.Service.shrink(ns, {"v": 1, "alerts": [], "huge": "x" * 200000, "other": "y" * 200000})
count = events.read_text().count("state over its size, 2 keys left out") if events.exists() else 0
L.check("two keys too big: both go, and the log counts them", len(text) <= service.STATE_MAX and count == 1
        and json.loads(text).get("huge") is None and json.loads(text).get("other") is None, count)
L.finish()
