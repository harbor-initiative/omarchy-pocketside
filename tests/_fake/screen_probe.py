# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window part as the service loads it, with test hooks added. The real screen.py is loaded from the service
folder and nothing in it is changed. The commands of the hooks, for tests only:
  probe woke     the phone woke: the same call the clock makes
  probe net      the network changed: the same call the netlink watch makes
  probe refuse   the gate refuses (as the lock option does while this computer is locked), and the parts are told
  probe allow    the gate allows again, and the parts are told
  probe linkwoke the link's own woke(), as the clock calls it after sleep
  probe linknet  the link's own network_changed(), as the netlink watch calls it
  probe boom     a task that raises: the service logs it as internal
  probe ask      asks the phone for a verb it may never answer; FAKE_DIR/ask.json gets the answer (None when the
                 link drops first)
  probe card on|off  another part shows a card (its covering() says so) while on
  probe fault    the next window's start raises once, inside the window part
  probe lock_on_gate  the next gate call writes the lock "yes" and tells the parts: the lock comes between a click and the start
  probe place on|off the placing sum raises while on (inside the window's placing)
  probe touch on|off the touch translator raises an IndexError while on (control passes unchanged)
Files the injections read, all in FAKE_DIR: fault_once (the start raises once), place_break, touch_break.
Pop-ups are written to FAKE_DIR/popups.log instead of the session bus (the test has no bus), one text a line.
The gate reads FAKE_DIR/refuse, so it is the same refusal that Parts.gate gives for any part."""
import importlib.util
import os
from pathlib import Path

SERVICE = Path(__file__).resolve().parents[2] / "service"
spec = importlib.util.spec_from_file_location("screen_real", str(SERVICE / "screen.py"))
real = importlib.util.module_from_spec(spec)
spec.loader.exec_module(real)
if os.environ.get("FAKE_AWAKE_PORT"):          # the keep-awake byte goes to a port the test listens on, not to 9
    real.AWAKE_PORT = int(os.environ["FAKE_AWAKE_PORT"])
if os.environ.get("FAKE_SLOW_OPEN"):           # the slow-open wait, so a slow computer still counts as "in time"
    real.SLOW_OPEN = float(os.environ["FAKE_SLOW_OPEN"])


async def _boom():
    raise RuntimeError("probe")


def _flag(name):
    return os.path.exists(os.path.join(os.environ.get("FAKE_DIR", "."), name))


_window_box = real.placing.window_box


def _placing_fault(*a, **k):
    if _flag("place_break"):
        raise RuntimeError("probe")
    return _window_box(*a, **k)


real.placing.window_box = _placing_fault                 # the placing sum, while the flag file is there

_pump_control = real.touch.pump_control


async def _translator_fault(reader, writer, chords=True):
    with open(os.path.join(os.environ.get("FAKE_DIR", "."), "touch_calls"), "a") as f:
        f.write("1\n")                              # one line for each window's translator run
    if _flag("touch_break"):
        raise IndexError("probe")
    return await _pump_control(reader, writer, chords)


real.touch.pump_control = _translator_fault              # the translator, while the flag file is there


async def _popup(text, replace=0, app=None):
    with open(os.path.join(os.environ["FAKE_DIR"], "popups.log"), "a", encoding="utf-8") as f:
        f.write(text + "\n")
    return None


real.common.popup = _popup


class Card(real.parts.Part):
    """Another part, showing a card while the probe says so."""

    def covering(self):
        return _flag("card")


class Part(real.Part):
    COMMANDS = real.Part.COMMANDS + ("probe",)

    def refused(self):
        folder = os.environ.get("FAKE_DIR")
        return bool(folder) and os.path.exists(os.path.join(folder, "refuse"))

    async def gate(self, why):
        if _flag("lock_on_gate"):                  # the lock arrives after the click, before the window starts
            os.remove(os.path.join(os.environ["FAKE_DIR"], "lock_on_gate"))
            real.common.write_file(real.common.RUN / "locked", "yes")
            self.svc.parts.each("locked_changed")
        return not self.refused()

    async def once(self):
        if _flag("fault_once"):
            os.remove(os.path.join(os.environ["FAKE_DIR"], "fault_once"))
            raise RuntimeError("probe")
        await super().once()

    async def ask(self):
        import json
        import time
        answer = await self.svc.link.request("sleep", limit=20)
        with open(os.path.join(os.environ["FAKE_DIR"], "ask.json"), "w") as f:
            json.dump({"answer": answer, "at": time.monotonic()}, f)

    def command(self, cmd, said):
        if cmd[0] != "probe":
            return super().command(cmd, said)
        what = cmd[1] if len(cmd) > 1 else ""
        if what == "woke":
            self.woke()
        elif what == "net":
            self.network_changed()
        elif what == "linkwoke":
            self.svc.link.woke()
        elif what == "linknet":
            self.svc.link.network_changed()
        elif what == "boom":
            self.svc.spawn(_boom())
        elif what == "card":
            flag = os.path.join(os.environ["FAKE_DIR"], "card")
            open(flag, "w").close() if cmd[2:3] == ["on"] else os.path.exists(flag) and os.remove(flag)
            if cmd[2:3] == ["on"] and "card" not in self.svc.parts.all:
                self.svc.parts.all["card"] = Card(self.svc)
        elif what == "fault":
            open(os.path.join(os.environ["FAKE_DIR"], "fault_once"), "w").close()
        elif what == "lock_on_gate":
            open(os.path.join(os.environ["FAKE_DIR"], "lock_on_gate"), "w").close()
        elif what in ("place", "touch"):
            flag = os.path.join(os.environ["FAKE_DIR"], what + "_break")
            open(flag, "w").close() if cmd[2:3] == ["on"] else os.path.exists(flag) and os.remove(flag)
        elif what == "ask":
            self.svc.spawn(self.ask())
        elif what in ("refuse", "allow"):
            flag = os.path.join(os.environ["FAKE_DIR"], "refuse")
            if what == "refuse":
                open(flag, "w").close()
            elif os.path.exists(flag):
                os.remove(flag)
            self.svc.parts.each("locked_changed")
        else:
            return False, "That command wasn't understood."
        return True, ""
