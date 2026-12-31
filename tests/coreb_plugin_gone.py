# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""When the plugin folder named by placed.json is deleted while the service runs: the link is cut, the person is
told how to finish in one pop-up and in the state, nothing is deleted, one log line is written, and the phone cannot
link again. A missing manifest in a folder that still exists is not that case."""
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

SENTENCE = "The plugin folder is gone; run pocketside uninstall to finish."
PLUGIN = "example.pocketside"
box = L.Box(stand_ins={"bus": str(HERE / "_alerts_bus.py"), "screen": str(L.FAKE / "stand_in.py")})
plugin = box.dir / "plugins" / PLUGIN
placed = box.dir / "state" / "pocketside" / "placed.json"
manifest = plugin / "manifest.json"
plugin.mkdir(parents=True)
placed.parent.mkdir(parents=True, exist_ok=True)
manifest.write_text(json.dumps({"version": "0.1.0"}))
placed.write_text(json.dumps({"v": 1, "done": True, "plugin": str(plugin), "items": []}))
box.start()
box.command(["locked", "no"])


def need():
    return ((box.state() or {}).get("needs") or {})


def rows(name):
    p = box.fake_dir / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def kept_files():
    return sorted(p.relative_to(box.dir) for p in box.dir.rglob("*")
                  if p.is_file() and box.dir / "run" not in p.parents and not str(p).startswith(str(plugin)))


before = kept_files()
try:
    L.check("the service is up", bool(box.wait_state(lambda s: s is not None, 8)))
    phone = L.Peer(box).dial()
    L.check("the phone is linked before the folder goes", bool(box.wait_state(lambda s: s["phone"]["bridge"], 8)))

    manifest.unlink()
    time.sleep(1.5)
    L.check("a manifest missing from a folder that is there is not a deleted folder",
            need().get("code") != "plugin_gone" and (box.state() or {})["phone"]["bridge"] is True,
            (need(), (box.state() or {}).get("phone")))
    manifest.write_text(json.dumps({"version": "0.1.0"}))
    time.sleep(0.5)

    shutil.rmtree(plugin)
    state = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "plugin_gone", 8)
    L.check("deleting the plugin folder sets needs to plugin_gone with the exact sentence",
            bool(state) and state["needs"]["text"] == SENTENCE and state["needs"]["action"] is None,
            state and state.get("needs"))
    L.check("the link to the phone is cut", bool(L.until(8, lambda: not (box.state() or {})["phone"]["bridge"], 0.05)),
            (box.state() or {}).get("phone"))
    L.check("the phone's connection was closed", phone.closed.wait(5))
    tell = L.until(5, lambda: next((r for r in rows("notify.log") if r["body"] == SENTENCE), None), 0.05)
    L.check("the sentence is said in one pop-up", bool(tell), rows("notify.log"))
    L.check("nothing is deleted: the keys, record and files stay",
            all((box.dir / p).exists() for p in before), [str(p) for p in before if not (box.dir / p).exists()][:5])
    after = kept_files()
    L.check("no file is removed by the plugin-gone handling",
            not (set(before) - set(after)), sorted(set(before) - set(after))[:5])

    connected_before = box.log().count("phone connected")
    try:
        again = L.Peer(box).dial(reading=False)
        again.close()
    except Exception:
        pass
    time.sleep(1.0)
    L.check("the phone cannot link again while the plugin is gone",
            (box.state() or {})["phone"]["bridge"] is False
            and box.log().count("phone connected") == connected_before,
            ((box.state() or {}).get("phone"), box.log().count("phone connected")))
    time.sleep(1.5)
    L.check("one log line names the plugin-gone cut",
            box.log().count("the plugin folder is gone, the link is cut; nothing is deleted") == 1,
            box.log().count("the plugin folder is gone"))
finally:
    box.close()
L.finish()
