#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping internet: while a child connects, while the helper is being armed, while on the hotspot, and while the
automatic watcher waits. The child ends within 5 s and restores the previous network in its finally; no timer,
child or arm process is left; a working hotspot connection is not hung up; nothing starts again after stop; and
switching the option off writes the setting, asks systemd to restart and says so in the log."""
import asyncio
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="option-internet-stop-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(WORK / sub)
os.environ["PATH"] = f"{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}"
sys.path.insert(0, str(L.SERVICE))
import common  # noqa: E402

SRC = L.SRC / "options" / "internet"
loader = importlib.machinery.SourceFileLoader("option_internet_stop_unit", str(SRC / "__init__.py"))
spec = importlib.util.spec_from_loader("option_internet_stop_unit", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["option_internet_stop_unit"] = mod
spec.loader.exec_module(mod)
MOD = Path(tempfile.mkdtemp(prefix="option-internet-stop-mod-", dir=WORK))


class Link:
    tailscale_off = False
    can = {"bridge": frozenset(), "app": frozenset()}


class Svc:
    def __init__(self):
        self.link = Link()
        self.tasks = set()
        self.published = 0
        self.notifications = []
        self.rows = []
        self.net = {"state": "offline", "manager": "offline", "check": "none", "radio": "enabled",
                    "wifi_dev": "wlan0"}
        self.no_internet = False
        self.nmcli = []
        self.lock = False

    def part(self, name):
        return None

    def option(self, name):
        return name == "internet"

    def setting(self, key):
        return None

    def locked(self):
        return self.lock

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    def publish(self):
        self.published += 1


CHILD = r'''#!/usr/bin/python3 -I
import json, signal, sys, time
from pathlib import Path
base = Path(__file__).resolve().parent
def note(event):
    with (base / "child.log").open("a") as f:
        f.write(json.dumps({"event": event, "argv": sys.argv[1:]}) + "\n")
def term(*_):
    note("term")
    (base / "restored").write_text("yes\n")
    sys.exit(1)
signal.signal(signal.SIGTERM, term)
note("start")
while True:
    time.sleep(0.02)
'''
ARM = r'''#!/usr/bin/python3 -I
import signal, sys, time
from pathlib import Path
base = Path(__file__).resolve().parent
with (base / "arm.log").open("a") as f:
    f.write("arm\n")
def term(*_):
    with (base / "arm.log").open("a") as f:
        f.write("term\n")
    (base / "arm_restored").write_text("yes\n")
    sys.exit(1)
signal.signal(signal.SIGTERM, term)
while True:
    time.sleep(0.02)
'''


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def case(name, arm_sleep=False, **kw):
    d = Path(tempfile.mkdtemp(prefix=name + "-", dir=MOD))
    root = d / "root"
    root.mkdir()
    for dest in mod.ROOT_FILES:
        p = root / dest.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n")
    (d / "child").write_text(CHILD)
    (d / "child").chmod(0o755)
    (d / "arm").write_text(ARM if arm_sleep else "#!/usr/bin/python3 -I\nimport sys\nsys.exit(0)\n")
    (d / "arm").chmod(0o755)
    svc = Svc()
    for k, v in kw.items():
        setattr(svc, k, v)
    mod.ROOT = root
    mod.MEMORY = d / "internet.json"
    mod.RUN_DIR = d / "run"
    mod.SESSION = mod.RUN_DIR / "session.json"
    mod.CHILD = d / "child"
    mod.ARM_ARGV = [sys.executable, "-I", str(d / "arm")]
    mod.NET_COUNTERS = d / "sysnet"
    mod.OFFLINE_FOR = 0.05
    mod.DEAD_FOR = 0.05
    mod.RADIO_ASK = 0.03
    mod.BACKOFF = (0.2, 0.4, 0.8, 1.6)
    mod.RETURN_AFTER = (0.2, 0.4, 0.8, 1.6)
    mod.ARM_EVERY = 1000
    mod.TICK_IDLE = 0.02
    mod.TICK_WORK = 0.02
    mod.TICK_DEAD = 0.02
    mod.TICK_HOTSPOT = 0.02
    mod.ARM_LIMIT = 20

    async def notify(title, body="", **more):
        svc.notifications.append(title)

    async def nmcli(*args, t=8):
        svc.nmcli.append(list(args))
        return ""

    async def active_rows():
        rows = svc.rows() if callable(svc.rows) else svc.rows
        return [list(r) for r in rows]

    async def net_state():
        return dict(svc.net)

    async def visible(rescan="no"):
        return dict(kw.get("seen", {}))

    async def known_wifi():
        return dict(kw.get("known", {}))

    async def no_internet():
        return svc.no_internet

    mod.notify = notify
    mod.nmcli = nmcli
    mod.active_rows = active_rows
    mod.net_state = net_state
    mod.visible = visible
    mod.known_wifi = known_wifi
    mod.no_internet = no_internet
    common.EVENTS.unlink(missing_ok=True)
    return svc, mod.Option(svc), d


async def wait_for(cond, limit=3.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        v = cond()
        if v:
            return v
        await asyncio.sleep(0.01)
    return cond()


def child_events(d):
    try:
        return [json.loads(x) for x in (d / "child.log").read_text().splitlines() if x]
    except OSError:
        return []


failed = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        failed.append(what)


async def run_all():
    # 1. service stopped while a child connects: ends within 5 s, restores in its finally, nothing after stop
    svc, opt, d = case("stopped")
    opt.command(["internet", "phone"], None)
    await wait_for(lambda: any(e["event"] == "start" for e in child_events(d)), 2)
    proc = opt.child
    pub_before = svc.published
    log_before = common.EVENTS.read_text() if common.EVENTS.exists() else ""
    started = time.monotonic()
    await opt.stop()
    took = time.monotonic() - started
    check("service stopped while a child connects: stop ends within 5 s",
          took < 5.0 and proc is not None and proc.returncode is not None and not alive(proc.pid), (round(took, 2), proc))
    check("break: the child is terminated so it restores the network in its finally",
          (d / "restored").exists() and any(e["event"] == "term" for e in child_events(d)), child_events(d))
    await asyncio.sleep(0.15)
    check("break: after stop no switch restarts and nothing is published, notified or logged",
          len([e for e in child_events(d) if e["event"] == "start"]) == 1 and svc.published == pub_before
          and not svc.notifications
          and (common.EVENTS.read_text() if common.EVENTS.exists() else "") == log_before,
          (child_events(d), svc.published, pub_before))
    check("break: no timer or task is left after stop",
          opt.watch_task is None and (opt.work_task is None or opt.work_task.done()), (opt.watch_task, opt.work_task))

    # 2. stopped while the helper is being armed: arm child gone, no connect child started
    svc, opt, d = case("arming", arm_sleep=True)
    opt.command(["internet", "phone"], None)
    await wait_for(lambda: (d / "arm.log").exists(), 2)
    arm = opt.arm_proc
    started = time.monotonic()
    await opt.stop()
    took = time.monotonic() - started
    check("break: stopped while arming: the arm child is gone within 5 s and no connect child starts",
          took < 5.0 and arm is not None and arm.returncode is not None and not alive(arm.pid)
          and (d / "arm_restored").exists() and not child_events(d),
          (round(took, 2), arm, child_events(d)))

    # 2b. stop with both an arm process and a child that ignore SIGTERM stays within 5 s
    svc, opt, d = case("overlap")
    sleeper = d / "ignore.sh"
    sleeper.write_text("#!/usr/bin/python3 -I\nimport signal, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                       "open(sys.argv[1], 'w').write('1')\nwhile True: time.sleep(0.1)\n")
    sleeper.chmod(0o755)
    opt.arm_proc = await asyncio.create_subprocess_exec(sys.executable, "-I", str(sleeper), str(d / "ready.arm"),
                                                        stdin=asyncio.subprocess.DEVNULL,
                                                        stdout=asyncio.subprocess.DEVNULL,
                                                        stderr=asyncio.subprocess.DEVNULL)
    opt.child = await asyncio.create_subprocess_exec(sys.executable, "-I", str(sleeper), str(d / "ready.child"),
                                                     stdin=asyncio.subprocess.DEVNULL,
                                                     stdout=asyncio.subprocess.DEVNULL,
                                                     stderr=asyncio.subprocess.DEVNULL)
    procs = [opt.arm_proc, opt.child]
    await wait_for(lambda: (d / "ready.arm").exists() and (d / "ready.child").exists(), 2)
    started = time.monotonic()
    await opt.stop()
    took = time.monotonic() - started
    check("break: stop with both an arm and a child process stays within 5 s and leaves neither",
          took < 5.0 and all(p.returncode is not None and not alive(p.pid) for p in procs),
          (round(took, 2), [(p.pid, p.returncode) for p in procs]))

    # 3. stopped while on the hotspot: the working connection is not hung up, no child/arm/timer left
    svc, opt, d = case("hotspot", rows=[("pocketside-hotspot", "802-11-wireless", "wlan0")])
    svc.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled",
               "wifi_dev": "wlan0"}
    mod.MEMORY.write_text(json.dumps({"month": time.strftime("%Y-%m"), "bytes": 500,
                                      "key": "ab" * 32, "bt": "AA:BB:CC:DD:EE:01"}))
    opt = mod.Option(svc)
    opt.meter.bytes = 700
    opt.start()
    await wait_for(lambda: opt.state()["internet"]["now"] == "phone", 2)
    pub_before = svc.published
    started = time.monotonic()
    await opt.stop()
    took = time.monotonic() - started
    down = [c for c in svc.nmcli if "down" in c]
    await asyncio.sleep(0.1)
    check("stopped while on the hotspot: ends within 5 s, does not hang up the connection, no child or arm",
          took < 5.0 and not down and not child_events(d) and not (d / "arm.log").exists()
          and svc.published == pub_before, (round(took, 2), down, child_events(d)))
    check("stopped while on the hotspot: the month count is saved and no timer is left",
          opt.watch_task is None and json.loads(mod.MEMORY.read_text())["bytes"] == 700
          and json.loads(mod.MEMORY.read_text())["key"] == "ab" * 32, mod.MEMORY.read_text())

    # 4. stopped while the automatic watcher waits: no switch starts after stop
    svc, opt, d = case("waiting")
    mod.OFFLINE_FOR = 0.12
    svc.net = {"state": "offline", "manager": "offline", "check": "none", "radio": "enabled", "wifi_dev": "wlan0"}
    opt.start()
    await asyncio.sleep(0.03)
    pub_before = svc.published
    await opt.stop()
    await asyncio.sleep(0.2)
    check("break: stopped while the automatic watcher waits: no switch starts afterwards",
          not child_events(d) and not svc.notifications and svc.published == pub_before
          and opt.watch_task is None, (child_events(d), svc.notifications, svc.published))


try:
    asyncio.run(run_all())
finally:
    shutil.rmtree(WORK, ignore_errors=True)

# 5. switched off in the real service: setting off, systemd restart asked, log says so, no file/child left
box = L.Box(settings={"on": {"internet": True}},
            stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    s = box.wait_state(lambda s: s.get("on", {}).get("internet") is True and "internet" not in s.get("broken", []), 8)
    L.check("switched off: the service is up with internet on (not ready without system files)",
            bool(s) and "internet" not in s.get("ready", []), s and (s.get("ready"), s.get("broken")))
    r = box.cli("option", "internet", "off")
    L.check("switched off: the command succeeds and says it restarts",
            r.returncode == 0 and "internet is off" in r.stdout and "restarting" in r.stdout, r.stdout)
    L.check("switched off: the setting is off",
            json.loads((box.config / "settings.json").read_text())["on"]["internet"] is False)
    L.check("switched off: systemd is asked to restart the unit",
            bool(L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box.calls("systemctl"))),
            box.calls("systemctl"))
    L.check("switched off: the log says the option went off and why it restarts",
            "option internet is off" in box.log() and "restarting itself after a change of internet" in box.log(),
            box.log()[-300:])
    L.check("switched off: no memory file, child or arm is left",
            not (box.state_dir / "internet.json").exists()
            and not (box.pocketside_run / "internet").exists())
finally:
    box.close()

for f in failed[:40]:
    print("  " + f)
print("all passed" if not failed else f"{len(failed)} FAILED", flush=True)
sys.exit(1 if failed else 0)
