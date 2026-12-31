# Options in the bar

An option is a folder `options/<name>/`. The name is two to twelve lower case letters. The folder holds
`option.json`, its Python parts, and its QML for the bar. This page is for the QML. All you need is QML.

The bar never names an option. It has **places**, and an option fills a place by putting a file of that name in its
folder and naming it in `option.json`:

```json
{ "name": "example", "title": "Example option", "bar": ["Row", "Page", "Tile"] }
```

The bar looks for no file that `bar` does not name. It loads a part only while the state's `ready` names the option.
An option that is off costs nothing in the bar and takes no room.

## The places

| File | Where it shows | Widest | Tallest |
|---|---|---|---|
| `Row.qml` | a row of the right-click menu | the menu | 56 |
| `Page.qml` | a page in the panel's place, opened by your row or your tile | the panel | any (it scrolls) |
| `Tile.qml` | a switch beside Clipboard and Sound | one tile | 96 |
| `Card.qml` | above the tiles; one card at most, by `rank` | the panel | 240 |
| `Line.qml` | under the tiles | the panel | 120 |
| `AlertsHead.qml` | a button in the head of the alerts | 120 | 40 |
| `AlertItem.qml` | in each alert's row: one button, one mark | 160 | 44 (mark 16) |
| `PhotosHead.qml` | a button or a field in the head of the photos | 200 | 44 |
| `PhotoItem.qml` | the upper corner of each photo | 28 | 28 |
| `Glyph.qml` | the glyph of the bar item; by `rank` | 8 characters | one line |
| `Window.qml` | a floating window of its own | yours | yours |

Sizes are in the shell's units: write `Style.space(40)`, not `40`. A part is as high as its `implicitHeight`. A
button or a corner mark that is wider than its place is cut at the edge. An `Act` is drawn `height` high, which is more
than its `implicitHeight`: an item around one takes `button.height`, or the button covers what stands below.

## On a locked computer

The panel's places are empty and the menu has no option rows. Tiles, the glyph and windows stay, and **show nothing
private**: no title, text, name of a file or of a photo. A tile and a glyph get the state as before, so that is yours to
keep. A window is kept for you by the bar: it gets `s: null` and `locked: true` and is not shown. It stays loaded, so
that what was typed in it is there after unlocking. Do not keep a copy of anything from the state where the window
could show it elsewhere. `Line` and `PhotosHead` parts are empty while locked, like the other panel places.

## What a part gets

The bar sets these, and only when your root item declares them:

| Property | What it is |
|---|---|
| `property var s` | the state: `s.phone`, `s.alerts`, `s.ready`, ... and your own `s.<name>` (below); `null` when there is none |
| `property bool connected` | the phone is connected |
| `property bool locked` | this computer is locked: show no name and no word from the phone |
| `property var act` | `act(args, input, done)` runs `pocketside` with these arguments; see "Sending" |
| `property var item` | in `AlertItem`, the alert; in `PhotoItem`, the photo |

And the bar reads these from your root item, when you declare them:

| Property | What it does |
|---|---|
| `property bool shown` | `false`: the part has nothing to show and takes no room |
| `property int rank` | `Card`, `Glyph`: where only one can be, the highest wins |
| `property bool typing` | `Page`: while `true`, every key goes to your page; Escape goes to `escapePressed()` first, else leads back |
| `function start()` | called once, after the properties above are set |
| `function escapePressed() -> bool` | any part: with the keyboard in it, Escape calls this first; `true` means the part used Escape, `false` or missing means the bar leads back or closes as before |
| `function open()` | `PhotosHead`: the `/` key on the panel's main page calls the first `PhotosHead` part that declares it |
| `function look(word)` | any part: `look(input)` is called on the first part that declares it when a `Window` asks `toPanel("photos", ...)` |
| `signal toPictures()` | `Line` or `PhotosHead`: the bar scrolls to the photos and puts the keyboard on the first photo |
| `signal toPanel(string what, var args, string input)` | `Window`: `"panel"` opens the panel and runs the command there, `"photos"` opens the panel and calls `look(input)`, `"first"` waits 150 ms and runs the command, `"close"` runs it at once |

Put your first steps in `start()`, not in `Component.onCompleted`: there the properties are not set yet, and the bar
cannot see a fault.

A part is taken out until the bar is loaded again, and named once in the shell's log, when it cannot be loaded, is no
item where one is drawn, is higher than its place allows, or throws from `start()` or from `press()` (see
`PhotoItem`). The rest stays. A fault in a handler or a binding of your own is only logged by Qt, with the file and
line.

A part may take the keyboard. Escape is not yours by default: when the keyboard is in your part and Escape is
pressed, the bar calls your `escapePressed()` first. Return `true` if you used Escape (for example, closed your own
line); return `false` or declare no `escapePressed()` and the bar does what it does today: leads back from a page or
closes the panel. A text field with the keyboard keeps `/` as its own text.

On the panel's main page, `/` (no Ctrl, Alt or Super, not repeated, no field focused, not parked) calls `open()` on
the first `PhotosHead` part that declares it. The bar never names an option; it finds parts by their declared hooks.

## The bar's own parts

With `import "../../bar"` a part can use what the bar is made of, and then looks like the rest:

| Part | What to set |
|---|---|
| `MenuRow` | `icon`, `label`, `detail`, `isSwitch`, `checked`, `pressable`; signal `clicked` |
| `Tile` | `icon`, `name`, `value`, `on`, `idle`, `accentValue`, `tooltipText`; signals `clicked`, `openPage` |
| `Act` | `text`, `iconText`, `kind` (`"quiet"`, `"soft"` or `"filled"`); signal `clicked` |
| `SectionHead` | `title`, `count`, `note`; buttons as children |

Do not use another file of `bar/`: the others read the panel and may change.

## One example for each place

The examples are for an option named `example`. The test `tests/bar_places.py` loads each of them as it stands here.

### Row.qml

A row that says `openPage()` opens your `Page.qml`. The smallest row of all is
[`options/_template/Row.qml`](../options/_template/Row.qml).

```qml
import QtQuick
import "../../bar"

MenuRow {
  signal openPage()

  icon: "\u{F0335}"
  label: "Example page"
  onClicked: openPage()
}
```

### Page.qml

`title` stands beside the arrow that leads back. Escape leads back too.

With a text field, say `property bool typing: field.activeFocus`: while it is `true` the panel takes no key for itself,
so arrows, Enter and letters reach your field. Your page then moves the keyboard on Up, Down and Tab itself.

```qml
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

Column {
  property string title: "Example title"
  property var act: null
  spacing: Style.spacing.md

  Text {
    width: parent.width
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    text: "This page takes the panel's place."
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
  Act {
    kind: "soft"
    text: "Do it on the page"
    onClicked: act(["example", "page"])
  }
}
```

### Tile.qml

```qml
import QtQuick
import "../../bar"

Tile {
  property var act: null
  property bool connected: false

  icon: "\u{F009A}"
  name: "Example tile"
  value: connected ? "Ready" : "Away"
  idle: !connected
  onClicked: act(["example", "tile"])
}
```

A tile whose root is a `Tile` can open your `Page.qml`: `onClicked: openPage()`. The signal is there already; do not
declare it again. It does nothing on a locked computer.

### Card.qml

```qml
import QtQuick
import qs.Commons
import qs.Commons as Commons

Rectangle {
  property int rank: 10
  property var s: null
  property bool shown: !!(s && s.example)

  implicitHeight: words.implicitHeight + Style.space(20)
  radius: Style.cornerRadius
  color: Style.normalFill

  Text {
    id: words
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: "Example card"
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }
}
```

### Line.qml

A `Line` may declare `function look(word)` (called by `toPanel("photos", ..., word)` from a window),
`function escapePressed()` (with the keyboard in the line, Escape calls it first and it returns `true` when it closes
its own line), and `signal toPictures()` (the bar scrolls to the photos and puts the keyboard on the first photo).

```qml
import QtQuick
import "../../bar"

Item {
  property var act: null
  implicitHeight: button.height

  Act {
    id: button
    kind: "soft"
    text: "Example line"
    onClicked: act(["example", "line"])
  }
}
```

### AlertsHead.qml

```qml
import QtQuick
import "../../bar"

Act {
  property var act: null

  text: "Example head"
  onClicked: act(["example", "head"])
}
```

### AlertItem.qml

The root item is the button, in the line of buttons of an opened alert. `mark` is drawn before the alert's title, and
`markWord` is what a screen reader says for it. `shown: false` leaves the button out and keeps the mark. The core
state row carries `mark: true` only while the computer is unlocked (`Safe.alertOf` keeps `mark` only as a boolean;
any other value is false); the bar's `AlertRow` updates its mark list and dot when a part's `mark` or `markWord`
changes, without waiting for the part to change, and `AlertList` sorts rows with `mark: true` first only when no
reply is open, no row has the keyboard, no menu is open and the pointer is not over the rows.

For an always-present mark such as a dot for `item && item.mark`, declare `property Component mark: markDot` always
present, give `markDot` the dot's `implicitWidth`/`implicitHeight` only while `item && item.mark` is true (0
otherwise) and `visible: item && item.mark`, keep the part root `shown: false`, and bind `markWord` to
`item && item.mark ? "May need you" : ""` so an unmarked row adds neither word nor width.

```qml
import QtQuick
import qs.Commons
import qs.Commons as Commons
import "../../bar"

Act {
  property var item: null
  property var act: null
  property string markWord: "Marked"
  property Component mark: Rectangle {
    implicitWidth: Style.space(8)
    implicitHeight: Style.space(8)
    radius: width / 2
    color: Commons.Color.accent
  }

  kind: "soft"
  text: "Example alert"
  onClicked: act(["example", "alert", item.id])
}
```

### PhotosHead.qml

Say `source: "example"` and the photos show your list in place of the newest, until you set `source` back to `""`.
The list stands in the state under your option's name, in the shape of `photos`:
`"example": { "state": "ready", "items": [ { "id", "kind", "name", "when", "thumb", "path" } ], "error": null }`.
A `thumb` must be a file below `$XDG_RUNTIME_DIR/pocketside/` or in a "From phone" folder, a `path` in a "From phone"
folder. While `source` names an option list, `Photos` draws none of its own loading, error or Retry block: the
option's `Line` owns messages and Retry, and `Photos` uses the option list's `state` and `error`. A `PhotosHead` may
declare `function open()` for the `/` key (the bar calls the first `PhotosHead` part that declares it) and
`signal toPictures()`.

```qml
import QtQuick
import "../../bar"

Act {
  property string source: ""

  text: source === "" ? "Example photos" : "Newest photos"
  onClicked: source = source === "" ? "example" : ""
}
```

### PhotoItem.qml

While `picking` is true, a press on the photo calls `press()` instead of copying the photo, and nothing is dragged.
The key P on a focused photo calls `press()` too, once for each time it is pressed down.

```qml
import QtQuick
import qs.Commons
import qs.Commons as Commons

Rectangle {
  property var item: null
  property var s: null
  property var act: null
  property bool picking: !!(s && s.example && s.example.choosing)
  function press() { act(["example", "pick", item.id]) }

  implicitWidth: Style.space(24)
  implicitHeight: Style.space(24)
  radius: width / 2
  color: Commons.Color.popups.background

  Text {
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: "+"
    color: Commons.Color.popups.text
  }
  MouseArea {
    anchors.fill: parent
    onClicked: parent.press()
  }
}
```

### Glyph.qml

Nothing is drawn from this file: the bar draws `glyph` in place of its own, and uses `word` as the tooltip and for
screen readers. With `property bool urgent: true` the glyph is in the warning colour. On a locked computer only the
first character of `glyph` shows, and `word` is not used. Keep names out of `glyph`.

```qml
import QtQml

QtObject {
  property int rank: 10
  property string glyph: "\u{F0100}"
  property string word: "Example sign"
}
```

### Window.qml

The window is made by the bar of one screen only, so there is one however many screens there are. It is made as soon
as the option is ready: keep it unseen until it has something to do. The bar sets the root's `visible` to `false`
while the computer is locked (see above), and `s` is `null` then. So the root is one of two things:

- the window itself, with no other window inside, or
- a `QtObject` with `property bool visible` that holds its own windows (layer windows, say) in properties and binds each
  of them to it, as in `visible: root.visible`.

An `Item` does not work as the root: inside the bar it reads `visible` `false`.

A window may declare `signal toPanel(string what, var args, string input)` to ask for the panel's actions: `"panel"`
opens the panel and runs `args`/`input` through the runner (its answer shows in the panel), `"photos"` opens the panel
and calls `look(input)` on the first option part that declares it (the search line), `"first"` waits 150 ms and runs
the command (the card is gone before a page or photo command runs), and `"close"` runs it at once.

```qml
import QtQuick
import Quickshell

FloatingWindow {
  property var s: null
  property var act: null
  visible: !!(s && s.example && s.example.window)

  implicitWidth: 320
  implicitHeight: 200
  title: "Example window"

  function start() { act(["example", "window"]) }
}
```

## Your own data

What your Python part puts into the state under your option's name, your parts read as `s.<name>`. Texts are cut to
2,000 characters, lists to 100, objects to 40 keys, and nothing lies deeper than four levels. A path in it is not
checked: check it yourself.

## Sending

Only through `act`. Give each argument as its own item: `act(["example", "alert", item.id])`. What a person typed
goes into `input`, never into `args`, and reaches the command on standard input. `act` returns nothing: the answer
comes back in the state. A third optional argument `act(args, input, done)` is called by the runner as
`done(code, sentence)` when the command ends, with its exit code and the one sentence of a failure (empty on success).
The first word must be one your Python part takes. An option does not write into the plugin's folder (each write there
reloads the bar), does not run programs from QML, and does not read or change the bar's files.

## Words and safety

- Text is `Text.PlainText`, and it is short. Words go in your own `i18n/en.json`, read with
  `Commons.Translations { directory: Qt.resolvedUrl("i18n") }`.
- Text from the phone or from the state is data. Never build a command or a path from it unchecked.
- `tests/bar_load.py` loads every QML file of `bar/` and `options/` and names any error.

## The "What may it do?" page

`option.json` gives the title and the sentence there. The page greys an option in `impossible` (this phone's Android
cannot run it) and one in `broken` (it failed to load). An option that is on can always be switched off.

The rest of an option (its Python hooks, its part on the phone) will be described in `docs/options.md`.
