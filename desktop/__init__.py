# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop part of Pocketside: the window rules and the keys (one Lua file of ours, which Omarchy loads at each
reload after the person's own settings), the launcher's entry, the icon and, with the `dock` switch, the dock's pin.

place() puts what the switches ask for and takes away what they no longer ask for. It may run again at any time: setup,
update, and a change of `keys` or `dock`. Everything it writes goes through the record, so uninstall takes it back."""
import json
import os
import subprocess
from pathlib import Path

from . import keys

SRC = Path(__file__).resolve().parent
ENTRY = "pocketside"                                   # the desktop entry's name, and the dock's pin
LAUNCHER = "pocketside"                                # the command in ~/.local/bin, which the entry and keys run
RULES_MARK = "pocketside_rules_loaded"                 # the global the rules file sets first: the check looks for it

# every key this file may bind, with its description; the one place the descriptions are written
TEXT = {
    "SUPER + CTRL + code:10": "Bar panel 1 (in the phone: Home)",
    "SUPER + CTRL + code:11": "Bar panel 2 (in the phone: open apps)",
    "SUPER + CTRL + code:12": "Bar panel 3 (in the phone: all apps)",
    "SUPER + CTRL + code:13": "Bar panel 4 (in the phone: Settings)",
    "SUPER + CTRL + code:14": "Bar panel 5 (in the phone: screenshot)",
    "SUPER + CTRL + LEFT": "Move grouped window focus left (in the phone: Back)",
    "SUPER + CTRL + RIGHT": "Move grouped window focus right (in the phone: last app)",
    "SUPER + CTRL + UP": "In the phone: close notifications",
    "SUPER + CTRL + DOWN": "In the phone: notifications, again for quick settings",
    "SUPER + CTRL + code:19": "Show or hide the phone",
    "SUPER + CTRL + J": "This page, on the phone",
    "SUPER + CTRL + G": "Grab the newest photo from the phone",
}
# the keys that run one of our commands from anywhere: (keys, command in ~/.local/bin)
COMMANDS = (
    ("SUPER + CTRL + J", "pocketside page"),
    ("SUPER + CTRL + G", "pocketside photo grab"),
)
NO_LIVE_KEYS = ("Hyprland is not answering here, so no shortcut is set, because Pocketside cannot tell which keys are "
                "yours; once Hyprland answers, run: pocketside setup desktop")
NOT_YET = "Hyprland is not running here. The window rules and keys take effect when your session starts."
KEPT = "These keys are already yours, so Pocketside leaves them alone: {}."
UNREADABLE = ("Pocketside could not read {} in your Hyprland settings, so it leaves every shortcut key alone. Check that "
              "file, then run: pocketside setup desktop")
BY_HAND = ("The window rules did not load. Add this line to ~/.config/hypr/hyprland.lua, then run hyprctl reload: "
           "dofile({})")
PIN_FAILED = "The dock did not take the Pocketside icon. Run: omarchy dock pin pocketside"
UNPIN_FAILED = "The dock still shows Pocketside. Run: omarchy dock unpin pocketside"


def home():
    return Path(os.path.expanduser("~"))


def rules_path():
    return keys.xdg_folder("XDG_STATE_HOME", ".local/state") / "omarchy" / "toggles" / "hypr" / "pocketside.lua"


def entry_path():
    return home() / ".local" / "share" / "applications" / "pocketside.desktop"


def icon_path():
    return home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "pocketside.svg"


def launcher_path():
    return home() / ".local" / "bin" / LAUNCHER


def dial_entry_path():
    return keys.xdg_folder("XDG_DATA_HOME", ".local/share") / "applications" / "pocketside-tel.desktop"


def folio_folder_path():
    return keys.xdg_folder("XDG_DATA_HOME", ".local/share") / "folio" / "plugins" / "pocketside-send"


def folio_manifest_path():
    return folio_folder_path() / "manifest.json"


def folio_send_path():
    return folio_folder_path() / "send"


def switches():
    """The `on` switches of settings.json: True only where the file says true; a missing or broken file says none."""
    try:
        data = json.loads((keys.xdg_folder("XDG_CONFIG_HOME", ".config") / "pocketside" / "settings.json").read_text())
    except (OSError, ValueError):
        data = {}
    on = data.get("on") if isinstance(data, dict) and isinstance(data.get("on"), dict) else {}
    return {name: on.get(name) is True for name in on}


def option_rows(on):
    """The keys an option adds: its option.json lists them under "keys" as {keys, description, command}. Only for
    options that are on; the core's own keys are above."""
    rows = []
    for meta in sorted((SRC.parent / "options").glob("*/option.json")):
        try:
            info = json.loads(meta.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(info, dict) or on.get(meta.parent.name) is not True:
            continue
        for row in info.get("keys") or ():
            if isinstance(row, dict) and {"keys", "description", "command"} <= row.keys():
                rows.append(row)
    return rows


def lua(text):
    """A Lua string literal of the text. A quote and a backslash get a backslash; a control character (a line break
    among them) becomes a three-digit decimal escape, and a lone surrogate becomes the replacement character, so no
    text can end the string or the line it is on."""
    out = []
    for ch in text:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif code < 32 or code == 127:
            out.append(f"\\{code:03d}")
        elif 0xD800 <= code <= 0xDFFF:
            out.append("\N{REPLACEMENT CHARACTER}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def rules_file(keys_on, left, texts, rows):
    """The one rules file: the window rules and the keyboard always; with the `keys` switch also the shortcuts, with
    their descriptions, the commands they run, and the keys the person has bound (left out, so not bound here)."""
    head = ("-- SPDX-License-Identifier: LicenseRef-MITNC-1.1\n"
            "-- Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE\n"
            "-- Written by Pocketside. Omarchy loads this file at each reload, after the person's own settings.\n"
            f"{RULES_MARK} = true                       -- set first, so the check after a reload finds the file\n")
    body = [(SRC / "rules.lua").read_text()]
    tail = ['run_part("windows", windows)', 'run_part("keyboard", keyboard)']
    if keys_on:
        table = ",\n  ".join(f"[{lua(k)}] = {lua(v)}" for k, v in texts.items())
        commands = ",\n  ".join(f"{{ keys = {lua(k)}, command = {lua(c)} }}" for k, c in rows)
        alone = ", ".join(f"[{lua(k)}] = true" for k in sorted(left))
        head += (f"local TEXT = {{\n  {table},\n}}\n"
                 f"local LEFT_ALONE = {{ {alone} }}\n"
                 f"local ROWS = {{\n  {commands},\n}}\n")
        body.append((SRC / "shortcuts.lua").read_text())
        tail.append('run_part("shortcuts", shortcuts)')
    return head + "\n".join(body) + "\n" + "\n".join(tail) + "\n"


def exec_value(launcher):
    """The launcher as an Exec argument in a desktop entry: quoted, with the special characters escaped inside the
    quotes and the backslash doubled for the file's string escapes."""
    arg = str(launcher).replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    quoted = '"' + arg.replace("%", "%%") + '"'
    return quoted.replace("\\", "\\\\")


def entry(launcher):
    """The entry with the launcher in Exec. The Exec argument is quoted, and inside the quotes a double quote, a
    backtick, a dollar sign and a backslash get a backslash; a percent sign is doubled (it starts a field code). The
    entry file itself escapes each backslash once more, as every string value of a desktop entry does."""
    return (SRC / "pocketside.desktop.in").read_text().replace("@POCKETSIDE@", exec_value(launcher))


def sh_quote(word):
    """One word for /bin/sh, in single quotes."""
    return "'" + str(word).replace("'", "'\"'\"'") + "'"


def _joined(path):
    path = os.path.abspath(os.path.expanduser(str(path)))
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


def _display(path):
    p = _joined(path)
    root = os.path.realpath(os.path.expanduser("~"))
    if p == root:
        return "~"
    if p.startswith(root + "/"):
        return "~" + p[len(root):]
    return p


def _folders_above(path):
    """The records' names of the folders strictly above `path`, stopping at the home folder or the root."""
    root = os.path.realpath(os.path.expanduser("~"))
    out, p = set(), os.path.dirname(_joined(path))
    while p and p not in ("/", root):
        out.add(_display(p))
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return out


def _take_option_items(rec, files=(), default=False):
    """Take back only the option's own items (the named files, the default line, and folders made on their way)."""
    files = {_display(p) for p in files}
    folders = set()
    for p in files:
        folders |= _folders_above(p)
    items = rec.items()
    target = {it["n"] for it in items
              if it["kind"] == "file" and it["what"] in files
              or default and it["kind"] == "default"
              or it["kind"] == "folder" and it["what"] in folders}
    if target:
        rec.take_back(keep=lambda item: item["n"] not in target, sweep=False)


def _place_dial(rec, on):
    source = SRC.parent / "options" / "dial" / "pocketside-tel.desktop.in"
    dest = dial_entry_path()
    if not on:
        _take_option_items(rec, files=[dest], default=True)
        return
    if not source.is_file():
        return
    data = source.read_text().replace("@POCKETSIDE@", exec_value(launcher_path()))
    rec.place_file(dest, data.encode(), mode=0o644)
    rec.place_default("x-scheme-handler/tel", "pocketside-tel.desktop")


def _place_folio(rec, on):
    source = SRC.parent / "options" / "folio"
    manifest, send = folio_manifest_path(), folio_send_path()
    if not on:
        _take_option_items(rec, files=[manifest, send])
        return
    if (source / "manifest.json").is_file():
        rec.place_file(manifest, (source / "manifest.json").read_bytes(), mode=0o644)
    if (source / "send").is_file():
        text = (source / "send").read_text().replace("@LAUNCHER@", sh_quote(launcher_path()))
        rec.place_file(send, text.encode(), mode=0o755)


def run(*cmd, t=20):
    """(return code, stdout) of a program; a program that is not there or does not answer is a failure."""
    try:
        done = subprocess.run(list(cmd), capture_output=True, text=True, timeout=t)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return done.returncode, done.stdout


def dock(rec, say, on):
    """The pin: written to the record before it is made, and taken back with the switch."""
    pins = [it for it in rec.items() if it["kind"] == "pin"]
    if on and not pins:
        item = rec.add("pin", ENTRY)
        if run("omarchy", "dock", "pin", ENTRY)[0]:
            rec.drop(item["n"])
            say(PIN_FAILED)
    if not on:
        for item in pins:
            if run("omarchy", "dock", "unpin", item["what"])[0]:
                say(UNPIN_FAILED)
            else:
                rec.drop(item["n"])


def hyprland(say, changed, quiet=False):
    """Reload when the file changed, then ask Hyprland whether the file set its mark. `hyprctl eval` exits 0 and prints
    `ok` when the code ran; a Lua error exits 7 and prints `error: ...`. The mark is a global, so it is there after a
    load by Omarchy (require) and after a line `dofile(...)` in the person's file alike. `quiet` leaves out the sentence
    for a session that is not running, when another sentence already says so."""
    name = keys.instance()
    if name is None:
        if changed and not quiet:
            say(NOT_YET)
        return
    if changed:                                  # also when Hyprland runs but its key list could not be read
        run("hyprctl", "-i", name, "reload")
    code, out = run("hyprctl", "-i", name, "eval", f"assert({RULES_MARK})")
    if code or out.strip() != "ok":
        say(BY_HAND.format(lua(str(rules_path()))))


def place(rec, say):
    on = switches()
    rows = list(COMMANDS) + [(r["keys"], r["command"]) for r in option_rows(on)]
    texts = {**TEXT, **{r["keys"]: r["description"] for r in option_rows(on)}}
    keys_on = on.get("keys") is True
    left = set()
    told = False            # the no-Hyprland sentence already says that the rules wait for the session
    if keys_on:
        binds = keys.live_binds()
        if binds is None:
            say(NO_LIVE_KEYS)
            left = set(texts)
            told = True
        else:
            found, unreadable = keys.person_binds()
            if unreadable:
                left = set(texts)
                say(UNREADABLE.format(", ".join(unreadable)))
            else:
                # this version's descriptions, and those of the rules file placed before (an older version's binds)
                ours = set(texts.values()) | keys.placed_texts(rules_path())
                left = keys.taken(binds, ours, set(texts), found)
                if left:
                    say(KEPT.format(", ".join(sorted(left))))
    text = rules_file(keys_on, left, texts, rows)
    changed = rec.place_file(rules_path(), text.encode(), mode=0o644) == "placed"
    rec.place_file(entry_path(), entry(launcher_path()).encode(), mode=0o644)
    rec.place_file(icon_path(), (SRC / "pocketside.svg").read_bytes(), mode=0o644)
    _place_dial(rec, on.get("dial") is True)
    _place_folio(rec, on.get("folio") is True)
    dock(rec, say, on.get("dock") is True)
    hyprland(say, changed, quiet=told)
