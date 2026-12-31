# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""service/bus.py on a private session bus: a dbus-daemon of this test's own, and a notification stand-in on it that
refuses what the shell refuses (tests/_alerts_notifyd.py). The real bus.notify sends the pop-ups: their buttons,
their click, a picture, a replacement, and the bad ones that must be refused. Nothing reaches the real session bus
or the desktop: the sealed box has none."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import bus  # noqa: E402

if not Path("/usr/bin/dbus-daemon").exists():
    print("skipped: dbus-daemon is not installed here")
    sys.exit(0)

tmp = Path(tempfile.mkdtemp(prefix="pk-w2d-bus-"))
address = f"unix:path={tmp}/bus"
quiet = tmp / "home" / ".local/state/omarchy/notifications"     # the stand-in's own home: the shell's Do Not Disturb file
quiet.mkdir(parents=True)
env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=address, FAKE_DIR=str(tmp), HOME=str(tmp / "home"))
daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--nopidfile", f"--address={address}"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
notifyd = None
try:
    L.until(10, lambda: (tmp / "bus").exists())
    notifyd = subprocess.Popen([sys.executable, "-I", str(HERE / "_alerts_notifyd.py")], env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    L.check("the private bus is up with a notification stand-in on it", bool(L.until(10, lambda: (tmp / "ready").exists())))

    pocketside = str(HERE.parent / "service" / "pocketside")
    picture = tmp / "chat.png"
    picture.write_bytes(b"")

    async def send_all():
        got = {
            "plain": await bus.notify(address, "Chat \u00b7 Ana", "Lunch at noon?", app="Pocketside", expire=8000,
                                      transient=True),
            "buttons": await bus.notify(address, "Acme \u00b7 Login", "Look at your phone.", expire=30000,
                                        actions=[("Copy code", [pocketside, "alert", "code", "t:1"]),
                                                 ("Open", [pocketside, "alert", "open", "t:1"])]),
            "three": await bus.notify(address, "Three", "x", actions=[("a", ["/bin/true"]), ("b", ["/bin/true"]),
                                                                      ("c", ["/bin/true"])]),
            "four": await bus.notify(address, "Four", "x", actions=[(str(i), ["/bin/true"]) for i in range(4)]),
            "markup": await bus.notify(address, "<b>Bold</b> title", "x"),
            "body_markup": await bus.notify(address, "Plain", "<a href='x'>link</a>"),
            "dash_argv": await bus.notify(address, "Dash", "x", actions=[("d", ["-rf", "/"])]),
            "image": await bus.notify(address, "Picture", "x", image=str(picture)),
            "image_proc": await bus.notify(address, "Picture", "x", image="/proc/self/status"),
            "image_dots": await bus.notify(address, "Picture", "x", image="/tmp/../etc/x.png"),
            "replace": await bus.notify(address, "Chat \u00b7 Ana", "Lunch at one?", replaces=1),
        }
        (quiet / "quiet.json").write_text(json.dumps({"dnd": True}))
        got["dnd_plain"] = await bus.notify(address, "Chat \u00b7 Ana", "Quiet lunch?", app="Pocketside")
        got["dnd_dropped"] = await bus.notify(address, "Chat \u00b7 Ana", "Quiet drop?", app="Pocketside",
                                              transient=True)
        got["dnd_call"] = await bus.notify(address, "Phone \u00b7 Ana", "Incoming call", app="omarchy-action",
                                           transient=True)
        (quiet / "quiet.json").write_text(json.dumps({"dnd": False}))
        got["off_plain"] = await bus.notify(address, "Chat \u00b7 Ana", "Lunch is on", app="Pocketside",
                                            transient=True)
        # the kept connection is dead under the next pop-up: its send fails, and the card goes over a new one
        first = await bus.notify(address, "Kept \u00b7 Ana", "first kept", app="Pocketside")
        kept = bus._kept[1]
        asyncio.get_running_loop().remove_reader(kept.sock.fileno())
        kept.sock.close()
        again = await bus.notify(address, "Kept \u00b7 Ana", "second kept", app="Pocketside")
        got["kept_first"], got["kept_again"], got["kept_new"] = first, again, bus._kept[1] is not kept
        got["closed"] = await bus.close_notification(address, got["plain"])
        got["closed_id"] = got["plain"]
        return got

    got = asyncio.run(send_all())
    accepted = [json.loads(x) for x in (tmp / "notifyd.log").read_text().splitlines()] \
        if (tmp / "notifyd.log").exists() else []
    refused = [json.loads(x) for x in (tmp / "notifyd.refused").read_text().splitlines()] \
        if (tmp / "notifyd.refused").exists() else []
    held = [json.loads(x) for x in (tmp / "notifyd.held").read_text().splitlines()] \
        if (tmp / "notifyd.held").exists() else []
    dropped = [json.loads(x) for x in (tmp / "notifyd.dropped").read_text().splitlines()] \
        if (tmp / "notifyd.dropped").exists() else []
    closed = [json.loads(x) for x in (tmp / "notifyd.closed").read_text().splitlines()] \
        if (tmp / "notifyd.closed").exists() else []
    L.check("a plain pop-up gets its id", isinstance(got["plain"], int), got["plain"])
    L.check("a pop-up with two buttons is shown with both", isinstance(got["buttons"], int)
            and [r["label"] for r in json.loads(accepted[1]["hints"]["omarchy-actions"])] == ["Copy code", "Open"],
            got["buttons"])
    L.check("a pop-up with three buttons is shown", isinstance(got["three"], int))
    L.check("a pop-up with four buttons is refused by the shell's rules", got["four"] is None
            and any(r["why"] == "more than three buttons" for r in refused), refused[-1:])
    L.check("a title with markup is refused: it would be read as markup", got["markup"] is None
            and any("title" in (r["why"] or "") for r in refused))
    L.check("a body with markup is refused", got["body_markup"] is None)
    L.check("a button whose command starts with a dash is refused", got["dash_argv"] is None)
    L.check("a picture under /proc is refused", got["image_proc"] is None)
    L.check("a picture path with dots is refused", got["image_dots"] is None)
    L.check("a picture of ours is shown", isinstance(got["image"], int)
            and any(r["hints"].get("image-path") == str(picture) for r in accepted))
    L.check("a replacement gives the id it replaces", isinstance(got["replace"], int)
            and any(r["replaces"] == 1 for r in accepted))
    L.check("a pop-up that is transient says so, and one with buttons sends its click's command", any(
        r["hints"].get("transient") is True for r in accepted)
        and any("omarchy-exec-argv" in r["hints"] and "omarchy-actions" in r["hints"] for r in accepted),
        [r["hints"] for r in accepted][:2])
    L.check("every accepted pop-up's title is plain text", all(
        not any(c in r["summary"] for c in "<>") for r in accepted))
    L.check("a pop-up with the phone's name is shown while Do Not Disturb is off", isinstance(got["off_plain"], int)
            and any(r["body"] == "Lunch is on" and r["app"] == "Pocketside" for r in accepted), accepted[-1:])
    L.check("while Do Not Disturb is on, a pop-up with the phone's name is held, not shown", isinstance(
        got["dnd_plain"], int) and any(r["body"] == "Quiet lunch?" and r["app"] == "Pocketside" for r in held)
        and not any(r["body"] == "Quiet lunch?" for r in accepted), held[-1:])
    L.check("while Do Not Disturb is on, a transient pop-up is dropped, as the shell drops it: not held, not shown",
            isinstance(got["dnd_dropped"], int) and any(r["body"] == "Quiet drop?" for r in dropped)
            and not any(r["body"] == "Quiet drop?" for r in held + accepted), (dropped[-1:], held[-1:]))
    L.check("while Do Not Disturb is on, a call's pop-up named omarchy-action is shown", isinstance(
        got["dnd_call"], int) and any(r["body"] == "Incoming call" and r["app"] == "omarchy-action" for r in accepted),
        accepted[-1:])
    L.check("a pop-up whose kept bus connection is dead is sent once more over a new one", isinstance(got["kept_again"], int)
            and got["kept_new"] and any(r["body"] == "second kept" for r in accepted),
            (got["kept_first"], got["kept_again"], got["kept_new"]))
    L.check("a card can be closed by the id its Notify gave", got["closed"] is True
            and any(r["closed"] == got["closed_id"] for r in closed), (got["closed"], closed))
finally:
    for p in (notifyd, daemon):
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
    shutil.rmtree(tmp, ignore_errors=True)
L.finish()
