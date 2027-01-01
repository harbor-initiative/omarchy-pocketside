#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Presses the bar's buttons, rows, keys and photos on a hidden desktop, all in one Quickshell, and checks the command
each one sends against the documented command line. The commands reach stub programs placed first on the
path, which only log their arguments and standard input; nothing runs. Each step is marked in the log, so the lines it
produced are checked on their own: a step that expects none must send none. The line that opens a terminal is also run
through a shell, as Omarchy's launcher runs it, from a plugin folder whose name has a space and a quote.
Usage: python3 -I tests/bar_commands.py"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

SAY = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
TYPED = "Yes, at noon"
ODD_PKG = "example.mail it's $(id) \"x\""
# a plugin folder whose name a shell would cut and unquote, were it not quoted
ODD_FOLDER = "plug in's $(id)"
# stands in for service/pocketside: says what it was given, and loads a module beside itself as the real one does
STAND_IN = """import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import beside
print(beside.WORD, *sys.argv[1:])
"""


def sends(*words):
    """The stub line of one pocketside command."""
    return "pocketside " + " ".join("[%s]" % w for w in words)


def terminal(subcommand, top=None):
    service = str(Path(top or TOP) / "service" / "pocketside").replace("'", "'\\''")
    return "omarchy-launch-floating-terminal-with-presentation [python3 -B -I '%s' %s]" % (service, subcommand)


def press(word, *lines):
    return (("press", word), list(lines))


def step(*verb, lines=()):
    return (verb, list(lines))


def is_(name, value):
    return step("is", name, value)


def see(word):
    return step("see", word)


def cases():
    """(case name, fixture, knobs laid over the fixture's, [(step, stub lines it must produce)])."""
    reply = [sends("alert", "reply", "a1", "s1"), "stdin " + TYPED]
    typed = step("type", TYPED)
    open_reply = {"openId": "a1", "replyId": "a1", "steps": []}
    return [
        ("panel", "connected-empty", {}, [
            press(SAY["screen.open"], sends("screen", "open")),
            press(SAY["tile.sound"], sends("sound", "off")),
            press(SAY["tile.clipboard"], sends("option", "clipboard", "off")),
            press(SAY["files.send"], sends("send")),
            press(SAY["pause.button"], sends("alerts", "pause", "1h")),
            press(SAY["hero.options"]),
            is_("menuOpen", "true"),
        ]),
        ("phone-window", "phone-open", {}, [press(SAY["screen.close"], sends("screen", "close"))]),
        ("bar-item", "connected-empty", {"part": "bar"}, [
            step("mouse", "left"), is_("panelOpen", "true"), step("close"), is_("panelOpen", "false"),
            step("mouse", "right"), is_("menuOpen", "true"), is_("panelOpen", "false"),
            # press and hold opens the menu, and the release that follows opens no panel
            step("close"), step("hold", 900), is_("menuOpen", "true"), is_("panelOpen", "false"),
            # a short press is a click, and no menu comes later
            step("close"), step("hold", 80), step("wait", 600), is_("panelOpen", "true"), is_("menuOpen", "false"),
        ]),
        # with the panel open, its catcher gets the press and tells the bar: the hold opens the menu all the same
        ("hold-open", "connected-empty", {"part": "bar"}, [
            step("panel", lines=[sends("photos", "refresh")]), step("wait", 200),
            step("hold", 900), is_("menuOpen", "true"), is_("panelOpen", "false"),
            # no click ended that hold, and the next short press is a click all the same
            step("close"), step("wait", 300), step("hold", 80), step("wait", 300), is_("panelOpen", "true"),
        ]),
        # a press that drags the widget away is no hold
        ("hold-drag", "connected-empty", {"part": "bar"}, [
            step("hold", 900, 0, 60, 100), is_("menuOpen", "false"), is_("panelOpen", "false"),
        ]),
        # presses that come before the first one is answered: each command still goes, in order
        ("quick", "connected-empty", {"command": "pk-slow"}, [
            step("burst", [SAY["tile.sound"], SAY["tile.clipboard"], SAY["files.send"]],
                 lines=[sends("sound", "off"), sends("option", "clipboard", "off"), sends("send")]),
        ]),
        ("tab", "eight-tiles", {}, [
            step("tabto", SAY["tile.clipboard"]),
            step("key", "Return", lines=[sends("option", "clipboard", "off")]),
        ]),
        ("odd-words", "odd-words", {}, [press(SAY["alerts.silence"], sends("silence", ODD_PKG, "on"))]),
        ("list", "many-alerts", {}, [
            press("Show 8 more"),
            see("Sam 12"),
            press(SAY["alerts.clearAll"],
                  sends("alerts", "clear", *[x for n in range(1, 13) for x in ("a%d" % n, "s%d" % n)])),
        ]),
        ("row", "code", {}, [
            press(SAY["alerts.copy"], sends("alert", "code", "a2")),
            see(SAY["alerts.copied"]),
            press(SAY["alerts.silence"], sends("silence", "example.mail", "on")),
            step("row", "a2"), press(SAY["alerts.clear"], sends("alert", "clear", "a2", "s2")),
            step("row", "a2"), press(SAY["alerts.openPhone"], sends("alert", "open", "a2", "s2")),
            is_("panelOpen", "false"),
        ]),
        ("reply", "reply", open_reply, [
            # a reply of spaces alone is no reply
            step("type", "   "), press(SAY["reply.send"]),
            typed,
            step("close"), step("panel"), see(TYPED),
            press(SAY["reply.send"], *reply),
            # a second press while the reply is on its way sends nothing
            step("none", SAY["reply.send"]),
            step("state", "reply-ok"), see(SAY["reply.sent"]), step("gone", SAY["reply.send"]),
        ]),
        ("reply-newer", "reply", open_reply, [
            typed,
            step("state", "reply-newer"),
            press(SAY["reply.send"]),
            see(SAY["reply.checked"]),
            step("wait", 800),
            press(SAY["reply.send"], sends("alert", "reply", "a1", "s9"), "stdin " + TYPED),
        ]),
        ("reply-gone", "reply", open_reply, [
            typed,
            step("state", "connected-empty"), see(SAY["reply.lost"]), see(TYPED),
            press(SAY["reply.discard"]), step("gone", TYPED),
        ]),
        ("reply-delivered", "reply", open_reply, [
            typed,
            press(SAY["reply.send"], *reply),
            step("state", "reply-replied"), see(SAY["reply.sentGone"]),
            press(SAY["reply.ok"]), step("gone", SAY["reply.sentGone"]),
        ]),
        ("reply-cancel", "reply", open_reply, [
            typed,
            press(SAY["reply.cancel"]), step("gone", SAY["reply.send"]),
            step("close"), step("panel"), step("gone", TYPED),
        ]),
        ("keyboard", "right-to-left", {"language": "en"}, [
            step("focus", "a2"),
            step("letter", "c", lines=[sends("alert", "code", "a2")]),
            step("key", "Delete", lines=[sends("alert", "clear", "a2", "s2")]),
            step("focus", "a1"),
            step("letter", "r"), see(SAY["reply.send"]),
            step("key", "Escape"), step("gone", SAY["reply.send"]), is_("panelOpen", "true"),
            step("letter", "o", lines=[sends("alert", "open", "a1", "s1")]),
            is_("panelOpen", "false"),
            step("panel"), step("key", "Escape"), step("key", "Escape"), is_("panelOpen", "false"),
        ]),
        ("shared", "ask", {}, [
            press(SAY["ask.save"], sends("ask", "yes", "1")),
            press(SAY["ask.no"], sends("ask", "no", "1")),
            press(SAY["ask.copy"], sends("ask", "copy", "2")),
            press(SAY["ask.open"], sends("ask", "open", "3")),
        ]),
        ("transfer", "transfer", {}, [press(SAY["transfer.cancel"], sends("cancel"))]),
        ("paused", "paused-long", {}, [press(SAY["pause.resumeShort"], sends("alerts", "resume"))]),
        ("silenced", "silenced", {}, [
            press("News", sends("silence", "example.news", "off")),
            press("Chat", sends("silence", "example.chat", "off")),
        ]),
        ("choices", "options-page", {}, [
            press(SAY["switch.%s.title" % n], sends("option", n, "off"))
            for n in ("clipboard", "codes", "replies", "photos", "save", "links", "keys", "dock")
        ] + [
            press(SAY["choices.size.small"], sends("set", "size", "small")),
            press(SAY["choices.quality.high"], sends("set", "quality", "high")),
            press("Lock", sends("option", "lock", "off")),
            step("none", "Door"),
            press(SAY["choices.title"]),
            is_("page", "main"),
        ]),
        ("choices-broken", "broken-option", {}, [press("Apps", sends("option", "apps", "off"))]),
        ("keys-page", "keys-page", {}, [step("key", "Escape"), is_("page", "main"), is_("panelOpen", "true")]),
        ("tile", "one-option", {}, [press("Ring", sends("option", "ring", "on"))]),
        ("tiles", "eight-tiles", {}, [press("Internet", sends("option", "internet", "on"))]),
        # the wizard opens without a terminal; the terminal setup stays its own button
        ("first-run", "first-run", {}, [
            press(SAY["setup.button"]),
            press(SAY["setup.terminal"], terminal("setup")),
        ]),
        ("finish", "finish-setup", {}, [
            press(SAY["finish.button"]),
            press(SAY["setup.terminal"], terminal("setup")),
        ]),
        ("stopped", "not-running", {}, [
            press(SAY["stopped.start"], sends("start")),
            press(SAY["menu.log"], terminal("log")),
        ]),
        ("old-state", "old-state", {}, [press(SAY["stopped.start"], sends("start"))]),
        ("service-old", "service-old", {}, [press(SAY["need.serviceOldButton"], terminal("update"))]),
        ("phone-old", "phone-old", {}, [press("Update", terminal("update"))]),
        # of a command that fails, its sentence is shown and nothing it wrote beside it
        ("notice", "notice", {"steps": []}, [
            press(SAY["screen.open"]),
            see("Your phone did not answer. Try again in a moment."),
            step("nowhere", "Traceback"), step("nowhere", "/srv/trace"),
        ]),
        ("crash", "notice", {"steps": [], "command": "pk-crash"}, [
            press(SAY["screen.open"]),
            see(SAY["error.generic"]),
            step("nowhere", "Traceback"), step("nowhere", "/srv/trace"),
        ]),
        ("odd-folder", "first-run", {}, [press(SAY["setup.terminal"], terminal("setup", ODD_TOP))]),
        ("photos", "photos", {}, [
            step("close"),
            step("panel", lines=[sends("photos", "refresh")]),
            step("tap", 0, lines=[sends("photo", "get", "p1")]),
            step("drag", 1, lines=[sends("photo", "fetch", "p2")]),
            step("release", 1, lines=[sends("photo", "get", "p2")]),
            press(SAY["photos.more"]),
            see(SAY["alerts.showFewer"]),
            press(SAY["files.send"], sends("send")),
        ]),
        ("photos-error", "photos-error", {}, [press(SAY["photos.retry"], sends("photos", "refresh"))]),
        ("menu", "menu", {}, [
            press(SAY["menu.openPhone"], sends("screen", "open")), is_("menuOpen", "false"),
            step("menu"), press(SAY["menu.sound"], sends("sound", "off")),
            step("menu"), press(SAY["menu.clipboard"], sends("option", "clipboard", "off")),
            step("menu"), press(SAY["menu.sendFiles"], sends("send")),
            step("menu"), press(SAY["menu.page"], sends("page")),
            step("menu"), press(SAY["menu.pauseShortHour"], sends("alerts", "pause", "1h")),
            step("menu"), press(SAY["menu.pauseShortTomorrow"], sends("alerts", "pause", "tomorrow")),
            step("menu"), press(SAY["menu.reconnect"], sends("reconnect")),
            step("menu"), press(SAY["menu.log"], terminal("log")),
            step("menu"), press(SAY["menu.silenced"]), is_("panelOpen", "true"), see(SAY["silenced.title"]),
            step("menu"), press(SAY["menu.keys"]), is_("page", "keys"),
            step("menu"), press(SAY["menu.choices"]), is_("page", "choices"),
        ]),
        ("menu-paused", "menu-paused", {}, [press(SAY["pause.resume"], sends("alerts", "resume"))]),
        ("menu-stopped", "menu-stopped", {}, [press(SAY["menu.start"], sends("start"))]),
        ("menu-setup", "menu-setup", {}, [
            press(SAY["menu.setup"]),
            step("menu"), press(SAY["menu.terminalSetup"], terminal("setup")),
        ]),
        ("menu-option", "menu-option", {}, [press("Example", sends("template", "hello"))]),
        # what a drag hands over is the file itself, never its small picture
        ("drag", "photos-here", {}, [step("carries", 0, "file://@WORK@/From phone/Picture 1.jpg\r\n")]),
    ]


def run_terminal_line(work, got, top):
    """The terminal's line run as Omarchy's launcher runs it (one string, to bash), with a stand-in for the command:
    the command gets its word, and nothing is written into the plugin's folder."""
    lines = [l for l in got.get("odd-folder", {}).get(0, []) if l.startswith("omarchy-launch")]
    if not lines:
        return ["no terminal line to run"]
    command = re.fullmatch(r"omarchy-launch-floating-terminal-with-presentation \[(.*)\]", lines[0]).group(1)
    service = top / "service"
    service.mkdir()
    (service / "pocketside").write_text(STAND_IN, encoding="utf-8")
    (service / "beside.py").write_text("WORD = 'ran'\n", encoding="utf-8")
    before = sorted(str(p) for p in top.rglob("*"))
    out = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=30, cwd=work,
                         env={"PATH": "/usr/bin:/bin", "HOME": str(work)})
    bad = []
    if out.stdout != "ran setup\n":
        bad.append("the terminal's line printed %r and %r" % (out.stdout, out.stderr[-300:]))
    new = [p for p in sorted(str(p) for p in top.rglob("*")) if p not in before]
    if new:
        bad.append("running it wrote into the plugin's folder: " + ", ".join(new))
    return bad


failed, steps_run = [], 0
work = quick.scratch()
try:
    desk = quick.start_desktop(work, keyboard=True)
    try:
        quick.pictures_for(desk["run_dir"])
        TOP = quick.plugin(work)
        ODD_TOP = quick.plugin(work, ODD_FOLDER)
        specs = cases()
        built = []
        for name, fixture, knobs, steps in specs:
            fx = quick.load_state(fixture)
            fx["knobs"] = dict(fx["knobs"], **knobs)
            states = [s[1] for s, _ in steps if s[0] == "state"]
            fx["knobs"].pop("steps", None)
            if fixture == "reply":
                fx["knobs"].update(openId="a1", replyId="a1")
            top = ODD_TOP if name == "odd-folder" else TOP
            said_here = [tuple(x.replace("@WORK@", str(work)) if isinstance(x, str) else x for x in s) for s, _ in steps]
            built.append(quick.prepare(work, desk, top, name, fx, steps=said_here, states=states))
            built[-1]["terminals"] = {i: n for i, (_, want) in enumerate(steps)
                                      for n in [sum(l.startswith("omarchy") for l in want)] if n}
        # two runs: on a busy computer one alone would not end in the time a run may hold the lock
        got, said = {}, []
        for batch in (built[::2], built[1::2]):
            rc, log, got_here = quick.run_cases(work, desk, batch)
            failed += quick.complaints(rc, log, batch)
            got.update(got_here)
            said += Path(work, "stub.log").read_text(encoding="utf-8").splitlines()
    finally:
        quick.stop_desktop(desk)
    for name, _, _, steps in specs:
        for i, (verb, want) in enumerate(steps):
            steps_run += 1
            have = [l for l in got.get(name, {}).get(i, []) if l.strip()]
            # the newest photos are asked for by themselves whenever the panel comes to its main page
            if sends("photos", "refresh") not in want:
                have = [l for l in have if l != sends("photos", "refresh")]
            if have != want:
                failed.append("%s, step %d %r sent %r, expected %r" % (name, i, verb, have, want))
    if sends("locked", "no") not in said:
        failed.append("the service was never told the lock state")
    failed += run_terminal_line(work, got, ODD_TOP)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "%d steps in %d cases send the documented command, or none"
                      % (steps_run, len(specs))))
