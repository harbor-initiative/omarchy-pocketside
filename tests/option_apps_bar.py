#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The apps alert-row button on a hidden desktop: the real AlertItem.qml loads and is shown only for an alert that
is openable and is not a login code, says Open here in the bar's words, and sends app open ID SEEN through act."""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

HARNESS = r'''import QtQuick
import Quickshell

ShellRoot {
  id: root
  FloatingWindow {
    id: win
    visible: true
    implicitWidth: 560
    implicitHeight: 800
    Rectangle { id: holder; anchors.fill: parent; color: "white" }
  }
  property var calls: []
  property string dir: Quickshell.env("APPS_DIR")
  property int phase: 0

  function ok(name, cond) { console.log("CHECK " + name + " " + (cond ? "pass" : "fail")) }
  function act(args, input) { calls.push({ args: args, input: input }) }
  function make(item) {
    var c = Qt.createComponent("file://" + dir + "/AlertItem.qml")
    if (c.status === Component.Error) { console.log("FAIL load " + c.errorString()); return null }
    var o = c.createObject(holder, { item: item, act: act })
    if (o === null) console.log("FAIL make " + c.errorString())
    return o
  }
  function first() {
    var o = make({ id: "a1", seen: "s1", open: true, code: false })
    ok("AlertItem.qml loads", o !== null)
    if (o !== null) {
      ok("shown for an openable alert and says Open here",
         o.shown === true && o.visible === true && o.text === "Open here", o.text)
      calls = []
      o.clicked()
      ok("a click sends app open ID SEEN with no words as arguments",
         calls.length === 1 && calls[0].args.join(" ") === "app open a1 s1" && calls[0].input === "",
         JSON.stringify(calls))
      o.destroy()
    }
    o = make({ id: "a2", seen: "", open: true, code: false })
    calls = []
    if (o) o.clicked()
    ok("an alert without seen sends -", o !== null
       && calls.length === 1 && calls[0].args.join(" ") === "app open a2 -", JSON.stringify(calls))
    if (o) o.destroy()
    o = make({ id: "a3", seen: "s3", open: true, code: true })
    ok("hidden for a login code", o !== null && o.shown === false && o.visible === false,
       o && String(o.shown))
    if (o) o.destroy()
    o = make({ id: "a4", seen: "s4", open: false, code: false })
    ok("hidden for an alert that cannot open", o !== null && o.shown === false && o.visible === false,
       o && String(o.shown))
    if (o) o.destroy()
    o = make(null)
    ok("hidden with no alert", o !== null && o.shown === false && o.visible === false,
       o && String(o.shown))
    if (o) o.destroy()
    console.log("DONE")
    Qt.quit()
  }
  Component.onCompleted: Qt.callLater(first)
}
'''

expected = [
    "AlertItem.qml loads", "shown for an openable alert and says Open here",
    "a click sends app open ID SEEN with no words as arguments",
    "an alert without seen sends -", "hidden for a login code",
    "hidden for an alert that cannot open", "hidden with no alert",
]

failed = []
work = quick.scratch()
try:
    home = Path(work, "home")
    home.mkdir(exist_ok=True)
    desk = quick.start_desktop(work)
    try:
        cfg = Path(work, "config")
        cfg.mkdir(parents=True)
        for item in quick.OMARCHY.iterdir():
            if item.name != "shell.qml":
                (cfg / item.name).symlink_to(item)
        (cfg / "shell.qml").write_text(HARNESS, encoding="utf-8")
        extra = {"WAYLAND_DISPLAY": desk["socket"], "QT_QPA_PLATFORM": "wayland",
                 "QT_QUICK_BACKEND": "software", "APPS_DIR": str(quick.ROOT / "options" / "apps")}
        env = quick.clean_env(home, desk["run_dir"], extra)
        log_path = Path(work, "log.txt")
        cmd = ["timeout", "110", "nice", "-n", "15", "quickshell", "-p", str(cfg), "--no-color"]
        with quick.heavy(), open(log_path, "w", encoding="utf-8") as out:
            rc = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT).returncode
        log = log_path.read_text(errors="replace")
        got = {}
        for line in log.splitlines():
            if "CHECK " in line:
                tail = line[line.index("CHECK ") + len("CHECK "):]
                marker = " pass" if tail.endswith(" pass") else " fail"
                name = tail[:-len(marker)].strip()
                got[name] = marker == " pass"
            elif "FAIL " in line:
                failed.append(line[line.index("FAIL "):].strip())
        for name in expected:
            if name not in got:
                failed.append("missing check: " + name)
            elif not got[name]:
                failed.append("check failed: " + name)
        if "DONE" not in log:
            failed.append("the harness did not finish (exit %s)" % rc)
        failed += ["log: " + b for b in quick.problems(log)]
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:10] + failed[-10:]:
    print("  " + f)
if failed and "DONE" not in log:
    print("--- log ---")
    print(log[-3000:])
sys.exit(quick.finish(bool(failed), "AlertItem.qml loads, shows for openable non-code alerts and sends app open"))
