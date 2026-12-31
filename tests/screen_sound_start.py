# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Sound switched off while the window is starting: the phone's sound must not reach scrcpy. The fake scrcpy shows
its picture first and connects the sound only when the test says go. With sound left on, the phone's sound does
reach it (the control case), so the empty result after the switch-off means something."""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

PHONE = {"width": 1080, "height": 2340, "corner": 108}


def run(switch_off, oversize=False):
    """One start: the picture comes, the sound waits for the go; returns what scrcpy's sound socket received. With
    `oversize`, a packet of 100 000 bytes follows the codec on the phone's sound stream: it must not get through."""
    box = W.new_box(mode="hold_sound")
    phone = None
    try:
        phone = W.start_phone(box, **PHONE)
        box.command(["screen", "open"])
        opened = W.wait_screen(box, "open")
        if oversize:
            streams = L.until(5, lambda: next(iter(phone.streams.values()), None), 0.02)   # stored when all are up
            stream = streams[6]                                 # the sound stream's end on the phone's side
            stream.sendall(struct.pack(">QI", 0, 100000) + b"a" * 100000)
        if switch_off:
            box.command(["sound", "off"])
        (box.fake_dir / "go").write_text("go")
        heard = L.until(15, lambda: (box.fake_dir / "sound.bin").exists() and (box.fake_dir / "sound.bin").read_bytes()
                        if (box.fake_dir / "sound.bin").exists() else None, 0.05)
        still = W.screen(box)["state"]
        return {"opened": bool(opened), "heard": heard, "state": still, "sound": (box.state() or {}).get("sound")}
    finally:
        if phone:
            phone.close()
        box.close()


control = run(switch_off=False)
L.check("control: with sound on, the phone's sound reaches scrcpy's sound socket",
        control["opened"] and control["heard"] is not None and control["heard"].startswith(b"opus"),
        (control["state"], control["sound"], control["heard"]))

race = run(switch_off=True)
L.check("sound switched off while starting: scrcpy's sound socket gets nothing",
        race["opened"] and race["heard"] == b"", (race["state"], race["sound"], race["heard"]))
L.check("the window stays open with its picture when the sound is off", race["state"] == "open", race["state"])

big = run(switch_off=False, oversize=True)
L.check("a sound packet over 64 KiB: it is not sent on (the codec only)",
        big["heard"] == b"opus", (big["state"], len(big["heard"] or b"")))
L.finish()
