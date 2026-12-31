# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's window with the part as it is: open, close, toggle, one window at a time, the arguments scrcpy is
given, sound on and off, a window closed by hand, scrcpy that dies at once, another scrcpy version, a missing one,
and what is never logged."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _window as W  # noqa: E402

# what scrcpy is given for a window at home, medium quality, with sound (written out, not computed)
MEDIUM_HOME_SOUND = ["-s", "pocketside", "--force-adb-forward", "--window-title=Example phone",
                     "--max-size=1344", "--video-bit-rate=8000000", "--max-fps=60", "--turn-screen-off",
                     "--power-off-on-close", "--no-clipboard-autosync", "--no-mouse-hover", "--shortcut-mod=lalt",
                     "--keyboard=uhid", "--audio-source=output", "--audio-bit-rate=128000", "--audio-buffer=80"]


def last_tickets(phone):
    """How many tickets the window's last request for its server had."""
    asks = [m for m in phone.seen if m.get("do") == "screen-start"]
    return len(asks[-1].get("tickets", [])) if asks else None


def saved_sound(box):
    path = box.state_dir / "screen.json"
    return path.read_text().strip() if path.exists() else ""


def main_flow():
    options = L.make_options(tempfile.mkdtemp(prefix="pocketside-options-"))
    box = L.Box(env={"FAKE_SCREEN": "1"}, patch={"parts.OPTIONS_DIR": str(options)}, network="wifi")
    W.hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")     # this computer is not locked: the title is the phone's name
    phone = None
    try:
        phone = W.start_phone(box, corner=108)
        ok, text = box.command(["screen", "open"])
        L.check("open is accepted", ok, text)
        L.check("open: the window reaches open", bool(W.wait_screen(box, "open")), str(W.screen(box)))
        args = (W.window(box) or {}).get("args")
        L.check("open: scrcpy gets the arguments for medium at home with sound", args == MEDIUM_HOME_SOUND, str(args))
        env = (W.window(box) or {}).get("env", {})
        L.check("open: the window's id, the adb stand-in and the socket are set",
                env.get("SDL_APP_ID") == "pocketside" and env.get("SDL_VIDEO_DRIVER") == "wayland"
                and str(env.get("ADB", "")).endswith("/adb-standin")
                and env.get("LINK_SOCK") == str(box.pocketside_run / "adb.sock"), str(env))
        L.check("open: the state has the phone's shape (2.17) and corner (0.1)",
                W.screen(box) == {"state": "open", "error": None, "ratio": 2.17, "corner": 0.1}, str(W.screen(box)))
        push = (box.fake_dir / "window.push").read_text() if (box.fake_dir / "window.push").exists() else ""
        L.check("the server file is not copied here: the push to the phone answers 0 and does nothing",
                push == "0", push)
        r = box.cli("option", "lock", "on")
        L.check("a switch cannot change while the window is open: the part's sentence says so",
                r.returncode != 0 and "window is open" in r.stdout + r.stderr, (r.stdout + r.stderr)[:120])
        ok, _ = box.command(["screen", "open"])
        time.sleep(1)
        L.check("one window at a time: a second open does not start a second scrcpy",
                ok and W.scrcpy_runs(box) == 1, f"{ok} {W.scrcpy_runs(box)}")
        ok, text = box.command(["screen", "close"])
        L.check("close is accepted", ok, text)
        L.check("close: the window is closed, with no error",
                bool(W.wait_screen(box, "closed")) and W.screen(box)["error"] is None, str(W.screen(box)))
        L.check("close: the phone's server is asked to stop", L.until(3, lambda: any(
            m.get("do") == "screen-stop" for m in phone.seen), 0.05) is not None)
        box.command(["screen", "toggle"])
        L.check("toggle opens a closed window", bool(W.wait_screen(box, "open")), str(W.screen(box)))
        box.command(["screen", "toggle"])
        L.check("toggle closes an open window", bool(W.wait_screen(box, "closed")), str(W.screen(box)))

        box.command(["sound", "off"])
        L.check("sound off: the choice is kept in the state folder", '"sound": false' in saved_sound(box),
                saved_sound(box))
        box.command(["screen", "open"])
        W.wait_screen(box, "open")
        args = (W.window(box) or {}).get("args", [])
        L.check("sound off: the window is opened without sound",
                "--no-audio" in args and not any(a.startswith("--audio") for a in args), str(args))
        L.check("sound off: the server is given two tickets, not three", last_tickets(phone) == 2,
                str(last_tickets(phone)))
        box.command(["screen", "close"])
        W.wait_screen(box, "closed")

        box.command(["sound", "on"])
        L.check("sound on: the choice is kept in the state folder", '"sound": true' in saved_sound(box),
                saved_sound(box))
        box.command(["screen", "open"])
        W.wait_screen(box, "open")
        args = (W.window(box) or {}).get("args", [])
        L.check("sound on again: the window is opened with sound and three tickets",
                "--audio-source=output" in args and last_tickets(phone) == 3, f"tickets {last_tickets(phone)}")
        box.command(["screen", "close"])
        W.wait_screen(box, "closed")

        box.command(["screen", "open"])
        W.wait_screen(box, "open")
        (box.fake_dir / "window.close").write_text("")
        L.check("closed by hand: the state is closed with no error",
                bool(W.wait_screen(box, "closed")) and W.screen(box)["error"] is None, str(W.screen(box)))
        L.check("closed by hand: the window is not opened again by itself", not W.wait_screen(box, "open", limit=2))

        text = box.log()
        L.check("nothing of the picture or the sound is logged",
                "Texture" not in text and "opus" not in text and "made up" not in text, "")

        (box.fake_dir / "window.mode").write_text("die")
        box.command(["screen", "open"])
        failed = L.until(10, lambda: W.screen(box).get("error") is not None and W.screen(box)["state"] == "closed",
                         0.05)
        L.check("scrcpy dies at once: the error says the screen didn't open, and the state is closed",
                bool(failed) and W.screen(box)["error"]["code"] == "screen_failed", str(W.screen(box)))
        L.check("scrcpy dies at once: the phone is asked to sleep", L.until(3, lambda: any(
            m.get("do") == "sleep" for m in phone.seen), 0.05) is not None)
    finally:
        if phone:
            phone.close()
        box.close()


def another_version():
    box = L.Box(env={"FAKE_SCREEN": "1", "FAKE_SCRCPY": "scrcpy 6.0.0 <https://example.org>"}, network="wifi")
    W.hypr_folder(box)
    box.start()
    (box.pocketside_run / "locked").write_text("no")
    phone = None
    try:
        phone = W.start_phone(box, sound=False)
        needs = (box.state() or {}).get("needs") or {}
        need, need_text = needs.get("code"), needs.get("text") or ""
        L.check("another scrcpy version: the part says so, as a need, in the documented words",
                need == "scrcpy_other" and need_text == "This scrcpy version is untested with Pocketside. "
                "The window may not work." and len(need_text) < 80, need_text)
        opened = box.command(["screen", "open"])[0] and bool(W.wait_screen(box, "open"))
        L.check("another scrcpy version: the window still opens", opened, str(W.screen(box)))
        args = (W.window(box) or {}).get("args", [])
        L.check("a phone without sound: scrcpy is given no sound", "--no-audio" in args
                and "--audio-source=output" not in args, str(args))
    finally:
        if phone:
            phone.close()
        box.close()


def missing_scrcpy():
    """The stand-ins are on the path, all but scrcpy, with a python3 for their first line; no system folder."""
    nos = Path(tempfile.mkdtemp(prefix="pocketside-nos-"))
    try:
        (nos / "python3").symlink_to(sys.executable)
        for f in L.FAKE.iterdir():
            if f.name not in ("scrcpy", "__pycache__") and f.is_file():
                (nos / f.name).symlink_to(f)
        box = L.Box(env={"FAKE_SCREEN": "1", "PATH": str(nos)})
        W.hypr_folder(box)
        box.start()
        (box.pocketside_run / "locked").write_text("no")
        phone = None
        try:
            phone = W.start_phone(box)
            box.command(["screen", "open"])
            failed = L.until(5, lambda: W.screen(box).get("error") is not None, 0.05)
            L.check("scrcpy missing: the error says it is not installed, and the state is closed",
                    bool(failed) and W.screen(box)["error"]["code"] == "scrcpy_missing"
                    and W.screen(box)["state"] == "closed", str(W.screen(box)))
        finally:
            if phone:
                phone.close()
            box.close()
    finally:
        shutil.rmtree(nos, ignore_errors=True)


main_flow()
another_version()
missing_scrcpy()
L.finish()
