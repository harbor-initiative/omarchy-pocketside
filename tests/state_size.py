# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The state file is never longer than its limit, whatever a part puts in it: through a running service, a key of a
part that is too big is left out, the log says how many keys went, and it says so once while the state stays over;
a key that fits again comes back."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
sys.path.insert(0, str(L.SERVICE))
import service  # noqa: E402

box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
try:
    (box.fake_dir / "huge.size").write_text(str(service.STATE_MAX * 2))
    box.command(["locked", "no"])
    raw = (box.pocketside_run / "state.json").read_text()
    L.check("a key twice the limit: the state is written, and it is within the limit", len(raw) <= service.STATE_MAX,
            len(raw))
    L.check("the big key is left out, the rest is there", "huge" not in json.loads(raw)
            and "ready" in json.loads(raw), sorted(json.loads(raw)))
    L.check("the log says one key was left out", box.log().count("state over its size, 1 keys left out") == 1)
    box.command(["locked", "yes"])
    box.command(["locked", "no"])
    L.check("it stays over: the log does not say it again", box.log().count("state over its size") == 1)
    (box.fake_dir / "huge.size").write_text("10")
    box.command(["locked", "yes"])
    s = box.state() or {}
    L.check("a key that fits again is in the state", len(s.get("huge", "")) == 10, len(s.get("huge", "")))
    L.check("the service is still running", box.proc.poll() is None and box.command(["status"])[0])

    os.chmod(box.pocketside_run, 0o500)                  # the state cannot be written from here on
    box.command(["set", "size", "small"])
    L.check("a state that cannot be written is said once in the log, and the service goes on",
            box.log().count("cannot write the state file (EACCES)") == 1 and box.proc.poll() is None)
    box.command(["set", "size", "large"])
    L.check("it is said once, not at every change", box.log().count("cannot write the state file") == 1)
    os.chmod(box.pocketside_run, 0o700)
    box.command(["set", "size", "auto"])
    L.check("once the folder is writable again, the state is written", bool(box.state())
            and box.state().get("ready") is not None)
finally:
    box.close()
L.finish()
