# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stop ends the program within 10 s, whatever an option does: a start that never returns, a stop or a close that never
returns, a newer program that takes over, and a permission that is refused for ever. The alert permission goes back first."""
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()



def appops(h):
    return [c[1:] for c in h.calls_of("cmd") if c[1:3] == ["appops", "set"]]


def hello(h, name):
    rid = secrets.token_hex(16)
    h.send({"id": rid, "do": "hello", "options": [name]})
    return rid


def leaves(h, limit):
    try:
        return h.proc.wait(limit)
    except Exception:
        return None


def hung_start_then_stop():
    h = hub.Hub().start(options=["hungstart"])
    try:
        h.ask("open-window")
        hello(h, "hungstart")                         # its start never returns: the hello waits
        time.sleep(2)
        r = h.ask("stop")
        L.check("stop is answered ok", r and r.get("ok") is True, r)
        code = leaves(h, 10)
        L.check("with a start that never returns, the program ends within 10 s with code 0", code == 0, code)
        last = appops(h)[-1:] if appops(h) else []
        L.check("the alert permission went back before the end", last and last[0][-1] == "default", appops(h)[-2:])
    finally:
        h.close()


def hung_stop():
    h = hub.Hub().start(options=["hungstop"])
    try:
        r = h.ask("hello", options=["hungstop"])
        L.check("hungstop loads", r and r.get("failed") == [], r)
        h.ask("stop")
        code = leaves(h, 10)
        L.check("with a stop that never returns, the program ends within 10 s", code == 0, code)
        L.check("the stop was called", "hungstop stop" in h.options_log(), h.options_log())
    finally:
        h.close()


def hung_close():
    h = hub.Hub().start(options=["hungclose"])
    try:
        r = h.ask("hello", options=["hungclose"])
        L.check("hungclose loads", r and r.get("failed") == [], r)
        h.ask("stop")
        code = leaves(h, 10)
        L.check("with a close that never returns, the program ends within 10 s", code == 0, code)
        L.check("the option's stop is still called after the close that never returns",
                "hungclose stop" in h.options_log(), h.options_log())
    finally:
        h.close()


def newer_takes_over():
    h = hub.Hub().start(options=["hungstart"])
    try:
        h.ask("open-window")
        hello(h, "hungstart")
        time.sleep(2)
        (h.bridge / "pid").write_text("999999")       # another program has taken the folder
        code = leaves(h, 10)
        L.check("a newer program that takes over ends this one within 10 s", code == 0, code)
        L.check("the program says why it leaves", "leaving for a newer instance" in h.log(), h.log()[-200:])
    finally:
        h.close()


def refused_for_ever():
    h = hub.Hub().start()
    try:
        h.ask("open-window")
        (h.phone / "appops-default-refusals.txt").write_text("1000")   # the permission never goes back
        h.ask("stop")
        code = leaves(h, 15)
        L.check("a permission that is refused for ever does not hold the program: it ends within 15 s", code == 0, code)
    finally:
        h.close()


hung_start_then_stop()
hung_stop()
hung_close()
newer_takes_over()
refused_for_ever()
L.finish()
