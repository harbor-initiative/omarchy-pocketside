# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Do Not Disturb on this computer quiets the phone through a lease.

The word comes from the core's dnd_changed hook. While Do Not Disturb is on here and the computer is unlocked the
phone is given a 1,800 s lease, renewed every 600 s; off here rings it again at once. A lock or sleep cuts a longer
lease to 120 s and never lengthens one. Stopping cuts a longer lease to 120 s so the phone does not ring during a
restart. At rest this part has no timer, no child and no file; the first-time notice is remembered in quiet.json."""
import asyncio
import contextlib
import json
import time

import common
from common import log
from parts import Part

LEASE, LOCK_LEASE, RENEW = 1800, 120, 600

TEXT = {
    "no_quiet": "Your phone couldn't go quiet. Run pocketside setup.",
    "quiet": "Your phone is quiet too. Calls won't ring.",
    "keep": "Keep it ringing",
}


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)        # goes on while asleep, as the phone's lease does


class Timer:
    """One call later, taken back by the next."""

    def __init__(self, svc):
        self.svc, self.handle = svc, None

    def set(self, seconds, coro):
        self.cancel()
        self.handle = asyncio.get_running_loop().call_later(seconds, lambda: self.svc.spawn(coro()))

    def cancel(self):
        if self.handle:
            self.handle.cancel()
            self.handle = None


class Option(Part):
    def __init__(self, svc):
        super().__init__(svc)
        self.file = common.STATE / "quiet.json"
        self.told = {"quiet": False}
        with contextlib.suppress(OSError, ValueError, AttributeError, RecursionError):
            for name, value in json.loads(self.file.read_text()).items():
                if name in self.told:
                    self.told[name] = value is True
        self.dnd = False                 # Do Not Disturb here, as last heard from the core
        self.locked = None               # as last heard: acted on when it changes
        self.until = 0.0                 # boottime at which the phone's lease ends, as the app confirmed it
        self.leased = False              # a lease was asked for and not ended
        self.ends = 0.0                  # when the last lease that was asked for is over (boot clock)
        self.owed = None                 # not said, the app was away: "off", or "lock" for the short lease
        self.seq = 0                     # counts asks: an answer from before the last one is ignored
        self.quiet_said = False
        self.renew_timer = Timer(svc)

    # ---------- what the service asks

    def _left_out(self):
        """The person left the phone's app out at setup: an app option that was on stays on but is not ready."""
        return self.svc.setting("alerts") is False

    def names(self):
        if self._left_out():
            return []
        return ["quiet"] if "quiet" in self.svc.link.can["app"] else []

    def phone(self):
        return {"quiet": not self._left_out() and "quiet" in self.svc.link.can["app"]
                and boottime() < self.until}

    def state(self):
        now = boottime()
        on = not self._left_out() and now < self.until
        return {"quiet": {"on": on, "until": int(time.time() + (self.until - now)) if on else 0}}

    def dnd_changed(self, on):
        self.dnd = on is True
        self.quiet_sync()

    def connected(self, side):
        if side == "app":
            self.quiet_sync(connected=True)

    def disconnected(self, side):
        if side == "app":
            self.seq += 1               # no late answer counts
            self.until = 0.0
            self.renew_timer.cancel()

    def locked_changed(self):
        locked = self.svc.locked()
        if locked == self.locked:       # the bar says it again and again
            return
        self.locked = locked
        if locked is False:
            self.quiet_sync()
        else:
            self.renew_timer.cancel()
            if locked and self.leased:
                if "quiet" in self.svc.link.can["app"]:
                    if self.ends > boottime() + LOCK_LEASE:
                        self.quiet_send(True, LOCK_LEASE)
                elif self.owed is None:
                    self.owed = "lock"

    def woke(self):
        """After sleep: cut a lease that reaches past the short one; never lengthen, and renew one that ran out."""
        if not self.quiet_wanted():
            return
        now = boottime()
        if self.leased and self.ends > now + LOCK_LEASE:
            self.quiet_send(True, LOCK_LEASE)
        elif self.leased and self.ends <= now and self.svc.locked() is False:
            self.quiet_sync()

    def message(self, side, m):
        if side == "app" and m.get("type") == "quiet" and m.get("on") is False:
            self.seq += 1               # an answer from before this, not looked at yet, no longer counts
            self.until = 0.0
            log("option_note", "quiet", "phone", "refused")
            self.svc.publish()

    async def stop(self):
        self.renew_timer.cancel()
        self.seq += 1
        if self.leased and self.ends > boottime() + LOCK_LEASE and "quiet" in self.svc.link.can["app"]:
            # not "off": after a restart the phone must not ring in between. A shorter lease is left as it is.
            alerting = self.svc.part("alerting")
            if alerting is not None:
                with contextlib.suppress(Exception):
                    await alerting.ask("quiet", 1, on=True, **{"for": LOCK_LEASE})

    # ---------- the lease

    def quiet_wanted(self):
        return bool(self.dnd and self.svc.option("quiet") and not self._left_out())

    def quiet_sync(self, connected=False):
        """Make the phone match: on for a lease while wanted and someone is here, off at once when not."""
        self.renew_timer.cancel()
        wanted = self.quiet_wanted()
        if "quiet" not in self.svc.link.can["app"]:
            if self.leased and not wanted:
                self.owed = "off"
            return
        owed, self.owed = self.owed, None
        if owed == "off" and wanted:            # an "off" there by the user lasts until ours: this is a new quiet
            self.quiet_send(False)
        elif owed == "lock" and wanted and self.svc.locked() is not False:
            if self.ends > boottime() + LOCK_LEASE:         # only ever sooner: nobody is here to miss a call
                self.quiet_send(True, LOCK_LEASE)
            return
        if not wanted:
            if self.leased or connected:        # a lease from before a restart or a lost link ends too
                self.quiet_send(False)
        elif self.svc.locked() is False:
            self.quiet_send(True, LEASE)

    def quiet_send(self, on, seconds=0):
        self.seq += 1
        self.leased = on
        self.ends = boottime() + seconds if on else 0.0
        if not on:
            self.until = 0.0
            self.renew_timer.cancel()
            self.svc.publish()
        elif seconds == LEASE:
            self.renew_timer.set(RENEW, self.renew)
        else:
            self.renew_timer.cancel()
        self.svc.spawn(self.tell_app(self.seq, on, seconds))

    async def renew(self):
        self.quiet_sync()

    async def tell_app(self, seq, on, seconds):
        sent = boottime()
        alerting = self.svc.part("alerting")
        if alerting is None:
            return
        m = await alerting.ask("quiet", on=on, **({"for": seconds} if on else {}))
        if seq != self.seq or not on:
            return
        if m is None:
            return                      # what was confirmed before runs out by itself
        if m.get("ok") is not True:
            self.until, self.leased = 0.0, False
            self.renew_timer.cancel()
            log("option_note", "quiet", "phone", "refused")
            self.svc.publish()
            if not self.quiet_said and m.get("error") == "no_access":
                self.quiet_said = True
                self.quiet_card("quiet:fault", TEXT["no_quiet"], [])
            return
        # "on" false: the user switched ours off there, and that holds until our next off. Renewing does no harm
        ours = m.get("on", True) is True
        self.until = sent + seconds if ours else 0.0
        self.svc.publish()
        if ours and not self.told["quiet"] and self.svc.locked() is False:
            self.quiet_card("quiet", TEXT["quiet"],
                            [{"label": TEXT["keep"], "cmd": ["option", "quiet", "off"]}])
            self.told["quiet"] = True
            self.save()

    def save(self):
        try:
            common.private_dir(common.STATE)
            common.write_file(self.file, json.dumps(self.told))
        except OSError:
            pass

    def quiet_card(self, key, body, buttons):
        """A card that Do Not Disturb lets through."""
        if self.svc.locked() is not False:
            return
        alerts = self.svc.part("alerts")
        if alerts is not None:
            alerts.popup(key, body, buttons, self.svc.loud())
