# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window of the phone program, on a computer: open-window switches the program's alert permission on, close-window
switches it off again, a window that stays open is closed by itself, a refused permission is failed, a link that goes
closes the window at once, and a permission that is refused when the program leaves is tried again until it works."""
import socket
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
PACKAGE = "io.github.harbor_initiative.pocketside"


def appops(h):
    return [c[1:] for c in h.calls_of("cmd") if c[1:3] == ["appops", "set"]]


def main():
    h = hub.Hub().start()
    try:
        perms = appops(h)
        L.check("the program changes no alert permission at its start", perms == [], perms)
        r = h.ask("open-window")
        L.check("open-window answers ok", r and r.get("ok") is True, r)
        L.check("open-window allows the alert permission for the app, and changes nothing before it",
                appops(h)[0] == ["appops", "set", PACKAGE, "SYSTEM_ALERT_WINDOW", "allow"], appops(h))

        r = h.ask("close-window")
        L.check("close-window answers ok", r and r.get("ok") is True, r)
        L.check("close-window puts the permission back to the default",
                any(c[-1] == "default" for c in appops(h)), appops(h))

        before = sum(1 for c in appops(h) if c[-1] == "default")
        r = h.ask("open-window")
        L.check("open-window again answers ok", r and r.get("ok") is True, r)
        h.wait(lambda: sum(1 for c in appops(h) if c[-1] == "default") > before, 12)
        L.check("a window that stays open is closed by the program itself",
                sum(1 for c in appops(h) if c[-1] == "default") > before, appops(h))

        h.phone_file("appops-refused.txt", "")
        r = h.ask("open-window")
        L.check("a refused permission is failed, and the window is not left open",
                r and r.get("error") == "failed" and appops(h)[-1][-1] == "default", (r, appops(h)[-1:]))
        (h.phone / "appops-refused.txt").unlink()

        r = h.ask("open-window", extra=1)
        L.check("open-window with a field it does not take is bad_argument", r and r.get("error") == "bad_argument", r)
        h.wait(lambda: h.control is not None, 5)
        r = h.ask("open-window")
        before = sum(1 for c in appops(h) if c[-1] == "default")
        h.control.shutdown(socket.SHUT_RDWR)          # the link goes: the window must close at once, not after its 3 s
        L.check("a link that goes closes the window at once",
                h.wait(lambda: sum(1 for c in appops(h) if c[-1] == "default") > before, 1.5) is not None, appops(h)[-2:])
    finally:
        h.close()


def leave_retries():
    """A permission that is refused when the program leaves is tried again until it works, before the program exits."""
    h = hub.Hub().start()
    try:
        r = h.ask("open-window")
        time.sleep(4)                                 # the window closes by itself first
        (h.phone / "appops-default-refusals.txt").write_text("2")   # the next two "default" calls are refused
        r = h.ask("open-window")
        r = h.ask("stop")
        L.check("stop is answered ok", r and r.get("ok") is True, r)
        h.wait(lambda: sum(1 for c in appops(h) if c[-1] == "default") >= 3, 9)
        try:
            code = h.proc.wait(15)
        except Exception:
            code = None
        defaults = sum(1 for c in appops(h) if c[-1] == "default")
        L.check("a refused permission is tried again until it works: three default calls, the last one not refused",
                defaults >= 3 and (h.phone / "appops-default-refusals.txt").read_text().strip() == "0", (defaults, appops(h)[-3:]))
        L.check("the program leaves with code 0 once the permission is back", code == 0, code)
    finally:
        h.close()


main()
leave_retries()
L.finish()
