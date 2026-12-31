#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock option's small rules: a PIN is 4 to 32 printable ASCII characters, whole counts are capped or unknown,
the computer-side sentences are in one TEXT dict, and the documented constants are kept."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import parts  # noqa: E402

folder = L.SRC / "options" / "lock"
cls = parts.load_file("option_lock_rule", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_lock_rule"]

L.check("the option part has the unlock command", cls.COMMANDS == ("unlock",), cls.COMMANDS)
L.check("constants LOOK, COVER, UNCOVER and WAIT_MOST are kept",
        mod.LOOK == 0.5 and mod.COVER == 0.6 and mod.UNCOVER == 0.4 and mod.WAIT_MOST == 86400,
        (mod.LOOK, mod.COVER, mod.UNCOVER, mod.WAIT_MOST))
L.check("the computer-side sentences are in TEXT", mod.TEXT.get("locked") == "Unlock this computer first."
        and mod.TEXT.get("first") == "Open your phone first." and mod.TEXT.get("not_pin") == "That isn't a PIN.",
        mod.TEXT)

GOOD = ["1234", "0000", "a" * 32, "abc def", "!~!~", "42 4", " !~ ", "12345678"]
BAD = [None, 1234, "", "123", "1" * 33, "1234\n", "1234\t", "1234\x7f", "1234\u00e9", ["1", "2", "3", "4"]]
L.check("PINs of 4 to 32 printable ASCII characters are accepted",
        all(mod.is_pin(x) for x in GOOD), [x for x in GOOD if not mod.is_pin(x)])
L.check("short, long, non-ASCII and non-string PINs are refused",
        not any(mod.is_pin(x) for x in BAD), [x for x in BAD if mod.is_pin(x)])
L.check("a 3-character PIN is refused and a 4-character one taken", not mod.is_pin("123") and mod.is_pin("1234"))

L.check("whole counts cap at the most and refuse wrong types or negative values",
        mod.whole(0, 4) == 0 and mod.whole(3, 4) == 3 and mod.whole(9, 4) == 4
        and mod.whole(90000, mod.WAIT_MOST) == mod.WAIT_MOST
        and mod.whole(-1, 4) is None and mod.whole("3", 4) is None and mod.whole(True, 4) is None
        and mod.whole(None, 4) is None, [(x, y, mod.whole(x, y)) for x, y in
                                         ((0, 4), (9, 4), (90000, 86400), (-1, 4), ("3", 4), (True, 4), (None, 4))])
L.finish()
