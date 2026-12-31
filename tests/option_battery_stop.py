#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stopping battery: switched off while it runs, and the service stopped while it runs. The service stop cancels
its timers so no notice appears afterwards, and ends an nmcli that is still running; switching off writes the
setting and asks systemd to restart. Breaks checked: a timer left, or an nmcli left."""
import asyncio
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


def alive(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        return state != "Z"
    except (OSError, IndexError):
        return False


work = Path(tempfile.mkdtemp(prefix="option-battery-stop-"))
try:
    bin_dir = work / "bin"
    bin_dir.mkdir()
    slow = bin_dir / "nmcli"
    slow.write_text("#!/bin/sh\n"
                    f'printf "%s" "$$" > "$PK_BATTERY_NMCLI_PID"\n'
                    "exec sleep 30\n")
    slow.chmod(0o755)

    # 1. service stopped while nmcli runs: the child is gone, the service ends within 5 s
    pid_file = work / "nmcli.pid"
    env = {"PATH": f"{bin_dir}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}",
           "PK_BATTERY_NMCLI_PID": str(pid_file)}
    box = L.Box(settings={"on": {"battery": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                env=env).start()
    try:
        L.check("the service is up with battery on", bool(box.wait_state(lambda s: s.get("ready") is not None, 8)))
        L.check("the option starts its nmcli look", bool(L.until(5, lambda: pid_file.exists()
                                                               and pid_file.read_text().strip().isdigit())),
                pid_file.exists() and pid_file.read_text())
        pid = int(pid_file.read_text().strip())
        L.check("the nmcli child is running", alive(pid), pid)
        started = time.monotonic()
        box.stop()
        took = time.monotonic() - started
        L.check("service stopped while it runs: it ends within 5 s", took < 5.0, round(took, 2))
        L.check("break: an nmcli left: the child is gone after the service stops",
                bool(L.until(3, lambda: not alive(pid))), (pid, alive(pid)))
    finally:
        box.close()

    # 2. switched off while it runs: setting off, systemd restart asked, and the running nmcli ends with the service
    pid_file2 = work / "nmcli2.pid"
    env2 = {"PATH": f"{bin_dir}:{L.FAKE}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            "PK_BATTERY_NMCLI_PID": str(pid_file2)}
    box2 = L.Box(settings={"on": {"battery": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                 env=env2).start()
    try:
        L.check("second run: service up", bool(box2.wait_state(lambda s: s.get("ready") is not None, 8)))
        L.check("second run: nmcli child started",
                bool(L.until(5, lambda: pid_file2.exists() and pid_file2.read_text().strip().isdigit())))
        pid2 = int(pid_file2.read_text().strip())
        r = box2.cli("option", "battery", "off")
        L.check("switched off while it runs: the command succeeds and says it restarts",
                r.returncode == 0 and "battery is off" in r.stdout and "restarting" in r.stdout, r.stdout)
        L.check("switched off while it runs: the setting is off",
                json.loads((box2.config / "settings.json").read_text())["on"]["battery"] is False)
        L.until(5, lambda: ["--user", "restart", "--no-block", "pocketside"] in box2.calls("systemctl"))
        L.check("switched off while it runs: systemd is asked to restart the unit",
                ["--user", "restart", "--no-block", "pocketside"] in box2.calls("systemctl"), box2.calls("systemctl"))
        L.check("the log says the option went off and why it restarts",
                "option battery is off" in box2.log() and "restarting itself after a change of battery" in box2.log(),
                box2.log()[-400:])
        box2.stop()
        L.check("break: an nmcli left after the switch and stop",
                bool(L.until(3, lambda: not alive(pid2))), (pid2, alive(pid2)))
    finally:
        box2.close()

    # 3. stop() takes back the timers: none fires afterwards
    unit = Path(tempfile.mkdtemp(prefix="option-battery-stop-unit-"))
    try:
        for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                         ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
            os.environ[var] = str(unit / sub)
        sys.path.insert(0, str(L.SERVICE))
        spec = importlib.util.spec_from_file_location("option_battery_stop_unit",
                                                      L.SRC / "options" / "battery" / "__init__.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["option_battery_stop_unit"] = mod
        spec.loader.exec_module(mod)
        mod.NMCLI = None
        mod.JOINED, mod.AWAY, mod.HELD = 0.15, 0.15, 0.15

        class Alerts:
            def __init__(self):
                self.cards = []

            def popup(self, key, body, buttons):
                self.cards.append((key, body))

        class Alerting:
            def __init__(self, svc):
                self.svc = svc

            def may_tell(self):
                return self.svc.lock is False

            def connected(self):
                return True

        class Link:
            def __init__(self):
                self.can = {"bridge": frozenset()}
                self.up = True

            def connected(self):
                return self.up

            async def request(self, do, limit=None, utf8=False, **kw):
                return None

        class Svc:
            def __init__(self):
                self.lock = False
                self.link = Link()
                self.alerts = Alerts()
                self.alerting = Alerting(self)
                self.tasks = set()
                self.published = 0

            def part(self, name):
                return {"alerts": self.alerts, "alerting": self.alerting}.get(name)

            def locked(self):
                return self.lock

            def spawn(self, coro):
                t = asyncio.get_running_loop().create_task(coro)
                self.tasks.add(t)
                t.add_done_callback(self.tasks.discard)
                return t

            def publish(self):
                self.published += 1

        async def stop_case():
            svc = Svc()
            o = mod.Option(svc)
            o.home = "HomeNet"
            o.moved_to(("Cafe", "wlan0"))
            o.power(84, True)
            o.power(85, True)
            L.check("three timers are armed before stop",
                    o.join_timer.handle is not None and o.left_timer.handle is not None
                    and o.full_timer.handle is not None,
                    (o.join_timer.handle, o.left_timer.handle, o.full_timer.handle))
            await o.stop()
            L.check("stop takes back all three timers",
                    o.join_timer.handle is None and o.left_timer.handle is None and o.full_timer.handle is None,
                    (o.join_timer.handle, o.left_timer.handle, o.full_timer.handle))
            await asyncio.sleep(0.3)
            L.check("break: a timer left: nothing is shown or published after stop",
                    not svc.alerts.cards and svc.published == 0, (svc.alerts.cards, svc.published))
            await o.stop()
            L.check("stop again with no timers is harmless", True)

        asyncio.run(stop_case())
    finally:
        shutil.rmtree(unit, ignore_errors=True)
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
