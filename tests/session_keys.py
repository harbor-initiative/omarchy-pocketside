#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The desktop part's shortcuts in the hidden Hyprland (run it inside tools/hidden-hyprland/box.sh). The person has
their own bind on Super + Ctrl + J, which must be left alone and named. Checks: the shortcuts Hyprland lists with
their descriptions, the switch off (no shortcut at all, the stock ones back), Q left for an option, the functions of the
shortcuts called through `hyprctl eval` (a key press itself is not sent: no test here presses a key), and the dock with
the real omarchy in the box. Key presses reach no bind in this box (see the report), so the calls stand in for them."""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC))
import _lib as L  # noqa: E402
import _desk as D  # noqa: E402
import desktop  # noqa: E402
import placed  # noqa: E402
from desktop import keys as K  # noqa: E402

S = D.S
OWN_KEY = "SUPER + CTRL + J"
OWN_TEXT = "Mine: opens nothing"
OWN_BIND = f'hl.bind("{OWN_KEY}", hl.dsp.exec_cmd("true"), {{ description = "{OWN_TEXT}" }})\n'


def sink(path):
    """A shell command that writes each key to the file as it is typed, with a ready mark once the terminal is set."""
    return f"stty -icanon -echo min 1 time 0; : > {path}.ready; cat > {path}"


def our_binds(env):
    """The binds that carry one of the shortcut descriptions, with the key they answer to."""
    texts = set(desktop.TEXT.values())
    return [b for b in D.binds(env) if b.get("description") in texts]


def bind_names(env):
    """The keys the wrapper saw, as the rules passed them to hl.bind (read back by a file from Lua)."""
    path = S.RUN / "pk-binds.txt"
    ok, _ = D.eval_lua(env, f'local f = io.open("{path}", "w"); for k in pairs(PK_BINDS) do f:write(k, "\\n") end; f:close()')
    return D.read_text(path).splitlines() if ok else []


def name_for(names, key):
    """The name the rules gave a key of the table: the same modifiers and the same key (for example code:10 and 1)."""
    want = K.split(key)
    return next((n for n in names if K.split(n) == want), None)


def main():
    env = D.start_stock(1, bindings=OWN_BIND)
    S.start_keyboard(env)           # a virtual keyboard, so that the functions which send a key have one to send it with
    texts = desktop.TEXT
    D.write_switches(True, False)
    said = D.place_desktop([])
    L.check("the person's own J bind is left alone, and the sentence names it",
            any(desktop.KEPT.split(":")[0] in s and OWN_KEY in s for s in said), said)
    L.check("the file is placed and Hyprland loads it", D.reload(env)
            and D.eval_lua(env, 'assert(package.loaded["pocketside"])')[0])

    binds = D.binds(env)
    ours = our_binds(env)
    have = {b["description"] for b in ours}
    expected = {v for k, v in texts.items() if k != OWN_KEY}
    L.check("with the switch on, every shortcut but J is bound with its own description",
            expected <= have, sorted(expected - have)[:4])
    L.check("J keeps the person's own bind, and no shortcut takes its description",
            any(b.get("description") == OWN_TEXT and b.get("modmask") == K.SUPER_CTRL for b in binds)
            and texts[OWN_KEY] not in have)
    L.check("the shortcuts use Super + Ctrl only (no other modifier, no other key)",
            all(b.get("modmask") == K.SUPER_CTRL for b in ours), sorted({b.get("modmask") for b in ours}))
    quick = [b for b in binds if b.get("modmask") == K.SUPER_CTRL and b.get("key", "").upper() == "Q"]
    L.check("Q is not bound (an option adds it, and this package does not)", not quick, [b.get("description") for b in quick])
    stock_one = [b for b in binds if b.get("description") == "Bar panel 1"]
    L.check("Omarchy's own 'Bar panel 1' is replaced by the phone's version (its function falls back to stock outside the phone)",
            not stock_one and any(b.get("description", "").startswith("Bar panel 1 (in the phone") for b in binds),
            [b.get("description") for b in stock_one])

    names = bind_names(env)
    own = [k for k in texts if k != OWN_KEY]
    missing = [k for k in own if name_for(names, k) is None]
    L.check("the rules gave every shortcut of ours a function (the wrapper saw each key)", not missing and bool(names),
            missing or len(names))
    # Outside the phone, the keys that the phone uses are not bound to act (their bind is off): they are called only
    # with the phone's window open and holding the keys. The keys that work everywhere are called without it.
    phone_only = {f"SUPER + CTRL + code:{n}" for n in range(10, 15)} | {
        f"SUPER + CTRL + {k}" for k in ("LEFT", "RIGHT", "UP", "DOWN")}
    elsewhere = [k for k in own if k not in phone_only and k != "SUPER + CTRL + code:19"]
    called = []
    for key in elsewhere:
        ok, text = D.eval_lua(env, f'PK_BINDS["{name_for(names, key)}"]()')
        if not ok:
            called.append((key, text[:100]))
    phone_out = S.RUN / "phone-keys.txt"
    D.open_window(env, "pocketside", "Pocketside", sink(phone_out))
    ready = S.wait_for(lambda: Path(f"{phone_out}.ready").exists(), 8)
    time.sleep(1.0)
    holds = bool(ready) and (D.active(env).get("class") == "pocketside")
    L.check("the phone's window is open and holds the keys for the phone's own keys", holds, D.active(env).get("class"))
    for key in sorted(phone_only):
        ok, text = D.eval_lua(env, f'PK_BINDS["{name_for(names, key)}"]()')
        if not ok:
            called.append((key, text[:100]))
    L.check("each shortcut's function runs without an error (key presses are not sent, see the report)",
            not called, called[:3])
    time.sleep(0.8)
    sent = D.read_text(phone_out)
    # The phone's window sees the key with Super + Ctrl held (foot writes xterm's chord, 13 = Ctrl + Super, for 1 and
    # the arrows). Foot writes Ctrl + 2 to Ctrl + 5 as legacy control bytes instead, so 2 to 5 are not matched here:
    # the phone's own window is an app, not foot, and only that window's own test can say what it receives.
    chords = ["\x1b[27;13;49~", "\x1b[1;13D", "\x1b[1;13C", "\x1b[1;13A", "\x1b[1;13B"]
    lost = [repr(c) for c in chords if c not in sent]
    L.check("the phone's window gets 1 and the four arrows with Super + Ctrl held, as the functions send them",
            not lost, f"missing {lost[:3]}; got {len(sent)} bytes")
    ok, text = D.eval_lua(env, f'PK_BINDS["SUPER + CTRL + code:19"]()')
    L.check("the 0 key's function (show or hide the phone) runs without an error", ok, text[:100])

    L.check("the file holds the shortcuts, and J is in its list of keys left alone",
            "togglePanelAt" in desktop.rules_path().read_text() and OWN_KEY in desktop.rules_path().read_text())

    # A bind the person writes after the setup: their file has it before Hyprland loads it, so the next placement sees
    # it without any reload; after the reload the key is theirs and none of ours is on it.
    own_file = D.home() / ".config" / "hypr" / "bindings.lua"
    with own_file.open("a", encoding="utf-8") as f:
        f.write('o.bind("SUPER + CTRL + G", "Mine: opens nothing", function() end)\n')
    said = D.place_desktop([])
    # J is named too: it is the person's own bind from the start, and Hyprland's list shows it as theirs as well.
    L.check("a bind written after the setup: the next placement leaves G alone, names it with J, and says nothing else",
            said == [desktop.KEPT.format("SUPER + CTRL + G, SUPER + CTRL + J")], said)
    D.reload(env)
    on_g = [b for b in D.binds(env) if K.bind_key(b) == K.canon("G") and b.get("modmask") == K.SUPER_CTRL]
    L.check("after the reload, G is the person's bind, and no shortcut of ours is on it",
            [b.get("description") for b in on_g] == ["Mine: opens nothing"],
            [b.get("description") for b in on_g])

    # Switch off: no shortcut at all, and the person's and the stock binds as they were.
    D.write_switches(False, False)
    desktop.place(placed.Record(), lambda s: None)
    D.reload(env)
    after = D.binds(env)
    still = [b for b in after if b.get("description") in set(texts.values())]
    L.check("the switch off: no shortcut is bound after the reload", not still, [b["description"] for b in still][:3])
    L.check("the switch off: the person's own J bind is still there",
            any(b.get("description") == OWN_TEXT for b in after))
    L.check("the switch off: Omarchy's own 'Bar panel 1' is back", any(b.get("description") == "Bar panel 1" for b in after))

    # The dock, with the real omarchy in the box (its answer is what the test takes).
    D.write_switches(True, True)
    said = D.place_desktop([])
    pins = [it for it in placed.Record().items() if it["kind"] == "pin"]
    failed = desktop.PIN_FAILED in said
    L.check("the dock with the real omarchy in the box: the pin is listed when it answers, else one sentence says so",
            bool(pins) != failed, (len(pins), said[-1:] if said else "no sentence"))
    print(f"      note  the real omarchy in the box {'refused' if failed else 'took'} the pin: "
          f"{'pin listed' if pins else 'no pin listed'}", flush=True)
    D.write_switches(False, False)
    desktop.place(placed.Record(), lambda s: None)


if __name__ == "__main__":
    try:
        main()
    except S.Stop as stop:
        print(f"not run  {stop}", flush=True)
        sys.exit(2)
    finally:
        D.stop()
    L.finish()
