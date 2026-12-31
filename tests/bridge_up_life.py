# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stop during a slow hello still calls the option's stop; stopAll does not run an option's stop beside a take; and
running() is not asked after stop()."""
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


def wait_exit(h, limit=10):
    try:
        return h.proc.wait(limit)
    except Exception:
        return None


def slow_start_is_stopped():
    h = hub.Hub().start(options=["slowstart"])
    try:
        h.send({"id": secrets.token_hex(16), "do": "hello", "options": ["slowstart"]})
        L.check("the option's five-second start begins",
                h.wait(lambda: "slowstart start" in h.options_log(), 5) is not None, h.options_log())
        rid = secrets.token_hex(16)
        h.send({"id": rid, "do": "stop"})
        r = h.answer(rid, 5)
        L.check("stop during a slow hello is answered ok", r and r.get("ok") is True, r)
        code = wait_exit(h)
        L.check("the program ends within 10 s, with code 0", code == 0, code)
        L.check("the option whose start was still running is stopped before the program ends",
                "slowstart stop" in h.options_log(), h.options_log())
    finally:
        h.close()


def stop_not_beside_take():
    h = hub.Hub().start(options=["workopt"])
    try:
        r = h.ask("hello", options=["workopt"])
        L.check("workopt loads", r and r.get("failed") == [], r)
        h.send({"id": secrets.token_hex(16), "do": "slow"})
        L.check("the option's take starts", h.wait(lambda: "workopt take-start" in h.options_log(), 5) is not None,
                h.options_log())
        rid = secrets.token_hex(16)
        h.send({"id": rid, "do": "stop"})
        r = h.answer(rid, 5)
        L.check("stop while a take runs is answered ok", r and r.get("ok") is True, r)
        code = wait_exit(h)
        log = h.options_log()
        L.check("the take ends before the option's stop starts: stop does not run beside take",
                code == 0 and "workopt take-end" in log and "workopt stop" in log
                and log.index("workopt take-end") < log.index("workopt stop"), (code, log))
    finally:
        h.close()


def no_running_after_stop():
    h = hub.Hub().start(options=["raceopt"])
    try:
        r = h.ask("hello", options=["raceopt"], limit=5)
        L.check("raceopt loads while up() waits", r and r.get("failed") == [], r)
        L.check("the option's up() question is under way", h.wait(lambda: "raceopt up-start" in h.options_log(), 5)
                is not None, h.options_log())
        rid = secrets.token_hex(16)
        h.send({"id": rid, "do": "stop"})
        L.check("stop reaches the option while up() is still waiting",
                h.wait(lambda: "raceopt stop" in h.options_log(), 6) is not None, h.options_log())
        h.phone_file("up-go", "")
        code = wait_exit(h)
        L.check("the program ends with code 0", code == 0, code)
        L.check("running() is not called if stop() ran while up() was under way",
                "raceopt up-end" in h.options_log() and "raceopt running" not in h.options_log(), h.options_log())
    finally:
        h.close()


slow_start_is_stopped()
stop_not_beside_take()
no_running_after_stop()
L.finish()
