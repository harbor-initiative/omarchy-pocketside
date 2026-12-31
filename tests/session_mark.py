#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop part's reload check, the shortcut's command path and the folder a crash leaves, in the hidden Hyprland
(run inside tools/hidden-hyprland/box.sh; one mode per run, as one Hyprland runs per process):
  require  Omarchy's loader loads the rules file (its way). The reload check passes after placing; a rules file that is
           gone gives the sentence by hand; a socket folder a crash left (the newest) is passed over for the live one.
  dofile   the person's own line dofile(...) loads the rules file, with no toggles loader: the check passes at the start
           and after a reload.
  home     Hyprland runs with a home folder that has a space, a quote and a dollar sign: the shortcut J runs its command.
Each mode prints what `hyprctl eval` answered for the check and for the old check (package.loaded) beside it, so that
a reader sees what each way gives. Key chords do not reach binds in this box (see session_keys), so a shortcut's
function is called through PK_BINDS, which runs the same command through Hyprland's exec."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "setup"))
import _lib as L  # noqa: E402
import _desk as D  # noqa: E402
import desktop  # noqa: E402

S = D.S
OLD_CHECK = 'assert(package.loaded["pocketside"])'           # the check before this round
ODD_HOME = Path("/tmp/pk home 'q\" $x")                       # Hyprland's HOME in the home mode: the box's own /tmp
MARKER = "pk-marker.txt"                                      # written by the stand-in command, in the box's home


def show(env, label, code):
    """Prints what hyprctl eval answers for one line of Lua: its exit code and its answer."""
    code_, out, err = S.hypr(env, "eval", code)
    answer = (out + err).strip()
    print(f"  eval {label}: exit {code_}, answer {answer!r}", flush=True)
    return code_, answer


def mark_ok(env):
    """The check as the desktop part makes it: the mark, and eval's answer ok with exit 0."""
    code_, answer = show(env, "the rules file's mark", f"assert({desktop.RULES_MARK})")
    return code_ == 0 and answer == "ok"


def start_box(config, as_home=None):
    """The hidden Hyprland with `config`. `as_home`, when given, is the HOME its process sees; the test keeps its own."""
    saved = os.environ["HOME"]
    if as_home is not None:
        os.environ["HOME"] = str(as_home)
    try:
        env = S.start_desktop(config=config, limit=40)
    finally:
        os.environ["HOME"] = saved
    os.environ.update({k: env[k] for k in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")})
    S.wait_for(lambda: S.hypr(env, "monitors")[0] == 0, 20)
    return env


def stale_folder(name):
    """A Hyprland folder with a socket file that nobody listens on, made the newest: what a crash leaves behind."""
    folder = S.RUN / "hypr" / name
    folder.mkdir(parents=True, exist_ok=True)
    raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    raw.bind(str(folder / ".socket.sock"))
    raw.close()
    now = time.time()
    os.utime(folder, (now, now))
    return name


def require_mode():
    env = D.start_stock(1, "")
    print("started: Omarchy's stock configuration, which loads the toggles folder with require", flush=True)
    show(env, "with no rules file yet", f"assert({desktop.RULES_MARK})")
    live = env["HYPRLAND_INSTANCE_SIGNATURE"]
    stale = stale_folder("crashed")
    crashed = subprocess.run(["hyprctl", "-i", stale, "version"], capture_output=True, text=True, timeout=10)
    print(f"  hyprctl -i {stale} version (the socket a crash left): exit {crashed.returncode}", flush=True)
    L.check("a socket a crash left, the newest folder, is passed over: the instance is the live Hyprland",
            desktop.keys.instance() == live, (desktop.keys.instance(), live))

    D.write_switches(True, False)
    said = D.place_desktop([])
    L.check("placing the rules and reloading: the check passes and no sentence is given", said == [], said)
    L.check("the check passes after Omarchy's loader (require) loaded the file", mark_ok(env))
    show(env, "the old check after require (package.loaded)", OLD_CHECK)

    rules = desktop.rules_path()
    rules.unlink()
    D.reload(env)
    said = []
    desktop.hyprland(said.append, False)
    L.check("a rules file that is gone: the check fails, and one sentence gives the dofile line by hand",
            said == [desktop.BY_HAND.format(desktop.lua(str(rules)))], said)
    said = D.place_desktop([])
    L.check("the rules file back and reloaded: no sentence, and the check passes again",
            said == [] and mark_ok(env), said)


def dofile_mode():
    S.guard_start()
    D.LOCK = D.take_heavy_lock()
    D.prepare_home(1, "")
    rules = desktop.rules_path()
    rules.parent.mkdir(parents=True, exist_ok=True)
    D.write_switches(True, False)
    rules.write_text(desktop.rules_file(True, set(), desktop.TEXT, list(desktop.COMMANDS)))   # the file before the start
    cfg = D.home() / ".config" / "hypr" / "hyprland.lua"
    lines = cfg.read_text().splitlines(keepends=True)
    if not any("default.hypr.toggles" in line for line in lines):
        raise S.Stop("the stock configuration has no toggles line to replace")
    cfg.write_text("".join(f"dofile({desktop.lua(str(rules))})\n" if "default.hypr.toggles" in line else line
                           for line in lines))
    env = start_box(cfg)
    print("started: the person's line dofile(...) loads the rules file; the toggles loader is not run", flush=True)
    show(env, "the old check at the start (package.loaded)", OLD_CHECK)
    said = D.place_desktop([])
    L.check("the dofile line loads the rules file: the placement's check passes and no sentence is given",
            said == [], said)
    L.check("the check passes at the start (dofile)", mark_ok(env))
    said = []
    desktop.hyprland(said.append, True)
    L.check("after a reload the dofile line runs again: the check passes and no sentence is given",
            said == [] and mark_ok(env), said)


def home_mode():
    S.guard_start()
    D.LOCK = D.take_heavy_lock()
    D.prepare_home(1, "")
    D.write_switches(True, False)
    bin_dir = ODD_HOME / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    (ODD_HOME / ".local" / "state").symlink_to(D.home() / ".local" / "state")
    (ODD_HOME / ".config").symlink_to(D.home() / ".config")
    script = bin_dir / "pocketside"
    script.write_text(f'#!/bin/sh\necho "$*" >> {D.home() / MARKER}\n')
    script.chmod(0o755)
    env = start_box(D.home() / ".config" / "hypr" / "hyprland.lua", as_home=ODD_HOME)
    print(f"started: Hyprland's HOME is {str(ODD_HOME)!r}; the box's own home is behind links from it", flush=True)
    said = D.place_desktop([])
    L.check("placing the shortcuts with that HOME: the check passes and no sentence is given", said == [] and mark_ok(env),
            said)
    marker = D.home() / MARKER
    for key, want in (("SUPER + CTRL + J", "page"), ("SUPER + CTRL + code:19", "screen toggle")):
        marker.unlink(missing_ok=True)
        ok, text = D.eval_lua(env, f'PK_BINDS["{key}"]()')
        ran = S.wait_for(marker.exists, 5)
        got = marker.read_text().strip() if ran else "no marker"
        L.check(f"{key}: its function runs, and the command in {str(ODD_HOME)!r} runs with {want!r}",
                ok and got == want, (text, got))


MODES = {"require": require_mode, "dofile": dofile_mode, "home": home_mode}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in MODES:
        print("usage: session_mark.py require|dofile|home", file=sys.stderr)
        sys.exit(2)
    try:
        MODES[mode]()
    except S.Stop as stop:
        print(f"not run  {stop}", flush=True)
        sys.exit(2)
    finally:
        D.stop()
    L.finish()
