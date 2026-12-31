# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the bar's tests. Runs Quickshell in a sealed box: a throwaway config links Omarchy's own shell modules
and one harness file as shell.qml; the process gets an empty environment with its own home and runtime folder. The
popup windows need a layer-shell display, so the tests start a headless sway (a hidden desktop) for their own run
and stop it at the end. Nothing is shown on a real screen and no command reaches the running shell, Hyprland or
Omarchy. Each start is wrapped in flock on the heavy-work lock and run at a low priority."""
import contextlib
import copy
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The repository. PK_ROOT points the tests at a copy of bar/ and options/ (for the break checks); the fixtures and the
# harnesses are always this repository's.
ROOT = Path(os.environ["PK_ROOT"]).resolve() if os.environ.get("PK_ROOT") else HERE.parent.parent
HARNESS = HERE / "harness"
OMARCHY = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy")) / "shell"
LOCK = "/tmp/pk-heavy.lock"
STATES = HERE / "states"
FIXTURE_OPTIONS = HERE / "fixtures" / "options"
THEMES = Path("/usr/share/omarchy/themes")

# Messages the platform prints by itself in the sealed box. Each is named with its reason; anything else that matches
# the problem pattern fails the test.
ENVIRONMENT_NOTES = [
    ("Unable to find hyprland", "no Hyprland session in the sealed box"),
    ("HYPRLAND_INSTANCE_SIGNATURE", "no Hyprland session in the sealed box"),
    ("hyprland_focus_grab_v1", "the hidden desktop is sway, which has no Hyprland focus grab; the menu needs none"),
    ("XDG_CURRENT_DESKTOP", "the kit's own Hyprland notice, printed under sway"),
]
PROBLEM = re.compile(r"WARN|ERROR|Error|TypeError|ReferenceError|unavailable|Cannot|is not defined|Required property|non-existent|not a type")
NODE_PARSE = ("const vm=require('vm'),fs=require('fs');const c={};"
              "vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),c);"
              "process.stdout.write(JSON.stringify(c.parseState(fs.readFileSync(process.argv[2],'utf8'))))")


def qml_files(root=ROOT):
    out = []
    for d in ("bar", "options"):
        base = Path(root) / d
        if base.is_dir():
            out += sorted(str(p) for p in base.rglob("*.qml"))
    return out


def merged(base, patch):
    """base with patch laid over it: objects are merged key by key, everything else is replaced."""
    if not isinstance(base, dict) or not isinstance(patch, dict):
        return patch
    out = dict(base)
    for k, v in patch.items():
        out[k] = merged(base.get(k), v)
    return out


def load_state(name):
    """A fixture under tests/bar/states: its name, knobs, raw state, placed, settings. One that names a "base" is
    that fixture with its own values laid over it."""
    fx = json.loads((STATES / (name + ".json")).read_text(encoding="utf-8"))
    if "base" in fx:
        base = load_state(fx.pop("base"))
        base.pop("helper", None)              # a state built on a helper is a state of its own
        base["knobs"] = dict({"part": base["knobs"]["part"]}, **fx.pop("knobs", {}))
        fx = merged(base, fx)
    return fx


def parse_state(raw):
    """What the bar gets from the state file: Safe.js's own parse, run by node."""
    if raw is None:
        return None
    with tempfile.TemporaryDirectory(prefix="pk-parse.") as d:
        p = Path(d, "state.json")
        p.write_text(json.dumps(raw), encoding="utf-8")
        out = subprocess.run(["node", "-e", NODE_PARSE, str(ROOT / "bar" / "Safe.js"), str(p)],
                             capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


# How long this test has waited for other heavy work, so that its own time can be told from the waiting.
WAITED = [0.0]


def gave_up(*_):
    raise SystemExit("NOT RUN: other heavy work held " + LOCK + " for 15 minutes, so nothing was tested. Run it again.")


@contextlib.contextmanager
def heavy():
    """Holds the heavy-work lock, waiting at most 15 minutes for it, in the queue with the others who wait."""
    with open(LOCK, "a") as lock:
        start = time.monotonic()
        before = signal.signal(signal.SIGALRM, gave_up)
        signal.alarm(900)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, before)
        WAITED[0] += time.monotonic() - start
        yield


def scratch():
    """A new folder for one run: below PK_SCRATCH when that is set, else a temporary one. The caller removes it."""
    top = os.environ.get("PK_SCRATCH") or None
    if top:
        Path(top).mkdir(parents=True, exist_ok=True)
    return tempfile.mkdtemp(prefix="pk-bar.", dir=top)


def clean_env(home, run_dir, extra):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_RUNTIME_DIR": str(run_dir),
           "XDG_STATE_HOME": str(run_dir / "state"), "XDG_CONFIG_HOME": str(home / ".config"),
           "XDG_CACHE_HOME": str(home / ".cache"), "LANG": "C.UTF-8"}
    env.update(extra)
    return env


def make_config(work, harness):
    cfg = Path(work) / "config"
    if not cfg.exists():                      # a second run in the same folder uses it again
        cfg.mkdir(parents=True)
        for item in OMARCHY.iterdir():
            if item.name != "shell.qml":
                (cfg / item.name).symlink_to(item)
    shutil.copy(HARNESS / harness, cfg / "shell.qml")
    return cfg


def start_desktop(work, keyboard=False):
    """A headless sway, started in the background. The heavy-work lock is held only for the launch.
    A headless desktop has no keyboard, so no window of it gets the keys; with `keyboard`, a virtual one is attached
    to this desktop alone for as long as it runs."""
    run_dir = Path(work, "desk")
    run_dir.mkdir(parents=True, mode=0o700)
    conf = Path(work, "sway.conf")
    # tall enough for a whole panel to be drawn
    conf.write_text("output * resolution 1400x2600\ndefault_border none\n", encoding="utf-8")
    home = Path(work, "home")
    home.mkdir(exist_ok=True)
    env = clean_env(home, run_dir, {"WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman",
                                    "WLR_LIBINPUT_NO_DEVICES": "1"})
    log = Path(work, "sway.log")
    with heavy():
        launch = subprocess.run(
            ["sh", "-c", 'nice -n 15 sway -c "$1" >"$2" 2>&1 </dev/null & echo $!', "sh", str(conf), str(log)],
            env=env, capture_output=True, text=True, timeout=60, check=True)
    pid = int(launch.stdout.strip())
    socket = None
    for _ in range(100):
        names = [p.name for p in run_dir.glob("wayland-*") if not p.name.endswith(".lock")]
        if names:
            socket = sorted(names)[0]
            break
        if not Path("/proc", str(pid)).exists():
            break
        time.sleep(0.1)
    if socket is None:
        end(pid)
        raise RuntimeError("the hidden desktop did not start; see " + str(log))
    desk = {"pid": pid, "socket": socket, "run_dir": run_dir, "env": env, "keyboard": None}
    if keyboard:
        # it types nothing: it only waits, and is stopped with the desktop. It must outlast long waits for the lock
        desk["keyboard"] = subprocess.Popen(["wtype", "-s", "14400000", "-k", "Shift_L"],
                                            env=dict(env, WAYLAND_DISPLAY=socket), stdin=subprocess.DEVNULL)
    return desk


def stop_desktop(desk):
    """Stops the hidden desktop this test started, and waits until it is gone."""
    if desk["keyboard"]:
        desk["keyboard"].terminate()
        desk["keyboard"].wait(timeout=10)
    end(desk["pid"])


def end(pid):
    try:
        os.kill(pid, 15)
    except ProcessLookupError:
        return
    for _ in range(50):
        if not Path("/proc", str(pid)).exists():
            return
        time.sleep(0.1)
    os.kill(pid, 9)


# Commands the bar could reach for. Each is a stub that records its arguments and does nothing else, placed first on
# the path, so a test sees a call and nothing runs.
STUBS = ["pocketside", "phone-link", "phone-internet", "omarchy", "omarchy-launch-floating-terminal-with-presentation",
         "hyprctl", "systemctl", "adb", "scrcpy", "notify-send", "xdg-open", "wl-copy", "wl-paste", "pk-mark"]
STUB_SCRIPT = """#!/bin/sh
name=$(basename "$0")
{ printf '%s' "$name"; for a in "$@"; do printf ' [%s]' "$a"; done; printf '\\n'; } >> "$PK_STUB_LOG"
# Only "alert reply" sends text; it is read as one line, so a pipe left open does not hold the command.
if [ "$name" = pocketside ] && [ "$1" = alert ] && [ "$2" = reply ]; then
  IFS= read -r text
  printf 'stdin %s\\n' "$text" >> "$PK_STUB_LOG"
fi
exit 0
"""
# A command that fails with its sentence, for the cases that show one. What a fault leaves on standard error beside it
# names folders of the computer, and is never to be shown.
FAIL_SCRIPT = """#!/bin/sh
echo 'Traceback (most recent call last): File "/srv/trace/service.py", line 1' >&2
echo "Your phone did not answer. Try again in a moment."
exit 1
"""
# A command that dies with nothing but a trace.
CRASH_SCRIPT = """#!/bin/sh
echo 'Traceback (most recent call last): File "/srv/trace/service.py", line 1' >&2
exit 1
"""
# A command that takes a while, for quick presses that come before the first one is answered.
SLOW_SCRIPT = """#!/bin/sh
sleep 0.4
exec pocketside "$@"
"""
# Waits, for 8 s at most, until the stub log has this many terminal lines after a step's mark: the terminal is started
# and not waited for, so nothing else says that it has come.
SEEN_SCRIPT = """#!/bin/sh
for i in $(seq 400); do
  n=$(awk -v mark="pk-mark [$1]" '$0 == mark { on = 1; next } on && /^omarchy/ { n++ } END { print n + 0 }' "$PK_STUB_LOG")
  [ "$n" -ge "$2" ] && exit 0
  sleep 0.02
done
exit 1
"""


def make_stubs(work):
    bin_dir = Path(work, "bin")
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        f = bin_dir / name
        f.write_text(STUB_SCRIPT, encoding="utf-8")
        f.chmod(0o755)
    for name, script in (("pk-fail", FAIL_SCRIPT), ("pk-crash", CRASH_SCRIPT), ("pk-slow", SLOW_SCRIPT),
                         ("pk-seen", SEEN_SCRIPT)):
        (bin_dir / name).write_text(script, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    return bin_dir


def marks(path):
    """How many steps and cases a run has begun so far."""
    try:
        return path.read_bytes().count(b"pk-mark [")
    except OSError:
        return 0


def watched(cmd, env, out, stub, stall):
    """Runs the command and ends it only when it stands still: no step begun for `stall` seconds. Returns its exit
    code, or None when it was ended for that."""
    child = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
    seen, since = 0, time.monotonic()
    while True:
        try:
            return child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        now = marks(stub)
        if now != seen:
            seen, since = now, time.monotonic()
        elif time.monotonic() - since > stall:
            child.terminate()           # timeout passes this on to what it runs
            child.wait(timeout=30)
            return None


def run(work, harness, extra_env, desktop, timeout=110, drawn=False, stall=None):
    """One Quickshell run of a harness in the sealed box. Returns (exit code, log text). The stub calls are in
    work/stub.log, the one place the bar's commands show up. With `stall` the run is also ended, with exit code None,
    when it begins no step for that long."""
    cfg = make_config(work, harness)
    bin_dir = make_stubs(work)
    home = Path(work, "home")
    home.mkdir(exist_ok=True)
    run_dir = desktop["run_dir"] if desktop else Path(work, "run")
    if not desktop:
        run_dir.mkdir(exist_ok=True)
        (run_dir / "state").mkdir(exist_ok=True)
    extra = dict(extra_env)
    if desktop:
        extra.update({"WAYLAND_DISPLAY": desktop["socket"], "QT_QPA_PLATFORM": "wayland"})
        # Qt's own drawing takes half the work of a software GL; `drawn` keeps the usual one, for pictures
        if not drawn:
            extra["QT_QUICK_BACKEND"] = "software"
    else:
        extra.update({"QT_QPA_PLATFORM": "offscreen"})
    extra["PATH"] = str(bin_dir) + ":/usr/bin:/bin"
    extra["PK_STUB_LOG"] = str(Path(work, "stub.log"))
    extra["OMARCHY_PATH"] = str(OMARCHY.parent)
    extra["PK_POINTER"] = str(HERE / "pointer.py")
    env = clean_env(home, run_dir, extra)
    # the time limit counts from the moment the lock is ours, not while another run holds it
    cmd = ["timeout", str(timeout), "nice", "-n", "15", "quickshell", "-p", str(cfg), "--no-color"]
    log = Path(work, "log.txt")
    with heavy(), open(log, "w") as out:
        if stall is None:
            rc = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT).returncode
        else:
            rc = watched(cmd, env, out, Path(work, "stub.log"), stall)
    return rc, log.read_text(errors="replace")


def problems(log):
    """Warnings and errors of the log, minus the named environment notes."""
    bad = []
    for line in log.splitlines():
        if not PROBLEM.search(line):
            continue
        if any(word in line for word, _ in ENVIRONMENT_NOTES):
            continue
        bad.append(line.strip())
    return bad


def declared(path):
    """(kind, name) of every property a QML file declares."""
    text = Path(path).read_text(encoding="utf-8")
    return [(m.group(1), m.group(2)) for m in
            re.finditer(r"^\s*(?:required\s+)?property\s+(\w+)\s+(\w+)", text, re.M)]


OBJECT_MARKERS = {"panel", "act", "bar", "anchorItem", "memory"}


SKIP = object()

# The popup components ask for the bar and their anchor; these files pass them to the kit's base.
POPUP_EXTRA = {"PhonePanel.qml": {"bar": "@bar", "anchorItem": "@anchor"},
               "OptionsMenu.qml": {"bar": "@bar", "anchorItem": "@anchor"},
               "BarWidget.qml": {"bar": "@bar"}}


def value_for(name, kind, sample, knobs):
    """A value for one property from the parsed fixture state and the fixture's knobs. SKIP leaves the default."""
    s = sample or {}
    alerts = s.get("alerts") or []
    table = {
        "s": s, "alert": alerts[0] if alerts else {}, "alerts": alerts,
        "status": knobs.get("status", "ok"), "running": True, "connected": True,
        "locked": bool(knobs.get("locked")), "open": True, "needShown": s.get("needs"),
        "optionNames": [], "replyId": knobs.get("replyId", ""), "openId": knobs.get("openId", ""),
        "page": knobs.get("page", "main"), "now": 1800000000,
        "modelData": alerts[0]["id"] if alerts else "",
    }
    if name in table:
        return table[name]
    if name in s and kind == "var":
        return s[name]
    return SKIP


def prop_values(path, sample, knobs):
    """The properties to give one file: object markers, the fixture's values, the file's own list. Others keep
    their defaults; a required one left out fails the load."""
    name_file = Path(path).name
    out = {}
    for kind, name in declared(path):
        if name in OBJECT_MARKERS:
            out[name] = "@" + name
            continue
        v = value_for(name, kind, sample, knobs)
        if v is not SKIP:
            out[name] = v
    out.update(POPUP_EXTRA.get(name_file, {}))
    return out


def finish(failed, label):
    if WAITED[0] >= 1:
        print("waited %.0f s for other heavy work" % WAITED[0])
    print(("FAILED: " if failed else "PASS: ") + label, flush=True)
    return 1 if failed else 0


def moved_to_now(state):
    """The fixture's times moved so that its newest moment is now; the spacing between them is kept."""
    if state is None:
        return None
    shift = int(time.time()) - state["time"]
    s = copy.deepcopy(state)
    s["time"] += shift
    if s["phone"].get("since"):
        s["phone"]["since"] += shift
    for a in s["alerts"]:
        a["when"] += shift
    for a in s["ask"]:
        a["until"] += shift
    if isinstance(s.get("paused_until"), (int, float)):
        s["paused_until"] += shift
    return s


# ---------- the cases of one run

# The fixture options that have a tile of their own here, in the order they are added.
TILE_OPTIONS = ["ring", "folio", "battery", "quiet", "calls", "internet"]
TILE = """import QtQuick
import "../../bar"

Tile {
  property var s: null
  property bool connected: false
  property bool locked: false
  property var act: null
  on: false
  icon: "\\u{F009A}"
  name: "%s"
  value: "Off"
  onClicked: if (act) act(["option", "%s", "on"], "")
}
"""
LINE = """import QtQuick
import qs.Commons
import qs.Commons as Commons

Text {
  property var s: null
  property bool connected: false
  property bool locked: false
  property var act: null
  textFormat: Text.PlainText
  text: "A line of an option"
  color: Commons.Color.popups.text
  font.family: Style.font.family
  font.pixelSize: Style.font.body
}
"""


def option(top, name, files, places):
    """One option folder of a laid-out plugin: its QML files, and option.json naming the places they fill."""
    d = top / "options" / name
    d.mkdir(exist_ok=True)
    (d / "option.json").write_text(json.dumps({"name": name, "title": name.capitalize(), "bar": places}),
                                   encoding="utf-8")
    for file, text in files.items():
        (d / file).write_text(text, encoding="utf-8")


def plugin(work, folder="plugin", catalogs=None):
    """The repository laid out as it is installed: bar/, manifest.json, and options/ with the fixtures' and the
    template's files, so an option's tile and row reach the bar's parts as they would. `catalogs`, {code: texts}, are
    further languages, written into a copy of bar/. Returns its folder."""
    top = Path(work, folder)
    (top / "options").mkdir(parents=True)
    if catalogs:
        shutil.copytree(ROOT / "bar", top / "bar")
        for code, texts in catalogs.items():
            (top / "bar" / "i18n" / (code + ".json")).write_text(json.dumps(texts, ensure_ascii=False),
                                                              encoding="utf-8")
    else:
        (top / "bar").symlink_to(ROOT / "bar")
    shutil.copy(HERE.parent.parent / "manifest.json", top / "manifest.json")
    for fixture in FIXTURE_OPTIONS.iterdir():
        shutil.copytree(fixture, top / "options" / fixture.name)
    for name in TILE_OPTIONS:
        files = {"Tile.qml": TILE % (name.capitalize(), name)}
        if name == "ring":
            files["Line.qml"] = LINE
        option(top, name, files, [f[:-4] for f in files])
    shutil.copytree(ROOT / "options" / "_template", top / "options" / "template")
    return top


def pictures_for(run_dir):
    """Two small thumbnails in the runtime folder, where the service puts them."""
    thumbs = Path(run_dir, "pocketside", "thumbs")
    thumbs.mkdir(parents=True, exist_ok=True)
    for name, colours in (("1", "#3465a4-#eeeeec"), ("2", "#4e9a06-#fce94f")):
        subprocess.run(["magick", "-size", "200x200", "gradient:" + colours, str(thumbs / (name + ".png"))],
                       check=True, timeout=60)


def theme_colors(light):
    name = "catppuccin-latte" if light else "anduril-bluechip"
    return (THEMES / name / "colors.toml").read_text(encoding="utf-8")


def prepare(work, desk, top, name, fx, steps=(), out=None, light=None, states=None):
    """One case for harness/Cases.qml: writes the files the widget reads for it, and says where they are. `states`
    names further fixtures whose state a step ["state", name] writes while the case runs."""
    knobs = fx["knobs"]
    folder = Path(work, "cases", name)
    folder.mkdir(parents=True)

    def text_of(state):
        raw = json.dumps(moved_to_now(state))
        return raw.replace("@RUN@", str(desk["run_dir"])).replace("@WORK@", str(work))

    if fx.get("placed") is not None:
        (folder / "placed.json").write_text(json.dumps(fx["placed"]), encoding="utf-8")
    if fx.get("settings") is not None:
        (folder / "settings.json").write_text(json.dumps(fx["settings"]), encoding="utf-8")
    font = knobs.get("font")
    light = knobs.get("light") is True if light is None else light
    case = {
        "name": name, "bar": "file://" + str(top / "bar" / "BarWidget.qml"), "optionsDir": str(top / "options"),
        "statePath": str(folder / "state.json"), "placedPath": str(folder / "placed.json"),
        "settingsPath": str(folder / "settings.json"), "colors": theme_colors(light),
        "shell": "[font]\nbase-size = %d\n" % {"small": 10, "large": 20}[font] if font else "",
        "state": text_of(fx["state"]) if fx.get("state") is not None else "", "age": knobs.get("age", 0),
        "language": knobs.get("language", "en"), "part": knobs["part"], "page": knobs.get("page", ""),
        "moreId": knobs.get("openId", ""), "replyId": knobs.get("replyId", ""),
        "vertical": knobs.get("vertical") is True, "sessionLocked": knobs.get("locked") is True,
        "silencedOpen": knobs.get("silencedOpen") is True,
        "steps": [list(s) for s in (list(knobs.get("steps", [])) + list(steps))],
        "states": {n: text_of(load_state(n)["state"]) for n in (states or knobs.get("states", []))},
    }
    for key in ("startLimit", "wait", "command"):
        if key in knobs:
            case[key] = knobs[key]
    if out:
        case["out"] = str(out)
    return case


# One Quickshell run of a batch takes about 20 to 30 s on a quiet computer. It gets about three times that, and never
# more than the lock rule's 120 s. A run that begins nothing new for a minute has stalled and ends there; one that keeps
# moving gets the full time.
STALL, LONGEST = 60, 120


def too_slow(rc, log, cases):
    """Ends the test when a run was cut for time: what was found until then, and a sentence that says it is the time.
    Nothing is known about the cases that were not reached."""
    for line in log.splitlines():
        for mark in ("FAIL ", "AUDIT "):
            if mark in line:
                print("  " + line[line.index(mark):].strip())
    seen = [l.split("CASE ", 1)[1].split()[0] for l in log.splitlines() if "CASE " in l]
    why = "no step began for %d s" % STALL if rc is None else "the run was still going after %d s" % LONGEST
    raise SystemExit("TOO SLOW: %s, in case %s (%d of %d finished). The rest was not tested: run it again when the "
                     "computer is quieter." % (why, seen[-1] if seen else "none yet", max(0, len(seen) - 1),
                                               len(cases)))


def run_cases(work, desk, cases, drawn=False, locked_too=False):
    """Every case in one Quickshell. Returns (exit code, log, {case name: {step number: stub lines}}). The lines that
    tell the service the lock state are left out unless `locked_too`: they are not a press's doing."""
    path = Path(work, "cases.json")
    path.write_text(json.dumps(cases), encoding="utf-8")
    stub = Path(work, "stub.log")
    stub.unlink(missing_ok=True)
    rc, log = run(work, "Cases.qml", {"PB_CASES": str(path)}, desk, timeout=LONGEST, drawn=drawn, stall=STALL)
    if rc is None or (rc == 124 and "DONE %d" % len(cases) not in log):
        too_slow(rc, log, cases)
    got, current = {}, None
    for line in stub.read_text(encoding="utf-8").splitlines() if stub.exists() else []:
        m = re.match(r"pk-mark \[(.*)\.(\d+|start)\]$", line)
        if m:
            number = m.group(2)
            current = got.setdefault(m.group(1), {}).setdefault(number if number == "start" else int(number), [])
        elif current is not None and (locked_too or not line.startswith("pocketside [locked]")):
            current.append(line)
    return rc, log, got


def complaints(rc, log, cases):
    """What a run of the cases says went wrong, besides the commands."""
    bad = [l[l.index("FAIL "):].strip() for l in log.splitlines() if "FAIL " in l]
    bad += [l[l.index("AUDIT "):].strip() for l in log.splitlines() if "AUDIT " in l]
    bad += ["log: " + b for b in problems(log) if "AUDIT " not in b and "FAIL " not in b]
    if "DONE %d" % len(cases) not in log:
        seen = [l.split("CASE ", 1)[1] for l in log.splitlines() if "CASE " in l]
        bad.append("the run did not finish (exit %s, after %s)" % (rc, seen[-1] if seen else "nothing"))
    return bad
