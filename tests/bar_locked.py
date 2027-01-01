#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What a locked computer shows, on a hidden desktop, all cases in one Quickshell. An option's window is among them.
The fixture's alert has a title and
a text, its photo, file and shared link have names, and one app is silenced; while locked none of these may be anywhere
in the tree of texts, tooltips and accessible names, shown or not. A control case shows that the same check finds every
one of them while unlocked. Also what the bar tells the service about the lock, with one screen and with two.
Usage: python3 -I tests/bar_locked.py"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

SAY = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
TYPED = "Yes, at noon"
# one of each kind of word the phone sends
SECRETS = ["Secret sender", "Secret words", "Secret app", "secret-photo.jpg", "secret-file.pdf", "secret-link",
           "Secret silenced"]
LOCKED_NO, LOCKED_YES = "pocketside [locked] [no]", "pocketside [locked] [yes]"
# A made-up option whose window shows the alerts, and keeps to nothing by itself: always visible as far as it says.
PEEK = """import QtQuick
import Quickshell

FloatingWindow {
  property var s: null
  property bool locked: false
  visible: true
  implicitWidth: 300
  implicitHeight: 120

  Column {
    TextInput { objectName: "field"; width: 280 }
    Repeater {
      model: s ? s.alerts : []
      delegate: Text {
        required property var modelData
        textFormat: Text.PlainText
        text: modelData.title + ": " + modelData.text
      }
    }
  }
}
"""
# A window made of an object that holds its own window, as layer windows are held.
SIGN = """import QtQuick
import Quickshell

QtObject {
  id: root
  property var s: null
  property bool locked: false
  property bool visible: true
  property var frame: FloatingWindow {
    visible: root.visible
    implicitWidth: 300
    implicitHeight: 80
    Text { textFormat: Text.PlainText; text: root.s && root.s.alerts.length ? root.s.alerts[0].title : "" }
  }
  readonly property bool seen: frame.visible
}
"""
# a tile that opens its option's page
OPENER = {"Tile.qml": 'import QtQuick\nimport "../../bar"\n\nTile {\n  name: "Opener tile"\n  onClicked: openPage()\n}\n',
          "Page.qml": 'import QtQuick\n\nText {\n  textFormat: Text.PlainText\n  text: "Opened page"\n}\n'}
HALF = "Half a line"
# what such a window shows of the fixture's alert
IN_WINDOW = ["Secret sender", "Secret words"]


TOP = None


def sends(*words):
    return "pocketside " + " ".join("[%s]" % w for w in words)


def terminal(subcommand):
    service = str(Path(TOP) / "service" / "pocketside").replace("'", "'\\''")
    return "omarchy-launch-floating-terminal-with-presentation [python3 -B -I '%s' %s]" % (service, subcommand)


def nowhere(*words):
    return [("nowhere", w) for w in words]


def is_(name, value):
    return ("is", name, value)


def hits(words, expected):
    """Steps that try each control even while disabled, each sending nothing."""
    return [(("hit", w), want) for w, want in zip(words, expected)]


def hidden_panel():
    """The open panel of a locked computer that holds the secrets."""
    return ([("see", SAY["locked.alerts"])] + nowhere(*SECRETS)
            + [("none", SAY["screen.open"]), is_("tooltip", SAY["tip.connectedNoName"])])


def hidden_menu():
    """The menu, already open when the computer locks, of a state that holds the secrets."""
    return (nowhere(*SECRETS)
            + [("see", SAY["menu.openPhone"]), ("none", SAY["menu.openPhone"]), ("gone", SAY["menu.silenced"])])


def menu_gated(labels, unlock=()):
    """Open the menu unlocked, lock, try every row and button, then check what still works unlocked."""
    seq = [(("menu",), []), (("lock",), [])]
    for w in labels:
        seq += [(("none", w), []), (("hit", w), [])]
    seq += [(("gone", SAY["menu.silenced"]), [])]
    seq += list(unlock)
    return [s for s, _ in seq], [w for _, w in seq]


def cases():
    """(name, fixture, knobs laid over it, state laid over it, steps[, expected lines per step])."""
    plain = {"part": "panel", "locked": False, "silencedOpen": True}
    bar = {"part": "bar", "locked": True}
    away = {"phone": {"name": "Secret phone", "connected": False, "reason": {"code": "x", "text": "Secret reason"}}}
    menu_labels = [SAY[k] for k in ("menu.openPhone", "menu.sound", "menu.clipboard", "menu.sendFiles", "menu.page",
                                    "menu.pause", "menu.pauseShortHour", "menu.pauseShortTomorrow", "menu.keys",
                                    "menu.choices", "menu.reconnect", "menu.log")]
    menu_steps, menu_want = menu_gated(menu_labels, [
        (("unlock",), []),
        (("press", SAY["menu.sound"]), [sends("sound", "off")]),
        (("menu",), []),
        (("press", SAY["menu.reconnect"]), [sends("reconnect")]),
    ])
    setup_menu_steps, setup_menu_want = menu_gated([SAY["menu.setup"], SAY["menu.terminalSetup"]], [
        (("unlock",), []),
        (("press", SAY["menu.setup"]), []),
        (("menu",), []),
        (("press", SAY["menu.terminalSetup"]), [terminal("setup")]),
    ])
    start_menu_steps, start_menu_want = menu_gated([SAY["menu.start"], SAY["menu.log"]], [
        (("unlock",), []),
        (("press", SAY["menu.start"]), [sends("start")]),
    ])
    resume_steps, resume_want = menu_gated([SAY["pause.resume"]], [
        (("unlock",), []),
        (("press", SAY["pause.resume"]), [sends("alerts", "resume")]),
    ])
    controls_steps = [("mouse", "left"), is_("panelOpen", "false"), ("mouse", "right"), is_("menuOpen", "false"),
                      ("hold", 900), is_("menuOpen", "false"), is_("panelOpen", "false"),
                      ("unlock",), ("mouse", "left"), is_("panelOpen", "true")]
    panel_steps = [("none", SAY["screen.open"]), ("hit", SAY["screen.open"]), ("hit", SAY["tile.sound"]),
                   ("hit", SAY["tile.clipboard"]), is_("panelOpen", "true"), is_("page", "main")]
    dots_steps = [("none", SAY["hero.options"]), ("hit", SAY["hero.options"]), is_("menuOpen", "false"),
                  ("unlock",), ("press", SAY["hero.options"]), is_("menuOpen", "true")]
    return [
        # the check can fail: unlocked, it finds every one
        ("open", "secrets", plain, {},
         [("somewhere", w) for w in SECRETS] + [is_("tooltip", "Example phone, connected")]),
        # the bar's own lock, while the state still says unlocked: the open panel has no secrets
        ("bar-lock", "secrets", dict(plain, locked=True), {}, hidden_panel()),
        # the state's lock, while the bar's own says unlocked, does the same to the open panel
        ("state-lock", "secrets", plain, {"locked": True}, hidden_panel()),
        # a menu already open at the lock has no secrets, and the same for the state's own lock
        ("bar-lock-menu", "secrets", {"part": "menu", "locked": False}, {},
         [("menu",), ("lock",)] + hidden_menu()),
        ("state-lock-menu", "secrets", {"part": "menu", "locked": False}, {},
         [("menu",), ("state", "state-locked")] + hidden_menu()),
        # nothing in the state says whether it is locked: that is locked
        ("unsaid-lock", "secrets", plain, {"locked": None}, [("see", SAY["locked.alerts"])] + nowhere(*SECRETS)),
        ("away-lock", "secrets", bar, away,
         [is_("tooltip", SAY["tip.notConnectedNoName"])] + nowhere("Secret reason", "Secret phone")),
        ("need-lock", "secrets", bar, {"needs": {"code": "x", "text": "Secret need", "action": None, "label": ""}},
         [is_("tooltip", SAY["tip.needsNoWords"])] + nowhere("Secret need")),
        # a reply typed for an alert that has gone is kept, and is not to be seen on a locked computer
        ("lost-reply", "reply", {"openId": "a1", "replyId": "a1", "steps": []}, {},
         [("type", TYPED), ("state", "connected-empty"), ("see", SAY["reply.lost"]), ("somewhere", TYPED), ("lock",),
          ("nowhere", TYPED), ("unlock",), ("somewhere", TYPED)]),
        # an option's window: unlocked it shows the alert; locked it gets no state and is not shown, but stays, and
        # what was typed in it is there after unlocking
        ("window-lock", "peeking", {"part": "bar"}, {},
         [("somewhere", w) for w in IN_WINDOW] + [("shows", "peek", "true"), ("write", "peek", HALF), ("lock",),
          ("shows", "peek", "false"), ("loaded", "peek/Window")] + nowhere(*SECRETS)
         + [("unlock",), ("shows", "peek", "true"), ("somewhere", HALF), ("somewhere", "Secret words")]),
        # the state's own lock does the same
        ("window-state-lock", "peeking", {"part": "bar"}, {"locked": True},
         [("loaded", "peek/Window"), ("shows", "peek", "false")] + nowhere(*SECRETS)),
        # a service that stops answering while the computer is locked does not take the window with it
        ("window-stale", "peeking", {"part": "bar"}, {},
         [("shows", "peek", "true"), ("write", "peek", HALF), ("lock",), ("old", "peeking"), ("is", "status", "stale"),
          ("loaded", "peek/Window"), ("shows", "peek", "false")] + nowhere(*SECRETS)
         + [("state", "peeking"), ("unlock",), ("shows", "peek", "true"), ("somewhere", HALF)]),
        # an option switched off while the computer is locked loses its window all the same
        ("window-off", "peeking", {"part": "bar"}, {},
         [("lock",), ("state", "secrets"), ("loaded", "")]),
        # a window that is an object with `visible`: hidden with what it holds while locked
        ("window-object", "peeking", {"part": "bar"}, {"ready": ["alerts", "sign"]},
         [("shows", "sign", "true"), ("part", "sign/Window", "seen", "true"), ("lock",), ("shows", "sign", "false"),
          ("part", "sign/Window", "seen", "false"), ("part", "sign/Window", "s", "null"), ("unlock",),
          ("shows", "sign", "true"), ("part", "sign/Window", "seen", "true")]),
        # a tile stays on a locked computer, and opens no page there; unlocked the same press does
        ("tile-locked", "connected-empty", {"part": "panel"}, {"ready": ["alerts", "opener"]},
         [("lock",), ("press", "Opener tile"), ("is", "turns", "0"), is_("page", "main"), ("nowhere", "Opened page"),
          ("unlock",), ("press", "Opener tile"), is_("page", "option:opener"), ("see", "Opened page")]),
        # the bar item's own press, right-click and hold open nothing while locked; the click works again unlocked
        ("bar-controls", "connected-empty", {"part": "bar", "locked": True}, {}, controls_steps,
         [[] for _ in controls_steps]),
        # the panel's own buttons and tile actions do nothing while locked
        ("panel-controls", "connected-empty", {"part": "panel", "locked": True}, {}, panel_steps,
         [[] for _ in panel_steps]),
        # the dots in the head are off while locked and open the menu again unlocked
        ("hero-dots-locked", "connected-empty", {"part": "panel", "locked": True}, {}, dots_steps,
         [[] for _ in dots_steps]),
        # every menu row and the pause buttons of a menu already open at the lock do nothing; unlocked sound and
        # reconnect work again
        ("menu-controls", "connected-empty", {"part": "menu", "locked": False}, {}, menu_steps, menu_want),
        # a locked menu closes the open phone window, the one action it may take
        ("menu-close-locked", "phone-open", {"part": "menu", "locked": False}, {},
         [("menu",), ("lock",), ("press", SAY["menu.closePhone"])],
         [[], [], [sends("screen", "close")]]),
        # the setup row of the menu
        ("menu-setup-locked", "first-run", {"part": "menu", "locked": False}, {}, setup_menu_steps, setup_menu_want),
        # the start and log rows of the menu
        ("menu-start-locked", "old-state", {"part": "menu", "locked": False}, {}, start_menu_steps, start_menu_want),
        # the resume row of a menu while alerts are paused
        ("menu-resume-locked", "paused", {"part": "menu", "locked": False}, {}, resume_steps, resume_want),
        # the card's need action does nothing while locked and updates again unlocked
        ("card-needs-locked", "phone-old", {"part": "panel", "locked": True}, {},
         [("none", "Update"), ("hit", "Update"), ("unlock",), ("press", "Update")],
         [[], [], [], [terminal("update")]]),
        # the card's start and log buttons too
        ("card-stopped-locked", "old-state", {"part": "panel", "locked": True}, {},
         [("none", SAY["stopped.start"]), ("hit", SAY["stopped.start"]), ("none", SAY["menu.log"]),
          ("hit", SAY["menu.log"]), ("unlock",), ("press", SAY["menu.log"]), ("press", SAY["stopped.start"])],
         [[], [], [], [], [], [terminal("log")], [sends("start")]]),
        # the setup page's wizard button opens the wizard; the terminal setup button stays one click away
        ("setup-locked", "first-run", {"part": "panel", "locked": True}, {},
         [("none", SAY["setup.button"]), ("hit", SAY["setup.button"]), ("none", SAY["setup.terminal"]),
          ("hit", SAY["setup.terminal"]), ("unlock",), ("press", SAY["setup.button"]),
          ("press", SAY["setup.terminal"])],
         [[], [], [], [], [], [], [terminal("setup")]]),
        # an open phone window can still be closed from the locked panel
        ("phone-close-locked", "phone-open", {"part": "panel", "locked": True}, {},
         [("press", SAY["screen.close"])], [[sends("screen", "close")]]),
        # two screens have two bars, and one of them tells the lock
        ("screens", "connected-empty", {"part": "bar"}, {}, [("screen",), ("lock",), ("unlock",)]),
    ]


# what the steps of the "screens" case must send, step by step
SENT = {("screens", 0): [], ("screens", 1): [LOCKED_YES], ("screens", 2): [LOCKED_NO]}

failed, wants = [], {}
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work)
        TOP = top
        quick.option(top, "peek", {"Window.qml": PEEK}, ["Window"])
        quick.option(top, "sign", {"Window.qml": SIGN}, ["Window"])
        quick.option(top, "opener", OPENER, ["Tile", "Page"])
        built = []
        for item in cases():
            name, fixture, knobs, state, steps = item[:5]
            want = item[5] if len(item) > 5 else None
            fx = quick.load_state(fixture)
            fx["knobs"] = dict(fx["knobs"], **knobs)
            fx["knobs"].pop("steps", None)
            if fx.get("state") is not None or state:
                fx["state"] = quick.merged(fx["state"], state)
            states = [s[1] for s in steps if s[0] in ("state", "old")]
            case = quick.prepare(work, desk, top, name, fx, steps=steps, states=states)
            if want is not None:
                wants[name] = want
                case["terminals"] = {i: n for i, lines in enumerate(want)
                                     for n in [sum(l.startswith("omarchy") for l in lines)] if n}
            built.append(case)
        rc, log, got = quick.run_cases(work, desk, built, locked_too=True)
    finally:
        quick.stop_desktop(desk)
    failed = quick.complaints(rc, log, built)
    for (name, step), want in SENT.items():
        have = got.get(name, {}).get(step, [])
        if have != want:
            failed.append("%s, step %d sent %r, expected %r" % (name, step, have, want))
    for name, want in wants.items():
        for i, expected in enumerate(want):
            have = [l for l in got.get(name, {}).get(i, [])
                    if l.strip() and not l.startswith("pocketside [locked]") and l != sends("photos", "refresh")]
            if have != expected:
                failed.append("%s, step %d sent %r, expected %r" % (name, i, have, expected))
    # one bar tells it once at its start
    told = [l for l in got.get("screens", {}).get("start", []) if l.startswith("pocketside [locked]")]
    if told != [LOCKED_NO]:
        failed.append("at its start the bar told %r, expected %r" % (told, [LOCKED_NO]))
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "a locked computer shows no word of the phone, and one bar tells the lock"))
