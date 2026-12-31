# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What Pocketside places and takes back, as data and rules: the kinds of item, the top folders, the table of what
the running program makes by itself, the closed list of places outside them, the sentences the person reads, and the
checks of a path. Nothing here touches the disk; placed.py does that."""
import errno
import json
import os
import re
import sys
from pathlib import Path


KINDS = ("file", "folder", "tree", "link", "unit", "pin", "default", "root", "phone-folder", "phone-app",
         "phone-right", "phone-pairing")
LOCAL = ("file", "folder", "tree", "link", "unit")
SIDES = ("computer", "phone")
ROOTS = ("CONFIG", "DATA", "STATE", "CACHE", "RUN")
HEX = re.compile(r"[0-9a-f]{64}")
# The twelve pinned files of phone/model.json when that file cannot be read (the same list the copy ships).
MODEL_PIN = ("e2b.gguf", "llama-server", "libllama-server-impl.so", "libllama-common.so", "libmtmd.so",
             "libllama.so", "libggml.so", "libggml-base.so", "libggml-cpu-android_armv8.6_1.so",
             "libggml-cpu-android_armv8.2_2.so", "LICENSE", "Apache-2.0.txt")


def _model_names():
    """The names of the local model copy: the entries of phone/model.json, or MODEL_PIN when it is missing."""
    path = Path(__file__).resolve().parent.parent / "phone" / "model.json"
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError):
        return MODEL_PIN
    names = []
    if isinstance(raw, list):
        for entry in raw:
            name = entry.get("name") if isinstance(entry, dict) else None
            if (isinstance(name, str) and name not in ("", ".", "..") and "/" not in name and "\x00" not in name
                    and name not in names):
                names.append(name)
    return tuple(names) if len(names) == len(MODEL_PIN) else MODEL_PIN
# What the running program makes by itself, as (root, path under the root, kind). The sweep takes an entry only when
# it is named here, so two kinds of file are not named on purpose: a `held/*.held` file is a file the person is
# waiting on (save or drop), and `adb/.android/adbkey*` is this computer's own key, which goes only when the phone
# has forgotten it (lifecycle.remove_adb_home). Neither is ever swept, whether or not index.json is readable.
RUNTIME = (
    ("CONFIG", r"settings\.json", "file"),
    ("CONFIG", r"settings\.json\.bad", "file"),
    ("CONFIG", r"\.settings\.json\.\d+", "file"),
    ("CONFIG", r"settings\.lock", "file"),
    ("CONFIG", r"phone\.json", "file"),
    ("CONFIG", r"link/app\.crt", "file"),
    ("CONFIG", r"link/pair\.json", "file"),
    ("CONFIG", r"link/pair-phone\.crt", "file"),
    ("CONFIG", r"link/host\.id", "file"),
    ("CONFIG", r"sign", "dir"),
    ("CONFIG", r"sign/\.(key|cert)\.pem\.tmp-\d+", "file"),
    ("CONFIG", r"\.phone\.json\.\d+", "file"),
    ("CONFIG", r"adb/\.android", "dir"),
    ("STATE", r"events\.log", "file"),
    ("STATE", r"\.events\.log\.\d+", "file"),
    ("STATE", r"screen\.json", "file"),
    ("STATE", r"\.screen\.json\.\d+", "file"),
    ("STATE", r"alerts\.json", "file"),
    ("STATE", r"\.alerts\.json\.\d+", "file"),
    ("STATE", r"camera\.json", "file"),
    ("STATE", r"\.camera\.json\.\d+", "file"),
    ("STATE", r"kit\.json", "file"),
    ("STATE", r"\.kit\.json\.\d+", "file"),
    ("STATE", r"quiet\.json", "file"),
    ("STATE", r"\.quiet\.json\.\d+", "file"),
    ("STATE", r"battery\.json", "file"),
    ("STATE", r"\.battery\.json\.\d+", "file"),
    ("STATE", r"calls\.json", "file"),
    ("STATE", r"\.calls\.json\.\d+", "file"),
    ("STATE", r"internet\.json", "file"),
    ("STATE", r"\.internet\.json\.\d+", "file"),
    ("STATE", r"\.placed\.json\.tmp", "file"),
    ("CACHE", r"held", "dir"),
    ("CACHE", r"held/index\.json", "file"),
    ("CACHE", r"held/\.index\.json\.\d+", "file"),
    ("CACHE", r"held/\.pocketside-[0-9a-f]{32}\.part", "file"),
    ("CACHE", r"download", "dir"),
    ("CACHE", r"download/[0-9a-f]{16}\.zip", "file"),
    ("CACHE", r"build", "dir"),
    ("CACHE", r"build/[^/]+", "file"),
    ("CACHE", r"setup-work", "dir"),
    ("CACHE", r"setup-work/[^/]+", "file"),
    ("CACHE", r"paper", "dir"),
    ("CACHE", r"paper/[0-9a-f]{32}", "dir"),
    ("CACHE", r"paper/[0-9a-f]{32}/.*", "dir"),
    ("CACHE", r"paper/[0-9a-f]{32}/.*", "file"),
    ("RUN", r"ctl\.sock", "file"),
    ("RUN", r"adb\.sock", "file"),
    ("RUN", r"state\.json", "file"),
    ("RUN", r"\.state\.json\.\d+", "file"),
    ("RUN", r"told\.json", "file"),
    ("RUN", r"\.told\.json\.\d+", "file"),
    ("RUN", r"locked", "file"),
    ("RUN", r"lock", "file"),
    ("RUN", r"thumbs", "dir"),
    ("RUN", r"thumbs/(img|doc)-\d{1,18}\.jpg", "file"),
    ("RUN", r"thumbs/(img|doc)-\d{1,18}\.new", "file"),
    ("RUN", r"icons", "dir"),
    ("RUN", r"icons/[0-9a-f]{32}\.png", "file"),
    ("RUN", r"icons/\.new\.\d+", "file"),
    ("RUN", r"search", "dir"),
    ("RUN", r"search/(img|doc)-\d{1,18}\.jpg", "file"),
    ("RUN", r"search/(img|doc)-\d{1,18}\.new", "file"),
    ("RUN", r"guard\.sock", "file"),
    ("RUN", r"internet", "dir"),
    ("RUN", r"internet/[^/]+", "file"),
    ("RUN", r"internet-install\.conf", "file"),
    ("DATA", r"versions", "dir"),
    ("DATA", r"phone", "dir"),
    ("DATA", r"(versions|phone)/\.[0-9.]+\.[0-9a-f]{12}\.tmp", "dir"),
    ("DATA", r"(versions|phone)/\.[0-9.]+\.[0-9a-f]{12}\.tmp/.*", "file"),
    ("DATA", r"(versions|phone)/\.[0-9.]+\.[0-9a-f]{12}\.tmp/.*", "dir"),
    ("DATA", r"camera", "dir"),
    ("DATA", r"camera/pocketside-camera", "file"),
    ("DATA", r"camera/pocketside-camera\.build\.\d+", "file"),
    ("DATA", r"camera/source\.sha256", "file"),
    ("DATA", r"model", "dir"),
    ("DATA", r"model/NOTICE\.txt", "file"),
    ("DATA", r"model/model\.sums", "file"),
) + tuple(("DATA", r"model/" + re.escape(name), "file") for name in _model_names())
_RUNTIME = tuple((root, re.compile(rx), kind) for root, rx, kind in RUNTIME)
DAMAGED = ("The list of what Pocketside placed is damaged, so nothing was removed. Copy the file placed.json "
           "from Pocketside's state folder somewhere safe, then ask for help. Do not delete it.")
NEWER = ("The list of what Pocketside placed was made by a newer Pocketside. Update Pocketside, then run this "
         "again. Nothing was changed.")
OTHER_HOME = ("The list of what Pocketside placed was made for another home folder, so nothing was changed or "
              "removed here.")
BUSY = "Another Pocketside step is still changing the list of what it placed. Wait for it, then run this again."
RUN_BUSY = "Pocketside's setup, update or uninstall is already running. Wait for it to finish, then run this again."
NOT_OURS = "{} is already there, and Pocketside did not put it there, so it was left alone."
CHANGED = "{} was changed after Pocketside placed it, so it was left. Remove it yourself if you do not want it."
TREE_CHANGED = ("{} was changed after Pocketside placed it, so Pocketside stopped there and left it as it is. To put "
                "Pocketside right, run `pocketside uninstall`, then set Pocketside up again.")
CHANGED_NOW = "{} changed while Pocketside was writing to it, so nothing was changed. Run this again."
NO_PLACE = "Pocketside does not write to {}: that is outside its own folders and the places it may change."
ROOT_FOLDER = "{} is one of Pocketside's top folders. It is never made or removed as an item."
NO_ROOM = "This computer has no room left for Pocketside. Free some space, then run this again."
CANT_OPEN = "Pocketside can't open the list of what it placed. Check the folder's permissions, then run this again."
STILL_THERE = "{} is still there. Run this again."
COULDNT = "Couldn't take back {}. It stays on the list; run this again."
NOT_EMPTY = "{} holds things Pocketside did not put there, so it was kept. Remove them yourself if you do not want them."
NO_HANDLER = "Pocketside can't take back {} from here. It stays on the list."
LEFT_AS_IS = "Pocketside did not put it there, so it was left."
SYMLINK_ROOT = "{} is a link or lies under one, so Pocketside did not change it."
STILL_LISTED = "Some of what Pocketside placed is still on the list, so the list stays. Run uninstall again."
BAD_NAMES = "The files to place do not all have plain names, so nothing was placed."

def _common():
    """The service's common module, found beside this folder."""
    service = str(Path(__file__).resolve().parent.parent / "service")
    if service not in sys.path:
        sys.path.insert(0, service)
    import common
    return common

def default_path():
    """The record in Pocketside's state folder (common.PLACED)."""
    return _common().PLACED

def adb_home():
    """The folder where Pocketside's adb keeps its key: the adb folder of the config folder."""
    return Path(_common().CONFIG) / "adb"

def _home():
    return os.path.realpath(os.path.expanduser("~"))

def _xdg(name, default):
    """The folder of an XDG variable when it holds an absolute path, else the default under the home folder: the
    rule of service/common.py, so that every part of setup finds the same folders."""
    value = os.environ.get(name, "")
    return value if os.path.isabs(value) else os.path.join(_home(), default)

def _xdg_bases():
    """The folders the top folders sit in (the XDG base folders). Setup may make one of them when it is missing."""
    return {os.path.dirname(r) for r in _roots().values()}

def _roots():
    """The realpath of each of Pocketside's top folders, by name."""
    c = _common()
    return {name: os.path.realpath(getattr(c, name)) for name in ROOTS}

def _top_paths():
    """The lexical path of each of Pocketside's top folders, without resolving a final link."""
    c = _common()
    return {name: os.path.abspath(str(getattr(c, name))) for name in ROOTS}

def _joined(path):
    """The absolute path with its parent folder resolved and its last name kept, so a link at the end stays a link."""
    p = os.path.abspath(os.path.expanduser(str(path)))
    return os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))

def _under(p, base):
    """True when `p` lies strictly inside the folder `base`."""
    return p.startswith(base.rstrip(os.sep) + os.sep)

def display(path):
    """A path as placed.json keeps it: ~ for the home folder, ~/... below it, else the absolute path."""
    p = _joined(path)
    home = _home()
    if p == home:
        return "~"
    if p.startswith(home + "/"):
        return "~" + p[len(home):]
    return p

def real(what):
    """The absolute path for `what`, with ~ expanded. A link at the end stays a link."""
    return Path(os.path.abspath(os.path.expanduser(str(what))))

def _outside_places():
    """The closed list of places outside Pocketside's own folders that setup may place, by kind."""
    home = _home()
    xdg_state = _xdg("XDG_STATE_HOME", os.path.join(".local", "state"))
    xdg_data = _xdg("XDG_DATA_HOME", os.path.join(".local", "share"))
    folio = os.path.join(xdg_data, "folio", "plugins", "pocketside-send")
    return {
        "file": {_joined(os.path.join(home, ".local", "share", "applications", "pocketside.desktop")),
                 _joined(os.path.join(home, ".local", "share", "icons", "hicolor", "scalable", "apps",
                                      "pocketside.svg")),
                 _joined(os.path.join(xdg_state, "omarchy", "toggles", "hypr", "pocketside.lua")),
                 _joined(os.path.join(xdg_data, "applications", "pocketside-tel.desktop")),
                 _joined(os.path.join(folio, "manifest.json")),
                 _joined(os.path.join(folio, "send"))},
        "link": {_joined(os.path.join(home, ".local", "bin", "pocketside")),
                 _joined(os.path.join(home, ".config", "systemd", "user", "graphical-session.target.wants",
                                      "pocketside.service"))},
        "unit": {_joined(os.path.join(home, ".config", "systemd", "user", "pocketside.service"))},
    }

def _allowed_file(p, kind):
    """A file, unit or link: inside one of our top folders, or one of the named places outside them."""
    return any(_under(p, r) for r in _roots().values()) or p in _outside_places().get(kind, ())

def _allowed_folder(p):
    """A folder that may be made or taken back: strictly inside a top folder, a folder under the home folder above a
    top folder or a named outside place, or a folder below an XDG base folder above such a place."""
    roots = list(_roots().values())
    home = _home()
    if p in roots or p == home:
        return False
    if any(_under(p, r) for r in roots):
        return True
    targets = set().union(*_outside_places().values()) | set(roots)
    bases = _xdg_bases() | {os.path.realpath(_xdg("XDG_DATA_HOME", os.path.join(".local", "share"))),
                            os.path.realpath(_xdg("XDG_STATE_HOME", os.path.join(".local", "state")))}
    if _under(p, home):
        return any(_under(x, p) for x in targets)
    if p in bases and p != os.sep:
        return True
    return any(_under(p, b) and any(_under(x, p) for x in targets) for b in bases)

def _allowed(p, kind):
    if kind == "folder":
        return _allowed_folder(p)
    if kind == "tree":
        return any(_under(p, r) for r in _roots().values())
    return _allowed_file(p, kind)

def _root_of(p):
    """(root name, path under it with / separators) for a folder inside a top folder, else None."""
    for name, base in _roots().items():
        if p == base:
            return name, ""
        if _under(p, base):
            return name, os.path.relpath(p, base).replace(os.sep, "/")
    return None

def _os_text(error, fallback):
    """The sentence for an OS error: no room when the disk is full, else the fallback."""
    return NO_ROOM if getattr(error, "errno", None) in (errno.ENOSPC, errno.EDQUOT) else fallback
