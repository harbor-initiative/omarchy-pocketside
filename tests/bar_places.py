#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The places an option can fill, on a hidden desktop, all cases in one Quickshell. Made-up options fill them:
"example" is the examples of bar/OPTIONS.md as they stand there; "other" ranks above it in Card and Glyph, has a mark
that is too high and a press() that throws; "tall" is too high in every place that has a height; "boom" throws from
start() in every place; "flat" has a tile that is no item and a line that is no QML. Every faulty part must be taken
out and named in the log once, the others stay, and each control sends its command. With no option ready there is no
slot at all. While the computer is locked the panel's places are empty. Also a part that grows while it is shown, a part
that keeps every key it is given, two of equal rank, and options/_template as it stands.
Usage: python3 -I tests/bar_places.py"""
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

SAY = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
PLACES = ["Row", "Page", "Tile", "Card", "Line", "AlertsHead", "AlertItem", "PhotosHead", "PhotoItem", "Glyph",
          "Window"]
ITEM = "import QtQuick\n"


def examples():
    """The QML of each place in bar/OPTIONS.md: the block under its heading."""
    text = (quick.ROOT / "bar" / "OPTIONS.md").read_text(encoding="utf-8")
    found = dict(re.findall(r"^### (\w+)\.qml\n(?:(?!^###).)*?^```qml\n(.*?)^```$", text, re.M | re.S))
    return {name + ".qml": code for name, code in found.items()}


def faulty(property_lines, height, glyph):
    """One file for each place: `property_lines` in its root, `height` as its height where it is an item."""
    files = {}
    for place in PLACES:
        if place in ("Glyph", "Window"):
            seen = "  property bool visible: false\n" if place == "Window" else ""
            files[place + ".qml"] = ('import QtQml\nQtObject {\n  property int rank: 99\n  property string glyph: "%s"\n'
                                     '%s%s\n}\n') % (glyph, seen, property_lines)
        else:
            files[place + ".qml"] = "import QtQuick\nItem {\n  property int rank: 99\n  implicitWidth: 20\n  implicitHeight: %d\n%s\n}\n" % (
                height, property_lines)
    return files


OTHER = {
    "Card.qml": ITEM + "Item {\n  property int rank: 20\n  implicitHeight: 30\n"
                "  Text { textFormat: Text.PlainText; text: \"Card of other\" }\n}\n",
    "Glyph.qml": "import QtQml\nQtObject {\n  property int rank: 20\n  property string glyph: \"O\"\n"
                 "  property string word: \"Other sign\"\n}\n",
    "AlertItem.qml": ITEM + "Item {\n  property Component mark: Item { implicitWidth: 4; implicitHeight: 60 }\n}\n",
    "PhotoItem.qml": ITEM + "Item {\n  property bool picking: true\n  implicitWidth: 4\n  implicitHeight: 4\n"
                     "  function press() { throw new Error(\"no\") }\n}\n",
}
# Page and Window have no height to be too high.
TALL = {k: v for k, v in faulty("", 900, "two\\nlines").items() if k not in ("Page.qml", "Window.qml")}
BOOM = faulty('  function start() { throw new Error("boom") }', 20, "B")
FLAT = {"Tile.qml": "import QtQml\nQtObject {}\n", "Line.qml": "import QtQuick\nItem { this is no QML\n"}
def card(word, rank):
    return (ITEM + "Item {\n  property int rank: %d\n  implicitHeight: 30\n"
            "  Text { textFormat: Text.PlainText; text: \"%s\" }\n}\n" % (rank, word))


def glyph(sign, rank, word):
    return ("import QtQml\nQtObject {\n  property int rank: %d\n  property string glyph: \"%s\"\n"
            "  property string word: \"%s\"\n}\n" % (rank, sign, word))


# the same rank as "other": the first of equals, in the order of the names, keeps the place
TWIN = {"Card.qml": card("Card of twin", 20), "Glyph.qml": glyph("W", 20, "Twin sign")}
# a sign and words beside it: on a locked computer only the sign shows
WORDY = {"Glyph.qml": glyph("\\u{F0100} Sam", 5, "Word sign")}
# one character more than the bar item has room for
LONG = {"Glyph.qml": glyph("123456789", 99, "Long sign")}
# grows when pressed: within what its place allows, and then beyond it
GROW = {
    "Line.qml": """import QtQuick
import "../../bar"

Column {
  property int extra: 0
  Act { id: button; kind: "soft"; text: "Grow"; onClicked: extra = 30 }
  Act { kind: "soft"; text: "Grow more"; onClicked: extra = 160 }
  Item { width: 1; height: extra }
}
""",
    "Card.qml": """import QtQuick
import "../../bar"

Column {
  property int extra: 0
  Act { kind: "soft"; text: "Grow card"; onClicked: extra = 180 }
  Item { width: 1; height: extra }
}
""",
}
# takes the keyboard and keeps every key, Escape too
KEEPER = """  TextInput {
    id: field
    objectName: "field"
    width: 200
    height: 24
    Keys.onPressed: function(event) { event.accepted = true }
    Keys.onEscapePressed: function(event) { event.accepted = true }
  }
"""
TYPER = {
    "Line.qml": 'import QtQuick\nimport "../../bar"\n\nColumn {\n  Act { kind: "soft"; text: "Type here"; '
                'onClicked: field.forceActiveFocus() }\n' + KEEPER + '}\n',
    "Page.qml": 'import QtQuick\n\nColumn {\n' + KEEPER
                + '  Timer { interval: 100; running: true; onTriggered: field.forceActiveFocus() }\n}\n',
}
def named(body):
    return 'import QtQuick\nimport "../../bar"\n\nTile {\n  name: "%s"\n  onClicked: openPage()\n}\n' % body


# a tile that opens its option's page, and one of an option that has none
OPENER = {"Tile.qml": named("Opener tile"),
          "Page.qml": ITEM + 'Item {\n  implicitHeight: 30\n  Text { textFormat: Text.PlainText; text: "Opened page" }\n}\n'}
NOPAGE = {"Tile.qml": named("Nopage tile")}
# says `typing` from the start and never stops
WRITER = {"Page.qml": 'import QtQuick\n\nColumn {\n  property bool typing: true\n'
                      '  TextInput { objectName: "field"; width: 200; height: 24 }\n}\n'}
# a second mark on the photos, with a choice going on; and one that has nothing to show
ZPICK = {"PhotoItem.qml": ITEM + 'Item {\n  property bool picking: true\n  property var item: null\n'
                          '  property var act: null\n  implicitWidth: 4\n  implicitHeight: 4\n'
                          '  function press() { act(["zpick", "pick", item.id]) }\n}\n'}
UNSEEN = {"PhotoItem.qml": ITEM + 'Item {\n  property bool shown: false\n  property var act: null\n'
                           '  function press() { act(["unseen", "pick"]) }\n}\n'}
FIXTURES = {"opener": OPENER, "nopage": NOPAGE, "writer": WRITER, "zpick": ZPICK, "unseen": UNSEEN, "other": OTHER, "twin": TWIN, "wordy": WORDY, "long": LONG, "grow": GROW, "typer": TYPER,
            "tall": TALL, "boom": BOOM, "flat": FLAT}

# every part that must be taken out, and named once
TAKEN = sorted(["other/AlertItem", "other/PhotoItem", "flat/Tile", "flat/Line", "long/Glyph", "grow/Line"]
               + ["tall/" + f[:-4] for f in TALL] + ["boom/" + f[:-4] for f in BOOM])

CORE = ["screen", "sound", "alerts", "pause", "send", "page", "clipboard", "photos", "replies"]
ALL = ["example", "other", "twin", "long", "tall", "boom", "flat"]
FOUND = {"state": "ready", "error": None, "items": [{"id": "x1", "kind": "image", "name": "found-one.jpg",
         "when": 1799998000, "thumb": "", "path": ""}]}
EXAMPLE_ALWAYS = ["AlertItem", "AlertsHead", "Card", "Glyph", "Line", "PhotoItem", "PhotosHead", "Row", "Tile",
                  "Window"]
OPEN = " ".join(["example/" + p for p in EXAMPLE_ALWAYS] + ["other/Card", "other/Glyph", "other/PhotoItem",
                                                            "twin/Card", "twin/Glyph"])
LOCKED = "example/Glyph example/Tile example/Window other/Glyph twin/Glyph"


def send(*words):
    return "pocketside " + " ".join("[%s]" % w for w in words)


def press(word, *lines):
    return (("press", word), list(lines))


def look(*verb):
    return (verb, [])


def state(ready, **more):
    photos = quick.load_state("photos")["state"]["photos"]
    photos = dict(photos, items=photos["items"][:2])
    return quick.merged(quick.load_state("many-alerts")["state"],
                        dict({"ready": CORE + ready, "example": FOUND, "photos": photos}, **more))


# what Down and Return send from the head of the main page, when the panel has its keys
BACK_AT_WORK = [send("screen", "open")]


def cases():
    """(name, knobs, state, [(step, stub lines it must produce)])."""
    panel, bar, menu = {"part": "panel"}, {"part": "bar"}, {"part": "menu"}
    return [
        ("panel", panel, state(ALL), [
            look("see", "Card of other"), look("gone", "Card of twin"), look("gone", "Example card"),
            look("see", "Example tile"),
            look("see", "Example line"), look("see", "Example head"), look("see", "Example photos"),
            look("loaded", OPEN), look("fits"),
            press("Example tile", send("example", "tile")),
            press("Example line", send("example", "line")),
            press("Example head", send("example", "head")),
            (("row", "a1"), []), look("fits"), press("Example alert", send("example", "alert", "a1")),
            look("somewhere", "Marked"),
            press("Example photos"), look("somewhere", "found-one.jpg"), look("nowhere", "Picture 1.jpg"),
            press("Newest photos"), look("somewhere", "Picture 1.jpg"), look("nowhere", "found-one.jpg"),
            # "other" says a choice is going on, and its press() throws: it goes, and the next press copies
            (("tap", 0), []),
            (("tap", 0), [send("photo", "get", "p1")]),
        ]),
        ("choosing", panel, state(["example"], example=dict(FOUND, choosing=True)), [
            (("tap", 0), [send("example", "pick", "p1")]),
            # nothing is dragged while a choice is going on
            (("drag", 1), []), (("release", 1), []),
        ]),
        ("page", menu, state(ALL), [
            press("Example page"), look("is", "page", "option:example"), look("see", "Example title"),
            look("see", "This page takes the panel's place."), look("gone", "Example tile"),
            press("Do it on the page", send("example", "page")),
            press("Example title"), look("is", "page", "main"), look("see", "Example tile"),
        ]),
        # Escape leads back too
        ("page-escape", dict(panel, page="option:example"), state(["example"]), [
            (("key", "Escape"), []), look("is", "page", "main"), look("is", "panelOpen", "true"),
        ]),
        # a page opened from the options menu has a focused item at once, and Escape leads back
        ("page-menu-escape", menu, state(["example"]), [
            press("Example page"), look("is", "page", "option:example"), look("see", "Example title"),
            look("focused", "true"), (("key", "Escape"), []), look("is", "page", "main"),
            look("is", "panelOpen", "true"), look("see", "Example tile"),
        ]),
        ("page-gone", menu, state(["example"]), [
            press("Example page"), look("is", "page", "option:example"),
            (("state", "connected-empty"), []), look("is", "page", "main"),
        ]),
        ("page-boom", dict(panel, page="option:boom"), state(ALL), [
            look("is", "page", "main"), look("see", "Example tile"),
        ]),
        ("glyph", bar, state(["example"]), [
            look("is", "label", "\U000F0100 80%"), look("is", "tooltip", "Example sign"),
            look("somewhere", "Example sign"),
        ]),
        ("glyph-rank", bar, state(ALL), [
            look("is", "label", "O 80%"), look("is", "tooltip", "Other sign"),
        ]),
        ("locked", dict(panel, locked=True), state(ALL), [
            look("see", "Example tile"), look("gone", "Card of other"), look("gone", "Example card"),
            look("gone", "Example line"), look("gone", "Example head"), look("gone", "Example photos"),
            look("nowhere", "found-one.jpg"), look("is", "tooltip", SAY["tip.connectedNoName"]),
            look("loaded", LOCKED), (("menu",), []), look("is", "menuOpen", "false"),
            look("gone", "Example page"),
        ]),
        # a menu already open when the computer locks loses the options' rows
        ("locked-menu", dict(menu, locked=False), state(ALL), [
            (("menu",), []), (("lock",), []), look("is", "menuOpen", "true"),
            look("gone", "Example page"), look("none", "Example page"),
        ]),
        ("off", panel, state([]), [
            look("see", SAY["tile.sound"]), look("slots", ""), (("menu",), []), look("slots", ""),
        ]),
        ("window", bar, state(["example"]), [(("screen",), [])]),
        # a page goes when the computer locks
        ("page-lock", dict(panel, page="option:example"), state(["example"]), [
            look("see", "Example title"), (("lock",), []), look("is", "page", "main"), look("gone", "Example title"),
        ]),
        # on a locked computer a glyph is its sign alone
        ("glyph-locked", dict(bar, locked=True), state(["wordy"]), [
            look("is", "label", "\U000F0100 80%"), look("is", "tooltip", SAY["tip.connectedNoName"]),
        ]),
        ("glyph-words", bar, state(["wordy"]), [look("is", "label", "\U000F0100 Sam 80%")]),
        ("grow", panel, state(["grow"]), [
            look("fits"), press("Grow"), (("wait", 300), []), look("fits"), look("loaded", "grow/Card grow/Line"),
            press("Grow card"), (("wait", 300), []), look("fits"), look("loaded", "grow/Card grow/Line"),
            press("Grow more"), look("loaded", "grow/Card"), look("see", SAY["tile.sound"]),
        ]),
        # Escape still leads back from a part that keeps every key
        ("typer-line", panel, state(["typer"]), [
            press("Type here"), look("keysin", "typer/Line"), (("key", "Escape"), []), look("is", "panelOpen", "false"),
        ]),
        ("typer-page", dict(panel, page="option:typer"), state(["typer"]), [
            (("type", "a"), []), look("keysin", "typer/Page"), (("key", "Escape"), []), look("is", "page", "main"),
            look("is", "panelOpen", "true"),
            # and from there on the next Escape closes the panel
            (("key", "Escape"), []), look("is", "panelOpen", "false"),
        ]),
        # a tile opens its option's page; one whose option has none does nothing
        ("tile-page", panel, state(["nopage", "opener"]), [
            press("Nopage tile"), look("is", "turns", "0"),
            press("Opener tile"), look("is", "page", "option:opener"), look("see", "Opened page"),
            (("key", "Escape"), []), look("is", "page", "main"), look("is", "turns", "2"),
        ]),
        # a page that types gets every key: the panel's arrows move nothing, and Escape still leads back
        ("writing", dict(panel, page="option:writer"), state(["writer"]), [
            look("is", "page", "option:writer"), (("type", "a"), []), look("keysin", "writer/Page"),
            (("key", "Down"), []), look("keysin", "writer/Page"), (("key", "Up"), []), look("keysin", "writer/Page"),
            (("key", "Escape"), []), look("is", "page", "main"), look("is", "panelOpen", "true"),
            # the page is gone, though it never stopped saying that it types: the panel's keys work again
            (("key", "Down"), []), (("key", "Return"), BACK_AT_WORK),
        ]),
        # also with the keyboard still on the way back, where the page was not yet entered
        ("writer-unentered", dict(panel, page="option:writer"), state(["writer"]), [
            look("keysin", ""), (("key", "Escape"), []), look("is", "page", "main"),
        ]),
        ("writer-off", dict(panel, page="option:writer"), state(["writer"]), [
            (("type", "a"), []), look("keysin", "writer/Page"),
            (("state", "connected-empty"), []), look("is", "page", "main"),
            (("key", "Down"), []), (("key", "Return"), BACK_AT_WORK),
        ]),
        ("writer-closed", dict(panel, page="option:writer"), state(["writer"]), [
            (("type", "a"), []), look("keysin", "writer/Page"),
            (("close",), []), (("panel",), []), look("is", "page", "main"),
            (("key", "Down"), []), (("key", "Return"), BACK_AT_WORK),
        ]),
        # P on a photo is the mark's press(): once however long it is held, and not with Ctrl, Alt or Super
        ("photo-key", panel, state(["example"]), [
            (("onphoto", 0), []), (("key", "P"), [send("example", "pick", "p1")]),
            (("key", "P", "Control"), []), (("key", "P", "Alt"), []), (("key", "P", "Meta"), []),
            (("key", "P", "Shift"), [send("example", "pick", "p1")]),
            (("onphoto", 1), []), (("holdkey", "p", 1500), [send("example", "pick", "p2")]),
        ]),
        # of two marks, the one with a choice going on
        ("photo-key-chooser", panel, state(["example", "zpick"]), [
            (("onphoto", 1), []), (("key", "P"), [send("zpick", "pick", "p2")]),
        ]),
        # no mark, or one that has nothing to show: P does nothing
        ("photo-key-unseen", panel, state(["unseen"]), [(("onphoto", 0), []), (("key", "P"), [])]),
        ("photo-key-none", panel, state([]), [(("onphoto", 0), []), (("key", "P"), [])]),
        # the template as it stands: its row sends its own verb
        ("template", menu, state(["template"]), [press("Example", send("template", "hello"))]),
        # a name that is a path loads nothing, though a file is there
        ("bare", panel, state([]), [look("bare", "../options/example", "Tile"), look("bare", "a/../example", "Tile")]),
    ]


failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work, keyboard=True)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work)
        written = examples()
        missing = [p for p in PLACES if p + ".qml" not in written]
        if missing:
            failed.append("bar/OPTIONS.md has no example for " + ", ".join(missing))
        quick.option(top, "example", written, PLACES)
        for name, files in FIXTURES.items():
            quick.option(top, name, files, [f[:-4] for f in files])
        built = []
        for name, knobs, its_state, steps in cases():
            fx = {"knobs": knobs, "placed": {"v": 1, "done": True}, "state": its_state}
            states = [s[1] for s, _ in steps if s[0] == "state"]
            built.append(quick.prepare(work, desk, top, name, fx, steps=[s for s, _ in steps], states=states))
        rc, log, got = quick.run_cases(work, desk, built)
    finally:
        quick.stop_desktop(desk)
    named = re.findall(r"Pocketside: options/(\w+/\w+)\.qml is taken out: (.*)", log)
    if sorted(n for n, _ in named) != TAKEN:
        failed.append("named as taken out: %s, expected once each: %s" % (sorted(n for n, _ in named), TAKEN))
    # Qt names the file that is no QML by itself
    rest = "\n".join(l for l in log.splitlines()
                     if "Pocketside: options/" not in l and "/options/flat/Line.qml" not in l)
    failed += quick.complaints(rc, rest, built)
    for name, _, _, steps in cases():
        for i, (verb, want) in enumerate(steps):
            have = [l for l in got.get(name, {}).get(i, []) if l.strip() and l != send("photos", "refresh")]
            if have != want:
                failed.append("%s, step %d %r sent %r, expected %r" % (name, i, verb, have, want))
    # one window however many screens: made by the leading bar alone
    made = [l for l in got.get("window", {}).get("start", []) if l == send("example", "window")]
    if len(made) != 1:
        failed.append("the window of the example was made %d times at the start, not once" % len(made))
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "an option fills every place of OPTIONS.md, and a faulty part is taken out alone"))
