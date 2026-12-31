# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Where the phone's window goes on a monitor, and the Hyprland calls that put it there. The arithmetic is pure;
look() asks Hyprland which monitors and window there are, and places the window once a look finds it should."""
import json

import settings
from common import log

MARGIN = 16                              # px of the monitor kept free beside the bar's height, for the window's room
GAP = 8                                  # px from the free area's right edge, and from its top
MIN = 200                                # px of room, and of free width, below which the window is not placed


def area(mon):
    """A monitor's width and height in its own logical pixels, as they are seen: Hyprland reports a turned monitor the
    way the panel is built."""
    w, h = mon["width"] / float(mon["scale"]), mon["height"] / float(mon["scale"])
    return (h, w) if mon.get("transform", 0) % 2 else (w, h)


def window_box(mon, phone_w, phone_h, corner, size, longest):
    """Where the phone's window goes on a monitor, in its own logical pixels, from the monitor's corner in the layout.
    The room is what bars and docks leave of the monitor's height (`reserved`: left, top, right, bottom), less a
    margin. auto is the picture's height at this scale, kept between 0.8 and 1 of the room and, on a monitor that
    stands upright, to half the free width; small is 0.7 of auto; large is the room. The width follows the phone's
    shape, the corners its own; a phone wider than what is free is made smaller as a whole. Less than MIN px of room
    or of free width gives None: the window is not sized or placed there. A monitor without its bars has none."""
    left, top, right, bottom = (int(v) for v in mon.get("reserved") or (0, 0, 0, 0))
    wide, high = area(mon)
    room = high - top - bottom - MARGIN
    free = wide - left - right - 2 * GAP
    if room < MIN or free < MIN:
        return None
    auto = min(max(min(room, longest / float(mon["scale"])), 0.8 * room), free / 2 * phone_h / phone_w)
    h = room if size == "large" else 0.7 * auto if size == "small" else auto
    w = min(h * phone_w / phone_h, free)
    h = w * phone_h / phone_w
    return {"w": round(w), "h": round(h), "x": round(mon.get("x", 0) + wide - right - w - GAP),
            "y": round(mon.get("y", 0) + top + GAP), "rounding": round((corner or 0) / phone_w * w)}


def monitor_of(mons, win):
    """The monitor a window is on: the one whose area holds the window's top-left corner. Hyprland's own monitor
    field of the window can lag behind a window that a program moved, so the position decides; the field is the
    fallback for a window that is not on any monitor."""
    x, y = win["at"]
    holds = next((m for m in mons if m["x"] <= x < m["x"] + area(m)[0] and m["y"] <= y < m["y"] + area(m)[1]), None)
    return holds or next((m for m in mons if m.get("id") == win.get("monitor")), None)


def setup_key(mon, phone, size, longest):
    """What the window's place depends on: the monitor, its scale, its turn and its bars, the phone's shape, the size and the
    picture's longest side. The window's own position is not in it: a window moved by hand is left where it is."""
    return (mon.get("name"), mon.get("x"), mon.get("y"), mon["width"], mon["height"], mon["scale"],
            mon.get("transform", 0), tuple(mon.get("reserved") or (0, 0, 0, 0)), phone["width"], phone["height"],
            phone.get("corner"), size, longest)


def lua_calls(box, cls):
    """Hyprland's Lua calls that put the window where `box` says, in whole numbers (the ones it reads as written)."""
    on = f'window = "class:^{cls}$" }})'
    return {"resize": f"hl.dsp.window.resize({{ x = {box['w']}, y = {box['h']}, {on}",
            "move": f"hl.dsp.window.move({{ x = {box['x']}, y = {box['y']}, {on}",
            "rounding": f'hl.dsp.window.set_prop({{ prop = "rounding", value = "{box["rounding"]}", {on}'}


async def look(part, cls):
    """One look at the monitors and the window, for a window part (`cls` is its class). Opening: the focused monitor.
    After that the window stays where it was put, by hand or not. It is placed again only when the setup (setup_key) of
    the monitor it is on changes, or when the monitor it was on is gone. A monitor that it was moved to is taken as it
    is. Until the window is listed, its first look settles nothing. A fault here is one log line; the next look goes on."""
    svc = part.svc
    try:
        phone = svc.link.phone
        mons = json.loads(await svc.hypr("monitors", "-j") or "[]")
        wins = json.loads(await svc.hypr("clients", "-j") or "[]")
        win = next((c for c in wins if c.get("class") == cls), None)
        longest = min(settings.picture(svc.setting("quality"), svc.link.at_home())[0],
                      max(phone["width"], phone["height"]))
        size = svc.setting("size")
        first = part.placed_on is None
        if first and win is None:                    # not listed yet: nothing is settled, the watch looks again soon
            return
        if first:
            mon = next((m for m in mons if m.get("focused")), None) or (mons[0] if mons else None)
        else:
            mon = monitor_of(mons, win) if win else None
        mon = mon or next((m for m in mons if m.get("name") == part.placed_on), None)
        if mon is None:
            return
        key = setup_key(mon, phone, size, longest)
        there = part.placed_on in [m.get("name") for m in mons]
        moved = there and mon["name"] != part.placed_on
        same = there and key == part.setup
        part.placed_on, part.setup = mon["name"], key
        if moved or same:
            return
        box = window_box(mon, phone["width"], phone["height"], phone.get("corner"), size, longest)
    except Exception as e:
        if "place" not in part.logged:
            part.logged.add("place")
            log("part_fault", "screen", "place", type(e).__name__)
        return
    if first:
        await part.hyprl("float", f'hl.dsp.window.float({{ action = "on", window = "class:^{cls}$" }})')
    if box is None:                                 # too little room here: floated only, one line
        if "small" not in part.logged:
            part.logged.add("small")
            log("part_fault", "screen", "place", "monitor too small")
        return
    calls = lua_calls(box, cls)
    for verb in ("resize", "move", "rounding"):
        await part.hyprl(verb, calls[verb])
