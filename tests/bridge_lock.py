# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock of the phone, as the program reports it: a lock line after each hello on a link and after each change,
with only the locked and secure flags, and the options told when the lock changes."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def is_lock(m):
    return m.get("type") == "lock"


def main():
    h = hub.Hub().start(options=["alpha"])
    try:
        h.phone_file("lock.json", {"locked": True, "secure": True})
        time.sleep(1.0)
        L.check("no lock line before the first hello on a link", not any(is_lock(m) for m in h.messages), h.messages)

        r = h.ask("hello", options=["alpha"])
        L.check("hello is answered ok", r and r.get("ok") is True, r)
        line = h.signal(is_lock, 5)
        L.check("after hello there is a lock line: locked and secure as the phone says",
                line and line.get("locked") is True and line.get("secure") is True, line)
        L.check("the lock line has only type, locked and secure", line and set(line) == {"type", "locked", "secure"}, line)
        msgs = list(h.messages)
        at_reply = next((i for i, m in enumerate(msgs) if m.get("re") == r.get("re")), None)
        at_lock = next((i for i, m in enumerate(msgs) if is_lock(m)), None)
        L.check("the lock line comes after the answer to hello", at_reply is not None and at_lock is not None and at_lock > at_reply,
                (at_reply, at_lock))

        h.phone_file("lock.json", {"locked": False, "secure": True})
        line = h.signal(lambda m: is_lock(m) and m.get("locked") is False, 6)
        L.check("a change to unlocked is sent as a lock line", line and line.get("secure") is True, line)
        h.wait(lambda: "alpha look true" in h.options_log(), 5)
        L.check("the options are told when the phone is unlocked", h.options_log().count("alpha look true") == 1,
                h.options_log())

        h.phone_file("lock.json", {"locked": False, "secure": False})
        line = h.signal(lambda m: is_lock(m) and m.get("secure") is False, 6)
        L.check("a change of secure is sent too", line and line.get("locked") is False, line)
        time.sleep(0.5)
        L.check("a change of secure alone does not tell the options again",
                h.options_log().count("alpha look true") == 1 and "alpha look false" not in h.options_log(), h.options_log())

        n = sum(1 for m in h.messages if is_lock(m))
        time.sleep(3.0)
        L.check("nothing is sent while the lock stays as it is",
                sum(1 for m in h.messages if is_lock(m)) == n, n)

        h.phone_file("lock.json", {"locked": True, "secure": False})
        line = h.signal(lambda m: is_lock(m) and m.get("locked") is True and m.get("secure") is False, 6)
        h.wait(lambda: "alpha look false" in h.options_log(), 5)
        L.check("locking again is sent, and the options are told it is locked",
                line is not None and h.options_log().count("alpha look false") == 1, h.options_log())
    finally:
        h.close()


main()
L.finish()
