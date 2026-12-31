# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for service/bus.py for the alerts tests. A pop-up is checked the way the shell's notification service
checks it (Security.js): no markup in its title or its body, at most three buttons, each with a label of at most 256
characters and an argv of at most 32 items of at most 4096 characters, argv[0] not starting with "-", no NUL, an image
that is an absolute path with no "." or ".." parts and not under /proc, /sys or /dev. One that breaks a rule is refused
and written to FAKE_DIR/notify.refused; one that passes goes to FAKE_DIR/notify.log. Both are JSON lines.
While the shell is quiet (Do Not Disturb in $HOME/.local/state/omarchy/notifications/quiet.json) it shows only a card
named "omarchy-action", as the shell does (Delivery.js bypassesQuiet); the others are held: written to
FAKE_DIR/notify.held and given an id, as the shell gives one to a card it mutes."""
import json
import os
import re

FOLDER = os.environ["FAKE_DIR"]
QUIET_NAME = "omarchy-action"
MARKUP = re.compile(r"[<>]|&[#a-zA-Z0-9]+;?|://")
DIRECTION = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def quiet_now():
    try:
        with open(os.path.join(os.environ["HOME"], ".local/state/omarchy/notifications/quiet.json")) as f:
            return json.load(f).get("dnd") is True
    except (OSError, ValueError, AttributeError):
        return False


def session_address():
    return "unix:path=/nonexistent/pocketside-test-bus"


def refusal(summary, body, actions, image):
    if MARKUP.search(summary) or DIRECTION.search(summary):
        return "title has markup or direction marks"
    if MARKUP.search(body) or DIRECTION.search(body):
        return "body has markup or direction marks"
    if len(actions) > 3:
        return "more than three buttons"
    for label, argv in actions:
        if len(label) > 256 or len(argv) > 32 or not argv or str(argv[0]).startswith("-"):
            return "a button's command breaks a rule"
        if any("\0" in str(x) or len(str(x)) > 4096 for x in argv):
            return "a button's command breaks a rule"
    if image is not None:
        parts = image.split("/")
        if not image.startswith("/") or "." in parts or ".." in parts:
            return "image path breaks a rule"
        if image.startswith(("/proc", "/sys", "/dev")):
            return "image path breaks a rule"
    return None


async def notify(address, summary, body="", app="", expire=-1, replaces=0, transient=False, actions=(), image=None,
                 click=True):
    rows = [(label, list(argv)) for label, argv in actions]
    why = refusal(summary, body, rows, image)
    muted = not why and quiet_now() and app != QUIET_NAME
    # as the shell does: a muted card that is transient is dropped, any other is held
    name = ("notify.refused" if why else "notify.dropped" if muted and transient else
            "notify.held" if muted else "notify.log")
    with open(os.path.join(FOLDER, name), "a") as f:
        f.write(json.dumps({"summary": summary, "body": body, "app": app, "expire": expire, "replaces": replaces,
                            "actions": rows, "image": image, "click": click, "why": why}) + "\n")
    return None if why else 1
