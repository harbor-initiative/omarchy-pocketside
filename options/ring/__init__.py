# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Make the phone ring loudly for 30 seconds from here, also while it is locked or on silent.

The alarm's volume is restored by the phone, unless the person changed it meanwhile. The computer only asks the
app to start or stop the sound and follows its `ringing` messages. At rest there is no timer and no state file."""
import asyncio
import contextlib

import common
from parts import Part

ASK_LIMIT = 5                   # s to wait for the app's answer before "didn't ring"
STOP_LIMIT = 2                  # s to wait while stopping, inside the 5 s a stop may take

TEXT = {
    "no_phone": "Can't reach your phone.",
    "failed": "Your phone didn't ring. Try again.",
    "left_out": "Find my phone needs Pocketside's app on your phone. Put it in with: pocketside setup app",
    "old": common.LINK_TEXT["phone_old"],
}


class Option(Part):
    COMMANDS = ("ring",)

    def __init__(self, svc):
        super().__init__(svc)
        self.ringing = False
        self.active = False              # a ring was asked for and not stopped yet
        self.task = None
        self.stopped = False

    def names(self):
        app = self.svc.part("alerting")
        if self.svc.setting("alerts") is False:
            return []
        if app is None or not app.connected() or "ring" not in self.svc.link.can["app"]:
            return []
        return ["ring"]

    def state(self):
        return {"ring": {"ringing": self.ringing}}

    def message(self, side, m):
        if side == "app" and m.get("type") == "ringing" and isinstance(m.get("on"), bool):
            self.ringing = self.active = m["on"]
            self.svc.publish()

    def disconnected(self, side):
        if side == "app":
            self.ringing = self.active = False
            self.svc.publish()

    async def stop(self):
        self.stopped = True
        task, self.task = self.task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.gather(task, return_exceptions=True)
        app = self.svc.part("alerting")
        if ((self.active or self.ringing) and app is not None and app.connected()
                and "ring" in self.svc.link.can["app"]):
            with contextlib.suppress(Exception):
                await app.ask("ring", limit=STOP_LIMIT, on=False)
        self.ringing = self.active = False
        self.svc.publish()

    def command(self, cmd, said):
        match cmd:
            case ["ring", ("on" | "off") as verb]:
                return self.ask(verb == "on")
        return False, "That command wasn't understood."

    def ask(self, on):
        if self.svc.setting("alerts") is False:
            return False, TEXT["left_out"]
        app = self.svc.part("alerting")
        if app is None or not app.connected():
            return False, TEXT["no_phone"]
        if "ring" not in self.svc.link.can["app"]:
            return False, TEXT["old"]
        if on:
            self.active = True
        self.task = self.svc.spawn(self.send(on))
        return True, ""

    async def send(self, on):
        app = self.svc.part("alerting")
        try:
            m = await app.ask("ring", limit=ASK_LIMIT, on=on)
        except Exception:
            m = None
        if self.stopped:
            return
        if m is not None and m.get("ok") is True:
            if not on:
                self.ringing = self.active = False
                self.svc.publish()
            return
        if m is not None and not on:
            self.active = self.ringing
        elif m is not None and not self.ringing:
            self.active = False
        try:
            app.say(TEXT["failed"])
        except Exception:
            pass
