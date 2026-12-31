#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The rest of pairing: no code can be typed without a terminal, Android 13 refused, Android 15 accepted, and a locked
computer that waits and then goes on."""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box

C.case("no code can be typed when there is no input",
       lambda: None, "pair", "", ["Open setup in a terminal"], lambda: None, fix_stdin="123456\n")
C.case("Android 13 is too old",
       lambda: box.phone_set(sdk=33), "pair", "123456\n", ["Pocketside needs Android 14 or newer"],
       lambda: box.phone_set(sdk=34), fix_step="pair")
C.case("Android 15 is accepted",
       lambda: box.phone_set(sdk=35), "pair", "123456\n", ["Paired with"], fails=False)


def locked_then_free():
    """This computer locked: setup waits and says so, and goes on once the lock is gone."""
    lock = box.run / "pocketside" / "locked"
    lock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock.write_text("yes")
    threading.Timer(3, lambda: lock.unlink(missing_ok=True)).start()


C.start()
locked_then_free()
code, text = C.run("pair", "123456\n")
S.check("this computer locked: setup says so and waits", "This computer is locked" in text, text.strip()[-200:])
S.check("this computer locked: then goes on to the pairing", code == 0 and "Paired with" in text, code)

box.cleanup()
S.finish()
