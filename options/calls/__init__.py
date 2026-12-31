# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Calls on the phone, computer side: the call card, the bar's call sign and the Bluetooth guard.

The option is not ready without its system files (the boot block and unit, the phone's address file and the
device-scoped WirePlumber rule), and not ready while its link refuses call sound. It never answers here, never uses
a microphone and never sends a call's sound to this computer."""

TEXT = {
    "locked": "Unlock the computer first.",
    "ended": "That call has ended.",
    "not_ringing": "That call isn't ringing.",
    "no_answer": "Couldn't answer from here. Answer on the phone.",
    "no_decline": "Couldn't decline from here. Use the phone.",
    "no_hangup": "Couldn't end it from here. Use the phone.",
    "on_phone": "The sound is on your phone.",
    "rule_missing": "Calls aren't set up on this computer: the sound rule is missing.",
    "unknown": "Unknown caller",
    "incoming": "Incoming call",
    "second": "Second call",
    "call_phone": "Call on your phone",
    "open": "Open",
    "answer_phone": "Answer on phone",
    "decline": "Decline",
    "hangup": "Hang up",
}

import asyncio
import contextlib
import json
import os
import re
import stat
from pathlib import Path

import common
from parts import Part
from . import guard as guard_mod
from . import calls as calls_mod

ROOT = Path("/")
BOOT_SCRIPT = "/usr/local/lib/pocketside/boot-block.sh"
PHONE_BT = "/etc/pocketside/phone-bt"
BOOT_UNIT = "/etc/systemd/system/pocketside-boot-block.service"
SOUND_RULE = "/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf"
ID = re.compile(r"[0-9a-f]{8}")
VERBS = ("show", "answer-phone", "decline", "hangup", "answer-here", "mute", "unmute")


class Option(Part):
    COMMANDS = ("call",)

    def __init__(self, svc):
        super().__init__(svc)
        self.task = None
        address = self._address()
        self.guard = guard_mod.Guard(
            address=address, root=ROOT, changed=self._guard_changed,
            note=lambda code: self._note("guard", code))
        self.calls = calls_mod.Calls(
            self._deliver, address=address, linked=self.guard.link, note=self._note)

    # ---------- what the service asks

    def _address(self):
        path = common.STATE / "calls.json"
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or set(data) != {"address"}:
            return None
        address = data.get("address")
        if not isinstance(address, str) or not guard_mod.ADDRESS.fullmatch(address.strip()):
            return None
        return address.strip().upper()

    def _regular(self, dest):
        path = Path(ROOT) / dest.lstrip("/")
        try:
            st = os.lstat(path)
        except OSError:
            return None
        if not stat.S_ISREG(st.st_mode):
            return None
        try:
            return path.read_text(errors="replace")
        except OSError:
            return None

    def _rule_missing(self):
        if self.calls is not None and self.calls.rule_missing:
            return True
        if self.guard is not None and self.guard.rule_missing:
            return True
        return False

    def installed(self):
        address = self._address()
        if not address:
            return False
        for dest in (BOOT_SCRIPT, BOOT_UNIT, SOUND_RULE):
            if self._regular(dest) is None:
                return False
        bt = self._regular(PHONE_BT)
        if bt is None or bt.strip() != address:
            return False
        if not guard_mod.rule_ok(address, ROOT):
            return False
        return not self._rule_missing()

    def need(self):
        if not self.installed():
            return {"code": "sound_rule_missing", "text": TEXT["rule_missing"], "action": "setup",
                    "label": "Set up"}
        return None

    def names(self):
        return ["calls"] if self.installed() else []

    def takes_call(self):
        return bool(self.names())

    def state(self):
        if not self.installed() or self.calls is None:
            return {"calls": None}
        return {"calls": self.calls.state()}

    def _note(self, event, code):
        common.log("option_note", "calls", event, code)

    def start(self):
        if not self.installed():
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self.task = self.svc.spawn(self._start())

    async def _start(self):
        try:
            if not await self.guard.start():
                return
            self.calls.address = self.guard.address
            await self.calls.start()
        except Exception:
            self._note("call", "failed")

    async def stop(self):
        task, self.task = self.task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.gather(task, return_exceptions=True)
        for part in (self.calls, self.guard):
            if part is None:
                continue
            try:
                await part.stop()
            except Exception:
                self._note("call", "failed")

    def _guard_changed(self, unlocked):
        if self.calls is not None:
            self.calls.set_locked(not unlocked)

    def locked_changed(self):
        locked = self.svc.locked()
        if self.calls is not None:
            self.calls.set_locked(locked is not False)
        if self.guard is not None:
            self.guard.set_locked(locked)

    def woke(self):
        if self.guard is not None:
            self.guard.woke()

    def message(self, side, m):
        if side == "app" and self.calls is not None:
            self.calls.app(m)

    def disconnected(self, side):
        if side == "app" and self.calls is not None:
            self.calls.app_disconnected()

    def command(self, cmd, said):
        if not (isinstance(cmd, list) and len(cmd) == 3 and cmd[0] == "call"
                and isinstance(cmd[1], str) and ID.fullmatch(cmd[1]) and cmd[2] in VERBS):
            return False, "That command wasn't understood."
        if not self.installed() or self.calls is None:
            return False, TEXT["rule_missing"]
        return self.calls.command(cmd)

    def _deliver(self, decisions):
        alerts = self.svc.part("alerts")
        for d in decisions:
            what = d.get("do")
            if what == "popup" and alerts is not None:
                alerts.popup(d["key"], d["body"], d["buttons"], d.get("app_name"), d.get("headline"),
                             d.get("bypass", False), d.get("timeout_ms"), d.get("replace"), click=False)
            elif what == "close" and alerts is not None:
                alerts.close(d["key"])
            elif what == "panel" and alerts is not None:
                alerts.show_panel()
            elif what == "publish":
                self.svc.publish()
            elif what == "say":
                tell = getattr(self.svc, "tell", None)
                if callable(tell):
                    tell(d["text"], True)
                else:
                    alerting = self.svc.part("alerting")
                    if alerting is not None:
                        alerting.say(d["text"])
