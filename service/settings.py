# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""settings.json: the choices the user made. A missing file is all defaults; a wrong value counts as its default;
keys this copy does not know are kept as they are. Every change is written to a new file that then replaces the
old one, and all changes go through one lock."""
import contextlib
import copy
import errno
import fcntl
import json
import os
import time

import common

FILE = common.CONFIG / "settings.json"
LOCK = common.CONFIG / "settings.lock"
LOCK_WAIT = 1                       # s the settings lock is waited for (the command line gives up after 2 s)
# the eight switches of the core, and the sixteen options (each one a folder in options/)
CORE = ("clipboard", "codes", "replies", "photos", "save", "links", "keys", "dock")
OPTIONS = ("lock", "apps", "camera", "kit", "paper", "music", "quiet", "ring", "dial", "battery", "folio", "add",
           "search", "judge", "calls", "internet")
SWITCHES = CORE + OPTIONS
# what setup, `pocketside option` and the panel say of each core switch (tests/core_says.py compares the panel's file)
CORE_SAYS = {
    "clipboard": "Text you copy goes to the other device by itself, both ways. Any program here can read it.",
    "codes": "Login codes that reach your phone show here too. Off hides the words of an alert that looks like one.",
    "replies": "You can answer alerts from this computer. Any program here can send such an answer.",
    "photos": "The newest photos of your phone show here, so you can send or copy them.",
    "save": "Files you share from your phone are saved here by themselves, without asking.",
    "links": "Links you share from your phone open here by themselves.",
    "keys": "Keyboard shortcuts for the phone's window: Super and Ctrl with a number or a letter.",
    "dock": "Your phone gets its own icon in the dock.",
}
SIZES = ("auto", "small", "large")
QUALITIES = ("low", "medium", "high")
LINKS = ("tailscale", "lan")
FOLDERS = ("photos", "files")
# quality: (longest side, pictures a second, bits a second) at home, then away
PICTURE = {"low": ((1024, 30, 3_000_000), (960, 30, 1_500_000)),
           "medium": ((1344, 60, 8_000_000), (1344, 30, 3_000_000)),
           "high": ((1920, 60, 16_000_000), (1344, 30, 3_000_000))}
# alerts: false once the person has left the phone's app out at setup, so that nothing asks for it
DEFAULTS = {"v": 1, "port": 47561, "size": "auto", "quality": "medium", "alerts": True, "link": "tailscale",
            "folders": {"photos": None, "files": None}, "on": dict.fromkeys(SWITCHES, False)}


def clean(raw):
    """The settings as they count: known keys checked, anything else kept as it was."""
    d = copy.deepcopy(raw) if isinstance(raw, dict) else {}
    port = d.get("port")
    v = d.get("v")
    d.update(v=v if type(v) is int and v >= 1 else 1, size=d.get("size") if d.get("size") in SIZES else "auto",
             quality=d.get("quality") if d.get("quality") in QUALITIES else "medium",
             port=port if type(port) is int and 1024 <= port <= 65535 else 47561,
             alerts=d.get("alerts") is not False,
             link=d.get("link") if d.get("link") in LINKS else "tailscale")
    folders = d.get("folders") if isinstance(d.get("folders"), dict) else {}
    d["folders"] = dict(folders, **{k: _folder(folders.get(k)) for k in FOLDERS})
    on = d.get("on") if isinstance(d.get("on"), dict) else {}
    d["on"] = dict(on, **{k: on.get(k) is True for k in SWITCHES})
    return d


def _folder(v):
    """A folder the user chose: an absolute path. None: the usual one, from xdg-user-dir."""
    return v if isinstance(v, str) and os.path.isabs(v) and len(v) <= 4096 else None


def load():
    """The settings as they count now. A file that cannot be read gives the defaults, and says so in the log."""
    try:
        raw = json.loads(FILE.read_text())
    except FileNotFoundError:
        raw = {}
    except (OSError, ValueError):
        common.log("settings_unreadable")
        with contextlib.suppress(OSError):          # kept aside for whoever wants to look; the next change does not write over it
            FILE.replace(FILE.with_name(FILE.name + ".bad"))
        raw = {}
    return clean(raw)


def update(change):
    """Edit the settings under the lock: `change` gets the dict and edits it; the result is written and returned."""
    common.private_dir(common.CONFIG)
    with open(LOCK, "a") as lock:
        os.chmod(LOCK, 0o600)
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise OSError(errno.EAGAIN, "the settings are busy")
                time.sleep(0.05)
        d = load()
        change(d)
        d = clean(d)
        common.write_file(FILE, json.dumps(d, indent=1) + "\n")
    return d


def check_set(key, value):
    """The value of `pocketside set KEY VALUE` as it is to be stored, or None when it is not allowed."""
    if key in ("size", "quality", "link"):
        return value if value in (LINKS if key == "link" else (SIZES if key == "size" else QUALITIES)) else None
    if key.endswith("-folder") and key[:-7] in FOLDERS:
        return value if _folder(value) else None
    return None


def picture(quality, home):
    """(longest side, pictures a second, bits a second) for the chosen quality, at home or away."""
    return PICTURE[quality if quality in QUALITIES else "medium"][0 if home else 1]
