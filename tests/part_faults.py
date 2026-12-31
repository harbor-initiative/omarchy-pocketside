# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A part that fails when the service starts, or fails on a command, is logged as a fault and the service goes on
(quick): its command answers that it did not work, and the command socket and the state keep working."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")})
(box.fake_dir / "raise_start").write_text("")
(box.fake_dir / "raise_command").write_text("")
box.start()
try:
    s = box.wait_state(lambda s: s.get("ready") is not None, 8)
    L.check("a part that fails when started: the service is up", bool(s))
    L.check("the failure is logged with its hook and its kind", "screen failed in start (ValueError)" in box.log(),
            box.log()[-200:])
    ok, text = box.command(["echo"])
    L.check("a part that fails on a command answers that it did not work", not ok
            and text == "That didn't work. Try again.", text)
    L.check("the failure on a command is logged too", "screen failed in command (ValueError)" in box.log())
    L.check("the service is still running and answers", box.proc.poll() is None and box.command(["modules"])[0])
finally:
    box.close()
L.finish()
