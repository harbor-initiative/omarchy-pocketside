#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""One case of the kill check, in its own sealed box: the update (or uninstall) is killed with SIGKILL at step N, then the
same command runs again. N = 0 kills nothing and returns the list of steps. Prints one JSON line. The driver
(update_kill.py, uninstall_kill.py) holds the heavy lock; this does not take it."""
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _w8_person as P  # noqa: E402

command, kill_at = sys.argv[1], int(sys.argv[2])
box = W.world()
checks = []
UPDATE_SERVICE = ("pocketside", "pocketside.service.in", "common.py", "report.py", "settings.py", "version.py",
                  "service.py", "link.py", "wire.py", "parts.py")
UNINSTALL_SERVICE = UPDATE_SERVICE + ("files.py", "bus.py")


def slim_copy(dst, version=None, proto=None, desktop=False, uninstall=False, setup=True):
    """A copy that keeps the service and setup modules these cases run; the other service parts are left out so
    that killing at every step stays within the test's time. The old running copy needs no setup files."""
    dst = W.make_copy(dst, version=version, proto=proto, desktop=desktop)
    keep = UNINSTALL_SERVICE if uninstall else UPDATE_SERVICE
    for p in (dst / "service").iterdir():
        if p.is_file() and p.name not in keep:
            p.unlink()
    if not setup:
        shutil.rmtree(dst / "setup")
    return dst


def slim_world(version="0.1.0"):
    """The installed old version and its dialling helper, as W.old_world, on a slim copy."""
    old = slim_copy(box.root / ("copy-" + version), setup=False)
    W.install_copy(old, version)
    (W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
    (W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
    W.systemctl(box, "start", W.UNIT)
    W.fake_phone(box, bridge_bytes=W.OLD_HELPER, pub_line=W.TEST_PUB)
    W.start_helper(box, version)
    if not W.wait_for(lambda: W.running(version)):
        raise SystemExit(f"the {version} service and its helper did not come up")
    return old


def slim_new_part(version="0.1.1", proto=1):
    """The new copy and its phone part, on a slim copy."""
    new = slim_copy(box.root / ("copy-" + version), version=version, proto=proto)
    target = box.root / ("phone-part-" + version)
    target.mkdir(exist_ok=True)
    (target / "bridge.dex").write_bytes(W.NEW_HELPER)
    (target / "app.apk").write_bytes(W.signed_app(box, version).read_bytes())
    return new, target


def check(what, ok, note=""):
    checks.append([what, bool(ok), "" if ok else str(note)[:200]])


def sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def describe(app_sha_new, app_sha_old):
    """What is on each device now: this computer's version, its current copy and its service's version, the phone's
    helper, its app and the helper's process. Each is "old", "new" or the value found."""
    cur = Path(os.path.realpath(W.data() / "current")).name if (W.data() / "current").exists() else None
    bridge = sha(box.stand / "files" / "bridge.dex")
    app = sha(box.stand / "apps" / W.PKG / "base.apk")
    st = W.service_state()
    return {"service": st.get("version"), "current": cur,
            "bridge": ("old" if bridge == hashlib.sha256(W.OLD_HELPER).hexdigest() else
                       "new" if bridge == hashlib.sha256(W.NEW_HELPER).hexdigest() else bridge),
            "app": "old" if app == app_sha_old else "new" if app == app_sha_new else app,
            "helper_connected": bool((st.get("phone") or {}).get("connected")),
            "phone_leftovers": sorted(p.name for p in (box.stand / "files").iterdir()
                                      if p.name.endswith((".old", ".old.new", ".new")))}


def whole(d, version):
    return (d["service"] == version and d["current"] == version and d["bridge"] == ("old" if version == "0.1.0" else "new")
            and d["app"] == ("old" if version == "0.1.0" else "new") and d["helper_connected"] and not d["phone_leftovers"])


def update_case():
    slim_world("0.1.0")
    app_old = sha(box.stand / "apps" / W.PKG / "base.apk")
    new, target = slim_new_part("0.1.1")
    app_new = sha(target / "app.apk")
    patch = {"helper": {"port": W.port(), "proto": 1}, "service_only": True}
    if kill_at == 0:
        code, out, err = W.run_cmd("update", new, target, patch)
        steps = [[int(x.split()[1]), x.split()[2]] for x in out.splitlines() if x.startswith("STEP ")]
        checks.append(["the dry run ends with 0", code == 0, err[-200:]])
        checks.append(["the dry run reaches the new version", whole(describe(app_new, app_old), "0.1.1"), describe(app_new, app_old)])
        return {"steps": steps}
    code1, out1, err1 = W.run_cmd("update", new, target, dict(patch, kill_at=kill_at))
    check("the update was killed at this step", code1 == -9, code1)
    after = describe(app_new, app_old)
    state = "old" if whole(after, "0.1.0") else "new" if whole(after, "0.1.1") else "between"
    code2, out2, err2 = W.run_cmd("update", new, target, patch)
    W.wait_for(lambda: W.running("0.1.1") or W.running("0.1.0"))
    final = describe(app_new, app_old)
    check("the same update, run again, ends with 0 or with the old version whole", code2 in (0, 1), f"{code2} {err2[-150:]}")
    if code2 == 0:
        check("after the run again: the new version runs whole on both devices", whole(final, "0.1.1"), final)
    else:
        check("after the run again that failed: the old version runs whole on both devices", whole(final, "0.1.0"), final)
    check("no two halves: this computer and the phone agree on the version", (final["bridge"] == "new") == (final["service"] == "0.1.1"),
          final)
    check("nothing printed names the phone's serial or this computer's key",
          W.S.SERIAL not in out1 + err1 + out2 + err2 and W.TEST_PUB not in out1 + err1 + out2 + err2)
    return {"after_kill": state, "after_kill_state": after, "rerun_code": code2, "final": final}


def uninstall_case():
    home = W.home()
    P.plant_person(home)
    copy = slim_copy(box.root / "copy", desktop=True, uninstall=True)
    W.install_copy(copy, "0.1.0")
    import placed
    rules = Path(os.environ["XDG_STATE_HOME"]) / "omarchy/toggles/hypr/pocketside.lua"
    rules.parent.mkdir(parents=True, exist_ok=True)
    rec = placed.Record()
    rec.place_file(rules, b"-- rules of Pocketside\n")         # the window rules file, as the desktop part places it
    rec.add("pin", "pocketside")                               # the dock's pin, as the desktop part writes it
    (box.run / "hypr" / "sig-kill").mkdir(parents=True, exist_ok=True)
    (box.run / "hypr" / "sig-kill" / ".socket.sock").write_text("")
    (W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
    (W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
    W.systemctl(box, "start", W.UNIT)
    W.fake_phone(box, pub_line=W.TEST_PUB)
    W.start_helper(box, "0.1.0")
    W.wait_for(lambda: W.running("0.1.0"))
    before = P.snapshot(home)
    person = [x for x in P.PERSON_ALL if x in before]
    check("the person's 30 entries are planted", len(person) == P.PERSON_COUNT, len(person))

    def same_person():
        after = P.snapshot(home)
        return all(after.get(k) == before[k] for k in person), [k for k in person if after.get(k) != before[k]][:3]

    if kill_at == 0:
        code, out, err = W.run_cmd("uninstall", copy, "-", {"yes": True})
        steps = [[int(x.split()[1]), x.split()[2]] for x in out.splitlines() if x.startswith("STEP ")]
        checks.append(["the dry run ends with 0", code == 0, out[-200:] + err[-200:]])
        return {"steps": steps, "person_entries": len(person)}
    code1, out1, err1 = W.run_cmd("uninstall", copy, "-", {"yes": True, "kill_at": kill_at})
    check("the uninstall was killed at this step", code1 == -9, code1)
    ok, names = same_person()
    check("after the kill: the person's entries are the same as before", ok, names)
    code2, out2, err2 = W.run_cmd("uninstall", copy, "-", {"yes": True})
    check("the same uninstall, run again, ends with 0", code2 == 0, f"{code2} {err2[-200:]}")
    ok, names = same_person()
    check("after the run again: the person's entries are the same as before", ok, names)
    ours = [W.command_path(), W.unit_path(), W.data() / "current", W.data() / "versions", W.state() / "placed.json",
            W.config() / "settings.json", W.config() / "link", W.config() / "sign", W.config() / "phone.json", rules]
    left = [str(p) for p in ours if os.path.lexists(p)]
    check("after the run again: nothing of Pocketside's list is left on this computer", not left, left[:4])
    check("after the run again: the phone has no app, no helper file and no folder of ours",
          box.phone_state().get("installed") is None and not (box.stand / "files" / "bridge.dex").exists(),
          box.phone_state().get("installed"))
    check("nothing printed names the phone's serial or this computer's key",
          W.S.SERIAL not in out1 + err1 + out2 + err2 and W.TEST_PUB not in out1 + err1 + out2 + err2)
    return {"killed_at": kill_at}


result = update_case() if command == "update" else uninstall_case()
W.finish(box)
print(json.dumps({"command": command, "n": kill_at, "checks": checks, **result}), flush=True)
