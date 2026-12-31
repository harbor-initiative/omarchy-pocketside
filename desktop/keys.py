# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's shortcuts, and which of their keys the person already uses.

A key is the person's when one of two sources has a bind on it that Omarchy does not give: Hyprland's list of binds as it
is now, and the person's own Lua files under ~/.config/hypr (a bind written after the setup is in the files before Hyprland
has it). Omarchy's own binds are read from its folder (literal ones, and the Bar panel loop), and a bind of ours is known
by its description. Without a running Hyprland nothing can be told for certain, so every key is left alone and place()
says so; the files alone do not decide it."""
import json
import os
import re
import subprocess
from pathlib import Path

OMARCHY = Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy") / "default"
SUPER_CTRL = 64 | 4                                # Hyprland's modifier mask for Super and Ctrl, nothing else
# Hyprland's own key codes for the names we use (xkb: evdev + 8); digits are the code of the key row
NAMED_CODES = {"LEFT": 113, "RIGHT": 114, "UP": 111, "DOWN": 116, "J": 44, "G": 42}
DIGIT_CODES = {"1": 10, "2": 11, "3": 12, "4": 13, "5": 14, "6": 15, "7": 16, "8": 17, "9": 18, "0": 19}
# the Bar panel binds of Omarchy: a loop over 1 to 9 in its utilities file (its keys are not literal there)
PANEL_LOOP = {f"code:{n + 9}": f"Bar panel {n}" for n in range(1, 10)}
BIND_CALL = re.compile(r'\b(?:o\.bind|o\.rebind|o\.bind_toggle|o\.bind_hold|hl\.bind)\(\s*"([^"]+)"\s*,\s*"([^"]*)"')
BIND_START = re.compile(r'\b(?:o\.bind|o\.rebind|o\.bind_toggle|o\.bind_hold|hl\.bind)\s*\(\s*"([^"]+)"')
SECOND_LITERAL = re.compile(r'\s*,\s*"([^"]*)"')
LONG_COMMENT = re.compile(r"--\[(=*)\[")                 # Lua's long comment, opened with any count of equal signs
LONG_STRING = re.compile(r"\[(=*)\[")                    # Lua's long string, kept whole (a dash inside is not a comment)
PLACED_TEXT = re.compile(r'\["([^"]+)"\] = "((?:[^"\\]|\\.)*)"')    # one row of the rules file's TEXT table
MOD_WORDS = {"SUPER": 64, "CTRL": 4, "SHIFT": 1, "ALT": 8}


def xdg_folder(variable, fallback):
    """A folder from its XDG variable when that holds an absolute path, else the usual folder under home. The same rule
    as service/common.py, which ignores a relative value."""
    value = os.environ.get(variable, "")
    return Path(value) if os.path.isabs(value) else Path(os.path.expanduser("~")) / fallback


def canon(name):
    """One name for a key: 'code:N' when its key code is known (digits and the named keys), else the name in capitals."""
    name = name.strip()
    if name.startswith("code:"):
        return name
    if name in DIGIT_CODES:
        return f"code:{DIGIT_CODES[name]}"
    if name.upper() in NAMED_CODES:
        return f"code:{NAMED_CODES[name.upper()]}"
    return name.upper()


def split(keys):
    """'SUPER + CTRL + LEFT' -> (modmask, canonical key). Only the modifiers Super, Ctrl, Shift and Alt are known."""
    parts = [p.strip() for p in keys.split("+")]
    mask = 0
    for word in parts[:-1]:
        mask |= MOD_WORDS.get(word.upper(), 0)
    return mask, canon(parts[-1])


def omarchy_binds():
    """(modmask, canonical key) -> set of the descriptions Omarchy gives that bind: read from its own files."""
    found = {}
    for path in sorted(OMARCHY.rglob("*.lua")):
        for keys, description in BIND_CALL.findall(path.read_text(errors="replace")):
            found.setdefault(split(keys), set()).add(description)
    for code, description in PANEL_LOOP.items():
        found.setdefault((SUPER_CTRL, code), set()).add(description)
    return found


def runtime_hypr():
    """The folder Hyprland keeps its instances in: under XDG_RUNTIME_DIR when that is an absolute path, else under
    /run/user/UID, as service/common.py takes it."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    return (Path(runtime) if os.path.isabs(runtime) else Path(f"/run/user/{os.getuid()}")) / "hypr"


def instance():
    """The folder name of the Hyprland that answers now, or None. Each folder with a socket file is asked, newest
    first, with `hyprctl -i NAME version`; a socket a crash left behind has no one listening, so it is passed over."""
    try:
        found = [p for p in runtime_hypr().iterdir() if (p / ".socket.sock").exists()]
    except OSError:
        return None
    for folder in sorted(found, key=modified, reverse=True):
        try:
            done = subprocess.run(["hyprctl", "-i", folder.name, "version"], capture_output=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0:
            return folder.name
    return None


def modified(path):
    """The modification time of a path, or 0 when it has gone."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0


def live_binds():
    """Hyprland's binds as it has them now (hyprctl -j binds), or None when no Hyprland answers."""
    name = instance()
    if name is None:
        return None
    try:
        done = subprocess.run(["hyprctl", "-i", name, "-j", "binds"], capture_output=True, text=True, timeout=10)
        binds = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return binds if isinstance(binds, list) else None


def bind_key(bind):
    """The canonical key of one entry of `hyprctl -j binds`: its key name, or its key code when it has no name."""
    return canon(bind["key"]) if bind.get("key") else f"code:{bind.get('keycode', 0)}"


def strip_comments(text):
    """The Lua text without its comments: `--[[ ]]` blocks and the rest of a line after `--`. Quoted strings are kept
    whole, so a `--` inside one is not a comment."""
    out, i, n = [], 0, len(text)
    while i < n:
        opened = LONG_COMMENT.match(text, i)
        if opened:
            close = "]" + opened.group(1) + "]"             # the same count of equal signs closes it
            end = text.find(close, opened.end())
            i = n if end < 0 else end + len(close)
            out.append(" ")
        elif text.startswith("--", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif LONG_STRING.match(text, i):
            opened = LONG_STRING.match(text, i)
            close = "]" + opened.group(1) + "]"
            end = text.find(close, opened.end())
            end = n if end < 0 else end + len(close)
            out.append(text[i:end])
            i = end
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


FILE_LIMIT = 2000        # Lua files read from the person's folder; beyond it the folder is named and no key is trusted


def person_binds():
    """The binds in the person's own Lua files under the Hyprland config folder (~/.config/hypr, or XDG_CONFIG_HOME),
    comments left out: a list of (keys, description) where the description is None when the call does not give it as a
    literal string (then it cannot be told apart and the key is left alone), and the names of what could not be read
    (a file, a folder, or the folder with more than FILE_LIMIT files, which is named and nothing else stops). A link to a
    folder is read as its folder, each real folder once. Not seen here: a bind whose key is built in code (a joined
    name, or a call with no literal first argument); Hyprland's list has it once the file is loaded."""
    root = xdg_folder("XDG_CONFIG_HOME", ".config") / "hypr"
    if not root.is_dir():
        return [], []
    found, unreadable = [], []

    def named(path):
        try:
            rel = Path(path).relative_to(root)
        except ValueError:
            return str(path)
        return "hypr" if rel == Path(".") else str(rel)

    seen, reads, pending = set(), 0, [root]
    while pending:
        folder = pending.pop()
        real = os.path.realpath(folder)
        if real in seen:                         # a link back to a folder already read (or to its own parent)
            continue
        seen.add(real)
        try:
            entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
        except OSError:
            unreadable.append(named(folder))     # a folder that cannot be listed is named, not skipped in silence
            continue
        for entry in entries:
            path = Path(entry.path)
            try:
                is_folder = entry.is_dir()       # follows a link, so a linked folder is read too
            except OSError:
                is_folder = False
            if is_folder:
                if entry.name.endswith(".lua"):  # a folder under a .lua name cannot be read as a file either
                    unreadable.append(named(path))
                else:
                    pending.append(path)
                continue
            if not entry.name.endswith(".lua"):
                continue
            reads += 1
            if reads > FILE_LIMIT:
                unreadable.append(named(folder))
                return found, unreadable
            try:
                text = strip_comments(path.read_text(errors="replace"))
            except OSError:
                unreadable.append(named(path))   # a dead link, or a file that cannot be read: named
                continue
            for call in BIND_START.finditer(text):
                second = SECOND_LITERAL.match(text, call.end())
                found.append((call.group(1), second.group(1) if second else None))
    return found, unreadable


def placed_texts(path):
    """The descriptions in the rules file placed before this one. A bind of ours from an earlier version keeps its old
    description until it is rebound, so those descriptions count as ours as well. Nothing when the file is missing."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    start = text.find("local TEXT = {")
    if start < 0:
        return set()
    table = text[start:text.find("\n}", start)]        # only the TEXT table: the shortcut rows below it are not ours
    return {re.sub(r"\\(.)", r"\1", m.group(2)) for m in PLACED_TEXT.finditer(table)}


def taken(binds, ours, shortcuts, person=()):
    """The keys of `shortcuts` (spelled as Omarchy spells them) that the person holds: by a bind in Hyprland's list
    (`binds`), or by a bind in their own files (`person`, from person_binds). `ours` is the set of descriptions this
    package gives; a bind with one of those, or with one of Omarchy's own on that key, is not the person's."""
    stock = omarchy_binds()
    result = set()
    for keys in shortcuts:
        mask, key = split(keys)
        allowed = ours | stock.get((mask, key), set())
        for bind in binds:
            if bind.get("modmask") != mask or bind_key(bind) != key:
                continue
            if bind.get("description", "") not in allowed:
                result.add(keys)
        for written, text in person:
            if split(written) != (mask, key):
                continue
            if text is None or text not in allowed:
                result.add(keys)
    return result
