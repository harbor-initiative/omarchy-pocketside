# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The command layer of `pocketside model get|put|remove`: get checks this computer's 12 pinned files and downloads
nothing; put copies the 10 payload files, NOTICE.txt and model.sums to the phone; remove takes the phone's model
folder's closed list away. Terminal only; the work itself is in setup/phone.py."""
import sys
from pathlib import Path

import common
import pair
import phone
from placed import Refused

USAGE = "Use: pocketside model get | put [DIR] | remove"
TERMINAL = "Run it in a terminal: pocketside model {}"
DEFAULT = common.DATA / "model"


def check(folder, say=print):
    """Whether the local folder holds all 12 pinned files at their size and sha256; print what is missing or changed."""
    try:
        _, bad = phone.model_local_problem(folder)
    except (OSError, ValueError):
        say(phone.MODEL_DAMAGE)
        return False
    if bad:
        say(phone.MODEL_DAMAGE)
        say(f"Missing or changed: {', '.join(bad)}.")
        return False
    say("The model on this computer is complete.")
    return True


def main(args):
    """`model get | put [DIR] | remove`: returns 0 done, 1 failed, 2 wrong use or no terminal."""
    args = list(args)
    if not (args in (["get"], ["remove"], ["put"]) or (len(args) == 2 and args[0] == "put")):
        print(USAGE)
        return 2
    if not sys.stdin.isatty():
        print(TERMINAL.format(" ".join(args)))
        return 2
    if args[0] == "get":
        return 0 if check(DEFAULT) else 1
    serial = pair.paired_serial()
    if serial is None:
        print(phone.NOT_CONNECTED)
        return 1
    folder = Path(args[1]) if args[0] == "put" and len(args) == 2 else DEFAULT
    with phone.Phone(serial) as p:
        try:
            p.connect()
        except Refused as e:
            print(e.text)
            return 1
        if args[0] == "put":
            ok = phone.model_put(p, folder, print)
        else:
            ok = phone.model_remove(p, folder, print)
    return 0 if ok else 1
