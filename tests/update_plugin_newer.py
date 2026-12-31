#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The plugin's folder is updated first (its files only): the service that still runs the old version says so, as
`service_old`, until `update` brings the service to the new version; then the flag goes."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
W.old_world(box, "0.1.0")
(W.plugin_dir() / "manifest.json").write_text(json.dumps({"id": "harbor-initiative.pocketside", "version": "0.1.1"}))
check("the plugin is newer: the service says service_old", W.wait_for(
    lambda: (W.service_state().get("needs") or {}).get("code") == "service_old", 30),
    W.service_state().get("needs"))
new, target = W.new_part(box, "0.1.1")
code, out, err = W.run_cmd("update", new, target, {"helper": {"port": W.port(), "proto": 1}})
check("update ends with 0", code == 0, f"{code} {err[-200:]}")
check("the new version runs on both devices", W.wait_for(lambda: W.running("0.1.1")), W.service_state().get("version"))
check("the service no longer says service_old", W.wait_for(
    lambda: (W.service_state().get("needs") or {}).get("code") != "service_old", 30), W.service_state().get("needs"))
W.finish(box)
end()
