# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window's calls against a real Hyprland (0.57, Lua configuration), nested in a headless sway in a folder of its
own: the calls that the service makes are answered "ok", the window floats where they put it with the rounding they
set, the old words are refused, and a second monitor is seen with the fields the placing reads. Skipped with a line
when Hyprland and sway are not both installed. Only the processes this test starts are stopped."""
import contextlib
import glob
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import placing  # noqa: E402

if not (shutil.which("Hyprland") and shutil.which("sway") and shutil.which("foot")):
    print("skipped: Hyprland, sway and foot are not all installed on this computer")
    sys.exit(0)
if not glob.glob("/dev/dri/renderD*"):
    print("skipped: this box has no graphics render node (Hyprland cannot start without one)")
    sys.exit(0)

# short on purpose: Hyprland's socket path (folder, instance name, socket) must stay under 108 bytes
RUN = Path(tempfile.mkdtemp(prefix="pk-", dir="/tmp"))
RUN.chmod(0o700)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("WAYLAND_", "DISPLAY", "HYPRLAND_", "SWAYSOCK"))}
# the outer compositor renders on the graphics chip: Hyprland needs the dmabuf buffers that only that renderer offers
RENDER = sorted(glob.glob("/dev/dri/renderD*"))[0]
ENV.update(XDG_RUNTIME_DIR=str(RUN), WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", WLR_RENDERER="gles2",
           WLR_RENDER_DRM_DEVICE=RENDER, HYPRLAND_NO_CRASHREPORTER="1", HYPRLAND_NO_SD_VARS="1",
           HYPRLAND_NO_SD_NOTIFY="1")
ENV.pop("DBUS_SESSION_BUS_ADDRESS", None)
STARTED = []                      # the processes this test starts, stopped in the end
SIG = {}


def start(args, env=ENV, **kw):
    proc = subprocess.Popen(args, env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                            stdout=open(RUN / f"{Path(args[0]).name}.log", "ab"), stderr=subprocess.STDOUT, **kw)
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


def hypr(*args):
    """hyprctl of the nested Hyprland: what it printed, on either stream."""
    env = dict(ENV, HYPRLAND_INSTANCE_SIGNATURE=SIG["hypr"])
    done = subprocess.run(["hyprctl", *args], env=env, capture_output=True, text=True, timeout=20)
    return (done.stdout + done.stderr).strip()


def hypr_json(*args):
    return json.loads(hypr(*args, "-j") or "[]")


try:
    (RUN / "sway.conf").write_text("xwayland disable\noutput HEADLESS-1 resolution 1440x960\ndefault_border none\n")
    start(["sway", "-c", str(RUN / "sway.conf")])
    outer = wait_for(lambda: next(iter(sockets(r"wayland-\d+")), None))
    L.check("sway runs headless and has its display", bool(outer), str(sorted(os.listdir(RUN))))
    if not outer:
        raise SystemExit(1)
    bumped = RUN / "bumped"
    start([sys.executable, "-I", str(HERE / "_fake" / "wayland_bump.py"), str(RUN / outer), str(bumped)])
    wait_for(bumped.exists)
    (RUN / "hypr.lua").write_text(
        'hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })\n'
        "hl.config({ misc = { disable_hyprland_logo = true, disable_splash_rendering = true },\n"
        "  animations = { enabled = false }, ecosystem = { no_update_news = true, no_donation_nag = true } })\n")
    start(["Hyprland", "--config", str(RUN / "hypr.lua")], env=dict(ENV, WAYLAND_DISPLAY="bumped"))
    sig = wait_for(lambda: next((n for n in os.listdir(RUN / "hypr") if (RUN / "hypr" / n / ".socket.sock").exists()),
                                None) if (RUN / "hypr").exists() else None)
    SIG["hypr"] = sig or ""
    version = wait_for(lambda: "Hyprland" in hypr("version") and hypr("version"), 15) if sig else None
    listing = {}
    for n in (os.listdir(RUN / "hypr") if (RUN / "hypr").exists() else []):
        log_text = (RUN / "hypr" / n / "hyprland.log").read_text(errors="replace") if (RUN / "hypr" / n / "hyprland.log").exists() else ""
        listing[n[:12]] = [x for x in os.listdir(RUN / "hypr" / n)] + [log_text[-500:]]
    L.check("Hyprland runs nested in sway and answers hyprctl", bool(version), (version or "")[:80] or str(listing))
    if not sig:
        raise SystemExit(1)
    inner = wait_for(lambda: next((n for n in sockets(r"wayland-\d+") if n != outer), None))
    client_env = dict(ENV, WAYLAND_DISPLAY=inner)
    hypr("output", "create", "headless")
    wait_for(lambda: len(hypr_json("monitors")) >= 2, 10)
    mons = hypr_json("monitors")
    L.check("a second monitor exists (a headless output made by Hyprland)", len(mons) == 2, [m["name"] for m in mons])

    start(["foot", "--app-id", "pocketside", "sh", "-c", "sleep 120"], env=client_env)
    win = wait_for(lambda: next((c for c in hypr_json("clients") if c.get("class") == "pocketside"), None))
    L.check("a window of class pocketside is open", bool(win), str(win)[:120])
    if not win:
        raise SystemExit(1)

    mon = next(m for m in mons if m["focused"])
    box = placing.window_box(mon, 1080, 2340, 108, "auto", 1344)
    calls = placing.lua_calls(box, "pocketside")
    answers = {}
    answers["float"] = hypr("dispatch", f'hl.dsp.window.float({{ action = "on", window = "class:^pocketside$" }})')
    for verb in ("resize", "move", "rounding"):
        answers[verb] = hypr("dispatch", calls[verb])
    L.check("the four calls the service makes are answered ok", all(a == "ok" for a in answers.values()), answers)
    time.sleep(0.5)
    got = next(c for c in hypr_json("clients") if c.get("class") == "pocketside")
    L.check("the window floats where the calls put it", got["floating"] is True
            and got["at"] == [box["x"], box["y"]] and got["size"] == [box["w"], box["h"]],
            f"at {got['at']} size {got['size']} wanted at {[box['x'], box['y']]} size {[box['w'], box['h']]}")
    rounding = hypr("getprop", "class:^pocketside$", "rounding")
    L.check("the rounding is set in whole pixels", rounding == str(box["rounding"]), rounding)

    old = hypr("dispatch", "resizewindowpixel exact 414 896,class:^pocketside$")
    L.check("the old words are refused", old.startswith("error"), old[:80])

    # the cost of one look: the two questions the watch asks, as CPU of the hyprctl children (the service's own
    # spawning is not in this figure)
    def cpu():
        own = resource.getrusage(resource.RUSAGE_CHILDREN)
        return own.ru_utime + own.ru_stime
    before = cpu()
    for _ in range(20):
        hypr("monitors", "-j")
        hypr("clients", "-j")
    per_look = (cpu() - before) / 20
    L.check("one look (two Hyprland questions) measured in the real session", per_look > 0,
            f"{per_look * 1000:.1f} ms CPU per look, {per_look / 5 * 100:.2f} % of a core at one look every 5 s")

    moved = hypr("dispatch", 'hl.dsp.window.move({ x = 1600, y = 40, window = "class:^pocketside$" })')
    time.sleep(0.5)
    now = next(c for c in hypr_json("clients") if c.get("class") == "pocketside")
    other = next(m for m in hypr_json("monitors") if m["id"] != mon["id"])
    L.check("moved onto the second monitor: the window is on that monitor by its place (the monitor field may lag)",
            moved == "ok" and placing.monitor_of(hypr_json("monitors"), now)["id"] == other["id"],
            f"field {now['monitor']} at {now['at']}; by place {placing.monitor_of(hypr_json('monitors'), now)['name']}")
finally:
    for proc in STARTED:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
    for proc in STARTED:
        with contextlib.suppress(Exception):
            proc.wait(5)
    shutil.rmtree(RUN, ignore_errors=True)
L.finish()
