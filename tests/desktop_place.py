#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""place() of the desktop part against the real record (setup/placed.py), in a home of its own: placed, again, the
switches on and off, and taken back. Without a running Hyprland, so no reload is asked. The dock's pin uses a stand-in
`omarchy`, which answers the two dock words the desktop part uses and refuses every other word, as the real program
refuses unknown words; the real dock is not touched by this test (the session test in the box does the real pin).
After everything is taken back the home is the home as it was. Two more groups: the entry's Exec line read back the
way a launcher reads it, in homes with a space, a dollar sign, a percent sign and the other characters that are special
inside quotes; and the person's own keys from their files, with Hyprland's list given by the test."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "setup"))
import _lib as L  # noqa: E402
import desktop  # noqa: E402
import placed  # noqa: E402

BASE = Path(tempfile.mkdtemp(prefix="pk-desk-place-"))
HOME = BASE / "home"


STAND_IN = """#!/bin/sh
# Stand-in for omarchy in the desktop tests: the two dock words the desktop part uses, and nothing else.
echo "$*" >> "$PK_TEST_CALLS"
[ -e "$PK_TEST_REFUSE" ] && exit 1
case "$*" in
  "dock pin pocketside"|"dock unpin pocketside") exit 0 ;;
esac
echo "unknown command" >&2
exit 2
"""


def fresh_env(home=HOME):
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        os.environ.pop(name, None)
    (BASE / "bin").mkdir(parents=True, exist_ok=True)
    (BASE / "bin" / "omarchy").write_text(STAND_IN)
    (BASE / "bin" / "omarchy").chmod(0o755)
    os.environ.update(HOME=str(home), XDG_RUNTIME_DIR=str(BASE / "run"), PATH=f"{BASE / 'bin'}:/usr/bin:/bin",
                      PK_TEST_CALLS=str(BASE / "calls"), PK_TEST_REFUSE=str(BASE / "refuse"))
    (BASE / "run").mkdir(exist_ok=True)
    home.mkdir(exist_ok=True)
    for folder in (".config", ".cache", ".local/share", ".local/state", ".local/bin"):
        (home / folder).mkdir(parents=True, exist_ok=True)     # what an Omarchy home has before any placement


def snapshot():
    """Every path under the home, with its kind and a digest of each file's content."""
    found = {}
    for path in sorted(HOME.rglob("*")):
        rel = path.relative_to(HOME)
        if path.is_symlink():
            found[str(rel)] = ("link", os.readlink(path))
        elif path.is_dir():
            found[str(rel)] = ("dir", None)
        else:
            found[str(rel)] = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
    return found


def said_of():
    lines = []
    return lines, lines.append


def take_back_pin(item):
    """The pin's take-back, as setup/uninstall.py does it: omarchy's dock unpin, and gone when it answers."""
    done = subprocess.run(["omarchy", "dock", "unpin", item["what"]], capture_output=True, text=True, timeout=20)
    return ("gone", "") if done.returncode == 0 else ("failed", desktop.UNPIN_FAILED)


def main():
    fresh_env()
    before = snapshot()
    rec = placed.Record()

    lines, say = said_of()
    desktop.place(rec, say)
    L.check("placed: the rules, the entry and the icon are in their folders",
            desktop.rules_path().is_file() and desktop.entry_path().is_file() and desktop.icon_path().is_file())
    L.check("placed: one sentence, that Hyprland is not running here", lines == [desktop.NOT_YET], lines)
    kinds = sorted((it["kind"], it["what"].rsplit("/", 1)[-1]) for it in rec.items() if it["kind"] == "file")
    L.check("placed: the record lists the three files, each with its mark",
            len(kinds) == 3 and all(it["mark"] for it in rec.items() if it["kind"] == "file"), kinds)
    rules_text = desktop.rules_path().read_text()
    L.check("keys off: the rules file has no shortcut in it",
            "togglePanelAt" not in rules_text and "LEFT_ALONE" not in rules_text)
    L.check("the entry runs the launcher by its full path and its dock click is 'new'",
            f'Exec="{HOME}/.local/bin/pocketside" screen toggle' in desktop.entry_path().read_text()
            and "X-Omarchy-Dock-Click=new" in desktop.entry_path().read_text())

    count = len(rec.items())
    lines, say = said_of()
    desktop.place(rec, say)
    L.check("again, nothing changed: no sentence, and the record lists the same items",
            lines == [] and len(rec.items()) == count, (lines, count, len(rec.items())))

    (HOME / ".config" / "pocketside").mkdir(parents=True, exist_ok=True)
    settings = HOME / ".config" / "pocketside" / "settings.json"
    settings.write_text('{"v": 1, "on": {"keys": true, "dock": false}}')
    lines, say = said_of()
    desktop.place(rec, say)
    L.check("keys on with no Hyprland: one sentence (the keys and what to run), and every key is left alone",
            lines == [desktop.NO_LIVE_KEYS] and all(f"[\"{k}\"] = true" in desktop.rules_path().read_text()
                                                    for k in desktop.TEXT), lines)
    L.check("keys on: the shortcuts are in the file, with the Q key left out", "togglePanelAt" in
            desktop.rules_path().read_text() and "SUPER + CTRL + Q" not in desktop.rules_path().read_text())

    settings.write_text('{"v": 1, "on": {"keys": true, "dock": true}}')
    lines, say = said_of()
    desktop.place(rec, say)
    pins = [it for it in rec.items() if it["kind"] == "pin"]
    L.check("dock on: the pin is in the record, and the stand-in was asked for it",
            len(pins) == 1 and "dock pin pocketside" in (BASE / "calls").read_text(), (pins, lines))
    settings.write_text('{"v": 1, "on": {"keys": true, "dock": false}}')
    lines, say = said_of()
    desktop.place(rec, say)
    L.check("dock off: the pin is taken back with the switch", not [it for it in rec.items() if it["kind"] == "pin"]
            and "dock unpin pocketside" in (BASE / "calls").read_text(), lines)
    settings.write_text('{"v": 1, "on": {"keys": true, "dock": true}}')
    (BASE / "refuse").write_text("")
    lines, say = said_of()
    desktop.place(rec, say)
    L.check("dock on, refused: one sentence, and the record has no pin left from the refused try",
            desktop.PIN_FAILED in lines and not [it for it in rec.items() if it["kind"] == "pin"], lines)
    (BASE / "refuse").unlink()
    lines, say = said_of()
    desktop.place(rec, say)
    pins = [it for it in rec.items() if it["kind"] == "pin"]
    L.check("dock on, answered yes again: the pin is listed, and no pin sentence", len(pins) == 1
            and desktop.PIN_FAILED not in lines, (pins, lines))

    settings.write_text('{"v": 1, "on": {"keys": false, "dock": false}}')
    lines, say = said_of()
    desktop.place(rec, say)
    L.check("dock off, keys off: the pin is taken back, and only the one sentence that the rules wait for the session",
            not [it for it in rec.items() if it["kind"] == "pin"] and lines == [desktop.NOT_YET], lines)
    L.check("keys off again: the file has no shortcut", "togglePanelAt" not in desktop.rules_path().read_text())

    (HOME / ".config" / "pocketside" / "settings.json").unlink()      # the test's own fixture, not a placed item
    (HOME / ".config" / "pocketside").rmdir()
    result = rec.take_back(handlers={"pin": take_back_pin})
    rec.drop_record()
    left = [r for r in result if r["status"] != "gone"] if isinstance(result, list) else []
    L.check("take back: everything the record lists is taken back", not left, left)
    after = snapshot()
    extra = {p: v for p, v in after.items() if p not in before}
    missing = {p: v for p, v in before.items() if p not in after}
    L.check("taken back: the home is as it was before the first placement", not extra and not missing,
            {"extra": sorted(extra), "missing": sorted(missing)})


def read_entry_key(text, key):
    """The value of one key of a desktop entry, as a reader of the file gets it: the file's own escapes undone."""
    line = next(x for x in text.splitlines() if x.startswith(key + "="))
    raw, simple, out, i = line[len(key) + 1:], {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}, [], 0
    while i < len(raw):
        if raw[i] == "\\" and i + 1 < len(raw):
            out.append(simple.get(raw[i + 1], "\\" + raw[i + 1]))
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return "".join(out)


def read_exec(value):
    """The program and its arguments, as a launcher gets them from Exec: the quoted first word, where a backslash takes
    the next character as it is and a doubled percent sign is one percent sign; then the words after the quotes."""
    if not value.startswith('"'):
        raise ValueError("Exec does not begin with a quoted word")
    word, i = [], 1
    while True:
        if i >= len(value):
            raise ValueError("Exec has no closing quote")
        c = value[i]
        if c == '"':
            break
        if c == "\\":
            word.append(value[i + 1])
            i += 2
        elif c == "%" and value[i + 1:i + 2] == "%":
            word.append("%")
            i += 2
        else:
            word.append(c)
            i += 1
    return ["".join(word)] + value[i + 1:].split()


def entry_escaping():
    """The entry's Exec line, read back as a launcher reads it, in a home with a space, a dollar sign and a percent sign,
    and in one with the characters that are special inside double quotes as well."""
    spaced = BASE / "pk home $HOME 100% ok"
    fresh_env(spaced)
    lines, say = said_of()
    # a record of its own: the default record's path is fixed by the first home this process uses
    desktop.place(placed.Record(BASE / "entry-record.json"), say)
    text = desktop.entry_path().read_text()
    exec_value = read_entry_key(text, "Exec")
    args = read_exec(exec_value)
    L.check("entry in a home with a space, a $ and a %: Exec gives the launcher's full path and 'screen toggle'",
            args == [str(spaced / ".local" / "bin" / "pocketside"), "screen", "toggle"], args)
    # The raw Exec value itself: the reader above is lenient, so the escapes are checked as written.
    L.check("entry in that home: the dollar sign is escaped and the percent sign doubled, as Exec needs",
            exec_value == '"' + str(BASE) + '/pk home \\$HOME 100%% ok/.local/bin/pocketside" screen toggle', exec_value)
    L.check("entry in that home: the file itself holds each backslash doubled, the bytes a desktop entry needs",
            "Exec=\"" in text and "\\\\$HOME" in text and "\\$HOME" not in text.replace("\\\\$HOME", ""), text)
    L.check("entry in that home: the other keys are as they were",
            read_entry_key(text, "Name") == "Pocketside" and read_entry_key(text, "X-Omarchy-Dock-Click") == "new", text)
    tricky = BASE / 'pk "q" `b` back\\slash $x 50%f' / ".local" / "bin" / "pocketside"
    raw = read_entry_key(desktop.entry(tricky), "Exec")
    args = read_exec(raw)
    L.check("entry with a double quote, a backtick, a backslash, a $ and a %f: Exec gives the path back exactly",
            args == [str(tricky), "screen", "toggle"], args)
    L.check("entry with those characters: each one is escaped in the raw Exec value, as Exec needs",
            raw == '"' + str(BASE) + '/pk \\"q\\" \\`b\\` back\\\\slash \\$x 50%%f/.local/bin/pocketside" screen toggle',
            raw)


def second_source():
    """The person's own keys from their files as well as from Hyprland's list: a bind written after the setup, a commented
    line, a bind of ours with our own description, one of ours with another description, a file that cannot be read,
    and no Hyprland. Hyprland's list is given by the test; the files are in the home of this group."""
    home = BASE / "home-own"
    fresh_env(home)
    hypr = home / ".config" / "hypr"
    hypr.mkdir(parents=True, exist_ok=True)
    (home / ".config" / "pocketside").mkdir(parents=True, exist_ok=True)
    (home / ".config" / "pocketside" / "settings.json").write_text('{"v": 1, "on": {"keys": true, "dock": false}}')
    bindings = hypr / "bindings.lua"
    live = {"binds": []}                                   # the list Hyprland would give; None when it is not running
    real_live, real_hyprland = desktop.keys.live_binds, desktop.hyprland
    desktop.keys.live_binds = lambda: live["binds"]
    desktop.hyprland = lambda say, changed, quiet=False: None           # no session here, so nothing is reloaded
    g, j = "SUPER + CTRL + G", "SUPER + CTRL + J"

    def place_now():
        lines, say = said_of()
        desktop.place(placed.Record(BASE / "own-record.json"), say)   # a record of its own, as above
        return lines, desktop.rules_path().read_text()

    def left(text, keys):
        return f'["{keys}"] = true' in text

    try:
        bindings.write_text("")
        lines, text = place_now()
        L.check("own keys: with no bind of theirs, no sentence and no shortcut is left alone",
                lines == [] and not left(text, g) and not left(text, j), lines)

        bindings.write_text('o.bind("SUPER + CTRL + G", "Mine: opens nothing", function() end)\n')
        lines, text = place_now()
        L.check("a bind written after the setup: the key is left alone and the sentence names it",
                lines == [desktop.KEPT.format(g)] and left(text, g) and not left(text, j), lines)

        bindings.write_text('-- o.bind("SUPER + CTRL + G", "Mine: opens nothing", function() end)\n')
        lines, text = place_now()
        L.check("a commented line does not count: the key is set and nothing is said",
                lines == [] and not left(text, g), lines)

        bindings.write_text('o.bind("SUPER + CTRL + J", "This page, on the phone", function() end)\n')
        lines, text = place_now()
        L.check("a bind of ours with our own description is not theirs", lines == [] and not left(text, j), lines)

        bindings.write_text('o.bind("SUPER + CTRL + J", "Mine: opens nothing", function() end)\n')
        lines, text = place_now()
        L.check("one of our keys with another description is theirs",
                lines == [desktop.KEPT.format(j)] and left(text, j), lines)

        bindings.write_text("")
        (hypr / "odd.lua").mkdir()                          # cannot be read: a folder under a .lua name
        lines, text = place_now()
        L.check("a file that cannot be read: named, every shortcut left alone, and the rest still placed",
                lines == [desktop.UNREADABLE.format("odd.lua")] and left(text, g) and left(text, j)
                and desktop.rules_path().is_file() and desktop.entry_path().is_file()
                and desktop.icon_path().is_file(), lines)
        (hypr / "odd.lua").rmdir()

        # a folder inside the person's folder that cannot be listed: its files cannot be seen, so the folder is named
        sealed = hypr / "sealed"
        sealed.mkdir()
        (sealed / "x.lua").write_text('o.bind("SUPER + CTRL + G", "Mine: opens nothing", function() end)\n')
        if os.geteuid() == 0:
            print("      note  the folder that cannot be listed was not tried: this user is root, which lists any folder",
                  flush=True)
        else:
            sealed.chmod(0)
            try:
                lines, text = place_now()
                L.check("a folder that cannot be listed: named, every shortcut left alone, and its files not skipped",
                        lines == [desktop.UNREADABLE.format("sealed")] and left(text, g) and left(text, j), lines)
            finally:
                sealed.chmod(0o755)
        shutil.rmtree(sealed)

        # a bind of ours from an earlier version: the rules file placed before has its old description, which is ours
        bindings.write_text("")
        live["binds"] = []
        real_text = desktop.TEXT[j]
        desktop.TEXT[j] = "This page"                      # the version before this one described J that way
        try:
            place_now()                                    # placed as ours, so the next placement may replace it
            written_older = '"This page"' in desktop.rules_path().read_text()
        finally:
            desktop.TEXT[j] = real_text
        live["binds"] = [{"modmask": 68, "key": "J", "description": "This page"}]
        lines, text = place_now()
        L.check("a bind of ours with an older description, as the rules file placed before has it: still ours",
                written_older and lines == [] and not left(text, j), (written_older, lines))

        live["binds"] = None
        bindings.write_text('o.bind("SUPER + CTRL + G", "Mine: opens nothing", function() end)\n')
        lines, text = place_now()
        L.check("no Hyprland: the files alone do not decide, so every key is left alone and one sentence says why",
                lines == [desktop.NO_LIVE_KEYS] and left(text, g) and left(text, j), lines)
    finally:
        desktop.keys.live_binds, desktop.hyprland = real_live, real_hyprland


def own_rules():
    """The own-key rule itself, with lists the test writes: a live bind of ours, one of the person's, one of Omarchy's
    own on a bar key, one of ours with an older description, and the comment stripping the files need."""
    K = desktop.keys
    shortcuts = set(desktop.TEXT)
    ours = set(desktop.TEXT.values())
    j, g = "SUPER + CTRL + J", "SUPER + CTRL + G"

    def live(key, text, mask=68):
        return {"modmask": mask, "key": key, "description": text}

    L.check("taken: a live bind with one of our descriptions is not theirs",
            K.taken([live("J", desktop.TEXT[j])], ours, shortcuts) == set())
    L.check("taken: a live bind of the person's on one of our keys is theirs",
            K.taken([live("J", "Mine: opens nothing")], ours, shortcuts) == {j})
    L.check("taken: Omarchy's own bar panel bind on a bar key is read from its folder, and is not theirs",
            (68, "code:10") in K.omarchy_binds()
            and K.taken([{"modmask": 68, "keycode": 10, "description": "Bar panel 1"}], ours, shortcuts) == set())
    L.check("taken: with the person's bind in the files and no live list, that key is theirs",
            K.taken([], ours, shortcuts, [(g, "Mine: opens nothing")]) == {g})
    L.check("taken: a file bind with no literal description is theirs (the safe side)",
            K.taken([], ours, shortcuts, [(g, None)]) == {g})
    rules_text = '-- a comment\nlocal TEXT = {\n  ["SUPER + CTRL + J"] = "This page",\n}\n'
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        path = Path(tmp) / "pocketside.lua"
        path.write_text(rules_text, encoding="utf-8")
        earlier = K.placed_texts(path)
        L.check("placed_texts: the descriptions of the rules file placed before are read from its TEXT table",
                earlier == {"This page"}, earlier)
        L.check("taken: a bind with a description of an earlier version of ours is not theirs",
                K.taken([live("J", "This page")], ours | earlier, shortcuts) == set())
        L.check("placed_texts: a missing rules file gives nothing", K.placed_texts(Path(tmp) / "none.lua") == set())
    stripped = K.strip_comments('--[==[ o.bind("SUPER + CTRL + G", "x") ]] still a comment ]==] real\n'
                                '-- o.bind("SUPER + CTRL + J", "y")\nkept "--not a comment"\n')
    L.check("strip_comments: a long comment with equal signs and a line comment are left out, a string is kept",
            "o.bind" not in stripped and "real" in stripped and '"--not a comment"' in stripped, stripped)
    kept = K.strip_comments('local a = [[--]] o.bind("SUPER + CTRL + G", "Mine", function() end)\n')
    L.check("strip_comments: a dash inside a long string is not a comment, so a bind after it on the line is kept",
            'o.bind("SUPER + CTRL + G"' in kept, kept)
    rules_like = ('local TEXT = {\n  ["SUPER + CTRL + J"] = "Say \\"hi\\"",\n}\n'
                  'local LEFT_ALONE = { }\nlocal ROWS = {\n  { keys = "SUPER + CTRL + UP", command = "x" },\n}\n'
                  'hl.bind("SUPER + CTRL + UP", f, { description = "Up" })\n')
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        path = Path(tmp) / "pocketside.lua"
        path.write_text(rules_like, encoding="utf-8")
        read_back = K.placed_texts(path)
    L.check("placed_texts: only the TEXT table counts, and an escaped quote is read back as itself",
            read_back == {'Say "hi"'}, read_back)


def file_rules():
    """The person's files, and the reload: a folder that is a link, a bind with a space before its bracket, the
    XDG config folder, and a reload when the rules changed but Hyprland's key list cannot be read."""
    home = BASE / "home-files"
    fresh_env(home)
    xdg = BASE / "xdg-config"
    hypr = home / ".config" / "hypr"
    hypr.mkdir(parents=True, exist_ok=True)
    (home / ".config" / "pocketside").mkdir(parents=True, exist_ok=True)
    (home / ".config" / "pocketside" / "settings.json").write_text('{"v": 1, "on": {"keys": true, "dock": false}}')
    g = "SUPER + CTRL + G"
    real_live, real_instance, real_run = desktop.keys.live_binds, desktop.keys.instance, desktop.run
    calls = []
    real_hyprland = desktop.hyprland
    desktop.keys.live_binds = lambda: []
    desktop.hyprland = lambda say, changed, quiet=False: None     # no session here, so no reload in these checks
    try:
        target = BASE / "linked-target"
        target.mkdir(exist_ok=True)
        (target / "bindings.lua").write_text('o.bind("SUPER + CTRL + G", "Mine", function() end)\n')
        (hypr / "link").symlink_to(target, target_is_directory=True)
        said, say = said_of()
        desktop.place(placed.Record(BASE / "file-record.json"), say)
        L.check("a linked folder is read: the person's bind in it keeps its key, and the sentence names it",
                said == [desktop.KEPT.format(g)] and f'["{g}"] = true' in desktop.rules_path().read_text(), said)
        (hypr / "link").unlink()

        (hypr / "sub").mkdir(exist_ok=True)
        (hypr / "sub" / "up").symlink_to(hypr, target_is_directory=True)     # a link back to the folder it is in
        said, say = said_of()
        desktop.place(placed.Record(BASE / "file-record.json"), say)
        L.check("a link back to its own parent: the walk ends with no fault, and the keys are set",
                said == [] and f'["{g}"] = true' not in desktop.rules_path().read_text(), said)
        shutil.rmtree(hypr / "sub")

        (hypr / "dead").symlink_to(BASE / "no-such-folder", target_is_directory=True)      # a link to nothing
        said, say = said_of()
        desktop.place(placed.Record(BASE / "file-record.json"), say)
        L.check("a dead link to a folder: nothing to read, so no fault, and the keys are set",
                said == [] and f'["{g}"] = true' not in desktop.rules_path().read_text(), said)
        (hypr / "dead").unlink()

        # more Lua files than the limit: the folder is named, and no key is trusted
        for name in ("a.lua", "b.lua", "c.lua"):
            (hypr / name).write_text("-- nothing here\n")
        desktop.keys.FILE_LIMIT = 2
        try:
            said, say = said_of()
            desktop.place(placed.Record(BASE / "file-record.json"), say)
            L.check("more Lua files than the limit: the folder is named and every key is left alone",
                    said == [desktop.UNREADABLE.format("hypr")] and f'["{g}"] = true' in desktop.rules_path().read_text(),
                    said)
        finally:
            desktop.keys.FILE_LIMIT = 2000
        for name in ("a.lua", "b.lua", "c.lua"):
            (hypr / name).unlink()

        (hypr / "bindings.lua").write_text('o.bind ("SUPER + CTRL + G", "Mine", function() end)\n')
        said, say = said_of()
        desktop.place(placed.Record(BASE / "file-record.json"), say)
        L.check("a bind with a space before its bracket is seen: G is left alone and named",
                said == [desktop.KEPT.format(g)], said)
        (hypr / "bindings.lua").unlink()

        xdg.mkdir(exist_ok=True)
        (xdg / "hypr").mkdir(exist_ok=True)
        (xdg / "hypr" / "bindings.lua").write_text('o.bind("SUPER + CTRL + G", "Mine", function() end)\n')
        (xdg / "pocketside").mkdir(exist_ok=True)           # the product's own settings follow XDG_CONFIG_HOME too
        (xdg / "pocketside" / "settings.json").write_text('{"v": 1, "on": {"keys": true, "dock": false}}')
        os.environ["XDG_CONFIG_HOME"] = str(xdg)
        said, say = said_of()
        desktop.place(placed.Record(BASE / "file-record.json"), say)
        L.check("the bind in the XDG config folder is seen: G is left alone and named",
                said == [desktop.KEPT.format(g)], said)
        os.environ.pop("XDG_CONFIG_HOME", None)

        # Hyprland runs but its key list cannot be read: the rules changed, so Hyprland is asked to reload
        desktop.keys.live_binds = lambda: None
        desktop.keys.instance = lambda: "test-instance"
        desktop.run = lambda *cmd, t=20: (calls.append(cmd), (0, "ok\n"))[1]
        desktop.hyprland = real_hyprland                          # the real reload, with the commands recorded above
        (xdg / "hypr" / "bindings.lua").unlink()
        said, say = said_of()
        desktop.place(placed.Record(BASE / "file-record.json"), say)
        reloads = [c for c in calls if c[:4] == ("hyprctl", "-i", "test-instance", "reload")]
        L.check("Hyprland runs but does not answer: the changed rules are reloaded, and one sentence says why",
                len(reloads) == 1 and said == [desktop.NO_LIVE_KEYS], (calls, said))
    finally:
        desktop.keys.live_binds, desktop.keys.instance, desktop.run = real_live, real_instance, real_run
        desktop.hyprland = real_hyprland
        os.environ.pop("XDG_CONFIG_HOME", None)


def eval_answer():
    """The reload's check reads Hyprland's `eval` answer: `ok` with exit 0 passes; an error (exit 7 and `error: ...`), an
    exit 0 with any other text, and no answer each give the sentence by hand, with the rules file's path as a Lua string.
    The check asks for the mark the rules file sets."""
    real_instance, real_run = desktop.keys.instance, desktop.run
    answers, asked = [], []

    def fake_run(*cmd, t=20):
        if "eval" in cmd:
            asked.append(cmd[-1])
            return answers.pop(0)
        return (0, "")

    desktop.keys.instance = lambda: "test-instance"
    desktop.run = fake_run
    try:
        cases = (
            ((0, "ok\n"), False, "an eval that prints ok with exit 0: no sentence"),
            ((7, "error: [string \"return assert(x);\"]:1: assertion failed!\n"), True,
             "an eval error with exit 7: the sentence, by hand"),
            ((0, "error: boom\n"), True, "an eval error text with exit 0 (an exit-code-only check misses it): the sentence"),
            ((0, ""), True, "an eval with no answer at all: the sentence"),
        )
        for answer, want, label in cases:
            answers.append(answer)
            said, say = said_of()
            desktop.hyprland(say, False)
            expected = [desktop.BY_HAND.format(desktop.lua(str(desktop.rules_path())))] if want else []
            L.check(label, said == expected, said)
        L.check("the check asks for the mark the rules file sets",
                asked and all(a == f"assert({desktop.RULES_MARK})" for a in asked), asked[:1])

        # a path with a quote and a backslash: the sentence's dofile call still holds the path as one Lua string
        os.environ["XDG_STATE_HOME"] = str(BASE / 'state "q" \\ back')
        answers.append((7, "error: boom\n"))
        said, say = said_of()
        desktop.hyprland(say, False)
        L.check("a rules path with a quote and a backslash is written as one Lua string in the sentence",
                len(said) == 1 and said[0].endswith("dofile(" + desktop.lua(str(desktop.rules_path())) + ")")
                and '\\"q\\"' in said[0] and "\\\\" in said[0], said)
    finally:
        desktop.keys.instance, desktop.run = real_instance, real_run
        os.environ.pop("XDG_STATE_HOME", None)


def xdg_relative():
    """A relative XDG value is ignored, as service/common.py ignores it: the usual folder under home is taken instead,
    in the rules path, the settings, the person's own files and Hyprland's folder."""
    home = BASE / "home-relative"
    fresh_env(home)
    try:
        hypr = home / ".config" / "hypr"
        hypr.mkdir(parents=True, exist_ok=True)
        (hypr / "bindings.lua").write_text('o.bind("SUPER + CTRL + G", "Mine", function() end)\n')
        (home / ".config" / "pocketside").mkdir(parents=True, exist_ok=True)
        (home / ".config" / "pocketside" / "settings.json").write_text('{"v": 1, "on": {"keys": true}}')
        os.environ.update(XDG_CONFIG_HOME="rel/config", XDG_STATE_HOME="rel/state", XDG_RUNTIME_DIR="rel/run")
        L.check("a relative XDG_CONFIG_HOME: the folder is the usual one under home",
                desktop.keys.xdg_folder("XDG_CONFIG_HOME", ".config") == home / ".config")
        L.check("a relative XDG_STATE_HOME: the rules file is under home's .local/state",
                desktop.rules_path() == home / ".local" / "state" / "omarchy" / "toggles" / "hypr" / "pocketside.lua",
                desktop.rules_path())
        L.check("a relative XDG_RUNTIME_DIR: Hyprland's folder is the one under /run/user",
                desktop.keys.runtime_hypr() == Path(f"/run/user/{os.getuid()}") / "hypr", desktop.keys.runtime_hypr())
        L.check("the product's settings are read from home's config folder",
                desktop.switches() == {"keys": True}, desktop.switches())
        found, unreadable = desktop.keys.person_binds()
        L.check("the person's files are read from home's config folder (G is bound there)",
                [k for k, _ in found] == ["SUPER + CTRL + G"] and not unreadable, (found, unreadable))
        absolute = BASE / "absolute-config"
        os.environ["XDG_CONFIG_HOME"] = str(absolute)
        L.check("an absolute XDG_CONFIG_HOME is used as it is",
                desktop.keys.xdg_folder("XDG_CONFIG_HOME", ".config") == absolute)
    finally:
        for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
            os.environ.pop(name, None)


def live_folder():
    """Hyprland's folders: one with a socket file that a crash left behind has no one listening. Each folder is asked
    (`hyprctl -i NAME version`), newest first, and the first that answers is the live one; none that answers: none."""
    run = BASE / "run-folders"
    fresh_env()
    os.environ["XDG_RUNTIME_DIR"] = str(run)
    base = run / "hypr"
    now = os.path.getmtime(BASE)
    for name, when in (("live-one", now - 100), ("crashed-newer", now)):
        (base / name).mkdir(parents=True, exist_ok=True)
        (base / name / ".socket.sock").write_text("")          # the file stands for the socket
        os.utime(base / name, (when, when))
    real_run = subprocess.run
    asked, answering = [], set()

    def fake_run(cmd, **kw):
        asked.append(cmd[2])
        return subprocess.CompletedProcess(cmd, 0 if cmd[2] in answering else 1, "", "")

    subprocess.run = fake_run
    try:
        answering = {"live-one"}
        found = desktop.keys.instance()
        L.check("a crashed folder is passed over: the newer one does not answer, so the live one is used",
                found == "live-one" and asked == ["crashed-newer", "live-one"], (found, asked))
        asked.clear()
        answering = {"crashed-newer", "live-one"}
        L.check("two that answer: the newer one is used",
                desktop.keys.instance() == "crashed-newer", asked)
        asked.clear()
        answering = set()
        L.check("no folder answers: no instance (every key is then left alone and named)",
                desktop.keys.instance() is None and sorted(asked) == ["crashed-newer", "live-one"], asked)
    finally:
        subprocess.run = real_run
        os.environ.pop("XDG_RUNTIME_DIR", None)


if __name__ == "__main__":
    try:
        main()
        entry_escaping()
        second_source()
        own_rules()
        file_rules()
        eval_answer()
        xdg_relative()
        live_folder()
    finally:
        shutil.rmtree(BASE, ignore_errors=True)
    L.finish()
