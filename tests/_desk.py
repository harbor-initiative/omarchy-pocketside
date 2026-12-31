# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the desktop's session tests, inside the box of tools/hidden-hyprland (box.sh): a hidden Hyprland that runs
Omarchy's own stock configuration, in the box's home, with the person's own binds (if a test gives any) before it. A
test's Lua wrapper (pkwrap.lua) remembers the function of each bind, so that a test can call it through `hyprctl eval`;
no key press reaches a bind here (see the report of the session tests)."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "setup"))
import _session as S  # noqa: E402  (the box's helpers: sway, the go-between, Hyprland, a virtual keyboard)

LOCK = None
STOCK = Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy") / "config" / "hypr"
WRAP = """-- test only: remembers the function of each bind, so a test can call it through hyprctl eval
PK_BINDS = {}
local real_bind = hl.bind
hl.bind = function(keys, press, options)
  PK_BINDS[keys] = press
  return real_bind(keys, press, options)
end
"""


def home():
    return Path(os.environ["HOME"])


def set_scale(scale):
    """The monitor's scale, as the box's monitors file says it (read at the next reload)."""
    (home() / ".config" / "hypr" / "monitors.lua").write_text(
        f'hl.monitor({{ output = "", mode = "preferred", position = "auto", scale = {scale} }})\n')


def prepare_home(scale=1, bindings=""):
    """Omarchy's stock Hyprland configuration in the box's home, with the test's wrapper before the toggles folder (the
    desktop part's file is loaded from there, after the person's own settings, as it is at home)."""
    cfg = home() / ".config" / "hypr"
    cfg.mkdir(parents=True, exist_ok=True)
    (home() / ".local" / "state" / "omarchy" / "toggles" / "hypr").mkdir(parents=True, exist_ok=True)
    (home() / ".local" / "state" / "default" / "hypr").mkdir(parents=True, exist_ok=True)
    stock = (STOCK / "hyprland.lua").read_text().splitlines(keepends=True)
    cut = next(i for i, line in enumerate(stock) if "default.hypr.toggles" in line)
    (cfg / "hyprland.lua").write_text("".join(stock[:cut]) + 'require("hypr.pkwrap")\n' + "".join(stock[cut:]))
    (cfg / "pkwrap.lua").write_text(WRAP)
    set_scale(scale)
    (cfg / "bindings.lua").write_text(bindings)
    for name in ("input", "looknfeel", "autostart"):
        (cfg / f"{name}.lua").write_text("-- test: nothing of the person's\n")
    (home() / ".local" / "state" / "default" / "hypr" / "autostart.lua").write_text("return {}\n")


def take_heavy_lock():
    """One heavy run at a time: a lock on /tmp/pk-heavy.lock, held until the process ends. Inside the box /tmp is the
    box's own folder, so the lock keeps one box's runs apart, not the runs of two boxes."""
    import fcntl
    handle = open("/tmp/pk-heavy.lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise S.Stop("another heavy run holds /tmp/pk-heavy.lock")
    return handle


def start_stock(scale=1, bindings=""):
    """Sway, the go-between, then Hyprland with the stock configuration. Returns the environment of its clients. The
    same start as _session.start_desktop, with Omarchy's configuration in place of the minimal one."""
    S.guard_start()                               # before the heavy lock and before anything is written into the home
    global LOCK
    LOCK = take_heavy_lock()
    prepare_home(scale, bindings)
    env = S.start_desktop(config=home() / ".config" / "hypr" / "hyprland.lua", limit=40)
    os.environ.update({k: env[k] for k in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")})
    S.wait_for(lambda: S.hypr(env, "monitors")[0] == 0, 20)
    return env


def reload(env):
    return S.hypr(env, "reload")[0] == 0


def eval_lua(env, code):
    """hyprctl eval of a line of Lua in the hidden Hyprland: (True when it answers ok, the answer)."""
    code_, out, err = S.hypr(env, "eval", code)
    return code_ == 0 and out.strip() == "ok", (out + err).strip()


def close_window(env, address):
    """Closes one window, by its address, through Hyprland's Lua dispatch (the old dispatch words are refused)."""
    return eval_lua(env, f'hl.dispatch(hl.dsp.window.close({{ window = "address:{address}" }}))')[0]


def focus_monitor(env, name):
    """Gives the keys and the new windows to one monitor, by its name."""
    return eval_lua(env, f'hl.dispatch(hl.dsp.focus({{ monitor = "{name}" }}))')[0]


def as_json(env, *args):
    code, out, _ = S.hypr(env, "-j", *args)
    return json.loads(out) if code == 0 and out.strip() else []


def clients(env):
    return as_json(env, "clients")


def binds(env):
    return as_json(env, "binds")


def monitors(env):
    return as_json(env, "monitors")


def active(env):
    """The window that has the keyboard (its class, title, address), or {} when none has it."""
    found = as_json(env, "activewindow")
    return found if isinstance(found, dict) else {}


def client(env, cls, title=None):
    """The newest client of that class (and that title, when given), or None."""
    found = [c for c in clients(env) if c.get("class") == cls and (title is None or c.get("title") == title)]
    return max(found, key=lambda c: c.get("focusHistoryID", 0)) if found else None


def wait_client(env, cls, title=None, limit=10, not_addresses=()):
    return S.wait_for(lambda: next((c for c in clients(env) if c.get("class") == cls
                                    and (title is None or c.get("title") == title)
                                    and c.get("address") not in not_addresses), None), limit)


def open_window(env, app_id, title, command):
    """A foot window of that class and title, running a shell command. Its output is the command's own."""
    return S.start_proc(["foot", "--app-id", app_id, "--title", title, "sh", "-c", command], env,
                        f"foot-{app_id}-{len(S.STARTED)}.log")


def type_text(env, text):
    subprocess.run(["wtype", text], env=env, capture_output=True, timeout=20)


def type_while(env, text, seconds):
    """Types the text again and again for a while, in a thread, while the caller does something else."""
    def run():
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            type_text(env, text)
            time.sleep(0.05)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def read_text(path):
    return Path(path).read_text(errors="replace") if Path(path).exists() else ""


def write_switches(keys, dock):
    """The person's switches, as the settings file of the desktop part says them."""
    folder = home() / ".config" / "pocketside"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "settings.json").write_text(json.dumps({"v": 1, "on": {"keys": keys, "dock": dock}}))


def place_desktop(said):
    """The desktop part's place(), with the real record, in this box's home. The sentences go to `said`."""
    import desktop
    import placed
    desktop.place(placed.Record(), said.append)
    return said


def stop():
    S.close_all()
