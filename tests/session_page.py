# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The page part's key sending and address reading on a hidden Hyprland inside the box (tests/_session.py). The part's
own methods run against the real hyprctl and the real wl-copy and wl-paste, through a stand-in service that asks hyprctl
the way the service does. Checks: the hl.dsp.send_key_state form answers "ok" for an open window and an error for a
window that is gone; and, if Firefox starts in the box with a NEW empty profile in the box's own home and stays under
600 MB, one read of https://example.invalid/page from its address bar. Run as: box.sh FOLDER python3 -I tests/session_page.py.
Not run outside the box: it stops first, and no browser profile of the person's is used or read."""
import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _session as S  # noqa: E402
sys.path.insert(0, str(HERE.parent / "service"))
import page  # noqa: E402

URL = "https://example.invalid/page"
MEMORY_MAX_MB = 600


class Svc:
    """What page.Part calls on the service: hypr() as the service runs hyprctl (stdout, "" when it fails), and locked()."""

    def __init__(self, env):
        self.env = env
        self.calls = []
        self.answers = []

    async def hypr(self, *args):
        p = await asyncio.create_subprocess_exec("hyprctl", "-i", self.env["HYPRLAND_INSTANCE_SIGNATURE"], *args,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                                                 env=self.env, start_new_session=True)
        out, err = await asyncio.wait_for(p.communicate(), 5)
        self.calls.append(args)
        self.answers.append((out.decode(errors="replace").strip(), err.decode(errors="replace").strip(), p.returncode))
        return out.decode(errors="replace")

    def locked(self):
        return False


def clients(env):
    return json.loads(S.hypr(env, "clients", "-j")[1] or "[]")


def wait_window(env, cls, limit=30):
    return L.until(limit, lambda: next((c for c in clients(env) if c.get("class") == cls), None))


def session_memory(pid):
    """The proportional memory (PSS, MB) of the processes of one session: Firefox's processes share one session."""
    total = 0
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as f:
                fields = f.read().rsplit(")", 1)[1].split()
            if int(fields[3]) != pid:            # field 6 of stat: the session id
                continue
            with open(f"/proc/{name}/smaps_rollup") as f:
                for line in f:
                    if line.startswith("Pss:"):
                        total += int(line.split()[1])
        except (OSError, IndexError, ValueError):
            continue
    return total / 1024


def selection():
    p = subprocess.run(["wl-paste", "--primary", "--no-newline", "--type", "text"], capture_output=True,
                       timeout=20, env=os.environ)
    return p.stdout.decode(errors="replace") if p.returncode == 0 else None


async def main():
    env = S.start_desktop()
    os.environ.update(env)
    where = S.guard_running(env)
    S.start_keyboard(env)
    L.check("the test runs on the hidden desktop only: its display and instance are in the box's folder", bool(where),
            {k: where[k] for k in ("WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")})
    svc = Svc(env)
    part = page.Part(svc)

    # 1. the key-sending form answers "ok" for an open window
    S.start_proc(["foot", "--app-id", "pk-probe", "sh", "-c", "sleep 120"], env, "foot.log")
    probe = wait_window(env, "pk-probe", 20)
    L.check("a probe window is open on the hidden desktop", bool(probe), (probe or {}).get("class"))
    window = await part.active()
    sent_down = await part.send_key(window, "", "Home", "down")
    sent_up = await part.send_key(window, "", "Home", "up")
    L.check("send_key_state, in the service's own form, answers ok for an open window (down and up)",
            sent_down and sent_up and svc.answers[-1][0] == "ok", svc.answers[-2:])
    expected = ('hl.dsp.send_key_state({ mods = "", key = "Home", state = "down", '
                f'window = "address:{window["address"]}" }})')
    L.check("the call that was sent is the form page.py builds for this window",
            svc.calls[-2] == ("dispatch", expected), svc.calls[-2:])

    # 2. the same form for a window that is gone: an error, nothing sent elsewhere
    gone_address = window["address"]
    os.killpg(S.STARTED[-1].pid, signal.SIGTERM)
    gone = L.until(15, lambda: not any(c.get("class") == "pk-probe" for c in clients(env)))
    L.check("the probe window has closed", bool(gone), "pk-probe in clients" if not gone else "")
    sent_gone = await part.send_key({"address": gone_address}, "", "Home", "down")
    answer = svc.answers[-1]
    L.check("send_key_state for a window that is gone answers an error (not ok), and nothing counts as sent",
            not sent_gone and answer[0] != "ok", answer)

    # 3. Firefox: a new empty profile in the box's own home, one read of the address bar
    profile = Path(S.BOX_HOME) / "pk-profile"
    profile.mkdir(parents=True, exist_ok=True)          # new and empty; without the folder Firefox shows "Profile Missing"
    ff_env = dict(env, MOZ_ENABLE_WAYLAND="1", HOME=S.BOX_HOME)
    ff = S.start_proc(["firefox", "--no-remote", "--new-instance", "-profile", str(profile), URL], ff_env, "firefox.log")
    peak = 0.0
    deadline = time.monotonic() + 90
    cls_window = None
    while time.monotonic() < deadline:
        peak = max(peak, session_memory(ff.pid))
        cls_window = next((c for c in clients(env) if c.get("class") == "firefox"), None)
        if cls_window or ff.poll() is not None or peak > MEMORY_MAX_MB:
            break
        time.sleep(0.5)
    L.check("Firefox starts in the box with a new empty profile (its window is up)", bool(cls_window),
            {"peak_MB": round(peak, 1), "exit": ff.poll()})
    if not cls_window or peak > MEMORY_MAX_MB:
        print("Firefox part left: it did not start in the box under the memory limit (see firefox.log in the folder)")
        return
    time.sleep(4)                                   # the page's own load (without a network it fails quickly)
    # Firefox's first-run "Welcome to Firefox" dialog takes the keys: setup only, by the box's own typing tool (wtype,
    # its own virtual keyboard), Tab, Return, Tab, Return. Preferences in user.js did not switch it off.
    for key in ("Tab", "Return", "Tab", "Return"):
        subprocess.run(["wtype", "-k", key], env=env, capture_output=True, timeout=10)
        time.sleep(0.7)
    time.sleep(1.0)
    peak = max(peak, session_memory(ff.pid))
    window = await part.active()
    L.check("the active window is Firefox's", bool(window) and window.get("class") == "firefox", (window or {}).get("class"))
    try:
        found = await part.read_address(window)
        after = selection()
        L.check("one read of the address bar gives the page's address, and the selection is put back empty",
                found == URL and after is None, {"found": found, "selection after": after})
    except page.Stop as e:
        L.check("one read of the address bar gives the page's address", False,
                {"stopped": e.why, "selection after": selection(), "keys": [a[0][:60] for a in svc.answers[-4:]]})
    L.check(f"Firefox stays under {MEMORY_MAX_MB} MB through the read (proportional memory, the samples' peak)",
            peak <= MEMORY_MAX_MB, round(peak, 1))
    print(f"observed: Firefox peak proportional memory {round(peak, 1)} MB")


try:
    asyncio.run(main())
except S.Stop as e:
    print(f"STOP: {e}")
    sys.exit(1)
finally:
    S.close_all()
L.finish()
