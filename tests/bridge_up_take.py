# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An option that opens its window in a take: the answer goes out only once the window is known, so the very next
screen is refused; with the window closed, the screen starts."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
TICKET = "0123456789abcdef0123456789abcdef"
SOUND_OFF = ["3.3.4", "scid=0123abcd", "tunnel_forward=true", "audio=false", "max_size=1024"]

h = hub.Hub().start(options=["winopt"])
try:
    (h.bridge / "scrcpy-server.jar").write_bytes(b"not a real server")
    r = h.ask("hello", options=["winopt"])
    L.check("winopt loads", r and r.get("failed") == [], r)
    r = h.ask("open")
    L.check("open answers ok", r and r.get("ok") is True, r)
    r = h.ask("screen-start", args=SOUND_OFF, tickets=[TICKET] * 2)
    L.check("the very next screen is refused: the window the take opened is known before its answer goes out",
            r and r.get("error") == "failed", r)
    r = h.ask("close")
    L.check("close answers ok", r and r.get("ok") is True, r)
    r = h.ask("screen-start", args=SOUND_OFF, tickets=[TICKET] * 2)
    L.check("with the window closed, the screen starts", r and r.get("ok") is True, r)
    h.ask("screen-stop")
finally:
    h.close()
L.finish()
