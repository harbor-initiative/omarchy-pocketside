#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The codes core switch runs `pocketside setup rights --auto` as a child: on and off both ask for the change, a
failure shows setup's sentence (or one clear fallback), and the switch itself is saved at once."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

SETUP = str(L.FAKE / "setup")
BUS = str(HERE / "_files_bus.py")


def rows(b, name):
    p = b.fake_dir / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def calls(b):
    p = b.fake_dir / "setup.log"
    return p.read_text().splitlines() if p.exists() else []


b = L.Box(settings={"on": {"codes": False}}, patch={"common.APP": SETUP, "common.SETUP_AUTO_LIMIT": 10},
          stand_ins={"bus": BUS}).start()
try:
    b.cli("locked", "no")
    (b.fake_dir / "auto.mode").write_text("code:")
    ok, text = b.command(["option", "codes", "on"])
    L.check("codes on is accepted at once and saved", ok and text == ""
            and json.loads((b.config / "settings.json").read_text())["on"]["codes"] is True, (ok, text))
    L.check("codes on runs setup rights --auto", L.until(8, lambda: any("rights" in x and x.endswith("--auto")
                                                                         for x in calls(b))), calls(b))
    L.check("a successful right change shows no failure pop-up", rows(b, "notify.log") == [], rows(b, "notify.log"))

    (b.fake_dir / "auto.mode").write_text("code:listener_back")
    ok, text = b.command(["option", "codes", "off"])
    L.check("codes off is accepted at once and saved", ok and json.loads((b.config / "settings.json").read_text())[
        "on"]["codes"] is False, (ok, text))
    L.check("codes off runs setup rights --auto again", L.until(8, lambda: sum(
        "rights" in x and x.endswith("--auto") for x in calls(b)) == 2), calls(b))
    row = L.until(8, lambda: next((r for r in rows(b, "notify.log") if r["body"] == "Sentence from setup."), None))
    L.check("a refused right change shows setup's clear sentence", bool(row), rows(b, "notify.log"))

    (b.fake_dir / "auto.mode").write_text("die")
    before = len(rows(b, "notify.log"))
    ok, _ = b.command(["option", "codes", "on"])
    L.check("codes on with a failed child is still saved", ok)
    L.check("a child that dies runs setup rights --auto", L.until(8, lambda: sum(
        "rights" in x and x.endswith("--auto") for x in calls(b)) == 3), calls(b))
    fallback = L.until(8, lambda: next((r for r in rows(b, "notify.log")[before:]
                                        if "couldn't be changed" in r["body"]), None))
    L.check("a failed child shows one clear fallback sentence", bool(fallback), rows(b, "notify.log")[before:])

    (b.fake_dir / "auto.mode").write_text("busy")
    before = len(rows(b, "notify.log"))
    ok, _ = b.command(["option", "codes", "off"])
    L.check("codes switch with a busy setup child is still saved", ok)
    L.until(8, lambda: sum("rights" in x and x.endswith("--auto") for x in calls(b)) == 4)
    time.sleep(0.6)
    L.check("a busy setup child shows no false failure pop-up", len(rows(b, "notify.log")) == before,
            rows(b, "notify.log")[before:])
finally:
    b.close()
L.finish()
