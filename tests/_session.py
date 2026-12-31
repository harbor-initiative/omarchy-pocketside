# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A hidden desktop for the session tests, run inside the box of tools/hidden-hyprland (box.sh): a headless sway, and
Hyprland nested in it, in a folder of their own. box.sh unsets the display and instance variables, gives an empty
runtime folder and an empty home (HOME=/tmp/home): the person's session sockets, clipboard, windows and browser profiles
are not in the box. guard_start() stops the test before it starts anything when that is not so; guard_running() stops it
when the variables do not point at the hidden desktop. Usage in a test: start_desktop(), then os.environ.update(env)."""
import contextlib
import glob
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUMP = HERE / "_fake" / "wayland_bump.py"
BOX_HOME = "/tmp/home"
STARTED = []
RUN = None


class Stop(Exception):
    """The test cannot run here, or the desktop it would use is not the hidden one: nothing else is touched."""


def guard_start():
    """Before anything else: started by box.sh, in the box's home (or a folder under the box's own /tmp, which the box
    keeps to itself: a test of a home with odd characters in its name), and no display or instance variable from
    outside."""
    if not os.environ.get("HIDDEN"):
        raise Stop("not inside tools/hidden-hyprland/box.sh (HIDDEN is not set)")
    home = os.environ.get("HOME", "")
    if home != BOX_HOME and not home.startswith("/tmp/"):
        raise Stop(f"HOME is not the box's own home ({BOX_HOME}) or a folder under the box's /tmp")
    for name in ("WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
        if os.environ.get(name):
            raise Stop(f"{name} is set, so it could point at a desktop that is not the hidden one")


def guard_running(env):
    """After the start: the display and the instance are the hidden desktop's, and both sockets are in the box's folder."""
    run = Path(env["XDG_RUNTIME_DIR"])
    sock = run / env["WAYLAND_DISPLAY"]
    inst = run / "hypr" / env["HYPRLAND_INSTANCE_SIGNATURE"] / ".socket.sock"
    if not (sock.is_socket() and inst.exists()):
        raise Stop("the display or the instance of the hidden desktop is missing")
    if not sock.resolve().is_relative_to(run) or not inst.resolve().is_relative_to(run):
        raise Stop("the display or the instance is outside the hidden desktop's folder")
    return {"WAYLAND_DISPLAY": env["WAYLAND_DISPLAY"], "HYPRLAND_INSTANCE_SIGNATURE": env["HYPRLAND_INSTANCE_SIGNATURE"],
            "XDG_RUNTIME_DIR": str(run)}


def start_keyboard(env):
    """A virtual keyboard on the hidden Hyprland: the box's own keyboard helper, from the folder that box.sh names in
    HIDDEN. Without a keyboard Hyprland answers send_key_state with "no keyboard"."""
    tools = os.environ.get("HIDDEN", "")
    helper = Path(tools) / "keyboard.py"
    if not helper.is_file():
        raise Stop("the box's keyboard helper is not there (HIDDEN does not name the tools folder)")
    start_proc([sys.executable, "-I", str(helper), str(RUN / env["WAYLAND_DISPLAY"])], env, "keyboard.log")
    if not wait_for(lambda: "keyboard there" in (RUN / "keyboard.log").read_text(errors="replace"), 15):
        raise Stop("the virtual keyboard did not appear (see keyboard.log in the test's folder)")


def start_proc(args, env, log_name):
    proc = subprocess.Popen(args, env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                            stdout=open(RUN / log_name, "ab"), stderr=subprocess.STDOUT)
    STARTED.append(proc)
    return proc


def wait_for(pred, limit=30):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if (found := pred()):
            return found
        time.sleep(0.1)
    return None


def sockets(prefix):
    return sorted(n for n in os.listdir(RUN) if re.fullmatch(prefix, n) and (RUN / n).is_socket())


def start_desktop(config=None, limit=30):
    """Starts sway, the go-between and Hyprland. Returns the environment of the hidden desktop's clients. `config` is
    the Hyprland configuration file to start with; without it a minimal one is written into the run folder. `limit`
    is the seconds Hyprland may take to create its socket."""
    global RUN
    guard_start()
    render = sorted(glob.glob("/dev/dri/renderD*"))
    if not render:
        raise Stop("this box has no graphics render node, so Hyprland cannot start")
    RUN = Path(tempfile.mkdtemp(prefix="pk-", dir="/tmp"))      # short: Hyprland's socket path must stay short
    RUN.chmod(0o700)
    base = {k: v for k, v in os.environ.items() if not k.startswith(("WAYLAND_", "DISPLAY", "HYPRLAND_", "SWAYSOCK"))}
    base.update(XDG_RUNTIME_DIR=str(RUN), WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", WLR_RENDERER="gles2",
                WLR_RENDER_DRM_DEVICE=render[0], HYPRLAND_NO_CRASHREPORTER="1", HYPRLAND_NO_SD_VARS="1",
                HYPRLAND_NO_SD_NOTIFY="1")
    base.pop("DBUS_SESSION_BUS_ADDRESS", None)
    (RUN / "sway.conf").write_text("xwayland disable\noutput HEADLESS-1 resolution 1440x960\ndefault_border none\n")
    start_proc(["sway", "-c", str(RUN / "sway.conf")], base, "sway.log")
    outer = wait_for(lambda: next(iter(sockets(r"wayland-\d+")), None))
    if not outer:
        raise Stop("sway did not start in the box (see sway.log in the test's folder)")
    bumped = RUN / "bumped"
    start_proc([sys.executable, "-I", str(BUMP), str(RUN / outer), str(bumped)], base, "bump.log")
    wait_for(bumped.exists)
    if config is None:
        config = RUN / "hypr.lua"
        config.write_text(
            'hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })\n'
            "hl.config({ misc = { disable_hyprland_logo = true, disable_splash_rendering = true },\n"
            "  animations = { enabled = false }, ecosystem = { no_update_news = true, no_donation_nag = true } })\n")
    start_proc(["Hyprland", "--config", str(config)], dict(base, WAYLAND_DISPLAY="bumped"), "hypr.log")
    sig = wait_for(lambda: next((n for n in os.listdir(RUN / "hypr") if (RUN / "hypr" / n / ".socket.sock").exists()),
                                None) if (RUN / "hypr").exists() else None, limit)
    if not sig:
        raise Stop("Hyprland did not start in the box (see hypr.log in the test's folder)")
    inner = wait_for(lambda: next((n for n in sockets(r"wayland-\d+") if n != outer), None))
    if not inner:
        raise Stop("the hidden Hyprland has no display socket")
    env = dict(base, WAYLAND_DISPLAY=inner, HYPRLAND_INSTANCE_SIGNATURE=sig)
    guard_running(env)
    return env


def hypr(env, *args):
    """hyprctl of the hidden Hyprland, as the service calls it: (return code, stdout, stderr)."""
    done = subprocess.run(["hyprctl", "-i", env["HYPRLAND_INSTANCE_SIGNATURE"], *args], env=env,
                          capture_output=True, text=True, timeout=20)
    return done.returncode, done.stdout, done.stderr


def close_all():
    for proc in STARTED:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
    for proc in STARTED:
        with contextlib.suppress(Exception):
            proc.wait(5)
    if RUN:
        shutil.rmtree(RUN, ignore_errors=True)
