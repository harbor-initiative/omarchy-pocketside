# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The plugin's version: a newer manifest.json than this service's sets needs to service_old; the same or an older
one does not; a missing or broken placed.json or manifest.json says nothing. The plugin's folder is the top-level
`plugin` key of placed.json: an item of placed.json is never it, since uninstall removes items. The files change while
the service runs, and each change is noticed at once, without waiting for its hourly look."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

PLUGIN = "example.pocketside"
box = L.Box(patch={"service.PLUGIN_EVERY": 1})     # the hourly look comes every second here: it is run as well
plugin = box.dir / "plugins" / PLUGIN
placed = box.dir / "state" / "pocketside" / "placed.json"
manifest = plugin / "manifest.json"
plugin.mkdir(parents=True)


def need():
    return ((box.state() or {}).get("needs") or {}).get("code")


def settle():
    time.sleep(1)                      # a change that is noticed would have shown by now


box.start()
try:
    L.check("the service is up", bool(box.wait_state(lambda s: s is not None, 8)))
    L.check("no placed.json: nothing is said", need() != "service_old")

    manifest.write_text(json.dumps({"version": "0.10.0"}))
    placed.write_text(json.dumps({"v": 1, "done": True, "items": [
        {"n": 1, "kind": "folder", "what": str(plugin), "mark": None, "had": None, "side": "computer"}]}))
    settle()
    L.check("an item of kind folder is not the plugin's place: a newer manifest says nothing", need() != "service_old")

    placed.write_text(json.dumps({"v": 1, "done": True, "plugin": str(plugin), "items": []}))
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "service_old", 5)
    L.check("the plugin key names the folder: a newer plugin (0.10.0) is service_old at once", bool(s))
    L.check("service_old offers the update", bool(s) and s["needs"]["action"] == "update")

    manifest.unlink()
    settle()
    L.check("the plugin's manifest is missing: nothing is said, no error",
            need() != "service_old" and "internal error" not in box.log())

    manifest.write_text("{ not json")
    settle()
    L.check("a broken manifest.json: nothing is said", need() != "service_old")

    manifest.write_text(json.dumps({"version": "0.0.9"}))
    settle()
    L.check("an older plugin: nothing is said", need() != "service_old")

    manifest.write_text(json.dumps({"version": "0.1.1"}))
    settle()
    L.check("the same version: nothing is said", need() != "service_old")

    manifest.write_text(json.dumps({"version": "0.10.0"}))
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "service_old", 5)
    L.check("a newer plugin again: service_old at once", bool(s))

    placed.write_text("{ not json")
    s = box.wait_state(lambda s: need() != "service_old", 5)
    L.check("a broken placed.json: the plugin's place is not known, so nothing is said", bool(s))

    placed.write_text(json.dumps({"v": 1, "done": True, "plugin": str(plugin)}))
    s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "service_old", 5)
    L.check("placed.json names the plugin again: service_old comes back", bool(s))

    manifest.write_text(json.dumps({"version": "0.1.1"}))
    L.check("the plugin is the same again: service_old goes at once",
            bool(box.wait_state(lambda s: need() != "service_old", 5)))
finally:
    box.close()
L.finish()
