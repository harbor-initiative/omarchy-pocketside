#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop part's window rules and keyboard routing in the hidden Hyprland (run it inside tools/hidden-hyprland/
box.sh). Omarchy's stock configuration, the desktop part placed with the shortcuts on, then: the phone's window at
three scales, the bar on each side, two monitors, a window that comes by itself while somebody types in another, and
the same while the phone's window had the keyboard. Each of the keyboard cases has a control that must fail the other
way (a window that a person opens takes the keyboard), so that a test which always passes is noticed."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _desk as D  # noqa: E402

S = D.S
POS_INDEX = {"left": 0, "top": 1, "right": 2, "bottom": 3}
PHONE = "pocketside"
CARD = "org.quickshell"


def expected(mon):
    """The rule's place and size for a monitor: its logical size, 41.6 % of the height wide and 90 % tall, 8 px in from
    the right edge and 4 % of the height down, as the desktop part's rule says (in the monitor's own units)."""
    w_log, h_log = mon["width"] / mon["scale"], mon["height"] / mon["scale"]
    width, height = h_log * 0.416, h_log * 0.9
    return (mon["x"] + w_log - width - 8, mon["y"] + h_log * 0.04, width, height)


def sink(path):
    """A shell command that writes each key to the file as it is typed (no waiting for Enter). It leaves a ready mark
    once the terminal is set, and the test types only after that mark."""
    return f"stty -icanon -echo min 1 time 0; : > {path}.ready; cat > {path}"


def wait_ready(path):
    return S.wait_for(lambda: Path(f"{path}.ready").exists(), 8)


def settle(env, addr, seconds=1.2):
    time.sleep(seconds)
    return next((c for c in D.clients(env) if c.get("address") == addr), None)


def open_phone(env, title, out):
    before = {c["address"] for c in D.clients(env)}
    D.open_window(env, PHONE, title, sink(out))
    new = D.wait_client(env, PHONE, not_addresses=before, limit=10)
    if not new:
        return None
    return settle(env, new["address"])


def close_all_windows(env):
    for c in D.clients(env):
        if c.get("class") in (PHONE, CARD, "pk-reader"):
            D.close_window(env, c['address'])
    S.wait_for(lambda: not [c for c in D.clients(env) if c.get("class") in (PHONE, CARD, "pk-reader")], 5)


def monitor_of(env, client):
    return next(m for m in D.monitors(env) if m["id"] == client["monitor"])


def same(a, b, tol=2):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def scale_case(env, scale, out):
    D.set_scale(scale)
    D.reload(env)
    S.wait_for(lambda: D.monitors(env)[0]["scale"] == scale, 10)
    mon = D.monitors(env)[0]
    c = open_phone(env, "Pocketside", out)
    got = (c["at"][0], c["at"][1], c["size"][0], c["size"][1]) if c else None
    want = expected(mon)
    L.check(f"scale {scale}: the phone's window is the rule's size and place for that scale",
            c is not None and same(got, want, 2), f"got {got}, expected about {tuple(round(v) for v in want)}")
    if c:
        D.close_window(env, c['address'])
        S.wait_for(lambda: not any(x["address"] == c["address"] for x in D.clients(env)), 5)


def bar_case(env, senv, pos, out):
    r = subprocess.run(["omarchy", "bar", "position", pos], env=senv, capture_output=True, text=True, timeout=60)
    moved = S.wait_for(lambda: D.monitors(env)[0]["reserved"][POS_INDEX[pos]] > 0
                       and all(v == 0 for i, v in enumerate(D.monitors(env)[0]["reserved"]) if i != POS_INDEX[pos]), 40)
    L.check(f"the bar moves to {pos} (the command answers, and Hyprland reserves that side)",
            r.returncode == 0 and bool(moved),
            f"{(r.stdout + r.stderr).strip()[:120]}; reserved now {D.monitors(env)[0]['reserved']}")
    if not moved:
        return
    mon = D.monitors(env)[0]
    c = open_phone(env, "Pocketside", out)
    if not c:
        L.check(f"bar {pos}: the phone's window opens", False)
        return
    x, y, w, h = c["at"][0], c["at"][1], c["size"][0], c["size"][1]
    left, top, right, bottom = mon["reserved"]
    W, H = mon["width"] / mon["scale"], mon["height"] / mon["scale"]
    inside = (x >= left and y >= top and x + w <= W - right + 1 and y + h <= H - bottom + 1)
    L.check(f"bar {pos}: the phone's window does not lie under the bar",
            inside, f"window at {x},{y} size {w}x{h}, reserved {mon['reserved']}, screen {int(W)}x{int(H)}")
    D.close_window(env, c['address'])
    S.wait_for(lambda: not any(z["address"] == c["address"] for z in D.clients(env)), 5)


def two_monitors(env, out):
    made = S.hypr(env, "output", "create", "headless")
    second = S.wait_for(lambda: next((m for m in D.monitors(env) if m["name"] != D.monitors(env)[0]["name"]), None), 10)
    L.check("a second monitor can be made in the box", made[0] == 0 and second is not None, made[1:])
    if not second:
        return
    D.focus_monitor(env, second["name"])
    time.sleep(0.5)
    c = open_phone(env, "Pocketside", out)
    if not c:
        L.check("two monitors: the phone's window opens", False)
        return
    want = expected(second)
    got = (c["at"][0], c["at"][1], c["size"][0], c["size"][1])
    L.check("two monitors: the phone opens on the focused monitor, at its own right edge with its own size",
            c["monitor"] == second["id"] and same(got, want, 2), f"monitor {c['monitor']}, got {got}, expected about "
            f"{tuple(round(v) for v in want)}")
    D.close_window(env, c['address'])
    D.focus_monitor(env, D.monitors(env)[0]["name"])


def reader(env, out):
    """A window that types into a file, so that the test can see which window got a key."""
    D.open_window(env, "pk-reader", "Reader", sink(out))
    return D.wait_client(env, "pk-reader", limit=10)


def keyboard_by_itself(env, out_dir):
    """The phone comes back by itself ('is back') while somebody types in the reader: the reader keeps the keys."""
    reader_out, phone_out = out_dir / "reader.txt", out_dir / "phone.txt"
    r = reader(env, reader_out)
    wait_ready(reader_out)
    time.sleep(0.5)
    L.check("the reader window has the keyboard", bool(r) and D.active(env).get("address") == r["address"],
            D.active(env).get("class"))
    typing = D.type_while(env, "abcdefgh", 3.0)
    D.open_window(env, PHONE, "Pocketside is back", sink(phone_out))
    time.sleep(3.2)
    typing.join(5)
    time.sleep(0.5)
    got_reader, got_phone = D.read_text(reader_out), D.read_text(phone_out)
    L.check("a phone that comes back by itself takes no keys: the reader keeps focus",
            D.active(env).get("address") == r["address"], D.active(env).get("class"))
    L.check("while the phone comes back, what is typed lands in the reader only",
            len(got_reader) >= 8 and got_phone == "", f"reader got {len(got_reader)} characters, phone got {got_phone!r}")
    close_all_windows(env)


def control_by_person(env, out_dir):
    """The same, with the phone opened by a person (its title has no 'is back'): that window takes the keys, as it
    should. If this fails, the keyboard test above proves nothing."""
    reader_out, phone_out = out_dir / "reader2.txt", out_dir / "phone2.txt"
    r = reader(env, reader_out)
    wait_ready(reader_out)
    time.sleep(0.5)
    typing = D.type_while(env, "ijklmnop", 3.0)
    D.open_window(env, PHONE, "Pocketside", sink(phone_out))
    time.sleep(3.2)
    typing.join(5)
    time.sleep(0.5)
    L.check("control: a phone a person opens takes the keys (so the test above can fail)",
            D.active(env).get("class") == PHONE, D.active(env).get("class"))
    close_all_windows(env)


def keyboard_phone_had(env, out_dir):
    """The phone has the keyboard and somebody types in it; a lock card comes back by itself: the phone keeps the keys."""
    phone_out, card_out = out_dir / "phone3.txt", out_dir / "card.txt"
    p = open_phone(env, "Pocketside", phone_out)
    wait_ready(phone_out)
    time.sleep(0.5)
    L.check("the phone has the keyboard when it is opened", bool(p) and D.active(env).get("class") == PHONE,
            D.active(env).get("class"))
    D.type_text(env, "one")
    time.sleep(0.5)
    typing = D.type_while(env, "xyzuvw", 3.0)
    D.open_window(env, CARD, "Pocketside lock is back", sink(card_out))
    time.sleep(3.2)
    typing.join(5)
    time.sleep(0.5)
    got_phone, got_card = D.read_text(phone_out), D.read_text(card_out)
    L.check("a lock card that comes back by itself takes no keys: the phone keeps focus",
            D.active(env).get("class") == PHONE, D.active(env).get("class"))
    L.check("while the card comes back, what is typed lands in the phone only",
            "xyzuvw" in got_phone and got_card == "",
            f"phone got {len(got_phone)} characters, card got {got_card!r}")
    close_all_windows(env)


def main():
    env = D.start_stock(1)
    out_dir = S.RUN
    D.write_switches(True, False)
    said = D.place_desktop([])
    L.check("the desktop part places its file with the shortcuts on, and Hyprland loads it",
            D.reload(env) and D.eval_lua(env, 'assert(package.loaded["pocketside"])')[0], said)
    for scale in (1, 1.5, 2):
        scale_case(env, scale, out_dir / f"phone-{scale}.txt")
    D.set_scale(1)
    D.reload(env)
    S.wait_for(lambda: D.monitors(env)[0]["scale"] == 1, 10)

    home = D.home()
    shutil.copytree("/usr/share/omarchy/themes/tokyo-night", home / ".local/state/omarchy/current/theme", dirs_exist_ok=True)
    (home / ".local/state/omarchy/current/theme.name").write_text("tokyo-night\n")
    senv = dict(env, OMARCHY_PATH="/usr/share/omarchy", XDG_CURRENT_DESKTOP="Hyprland", QS_DISABLE_FILE_WATCHER="1",
                QS_NO_RELOAD_POPUP="1", QS_DISABLE_CRASH_HANDLER="1", MALLOC_CONF="narenas:2")
    S.start_proc(["quickshell", "-n", "-p", "/usr/share/omarchy/shell"], senv, "shell.log")
    ping = S.wait_for(lambda: subprocess.run(["omarchy-shell", "shell", "ping"], env=senv, capture_output=True,
                                             text=True).stdout.strip() == "ok", 40)
    L.check("the desktop's bar (the shell) starts in the box", bool(ping))
    for pos in ("right", "left", "bottom", "top"):
        bar_case(env, senv, pos, out_dir / f"bar-{pos}.txt")
    two_monitors(env, out_dir / "phone-m2.txt")
    keyboard_by_itself(env, out_dir)
    control_by_person(env, out_dir)
    keyboard_phone_had(env, out_dir)


if __name__ == "__main__":
    try:
        main()
    except S.Stop as stop:
        print(f"not run  {stop}", flush=True)
        sys.exit(2)
    finally:
        D.stop()
    L.finish()
