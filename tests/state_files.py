# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What the service keeps from before it stopped: a lock note is not trusted at start, a socket a kill left behind
is removed, and a part's fault is logged once in a minute, not at every write of the state."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402


def lock_note_not_trusted():
    box = L.Box()
    box.pocketside_run.mkdir(parents=True, exist_ok=True)
    (box.pocketside_run / "locked").write_text("no")
    box.start()
    try:
        L.check("a lock note from before the stop: the state says locked until the bar says otherwise",
                box.state() is not None and box.state().get("locked") is True, (box.state() or {}).get("locked"))
    finally:
        box.close()


def stale_socket_removed():
    box = L.Box()
    box.pocketside_run.mkdir(parents=True, exist_ok=True)
    (box.pocketside_run / "ctl.sock").write_text("left by a kill\n")
    box.start(wait_up=False)
    try:
        ok = L.until(10, lambda: box.up())
        L.check("a socket a kill left behind: the service starts", bool(ok), box.log()[-200:])
    finally:
        box.close()


def fault_logged_once():
    box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")})
    (box.fake_dir / "bad_state").write_text("")
    box.start()
    try:
        for _ in range(5):
            box.cli("reconnect")
        n = box.log().count("screen failed in state (TypeError)")
        L.check("a part whose state fails at every write: the fault is logged once a minute", n == 1, n)
    finally:
        box.close()


lock_note_not_trusted()
stale_socket_removed()
fault_logged_once()
L.finish()
