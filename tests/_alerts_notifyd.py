#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for the shell's notification service on a private session bus: it answers Notify, and refuses what the
shell refuses (Security.js and Store.js): a title or body that has markup or direction marks, more than three
buttons, a button whose argv breaks a rule (argv[0] starts with "-", a NUL, more than 32 items, an item over 4096
characters), an image that is not an absolute path without "." or ".." parts, or one under /proc, /sys or /dev.
Accepted pop-ups go to FAKE_DIR/notifyd.log and refused ones to FAKE_DIR/notifyd.refused, one JSON line each; the
file FAKE_DIR/ready says it is listening. Runs with DBUS_SESSION_BUS_ADDRESS set to the private bus only.
While the shell is quiet (Do Not Disturb in $HOME/.local/state/omarchy/notifications/quiet.json) it shows only a card
named "omarchy-action" and holds the others in FAKE_DIR/notifyd.held, giving them an id as the shell does."""
import asyncio
import itertools
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "service"))
import bus  # noqa: E402

FOLDER = os.environ["FAKE_DIR"]
QUIET_NAME = "omarchy-action"
MARKUP = re.compile(r"[<>]|&[#a-zA-Z0-9]+;?|://")
DIRECTION = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def value(v):
    """A variant comes as (signature, value) or as the value itself."""
    return v[1] if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) else v


def argv_breaks(argv):
    if not isinstance(argv, list) or not argv or len(argv) > 32:
        return True
    if not all(isinstance(x, str) for x in argv) or str(argv[0]).startswith("-"):
        return True
    return any("\0" in x or len(x) > 4096 for x in argv)


def quiet_now():
    try:
        with open(os.path.join(os.environ["HOME"], ".local/state/omarchy/notifications/quiet.json")) as f:
            return json.load(f).get("dnd") is True
    except (OSError, ValueError, AttributeError):
        return False


def refusal(summary, body, hints):
    if MARKUP.search(summary) or DIRECTION.search(summary):
        return "title is not plain"
    if MARKUP.search(body) or DIRECTION.search(body):
        return "body is not plain"
    buttons = hints.get("omarchy-actions")
    if buttons is not None:
        rows = json.loads(buttons)
        if not isinstance(rows, list) or len(rows) > 3:
            return "more than three buttons"
        for row in rows:
            if len(str(row.get("label", ""))) > 256 or argv_breaks(row.get("argv")):
                return "a button breaks a rule"
    if "omarchy-exec-argv" in hints and argv_breaks(json.loads(hints["omarchy-exec-argv"])):
        return "the click's command breaks a rule"
    image = hints.get("image-path")
    if image is not None:
        parts = image.split("/")
        if not image.startswith("/") or "." in parts or ".." in parts or image.startswith(("/proc", "/sys", "/dev")):
            return "the image path breaks a rule"
    return None


async def main():
    link = bus.Bus(os.environ["DBUS_SESSION_BUS_ADDRESS"])
    await link.connect()
    ids = itertools.count(1)

    def serve(b, call):
        if call.member == "CloseNotification" and call.iface == "org.freedesktop.Notifications" \
                and isinstance(call.args, list) and len(call.args) == 1:
            with open(os.path.join(FOLDER, "notifyd.closed"), "a") as f:
                f.write(json.dumps({"closed": call.args[0]}) + "\n")
            b.reply(call)
            return
        if call.member != "Notify" or call.iface != "org.freedesktop.Notifications" or call.args is None:
            b.error(call, "org.freedesktop.DBus.Error.UnknownMethod", "")
            return
        app, replaces, icon, summary, body, actions, hints, expire = call.args
        hints = {k: value(v) for k, v in hints.items()}
        why = refusal(summary, body, hints)
        muted = not why and quiet_now() and app != QUIET_NAME
        record = {"summary": summary, "body": body, "app": app, "replaces": replaces, "hints": hints, "why": why}
        # as the shell does: a muted card that is transient is dropped, any other is held
        name = ("notifyd.refused" if why else "notifyd.dropped" if muted and hints.get("transient") is True else
                "notifyd.held" if muted else "notifyd.log")
        with open(os.path.join(FOLDER, name), "a") as f:
            f.write(json.dumps(record) + "\n")
        if why:
            b.error(call, "org.freedesktop.DBus.Error.Failed", why)
        else:
            b.reply(call, "u", next(ids))

    link.serve = serve
    await link.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName", "su",
                    "org.freedesktop.Notifications", 0)
    with open(os.path.join(FOLDER, "ready"), "w") as f:
        f.write("ready\n")
    await asyncio.Event().wait()


asyncio.run(main())
