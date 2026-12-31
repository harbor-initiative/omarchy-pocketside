# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The window's reactions to the phone and this computer: woke and a changed network (the window is broken and
opened once more, with " is back"), a lost connection (no reopen), the lock gate (waits as locked, then opens; a
window that is running ends), the PIN (the window stays and nothing unlocks the phone), a phone that refuses the
server, a picture that never comes, and sound that fails (the window is tried again without it)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402
from _window import new_box  # noqa: E402

SERVICE = Path(__file__).resolve().parents[1] / "service"

def titles(box):
    return ((W.window(box) or {}).get("args") or [""])[3] if (W.window(box) or {}).get("args") else ""


def test_woke_and_network():
    for how in ("woke", "net"):
        box = new_box()
        phone = W.start_phone(box, corner=108)
        try:
            box.command(["screen", "open"])
            W.wait_screen(box, "open")
            ok, _ = box.command(["probe", how])
            again = L.until(10, lambda: W.scrcpy_runs(box) == 2 and W.screen(box).get("state") == "open", 0.05)
            L.check(f"{how} while open: the window is broken and opened once more", ok and bool(again),
                    f"{ok} runs {W.scrcpy_runs(box)} {W.screen(box)}")
            L.check(f"{how} while open: the title says it is back",
                    titles(box) == "--window-title=Example phone is back", titles(box))
            time.sleep(2)
            L.check(f"{how} while open: the window is opened once only",
                    W.scrcpy_runs(box) == 2 and W.screen(box)["state"] == "open", str(W.scrcpy_runs(box)))
            box.command(["screen", "close"])
            W.wait_screen(box, "closed")
            box.command(["probe", how])
            time.sleep(1)
            L.check(f"{how} while closed: no window opens by itself", W.scrcpy_runs(box) == 2
                    and W.screen(box)["state"] == "closed", str(W.scrcpy_runs(box)))
        finally:
            phone.close()
            box.close()


def test_lost_connection():
    box = new_box()
    phone = W.start_phone(box, corner=108)
    try:
        box.command(["screen", "open"])
        W.wait_screen(box, "open")
        phone.close()
        lost = L.until(10, lambda: W.screen(box).get("error") is not None, 0.05)
        L.check("a lost connection: the state is closed with the lost-connection error",
                bool(lost) and W.screen(box)["state"] == "closed"
                and W.screen(box)["error"]["code"] == "screen_lost", str(W.screen(box)))
        phone = W.start_phone(box, corner=108)
        time.sleep(2)
        L.check("back after a lost connection: no window opens by itself",
                W.screen(box)["state"] == "closed" and W.scrcpy_runs(box) == 1, str(W.screen(box)))
    finally:
        phone.close()
        box.close()


def test_gate():
    box = new_box()
    phone = W.start_phone(box, corner=108)
    try:
        box.command(["probe", "refuse"])
        box.command(["screen", "open"])
        locked = L.until(5, lambda: W.screen(box).get("state") == "locked", 0.05)
        time.sleep(1)
        L.check("the lock gate refuses: the state is locked and no window is started",
                bool(locked) and W.scrcpy_runs(box) == 0, f"{W.screen(box)} runs {W.scrcpy_runs(box)}")
        box.command(["probe", "allow"])
        L.check("the gate allows again: the window opens", bool(W.wait_screen(box, "open")), str(W.screen(box)))
        box.command(["probe", "refuse"])
        ended = L.until(10, lambda: W.screen(box).get("state") == "locked", 0.05)
        L.check("the gate refuses a running window: it ends and the state is locked", bool(ended),
                str(W.screen(box)))
        box.command(["probe", "allow"])
        L.check("the window opens again once the gate allows", bool(W.wait_screen(box, "open")),
                str(W.screen(box)))
        box.command(["screen", "close"])
        W.wait_screen(box, "closed")
    finally:
        phone.close()
        box.close()


def test_pin():
    box = new_box()
    phone = W.start_phone(box, corner=108)
    try:
        box.command(["screen", "open"])
        W.wait_screen(box, "open")
        time.sleep(3)
        L.check("a PIN: the window stays open, the core shows what the phone shows and waits",
                W.screen(box)["state"] == "open" and W.screen(box)["error"] is None, str(W.screen(box)))
        L.check("a PIN: nothing asks the phone to dismiss its lock",
                not any(m.get("do") == "dismiss-keyguard" for m in phone.seen))
        text = "".join(p.read_text() for p in SERVICE.glob("*.py"))
        L.check("dismiss-keyguard appears nowhere in the service", "dismiss-keyguard" not in text)
        box.command(["screen", "close"])
        W.wait_screen(box, "closed")
    finally:
        phone.close()
        box.close()


def test_sound_retry():
    box = new_box(mode="sound_fail")
    phone = W.start_phone(box, corner=108)
    try:
        box.command(["screen", "open"])
        again = L.until(20, lambda: W.scrcpy_runs(box) == 2 and W.screen(box).get("state") == "open", 0.1)
        args = (W.window(box) or {}).get("args", [])
        L.check("sound that fails: the window is tried again without sound, and opens",
                bool(again) and "--no-audio" in args, f"runs {W.scrcpy_runs(box)} {args[-2:]}")
        box.command(["screen", "close"])
        W.wait_screen(box, "closed")
        (box.fake_dir / "window.mode").unlink()          # the phone's sound works again
        box.command(["screen", "open"])
        W.wait_screen(box, "open")
        args = (W.window(box) or {}).get("args", [])
        L.check("sound that failed: the next window is opened with sound again",
                "--audio-source=output" in args and W.scrcpy_runs(box) == 3, f"runs {W.scrcpy_runs(box)}")
        box.command(["screen", "close"])
        W.wait_screen(box, "closed")
    finally:
        phone.close()
        box.close()


test_woke_and_network()
test_lost_connection()
test_gate()
test_pin()
test_sound_retry()
L.finish()
