# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The setup road of one running service. recover() starts setup with --auto and reads its code: each code, a child
that dies, one that prints nothing and one that hangs (ended at the limit, with what it started) leave the service
running and say what they should. A repair that finds the lock held by a terminal's setup leaves quietly, and the
control socket has no setup command."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

SETUP = str(L.FAKE / "setup")
LIMIT = 2                                   # s, for the --auto setup: its hang is ended at this


def alive(pid):
    """A process that exists and has not ended (a zombie has ended)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def mode(box, flag, value):
    (box.fake_dir / f"{flag}.mode").write_text(value)


def calls(box, flag):
    p = box.fake_dir / "setup.log"
    return [x for x in p.read_text().splitlines() if x.endswith(flag)] if p.exists() else []


def runs(box):
    return box.proc.poll() is None and box.command(["status"])[0]


box = L.Box(patch={"common.APP": SETUP, "common.SETUP_AUTO_LIMIT": LIMIT}, network="wifi").start()
try:
    ok, _ = box.command(["locked", "no"])
    L.check("setup road: the screen is unlocked, so recover() may try", ok)

    # recover(): what the code asks, and that the service goes on
    cases = [
        ("code:", "started", "bridge_down"),
        ("code:bridge_down", "bridge_down", "bridge_down"),
        ("code:phone_unreachable", "phone_unreachable", None),     # held: shown only with the alerts app connected
        ("code:setup", "setup", "setup"),
        ("die", "failed", None),
        ("silent", "failed", None),
    ]
    for value, form, need in cases:
        before = box.log().count(f"phone's helper ({form})")
        mode(box, "auto", value)
        L.until(12, lambda: box.log().count(f"phone's helper ({form})") > before)
        time.sleep(0.3)                     # the state is written just after the line
        s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == need, 6) if need else box.wait_state(
            lambda s: s.get("needs") is None, 6)
        L.check(f"recover with {value!r}: asks for {need or 'nothing'}", bool(s), s and s.get("needs"))
        L.check(f"recover with {value!r}: the service is still running", runs(box))

    # a hang: the child is ended at the limit, and what it started with it
    mode(box, "auto", "hang")
    before = box.log().count("phone's helper (failed)")
    L.until(12, lambda: box.log().count("phone's helper (failed)") > before)
    mode(box, "auto", "silent")
    pid = int((box.fake_dir / "child.pid").read_text())
    L.check("recover with a hang: what the child started is ended at the limit", L.until(5, lambda: not alive(pid)))
    L.check("recover with a hang: the service is still running", runs(box))

    # the control socket has no setup command: it is refused, and nothing is started from it
    n_auto = len(calls(box, "--auto"))
    ok, text = box.command(["setup"])
    L.check("the control socket refuses a setup command", not ok, text)
    time.sleep(0.5)
    L.check("a refused setup command starts nothing", len(calls(box, "--auto")) == n_auto and runs(box))

    # a repair that finds the lock held by a terminal's setup leaves quietly: no sentence, and it is tried again
    mode(box, "auto", "busy")
    before = box.log().count("busy")
    L.check("a repair that finds the lock held is tried again later",
            L.until(15, lambda: box.log().count("busy") > before))
    L.check("a repair that finds the lock held shows no need", (box.state().get("needs") is None) and runs(box),
            box.state().get("needs"))
    mode(box, "auto", "silent")
    L.check("the service is still running after the setup road", runs(box))

    ok, text = box.command(["say"])
    L.check("say with nothing to say is refused", not ok and text == "Say one line of up to 300 characters.", text)
    ok, text = box.command(["set", "size", "huge"])
    L.check("set refuses a value that is not allowed", not ok and text == "That value isn't allowed here.", text)
    ok, text = box.command(["set", "photos-folder", "relative/path"])
    L.check("a folder that is not an absolute path is refused", not ok and text == "That value isn't allowed here.", text)
    ok, text = box.command(["set", "photos-folder", "/srv/example/Photos"])
    L.check("an absolute folder is kept in settings", ok and json.loads((box.config / "settings.json").read_text())[
        "folders"]["photos"] == "/srv/example/Photos", text)
finally:
    box.close()
L.finish()
