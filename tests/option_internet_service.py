#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The internet option on the computer: installed/needs/names, state shape, manual phone/wifi/cancel with latest
wins and cancel only for a manual switch, a press while an automatic switch runs refused and not cancelled, month
counting on the hotspot interface only (600 memory, key and bt kept), automatic timings/backoff/return/busy, the
beacon hand-join failure sentence, no network name in state/log/notification, no arbitrary command, and the real
child restoring the previous network in its finally when terminated."""
import asyncio
import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="option-internet-service-"))
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                 ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
    os.environ[var] = str(WORK / sub)
os.environ["PATH"] = f"{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}"
sys.path.insert(0, str(L.SERVICE))
import common  # noqa: E402

SRC = L.SRC / "options" / "internet"
loader = importlib.machinery.SourceFileLoader("option_internet", str(SRC / "__init__.py"))
spec = importlib.util.spec_from_loader("option_internet", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["option_internet"] = mod
spec.loader.exec_module(mod)
MOD = Path(tempfile.mkdtemp(prefix="option-internet-mod-", dir=WORK))


class Link:
    def __init__(self):
        self.tailscale_off = False
        self.can = {"bridge": frozenset(), "app": frozenset()}


class Svc:
    def __init__(self):
        self.link = Link()
        self.lock = False
        self.tasks = set()
        self.published = 0
        self.notifications = []
        self.rows = []
        self.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled",
                    "wifi_dev": "wlan0"}
        self.no_internet = False
        self.seen = {}
        self.known = {}
        self.nmcli_calls = []
        self.hotspot_counter = None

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


CHILD_BODY = r'''#!/usr/bin/python3 -I
import json, os, signal, sys, time
from pathlib import Path
base = Path(__file__).resolve().parent
log = base / "child.log"
def note(event):
    with log.open("a") as f:
        f.write(json.dumps({"event": event, "argv": sys.argv[1:]}) + "\n")
def term(*_):
    note("term")
    (base / "restored").write_text("yes\n")
    sys.exit(1)
signal.signal(signal.SIGTERM, term)
note("start")
if len(sys.argv) > 1 and sys.argv[1] == "home":
    (base / "home_started").write_text("1\n")
mode = (base / "child_mode").read_text().strip() if (base / "child_mode").exists() else "fast"
if mode == "sleep":
    while not (base / "child_release").exists():
        time.sleep(0.02)
res = (base / "child_result").read_text().strip() if (base / "child_result").exists() else "RESULT online"
print(res, flush=True)
sys.exit(0 if "failed" not in res else 1)
'''
ARM_BODY = r'''#!/usr/bin/python3 -I
import signal, sys, time
from pathlib import Path
base = Path(__file__).resolve().parent
with (base / "arm.log").open("a") as f:
    f.write("arm\n")
mode = (base / "arm_mode").read_text().strip() if (base / "arm_mode").exists() else "fast"
if mode == "sleep":
    def term(*_):
        with (base / "arm.log").open("a") as f:
            f.write("term\n")
        sys.exit(1)
    signal.signal(signal.SIGTERM, term)
    while True:
        time.sleep(0.05)
sys.exit(0)
'''


def make_case(name, installed=True, child_mode="fast", child_result="RESULT online", arm_mode="fast"):
    d = Path(tempfile.mkdtemp(prefix=name + "-", dir=MOD))
    root = d / "root"
    root.mkdir()
    for dest in mod.ROOT_FILES:
        p = root / dest.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n")
    if not installed:
        shutil.rmtree(root)
        root.mkdir()
    (d / "child").write_text(CHILD_BODY)
    (d / "child").chmod(0o755)
    (d / "arm").write_text(ARM_BODY)
    (d / "arm").chmod(0o755)
    (d / "child_mode").write_text(child_mode)
    (d / "child_result").write_text(child_result)
    (d / "arm_mode").write_text(arm_mode)
    svc = Svc()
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
    mod.ARM_LIMIT = 2

    async def notify(title, body="", **more):
        svc.notifications.append({"title": title, "body": body, "more": more})

    async def nmcli(*args, t=8):
        svc.nmcli_calls.append(list(args))
        return ""

    async def active_rows():
        rows = svc.rows() if callable(svc.rows) else svc.rows
        out = []
        for r in rows:
            out.append(list(r))
        return out

    async def net_state():
        return dict(svc.net)

    async def visible(rescan="no"):
        return dict(svc.seen)

    async def known_wifi():
        return dict(svc.known)

    async def no_internet():
        return svc.no_internet

    async def online():
        return True

    mod.notify = notify
    mod.nmcli = nmcli
    mod.active_rows = active_rows
    mod.net_state = net_state
    mod.visible = visible
    mod.known_wifi = known_wifi
    mod.no_internet = no_internet
    mod.online = online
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
    p = d / "child.log"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text().splitlines() if x]


def event_text():
    try:
        return common.EVENTS.read_text()
    except OSError:
        return ""


def reset():
    common.EVENTS.unlink(missing_ok=True)


failed = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        failed.append(what)


async def run_all():
    # 1. installed, needs, names, state shape
    reset()
    svc, opt, d = make_case("install")
    check("installed: all fixed root files present", opt.installed() is True)
    check("need is None when installed and Tailscale is on", opt.need() is None)
    check("names returns internet when installed, Tailscale ready and programs there",
          opt.names() == ["internet"], opt.names())
    st = opt.state()["internet"]
    check("state shape: now/busy/auto/month_bytes/error only, no names",
          set(st) == {"now", "busy", "auto", "month_bytes", "error"} and st["now"] in ("wifi", "phone", "bluetooth", "none")
          and st["busy"] is None and st["auto"] is False and st["month_bytes"] == 0 and st["error"] is None, st)
    svc.link.tailscale_off = True
    check("Tailscale off: not ready, need says Tailscale is off here",
          opt.names() == [] and opt.need()["code"] == "tailscale_off_here"
          and opt.need()["text"] == "Tailscale is off on this computer.", (opt.names(), opt.need()))
    ok, sentence = opt.command(["internet", "phone"], None)
    check("Tailscale off: command refused with the core sentence",
          not ok and sentence == "Tailscale is off on this computer.", sentence)
    svc.link.tailscale_off = False
    (mod.ROOT / mod.ROOT_FILES[0].lstrip("/")).unlink()
    check("one root file missing: not installed, names empty, need internet_system_missing",
          not opt.installed() and opt.names() == [] and opt.need()["code"] == "internet_system_missing"
          and opt.need()["text"] == "Internet isn't set up on this computer: its network files are missing.",
          opt.need())
    ok, sentence = opt.command(["internet", "phone"], None)
    check("missing system files: command refused with the needs sentence",
          not ok and sentence == "Internet isn't set up on this computer: its network files are missing.", sentence)
    for bad in (["internet", "reboot"], ["internet", "phone", "extra"], ["internet"], ["call", "1"]):
        ok, sentence = opt.command(bad, None)
        check(f"only phone|wifi|cancel are taken: {bad} refused", not ok and sentence == "That command wasn't understood.",
              (bad, ok, sentence))

    # 2. manual switch, latest wins, cancel only manual, auto refused not cancelled
    reset()
    svc, opt, d = make_case("manual", child_mode="sleep")
    svc.rows = []
    ok, sentence = opt.command(["internet", "phone"], None)
    started = await wait_for(lambda: any(e["event"] == "start" and e["argv"] == ["connect"] for e in child_events(d)))
    check("internet phone starts the child with the fixed connect argument and arms the helper first",
          ok and sentence == "" and started and (d / "arm.log").exists()
          and child_events(d) and child_events(d)[0]["argv"] == ["connect"], (ok, sentence, child_events(d)))
    check("while connecting: busy connecting, auto false, error null",
          opt.state()["internet"]["busy"] == "connecting" and opt.state()["internet"]["auto"] is False
          and opt.state()["internet"]["error"] is None, opt.state())
    # same verb while it runs: accepted once, no second child
    ok, sentence = opt.command(["internet", "phone"], None)
    await asyncio.sleep(0.05)
    starts = [e for e in child_events(d) if e["event"] == "start"]
    check("a second phone command while the same manual switch runs starts no second child",
          ok and len(starts) == 1, (ok, starts))
    # latest wins: wifi replaces phone: the first child is terminated (restores) and home starts
    ok, sentence = opt.command(["internet", "wifi"], None)
    await wait_for(lambda: any(e["event"] == "start" and e["argv"] == ["home"] for e in child_events(d)), 3)
    events = child_events(d)
    check("break: latest wins: wifi terminates the phone child (it restores) and starts home",
          ok and any(e["event"] == "term" for e in events) and (d / "restored").exists()
          and any(e["event"] == "start" and e["argv"] == ["home"] for e in events)
          and opt.state()["internet"]["busy"] == "returning", (events, opt.state()))
    # cancel stops a manual switch
    ok, sentence = opt.command(["internet", "cancel"], None)
    await wait_for(lambda: opt.state()["internet"]["busy"] is None, 3)
    check("cancel stops the manual child, logs cancel, clears busy and error",
          ok and sentence == "" and opt.state()["internet"]["busy"] is None
          and "option internet: switch cancel" in event_text(), (ok, sentence, opt.state(), event_text()[-200:]))
    check("no child is left after cancel", all(e["event"] == "term" for e in child_events(d)[-1:]), child_events(d)[-3:])

    # automatic switch: refuses a manual press and does not cancel
    reset()
    svc, opt, d = make_case("autobusy", child_mode="sleep")
    svc.rows = []
    opt.start_switch("phone", auto=True)
    await wait_for(lambda: any(e["event"] == "start" for e in child_events(d)), 3)
    await asyncio.sleep(0.05)
    n_before = len(child_events(d))
    ok, sentence = opt.command(["internet", "cancel"], None)
    check("break: cancel while an automatic switch runs is refused and does not stop the child",
          not ok and sentence == "The internet is already being switched. Try again in a moment."
          and len(child_events(d)) == n_before and not any(e["event"] == "term" for e in child_events(d))
          and opt.state()["internet"]["auto"] is True, (ok, sentence, child_events(d)))
    ok, sentence = opt.command(["internet", "phone"], None)
    check("break: a manual press while an automatic switch runs is refused, not cancelled",
          not ok and sentence == "The internet is already being switched. Try again in a moment."
          and not any(e["event"] == "term" for e in child_events(d)), (ok, sentence))
    check("the refused press is logged as internet_busy",
          "option internet: switch internet_busy" in event_text(), event_text()[-200:])
    await opt.stop()
    await wait_for(lambda: any(e["event"] == "term" for e in child_events(d)), 2)
    check("stop terminates the automatic child", any(e["event"] == "term" for e in child_events(d)), child_events(d))

    # 3. every failure sentence and the beacon hand-join sentence; no name in state/log/notification
    reset()
    svc, opt, d = make_case("failures", child_result="RESULT failed computer_wifi")
    svc.rows = [("pocketside-hotspot", "802-11-wireless", "wlan0")]
    svc.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled", "wifi_dev": "wlan0"}
    svc.known = {"ExampleNet": "uuid-example"}
    svc.seen = {"ExampleNet": 80}
    await opt.refresh(force=True)
    ok, _ = opt.command(["internet", "phone"], None)
    await wait_for(lambda: opt.state()["internet"]["error"] is not None, 3)
    err = opt.state()["internet"]["error"]
    check("break: the beacon hand-join failure says This computer's Wi-Fi couldn't reach your phone. Try again.",
          err == {"code": "computer_wifi",
                  "text": "This computer's Wi-Fi couldn't reach your phone. Try again."}, err)
    check("the failure code is logged and the network name is nowhere in state, log or notification",
          "option internet: switch computer_wifi" in event_text()
          and "ExampleNet" not in json.dumps(opt.state())
          and "ExampleNet" not in event_text()
          and "ExampleNet" not in json.dumps(svc.notifications)
          and "ExampleNet" not in json.dumps(svc.nmcli_calls), (event_text()[-200:], svc.notifications))
    expected = {
        "phone_away": "Your phone didn't answer. Check that it's on and near, with Bluetooth or Wi-Fi on.",
        "hotspot_failed": "Your phone didn't switch its hotspot on. Switch it on there, then try again.",
        "hotspot_unseen": "Your phone's hotspot didn't appear. Switch it on there, then try again.",
        "hotspot_off": "Your phone's hotspot didn't accept the connection.",
        "no_signal": "Your phone has no signal. Move, or go back to Wi-Fi.",
        "computer_wifi": "This computer's Wi-Fi couldn't reach your phone. Try again.",
        "phone_failed": "Couldn't get online through your phone. Try again.",
        "wifi_failed": "Couldn't get back on Wi-Fi.",
        "internet_busy": "The internet is already being switched. Try again in a moment.",
        "missing": "Internet isn't set up on this computer: its network files are missing.",
    }
    check("every failure sentence is as documented and the child RESULT code maps to its WHY code",
          all(mod.TEXT[k] == v for k, v in expected.items())
          and all(mod.result_code("RESULT failed " + k) == k
                  for k in expected if k not in ("missing", "internet_busy"))
          and mod.result_code("RESULT online") == "online" and mod.result_code("RESULT slow") == "slow"
          and mod.result_code("RESULT home") == "home" and mod.result_code("garbage") == "phone_failed")

    # 4. month counting: hotspot interface only, 600, month rollover, key and bt kept, save failure logged
    reset()
    svc, opt, d = make_case("meter")
    cur = time.strftime("%Y-%m")
    mod.MEMORY.write_text(json.dumps({"month": cur, "bytes": 100, "key": "ab" * 32,
                                      "bt": "AA:BB:CC:DD:EE:01"}))
    os.chmod(mod.MEMORY, 0o600)
    opt = mod.Option(svc)
    stats = mod.NET_COUNTERS / "wlan0" / "statistics"
    stats.mkdir(parents=True)
    (stats / "rx_bytes").write_text("1000")
    (stats / "tx_bytes").write_text("500")
    other = mod.NET_COUNTERS / "wlan1" / "statistics"
    other.mkdir(parents=True)
    (other / "rx_bytes").write_text("0")
    (other / "tx_bytes").write_text("0")
    svc.rows = [("pocketside-hotspot", "802-11-wireless", "wlan0")]
    await opt.refresh(force=True)
    (stats / "rx_bytes").write_text("2000")
    (stats / "tx_bytes").write_text("600")
    (other / "rx_bytes").write_text("999999")
    opt.last_save = time.monotonic() - 31
    await opt.refresh(force=True)
    saved = json.loads(mod.MEMORY.read_text())
    check("break: month bytes count only the hotspot interface's rx+tx difference",
          saved["bytes"] == 100 + 1100 and opt.state()["internet"]["month_bytes"] == 1200, saved)
    check("internet.json is 600 and keeps month, key and bt",
          stat.S_IMODE(os.stat(mod.MEMORY).st_mode) == 0o600
          and saved == {"month": cur, "bytes": 1200, "key": "ab" * 32, "bt": "AA:BB:CC:DD:EE:01"}, saved)
    check("the option state never holds the key, address, month string or a network name",
          set(opt.state()["internet"]) == {"now", "busy", "auto", "month_bytes", "error"}
          and "ab" * 32 not in json.dumps(opt.state())
          and "AA:BB:CC:DD:EE:01" not in json.dumps(opt.state()), opt.state())
    # a new month resets the count and logs month ok
    mod.MEMORY.write_text(json.dumps({"month": "2000-01", "bytes": 5555, "key": "cd" * 32,
                                      "bt": "AA:BB:CC:DD:EE:02"}))
    opt2 = mod.Option(svc)
    await opt2.refresh(force=True)
    saved2 = json.loads(mod.MEMORY.read_text())
    check("break: a new month resets the count, keeps key and bt, and logs month ok",
          saved2["month"] == cur and saved2["bytes"] == 0 and saved2["key"] == "cd" * 32
          and saved2["bt"] == "AA:BB:CC:DD:EE:02"
          and "option internet: month ok" in event_text(), (saved2, event_text()[-200:]))
    # a failed save logs month failed once and does not lose the count in memory
    real_write = mod.common.write_file
    mod.common.write_file = lambda *a, **k: (_ for _ in ()).throw(OSError("full"))
    try:
        opt.meter.bytes = 777
        ok = opt.meter.save()
        opt.meter.save()
    finally:
        mod.common.write_file = real_write
    check("break: a failed month save logs month failed once and keeps the count in state",
          not ok and event_text().count("option internet: month failed") == 1
          and opt.state()["internet"]["month_bytes"] == 777, (opt.state(), event_text()[-200:]))
    await opt.stop()

    # 5. automatic: offline timer, notification, success, return after two strong checks, busy rate, backoff
    reset()
    svc, opt, d = make_case("auto", child_mode="sleep", child_result="RESULT online")
    svc.net = {"state": "offline", "manager": "offline", "check": "none", "radio": "enabled", "wifi_dev": "wlan0"}
    svc.rows = []
    opt.start()
    await asyncio.sleep(0.02)
    check("break: before 20 s offline the automatic switch has not started (no child)",
          not child_events(d), child_events(d))
    await wait_for(lambda: any(e["event"] == "start" for e in child_events(d)), 2)
    check("no network: after the wait the automatic switch starts and notifies once",
          any(e["event"] == "start" and e["argv"] == ["connect"] for e in child_events(d))
          and {"title": "No network", "body": "Getting online through your phone…", "more": {}}
          in svc.notifications
          and opt.state()["internet"]["busy"] == "connecting" and opt.state()["internet"]["auto"] is True,
          (child_events(d), svc.notifications, opt.state()))
    # let the child finish online: active rows become hotspot
    svc.rows = [("pocketside-hotspot", "802-11-wireless", "wlan0")]
    svc.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled",
               "wifi_dev": "wlan0"}
    (d / "child_release").write_text("1\n")
    await wait_for(lambda: opt.state()["internet"]["busy"] is None, 3)
    await wait_for(lambda: opt.state()["internet"]["now"] == "phone", 2)
    await wait_for(lambda: any(n["title"] == "Online through your phone" for n in svc.notifications), 2)
    check("online through the phone: notification with the time, state now phone, no error",
          any(n["title"] == "Online through your phone" and n["body"].startswith("Took ")
              and n["body"].endswith(" seconds.") for n in svc.notifications)
          and opt.state()["internet"]["now"] == "phone" and opt.state()["internet"]["error"] is None,
          (svc.notifications, opt.state()))
    await opt.stop()

    # dead Wi-Fi and backoff after failure
    reset()
    svc, opt, d = make_case("backoff", child_mode="fast", child_result="RESULT failed phone_away")
    svc.net = {"state": "connected", "manager": "connected", "check": "none", "radio": "enabled", "wifi_dev": "wlan0"}
    svc.no_internet = True
    svc.rows = [("ExampleNet", "802-11-wireless", "wlan0")]
    opt.start()
    await wait_for(lambda: any(e["event"] == "start" for e in child_events(d)), 2)
    await wait_for(lambda: opt.state()["internet"]["busy"] is None, 2)
    first = len([e for e in child_events(d) if e["event"] == "start"])
    check("Wi-Fi without internet: automatic switch starts and says Your Wi-Fi has no internet",
          first == 1 and {"title": "Your Wi-Fi has no internet",
                          "body": "Getting online through your phone…", "more": {}} in svc.notifications
          and opt.state()["internet"]["error"] == {"code": "phone_away",
                                                   "text": mod.TEXT["phone_away"]},
          (svc.notifications, opt.state(), child_events(d)))
    await asyncio.sleep(0.08)
    mid = len([e for e in child_events(d) if e["event"] == "start"])
    check("break: after a failed automatic attempt it waits (backoff) before trying again",
          mid == 1 and "option internet: switch phone_away" in event_text(), (mid, event_text()[-200:]))
    await wait_for(lambda: len([e for e in child_events(d) if e["event"] == "start"]) >= 2, 1.5)
    check("after the backoff it tries again", len([e for e in child_events(d) if e["event"] == "start"]) >= 2,
          child_events(d))
    await opt.stop()

    # radio disabled: asks once with the Use my phone button (30 s)
    reset()
    svc, opt, d = make_case("radio")
    svc.net = {"state": "offline", "manager": "offline", "check": "none", "radio": "disabled", "wifi_dev": "wlan0"}
    svc.rows = []
    opt.start()
    await wait_for(lambda: svc.notifications, 1)
    await asyncio.sleep(0.1)
    asks = [n for n in svc.notifications if n["title"] == "Wi-Fi is off"]
    check("Wi-Fi switched off by hand: asks once with the Use my phone button for 30 s, no switch",
          len(asks) == 1 and asks[0]["body"] == "Get online through your phone?"
          and asks[0]["more"].get("expire") == 30000
          and asks[0]["more"].get("actions") == (("Use my phone", ("pocketside", "internet", "phone")),)
          and not child_events(d), (svc.notifications, child_events(d)))
    await opt.stop()

    # automatic return: two strong checks; busy rate waits; return runs home child
    reset()
    svc, opt, d = make_case("return", child_mode="fast", child_result="RESULT home")
    svc.rows = lambda: [("pocketside-hotspot", "802-11-wireless", "wlan0")] if not (d / "home_started").exists() \
        else [("ExampleNet", "802-11-wireless", "wlan0")]
    svc.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled", "wifi_dev": "wlan0"}
    svc.known = {"ExampleNet": "uuid-example"}
    svc.seen = {"ExampleNet": 80}
    opt.session = {"auto": True, "next": time.time() + 1000, "tries": 0}
    opt.start()
    await wait_for(lambda: any(e["event"] == "start" and e["argv"] == ["home"] for e in child_events(d)), 2)
    await wait_for(lambda: opt.state()["internet"]["busy"] is None, 2)
    await wait_for(lambda: any(n["title"] == "Back on your normal Wi-Fi" for n in svc.notifications), 2)
    check("break: a known Wi-Fi in range with good signal for 2 checks returns to it and notifies",
          any(e["argv"] == ["home"] for e in child_events(d))
          and any(n["title"] == "Back on your normal Wi-Fi" for n in svc.notifications)
          and "ExampleNet" not in json.dumps(svc.notifications), (child_events(d), svc.notifications))
    await opt.stop()

    # a manual stay (session auto false) still returns by the return wait when the link is quiet
    reset()
    svc, opt, d = make_case("manualreturn", child_mode="fast", child_result="RESULT home")
    svc.rows = lambda: [("pocketside-hotspot", "802-11-wireless", "wlan0")] if not (d / "home_started").exists() \
        else [("ExampleNet", "802-11-wireless", "wlan0")]
    svc.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled", "wifi_dev": "wlan0"}
    svc.known = {"ExampleNet": "uuid-example"}
    svc.seen = {"ExampleNet": 50}
    opt.session = {"auto": False, "next": time.time() - 1, "tries": 0}
    opt.strong = -100
    await opt.on_hotspot(time.monotonic())
    await wait_for(lambda: any(e["argv"] == ["home"] for e in child_events(d)), 2)
    await wait_for(lambda: opt.state()["internet"]["busy"] is None, 2)
    await wait_for(lambda: any(n["title"] == "Back on your normal Wi-Fi" for n in svc.notifications), 2)
    check("break: after a manual switch the return wait also returns when the link is not busy",
          any(e["argv"] == ["home"] for e in child_events(d))
          and any(n["title"] == "Back on your normal Wi-Fi" for n in svc.notifications)
          and "ExampleNet" not in json.dumps(svc.notifications), (child_events(d), svc.notifications))
    await opt.stop()

    # busy link: high rate and return wait under 900 s holds the return; over 900 s it returns
    reset()
    svc, opt, d = make_case("busyrate", child_mode="fast", child_result="RESULT home")
    svc.rows = lambda: [("pocketside-hotspot", "802-11-wireless", "wlan0")] if not (d / "home_started").exists() \
        else [("ExampleNet", "802-11-wireless", "wlan0")]
    svc.net = {"state": "connected", "manager": "connected", "check": "full", "radio": "enabled", "wifi_dev": "wlan0"}
    svc.known = {"ExampleNet": "uuid-example"}
    svc.seen = {"ExampleNet": 80}
    mod.counter = lambda dev: int(time.monotonic() * 1_000_000_000)     # a link rate well over 40,000 B/s
    opt.session = {"auto": True, "next": time.time() + 10, "tries": 0}
    opt.start()
    await asyncio.sleep(0.15)
    check("break: a busy link holds an automatic return while the return wait is under 900 s",
          not any(e["argv"] == ["home"] for e in child_events(d)), child_events(d))
    opt.session["next"] = time.time() - 1000
    await wait_for(lambda: any(e["event"] == "start" and e["argv"] == ["home"] for e in child_events(d)), 2)
    check("a return wait over 900 s returns even when the link looked busy",
          any(e["argv"] == ["home"] for e in child_events(d)), child_events(d))
    await opt.stop()

    # 6. arming every ARM_EVERY while on a working Wi-Fi; mutex/busy state; locked keeps numbers
    reset()
    svc, opt, d = make_case("arm")
    mod.ARM_EVERY = 0.04
    svc.rows = [("ExampleNet", "802-11-wireless", "wlan0")]
    svc.no_internet = False
    opt.start()
    await asyncio.sleep(0.02)
    check("break: before ARM_EVERY passes no arming child starts at rest",
          not (d / "arm.log").exists(), (d / "arm.log"))
    await wait_for(lambda: (d / "arm.log").exists() and "arm" in (d / "arm.log").read_text(), 1)
    await wait_for(lambda: "option internet: arm ok" in event_text(), 1)
    check("internet-arm runs as a short child every ARM_EVERY and logs arm ok",
          (d / "arm.log").exists() and "option internet: arm ok" in event_text(),
          (event_text()[-200:], (d / "arm.log")))
    svc.lock = True
    opt.locked_changed()
    await opt.refresh(force=True)
    st = opt.state()["internet"]
    check("while the computer is locked the state keeps its numbers and words, no names",
          set(st) == {"now", "busy", "auto", "month_bytes", "error"} and "ExampleNet" not in json.dumps(st), st)
    await opt.stop()

    # 6b. while the computer is locked: no notification and no action; commands are refused; unlocked unchanged
    reset()
    svc, opt, d = make_case("lockedtest")
    svc.lock = True
    svc.rows = []
    for verb in ("phone", "wifi", "cancel"):
        ok, sentence = opt.command(["internet", verb], None)
        check(f"break: internet {verb} is refused while the computer is locked",
              not ok and sentence == "Unlock this computer first." and not child_events(d)
              and opt.state()["internet"]["busy"] is None and opt.state()["internet"]["error"] is None,
              (verb, ok, sentence, child_events(d), opt.state()))
    opt.finish_phone(False, "online", 1)
    await asyncio.sleep(0.05)
    check("break: a locked computer gets no notification for a finished switch",
          svc.notifications == [], svc.notifications)
    svc.lock = False
    opt.finish_phone(False, "online", 1)
    await wait_for(lambda: any(n["title"] == "Online through your phone" for n in svc.notifications), 2)
    check("unlocked: the finished-switch notification is unchanged",
          any(n["title"] == "Online through your phone" for n in svc.notifications), svc.notifications)
    # Wi-Fi off by hand: no notification or action while locked; asks once after unlock
    svc.notifications.clear()
    svc.lock = True
    svc.net = {"state": "offline", "manager": "offline", "check": "none", "radio": "disabled", "wifi_dev": "wlan0"}
    opt.asked = False
    opt.offline_since = time.monotonic() - 1
    await opt.tick()
    check("break: no Wi-Fi-off notification or Use my phone action while locked",
          svc.notifications == [] and opt.asked is False, (svc.notifications, opt.asked))
    svc.lock = False
    await opt.tick()
    await wait_for(lambda: svc.notifications, 2)
    await opt.tick()
    asks = [n for n in svc.notifications if n["title"] == "Wi-Fi is off"]
    check("unlocked: the Wi-Fi-off notification with its action is shown once",
          len(asks) == 1 and asks[0]["more"].get("actions") == (("Use my phone", ("pocketside", "internet", "phone")),)
          and opt.asked is True, (svc.notifications, opt.asked))
    # unlocked command works again
    ok, sentence = opt.command(["internet", "phone"], None)
    await wait_for(lambda: any(e["event"] == "start" for e in child_events(d)), 2)
    check("unlocked: internet phone is accepted and starts the child",
          ok and sentence == "" and any(e["argv"] == ["connect"] for e in child_events(d)),
          (ok, sentence, child_events(d)))
    await opt.stop()

    # 7. the real child restores the previous network in its finally when terminated
    reset()
    d = Path(tempfile.mkdtemp(prefix="realchild-", dir=MOD))
    bin_dir = d / "bin"
    bin_dir.mkdir()
    for name in ("nmcli", "bluetoothctl", "ip", "iw", "curl"):
        (bin_dir / name).write_text(FAKE_BIN[name])
        (bin_dir / name).chmod(0o755)
    state_dir = d / "state"
    state_dir.mkdir()
    (state_dir / "internet.json").write_text(json.dumps({"month": time.strftime("%Y-%m"), "bytes": 0,
                                                         "key": "ab" * 32, "bt": "AA:BB:CC:DD:EE:01"}))
    env = dict(os.environ, PATH=f"{bin_dir}:/usr/bin:/bin", XDG_STATE_HOME=str(d / "xdgstate"),
               XDG_RUNTIME_DIR=str(d / "run"), XDG_CONFIG_HOME=str(d / "xdgconf"),
               XDG_DATA_HOME=str(d / "xdgdata"), XDG_CACHE_HOME=str(d / "xdgcache"),
               PK_FAKE=str(d))
    child = subprocess.Popen([sys.executable, "-I", str(SRC / "internet"), "connect"], env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    log = d / "nmcli.log"
    ok = await wait_for(lambda: log.exists() and "pocketside-beacon" in log.read_text(), 4)
    check("the real child starts the beacon when Bluetooth fails", ok, log.read_text() if log.exists() else "")
    child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
    calls = log.read_text() if log.exists() else ""
    lists = [json.loads(x) for x in calls.splitlines() if x.strip()]
    check("break: the real child, terminated during connect, restores the previous network in its finally",
          any(a[:4] == ["con", "up", "uuid", "" ] or ("con" in a and "up" in a and "uuid" in a
              and "11111111-2222-3333-4444-555555555555" in a) for a in lists)
          and any("con" in a and "down" in a and "pocketside-beacon" in a for a in lists)
          and any("con" in a and "down" in a and "pocketside-pan" in a for a in lists)
          and child.returncode is not None, (lists[-8:], child.returncode))
    out, err = child.communicate() if child.returncode is not None else ("", "")
    check("the real child prints fixed RESULT words only and no address or key",
          "RESULT " in out and "AA:BB" not in out and "ab" * 32 not in out
          and "AA:BB" not in err and "ExampleNet" not in out)
    check("break: no pid file is left after the child ends", not (d / "run" / "pocketside" / "internet" / "pid").exists(),
          list((d / "run" / "pocketside" / "internet").glob("*")) if (d / "run" / "pocketside" / "internet").exists() else [])


FAKE_BIN = {
    "nmcli": """#!/usr/bin/python3 -I
import json, os, sys
from pathlib import Path
log = Path(os.environ["PK_FAKE"]) / "nmcli.log"
args = sys.argv[1:]
with log.open("a") as f:
    f.write(json.dumps(args) + "\\n")
line = " ".join(args)
if "GENERAL.CON-UUID" in args:
    print("11111111-2222-3333-4444-555555555555"); sys.exit(0)
if "GENERAL.CONNECTION" in args:
    print(""); sys.exit(0)
if args[:2] == ["-t", "-f"] and "general" in args:
    print("disconnected:none:enabled"); sys.exit(0)
if args[:2] == ["-t", "-f"] and len(args) > 2 and args[2] == "DEVICE,TYPE":
    print("wlan0:wifi"); sys.exit(0)
if args[:2] == ["-t", "-f"] and len(args) > 2 and args[2] == "DEVICE,TYPE,STATE":
    print("wlan0:wifi:disconnected"); sys.exit(0)
if "up" in args and "pocketside-hotspot" in args:
    sys.exit(1)
if "up" in args and "pocketside-pan" in args:
    sys.exit(1)
if "up" in args and "pocketside-beacon" in args:
    print("Connection successfully activated"); sys.exit(0)
if "up" in args and "uuid" in args:
    print("Connection successfully activated"); sys.exit(0)
sys.exit(0)
""",
    "bluetoothctl": """#!/usr/bin/python3 -I
import sys
args = sys.argv[1:]
if args[:1] == ["show"]:
    print("Powered: yes")
elif args[:1] == ["info"]:
    print("Blocked: no")
sys.exit(0)
""",
    "iw": """#!/usr/bin/python3 -I
import sys
sys.exit(0)
""",
    "ip": """#!/usr/bin/python3 -I
import sys
sys.exit(0)
""",
    "curl": """#!/usr/bin/python3 -I
import sys
print("000"); sys.exit(0)
""",
}


try:
    asyncio.run(run_all())
finally:
    shutil.rmtree(WORK, ignore_errors=True)

for f in failed[:60]:
    print("  " + f)
print("all passed" if not failed else f"{len(failed)} FAILED", flush=True)
sys.exit(1 if failed else 0)
