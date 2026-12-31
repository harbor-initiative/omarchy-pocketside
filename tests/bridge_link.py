# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The link of the phone program, on a computer: the first line, the pinned certificate, the verbs of the core and
their fields, the lines it refuses (hostile, wrong, too long), repeated ids, and the unknown verbs."""
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
VERSION = (HERE.parent / "phone/VERSION").read_text().strip()


# What dumpsys display prints for a phone with rounded corners: the largest radius is 113 px.
ROUNDED_CORNERS = """  DisplayDeviceInfo{"Built-in screen": 1080 x 2340}
    RoundedCorner{position=TopLeft, radius=113, center=Point(113, 113)}
    RoundedCorner{position=TopRight, radius=99, center=Point(967, 113)}
    RoundedCorner{position=BottomLeft, radius=44, center=Point(44, 2296)}
"""


def send_raw(h, data):
    h.control.sendall(data)


def main():
    h = hub.Hub().start()
    try:
        first = h.first
        L.check("the first line carries v 1, proto 1, the version, who bridge, stream control",
                first.get("v") == 1 and first.get("proto") == 1 and first.get("version") == VERSION
                and first.get("who") == "bridge" and first.get("stream") == "control", first)
        L.check("the first line carries a boot id of hex", re.fullmatch(r"[0-9a-f]{8,32}", str(first.get("boot", ""))) is not None,
                first.get("boot"))
        L.check("the first line has no other fields", set(first) == {"v", "proto", "version", "who", "stream", "boot"},
                sorted(first))

        r = h.ask("ping")
        L.check("ping is answered ok", r and r.get("ok") is True and r.get("re"), r)
        types = {"build": str, "charging": bool, "net": str, "screen": bool, "sound": bool, "can": list, "zone": str}
        L.check("ping's fields have their types",
                r and all(isinstance(r.get(k), t) for k, t in types.items()), r)
        L.check("ping's can lists the core's own names",
                r and {"open-link", "newest"} <= set(r.get("can", [])), r and r.get("can"))

        r = h.ask("ping", extra="x")
        L.check("a verb with a field it does not take is bad_argument", r and r.get("error") == "bad_argument", r)
        r = h.ask("wake", extra=1)
        L.check("wake with an extra field is bad_argument", r and r.get("error") == "bad_argument", r)
        h.phone_file("name.txt", "Example\u202ePhone\u0001 name\n")      # a right-to-left mark and a control character
        h.phone_file("display.txt", ROUNDED_CORNERS)
        r = h.ask("hello", options=[])
        L.check("hello names the phone plainly: no control or right-to-left character",
                r and r.get("name") == "ExamplePhone name", r and r.get("name"))
        L.check("hello gives the largest rounded corner of the screen, in px",
                r and r.get("corner") == 113, r and r.get("corner"))
        h.phone_file("device.json", {"fail": True})                        # the phone's model call throws
        r = h.ask("hello", options=[], limit=8)
        L.check("a hello whose device call fails is answered failed, not left without an answer",
                r and r.get("ok") is False and r.get("error") == "failed", r)
        h.phone_file("device.json", {})
        r = h.ask("hello", options=[])
        L.check("hello answers ok again once the device call works", r and r.get("ok") is True, r)
        r = h.ask("dismiss-keyguard")
        L.check("dismiss-keyguard is not a verb: unknown_verb", r and r.get("error") == "unknown_verb", r)
        r = h.ask("no-such-verb")
        L.check("a verb nobody has is unknown_verb", r and r.get("error") == "unknown_verb", r)

        h.messages.clear()
        h.send({"id": "abc", "do": "ping"})                         # too short
        h.send({"id": "a" * 33, "do": "ping"})                      # too long
        h.send({"id": 5, "do": "ping"})                             # not a string
        h.send({"id": "ABCDEF12", "do": "ping"})                    # capitals are not an id
        h.send({"do": "ping"})                                      # no id
        time.sleep(0.8)
        L.check("ids that are not 8 to 32 lower hex characters get no answer", h.messages == [], h.messages)

        send_raw(h, b"this is not json\n")
        send_raw(h, b"[1,2,3]\n")
        send_raw(h, b'{"id":"0123abcd","do":5}\n')
        time.sleep(0.5)
        r = h.ask("ping")
        L.check("lines that are not objects, or whose do is not text, are ignored and the link stays up",
                r and r.get("ok") is True and h.links == 1, (r, h.links))

        rid = "0123456789abcdef"
        h.messages.clear()
        h.send({"id": rid, "do": "ping"})
        h.send({"id": rid, "do": "ping"})
        h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 5)
        L.check("ping, which only asks, answers a repeated id again each time",
                sum(1 for m in h.messages if m.get("re") == rid and m.get("ok") is True) == 2,
                [m.get("re") for m in h.messages])

        h.messages.clear()
        send_raw(h, b"x" * 70000 + b"\n")
        L.check("a line of more than 64 KB ends the link", h.wait(lambda: h.control is None or h.links >= 2, 6), h.links)
        L.check("the bridge comes back on a new link after a line too long", h.wait(lambda: h.links >= 2, 20), h.links)
        r = h.ask("ping")
        L.check("the new link answers ping", r and r.get("ok") is True, r)

        h.kill_bridge()
        (h.bridge / "computer.crt").write_text(make_stranger(h.root))
        h.launch()
        time.sleep(8)
        L.check("a bridge that does not trust the computer's certificate makes no link", h.first is None,
                h.first)
    finally:
        h.close()


def make_stranger(folder):
    """Another certificate, which the bridge is not to trust: made here, never a real one."""
    key, cert = folder / "stranger.key", folder / "stranger.crt"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                    "-days", "1", "-subj", "/CN=stranger", "-keyout", str(key), "-out", str(cert)],
                   check=True, capture_output=True)
    return cert.read_text()


main()
L.finish()
