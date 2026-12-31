#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The text a new person reads, from a terminal: the opening only while nothing is set up, the frames of pairing and
the alerts app word for word, the switches from one text, the ending word for word, and no line over 100 characters
outside those frames and switches. A second run from a terminal shows no opening."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

OPENING = ("Pocketside connects this computer with your Android phone. This takes about ten minutes.\n\n"
           "You need:\n"
           "  - your phone beside you, unlocked, on the same Wi-Fi as this computer\n"
           "  - for Tailscale: Tailscale on both, signed in with the same account (on the phone: from the Play Store)\n"
           "  - for a local network: both on the same Wi-Fi or local network\n\n"
           "It puts a command, a background service and window rules on this computer, and a helper and a\n"
           "small app on your phone. pocketside uninstall takes everything back.")
OPEN_ASK = "Press Enter to begin, or Ctrl+C to leave:"
PAIR_FRAME = ("Pairing: Your phone lets this computer in with a six-digit code. On the phone:\n"
              "  1. Settings > About phone > Software information: tap Build number seven times.\n"
              "     This shows Developer options. Skip it if you have them already.\n"
              "  2. Settings > Developer options: turn on Wireless debugging.\n"
              "  3. Tap the words Wireless debugging, then Pair device with pairing code. Leave that page open.\n"
              "The names differ a little from phone to phone.\n"
              "Good to know: a paired computer has full control of the phone. Do this on a network you trust.\n"
              "Waiting for your phone to show its code (Ctrl+C stops) ...")
FOUND = "Pairing: The network lists a phone at 192.0.2.10:37003: serial PKTEST0001, model Example-One."
ASK = "Check that this is your phone, then type the six digits it shows now and press Enter:"
APP_FRAME = ("App on your phone: To show your phone's alerts here, a small app goes on your phone. It is signed on\n"
             "this computer. It gets these rights:\n"
             "  - Notifications: it reads all of your phone's notifications and sends them to this computer only.\n"
             "  - Battery: it may run in the background, so alerts still arrive while the screen is off.\n"
             "  - Its own notices: it may show a note while it shares a file.\n"
             "Without the app the phone's screen still works here, but no alerts and no sharing from the phone.\n"
             "Press Enter to install it, or type n to leave it out:")
SWITCHES = [
    ("clipboard", "Text you copy goes to the other device by itself, both ways. Any program here can read it."),
    ("codes", "Login codes that reach your phone show here too. Off hides the words of an alert that looks like one."),
    ("replies", "You can answer alerts from this computer. Any program here can send such an answer."),
    ("photos", "The newest photos of your phone show here, so you can send or copy them."),
    ("save", "Files you share from your phone are saved here by themselves, without asking."),
    ("links", "Links you share from your phone open here by themselves."),
    ("keys", "Keyboard shortcuts for the phone's window: Super and Ctrl with a number or a letter."),
    ("dock", "Your phone gets its own icon in the dock."),
]
ENDING = ("Pocketside is ready. Click the phone in the bar to see your phone's alerts and to open its screen.\n"
          "What it may do: pocketside option        If something doesn't work: pocketside check\n"
          "Remove everything: pocketside uninstall, then omarchy plugin remove harbor-initiative.pocketside")

box = B.SetupBox()
src = box.src
box.fresh()
box.phone_set(pairing=[{"address": "192.0.2.10:37003"}])
code, text = B.child(src, "", 0, stdin="\n\n123456\n1 4\n\n", tty=True)
S.check("at a terminal, while nothing is set up: the opening is shown word for word", OPENING in text, text[:160])
S.check("the opening asks: Press Enter to begin, or Ctrl+C to leave:", OPEN_ASK in text)
S.check("the run from a terminal finishes", code == 0 and "Pocketside is ready" in text, text.strip()[-200:])
S.check("the pairing frame is shown word for word", PAIR_FRAME in text)
S.check("the phone's announced address, serial and model are shown before the code question",
        FOUND in text and ASK in text and text.index(FOUND) < text.index(ASK), text[-500:])
S.check("the alerts app frame is shown word for word, with its question", APP_FRAME in text)
S.check("the switches are listed from one text: name and sentence as the setting has them",
        all(f"  {n}. {name}: {says}" in text for n, (name, says) in enumerate(SWITCHES, 1)))
on = {name for name, value in json.loads(
    (box.home / ".config/pocketside/settings.json").read_text())["on"].items() if value is True}
S.check("the numbers typed turn on exactly those switches", on == {"clipboard", "photos"}, sorted(on))
S.check("the ending is shown word for word", ENDING in text, text.strip()[-220:])
for line in text.splitlines():
    if len(line) > 100 and not any(line.startswith(x) for x in ("  ", "Pairing:", "App on your phone:", "This ")) \
            and not any(f"{name}: {says}" in line for name, says in SWITCHES):
        S.check("no line of the run is over 100 characters outside the frames", False, line[:140])
        break
else:
    S.check("no line of the run is over 100 characters outside the frames", True)

code2, text2 = B.child(src, "", 0, stdin="\n", tty=True)
S.check("a second run from a terminal, once set up, shows no opening", code2 == 0 and OPEN_ASK not in text2,
        text2.strip()[-200:])
box.cleanup()
S.finish()
