# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Two fingers on the touchpad become one finger on the phone.

scrcpy sends a two-finger swipe as a mouse wheel, which Android's home screen ignores. Here, between
scrcpy and the phone, it becomes a finger that goes down at the pointer, moves and lifts, so the phone
decides what it means, as with a real touch. Escape becomes Back, and Ctrl + Super + a key the phone's own
buttons and panels (CHORDS; the window rules file pocketside.lua lets these keys through). Super stays on the
computer. All else passes unchanged.
The message layout is scrcpy 5.0.1's (control_msg.c). A message we do not know ends the translation,
never the stream.
"""
import asyncio
import ssl
import struct
import time
from collections import deque

from common import log

REF_WIDTH = 1080       # the phone width, in its own pixels, that the distances below were fitted on
SPEED = 20.0           # phone pixels the finger moves for one unit of scroll, at REF_WIDTH
START = 14.0           # pixels before the finger goes down: past Android's tap limit, so never a tap
FAST = 350.0           # pixels a second: a swipe that should glide on
LIFT_FAST = 0.028      # Android forgets the speed 40 ms after the last movement
LIFT_SLOW = 0.150      # a slow scroll has pauses; do not break it into pieces
EDGE = 3               # pixels kept from the edge of the picture
INSIDE = 60            # and for a pointer beside the picture, in the black bar: no edge gesture is meant there
FINGER = 0x5046        # our own finger, unlike scrcpy's mouse (-1), finger (-2) and pinch (-3)
DOWN, UP, MOVE, HOVER = 0, 1, 2, 7
ESCAPE, BACK, HID_ESCAPE = 111, 4, 0x29
CTRL, SUPER, SHIFT_ALT = 0x11, 0x88, 0x66      # left and right, as a keyboard report has them
# Ctrl + Super + key -> Android's key code, by the key's place in a keyboard report. All measured on one phone.
CHORDS = {0x1E: 3, 0x1F: 187, 0x20: 284, 0x21: 176, 0x22: 120, 0x50: BACK}   # 1 Home, 2 open apps, 3 all apps,
COPYING = {0x04, 0x06, 0x19, 0x1B}             # A, C, V, X: Omarchy sends Ctrl + these while Super is still down
APP_SWITCH, RIGHT, ARROW_DOWN, ARROW_UP = 187, 0x4F, 0x51, 0x52              # 4 Settings, 5 screenshot, left Back
TWICE = 0.15           # seconds between the two presses of "open apps" that go to the last app
SHADE, QUICK, CLOSE = b"\x05", b"\x06", b"\x07"         # scrcpy: notifications, quick settings, close both
AGAIN = 5.0            # a second "down" within this many seconds goes on to the quick settings
NOTCH = 2048           # one step of a real wheel on the wire; a touchpad sends fractions
FIXED = {0: 14, 2: 32, 3: 21, 4: 2, 5: 1, 6: 1, 7: 1, 8: 2, 10: 2, 11: 1, 14: 3, 15: 1, 17: 1, 18: 2,
         19: 1, 20: 1, 21: 5}


def length(b):
    """Length of the message at the start of b; 0 = not all here yet, None = unknown."""
    def after(at, size, fmt):
        return at + size + struct.unpack_from(fmt, b, at)[0] if len(b) >= at + size else 0
    kind = b[0]
    if kind in FIXED:
        return FIXED[kind]
    if kind in (1, 22):                    # text, file path
        return after(1, 4, ">I")
    if kind == 9:                          # clipboard
        return after(10, 4, ">I")
    if kind == 12:                         # new input device: name, then description
        n = after(7, 1, ">B")
        return n and after(n, 2, ">H")
    if kind == 13:                         # input from it
        return after(3, 2, ">H")
    if kind == 16:                         # app name
        return after(1, 1, ">B")
    return None


class Fingers:
    def __init__(self, chords=True):
        self.buf = bytearray()
        self.raw = False                   # translation given up
        self.chords = chords               # Super + Ctrl keys are the phone's buttons (the "keys" switch)
        self.k = 1.0                       # the phone's width over REF_WIDTH: every distance scales with it
        self.down = False
        self.size = (0, 0)
        self.at = self.start = (0.0, 0.0)
        self.owed = (0.0, 0.0)             # movement collected before the finger goes down
        self.last = 0.0
        self.trail = deque(maxlen=32)
        self.escape = False
        self.keys = set()                  # keys down in the last keyboard report
        self.taken = set()                 # those of them that were ours, until they are let go
        self.later = None                  # (when, what) to send a little later
        self.shade = -AGAIN                # when the notifications were asked for
        self.held = set()                  # mouse buttons or fingers scrcpy has on the glass

    # ---------- from scrcpy

    def feed(self, data, now):
        if self.raw:
            return data
        self.buf += data
        out = bytearray()
        while self.buf:
            n = length(self.buf)
            if n is None or n > 1 << 20:
                self.raw = True
                out += self.leave() + self.buf
                self.buf.clear()
            elif not n or len(self.buf) < n:
                break
            else:
                m = bytes(self.buf[:n])
                del self.buf[:n]
                out += self.message(m, now)
        return bytes(out)

    def message(self, m, now):
        if m[0] == 3:
            return self.scroll(m, now)
        if m[0] == 2:
            if m[1] == HOVER and self.down:
                return b""
            if m[1] == DOWN:
                self.held.add(m[2:10])
            elif m[1] == UP:
                self.held.discard(m[2:10])
            return self.end() + m          # a click or a real finger: ours leaves first
        if m[0] == 0 and struct.unpack_from(">I", m, 2)[0] == ESCAPE:
            return m[:2] + struct.pack(">I", BACK) + m[6:]
        if m[0] == 13 and len(m) == 13:
            return self.keyboard(m, now)
        return m

    def keyboard(self, m, now):
        """A report of the virtual keyboard: which keys are down now. Escape alone, our chords and Super are
        taken out."""
        mods, keys = m[5], set(m[7:]) - {0}
        out = b""
        if mods & CTRL and mods & SUPER and not mods & SHIFT_ALT and self.chords:
            for k in sorted(keys - self.keys):
                if action := self.chord(k, now):
                    self.taken.add(k)
                    out += action
        if mods & SUPER:                   # a key with Super is meant for the computer, never a letter for a chat
            self.taken |= keys - self.keys - (COPYING if mods & CTRL else set())
        self.keys = keys
        self.taken &= keys
        here = HID_ESCAPE in keys and not mods
        if here != self.escape:
            self.escape, self.shade = here, -AGAIN
            out += struct.pack(">BBIII", 0, DOWN if here else UP, BACK, 0, 0)
        gone = self.taken | ({HID_ESCAPE} if here else set())
        if not mods & SUPER and not gone:
            return out + m
        return out + m[:5] + bytes([mods & ~SUPER, m[6]]) + bytes(0 if k in gone else k for k in m[7:])

    def chord(self, key, now):
        def press(code):
            return struct.pack(">BBIII", 0, DOWN, code, 0, 0) + struct.pack(">BBIII", 0, UP, code, 0, 0)
        if key not in CHORDS and key not in (RIGHT, ARROW_DOWN, ARROW_UP):
            return b""
        first, again = self.leave(), key == ARROW_DOWN and now - self.shade < AGAIN
        self.shade = now if key == ARROW_DOWN else -AGAIN
        if key == ARROW_DOWN:
            return first + (QUICK if again else SHADE)
        if key == ARROW_UP:
            return first + CLOSE
        if key == RIGHT:
            self.later = (now + TWICE, press(APP_SWITCH))
            return first + press(APP_SWITCH)
        return first + press(CHORDS[key])

    def leave(self):
        """What is still owed: the second press of two, and no finger on the glass."""
        owed, self.later = self.later[1] if self.later else b"", None
        return owed + self.end()

    # ---------- the finger

    def scroll(self, m, now):
        x, y, w, h, dx, dy = struct.unpack_from(">iiHHhh", m, 1)
        if self.held:
            return m                       # a second finger beside the mouse would be a pinch
        if not self.down and now - self.last > LIFT_SLOW:
            self.owed = (0.0, 0.0)         # a light brush long ago
        if not self.down and self.owed == (0.0, 0.0) and dx % NOTCH == 0 and dy % NOTCH == 0:
            return m                       # a real wheel stays a wheel
        out = b""
        if (w, h) != self.size:            # the phone was turned, or it is another phone
            out += self.end()
            self.size = (w, h)
            self.k = w / REF_WIDTH if w else 1.0      # no width in a message: the reference numbers
        # Android: a wheel turned up shows what is above, so the finger moves down; sideways the other way
        dx, dy = -dx / NOTCH * SPEED * self.k, dy / NOTCH * SPEED * self.k
        if not self.down:
            if self.owed == (0.0, 0.0):
                self.start = self.inside(x, w), self.inside(y, h)
            self.last = now
            self.owed = (self.owed[0] + dx, self.owed[1] + dy)
            if abs(self.owed[0]) < START * self.k and abs(self.owed[1]) < START * self.k:
                return out
            dx, dy = self.owed
            return out + self.touch(self.start, now) + self.move(dx, dy, now)
        self.last = now
        if self.outside(0, dx) or self.outside(1, dy):
            out += self.move(dx, dy, now) + self.lift()
            self.start = self.again(dx, dy)
            self.owed = (0.0, 0.0)
            far = max(abs(dx), abs(dy), 0.01)
            k = max(1.0, START * self.k / far)
            return out + self.touch(self.start, now) + self.move(dx * k, dy * k, now)
        return out + self.move(dx, dy, now)

    def inside(self, p, size):
        gap = EDGE * self.k if 0 <= p < size else INSIDE * self.k
        return float(min(max(p, gap), size - 1 - gap))

    def outside(self, axis, by):
        """Would the finger leave the glass on this side? Moving along an edge or away from it does not."""
        to, size = self.at[axis] + by, self.size[axis]
        return by < 0 and to < EDGE * self.k or by > 0 and to >= size - EDGE * self.k

    def again(self, dx, dy):
        """Where a finger that ran out of glass is put down again: with room ahead, clear of the edges."""
        w, h = self.size
        if abs(dy) >= abs(dx):
            return self.at[0], h * (0.75 if dy < 0 else 0.25)
        return w * (0.75 if dx < 0 else 0.25), self.at[1]

    def clamp(self, x, y):
        w, h = self.size
        return min(max(x, 0.0), w - 1.0), min(max(y, 0.0), h - 1.0)

    def event(self, action):
        x, y = self.at
        return struct.pack(">BBQiiHHHII", 2, action, FINGER, round(x), round(y), *self.size,
                           0 if action == UP else 0xFFFF, 0, 0)

    def touch(self, at, now):
        self.at, self.down = self.clamp(*at), True
        self.trail.clear()
        self.trail.append((now, *self.at))
        return self.event(DOWN)

    def move(self, dx, dy, now):
        self.at = self.clamp(self.at[0] + dx, self.at[1] + dy)
        self.trail.append((now, *self.at))
        return self.event(MOVE)

    def lift(self):
        self.down, self.owed = False, (0.0, 0.0)
        return self.event(UP)

    def end(self):
        """No finger may stay on the glass."""
        self.owed = (0.0, 0.0)
        return self.lift() if self.down else b""

    def pace(self):
        """Points a second over the last moments."""
        t1, x1, y1 = self.trail[-1]
        t0, x0, y0 = next(p for p in self.trail if t1 - p[0] <= 0.06)
        dt = t1 - t0
        return ((x1 - x0) / dt, (y1 - y0) / dt) if dt > 0.004 else (0.0, 0.0)

    def due(self):
        """When to call tick, or None."""
        times = [t for t in (self.finger_due(), self.later and self.later[0]) if t is not None]
        return min(times, default=None)

    def finger_due(self):
        if not self.down:
            return None
        fast = max(map(abs, self.pace())) >= FAST * self.k
        return self.last + (LIFT_FAST if fast else LIFT_SLOW)

    def tick(self, now):
        """The fingers have left the touchpad: lift, and let a fast swipe glide on. Or the second press of two."""
        out = b""
        if self.later and now >= self.later[0]:
            out, self.later = self.later[1], None
        due = self.finger_due()
        if due is None or now < due:
            return out
        vx, vy = self.pace()
        if max(abs(vx), abs(vy)) >= FAST * self.k:  # one more movement right before lifting, or the speed is lost
            dt = min(now - self.last, 0.04)
            out += self.move(vx * dt, vy * dt, now)
        return out + self.lift()


def unfinished(data):
    """What is left of the control stream after its last whole message: read, and not yet written on."""
    view, at = memoryview(data), 0
    while at < len(view):
        n = length(view[at:])
        if n is None or n > 1 << 20:
            return b""                    # unknown: the translator passes it all on as it is
        if not n or at + n > len(view):
            break
        at += n
    return bytes(view[at:])


class Tap:
    """Keeps what was read and not yet written on, so that a translator that fails loses nothing: half a
    message dropped would put every later one out of step."""

    def __init__(self, reader, writer):
        self.reader, self.writer, self.unsent = reader, writer, b""
        self.drain = writer.drain

    async def read(self, n):
        self.unsent = unfinished(self.unsent)          # the translator has dealt with every whole message
        data = await self.reader.read(n)
        self.unsent += data
        return data

    def write(self, data):
        self.unsent = unfinished(self.unsent)
        self.writer.write(data)

    def close(self):
        pass                              # stays open, so that pump can take over


async def pump_control(reader, writer, chords=True):
    """Like pump, for the direction scrcpy to phone of the control stream. Logs once when translation gives up."""
    f, read, told = Fingers(chords), None, False
    try:
        while True:
            read = read or asyncio.ensure_future(reader.read(65536))
            due = f.due()
            done, _ = await asyncio.wait({read}, timeout=None if due is None else max(0.0, due - time.monotonic()))
            if done:
                data = read.result()
                read = None
                if not data:
                    break
                out = f.feed(data, time.monotonic())
                if f.raw and not told:
                    told = True
                    log("touch_raw")
            else:
                out = f.tick(time.monotonic())
            if out:
                writer.write(out)
                await writer.drain()
    except (OSError, ssl.SSLError):
        pass
    finally:
        if read:
            read.cancel()
        try:
            if last := f.leave():
                writer.write(last)
        except (OSError, RuntimeError):
            pass
        writer.close()
