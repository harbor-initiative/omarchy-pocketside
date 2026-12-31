# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""shape() accepts every command row and refuses each near miss."""
import importlib.machinery
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

cli = importlib.machinery.SourceFileLoader("pocketside_cli_shape",
                                           str(HERE.parent / "service" / "pocketside")).load_module()

HEX = "0123456789abcdef0123456789abcdef"
PKG = "com.example.app"
ID = "img:12"
VALID = [
    ["unlock"], ["unlock", "wake"],
    ["app", "open", ID], ["app", "open", ID, "1.c1"], ["app", "close"],
    ["camera"], *([["camera", x] for x in ("on", "off", "told", "front", "back", "turn", "keep",
                                           "again-firefox", "again-chrome")]),
    ["apk", "yes", HEX], ["apk", "no", HEX], ["apk", "open", PKG], ["apk", "forget", PKG],
    ["look"], ["look", "back"], ["look", "dark", "on"], ["look", "dark", "off"],
    ["look", "text", "on"], ["look", "text", "off"],
    ["door", "1024"], ["door", "65535"], ["door", "stop"], ["door", "stop", "1024"],
    ["applog"], ["applog", PKG], ["applog", "--pause"], ["applog", PKG, "--pause"],
    ["applog", "open"], ["applog", "open", PKG],
    ["paper", "pick", ID], ["paper", "clear"], ["paper", "make"], ["paper", "cancel"],
    ["media", "play"], ["media", "pause"], ["media", "next"], ["media", "previous"],
    ["ring", "on"], ["ring", "off"],
    ["dial", "number"], ["dial", "link", "tel:+15550100"], ["dial", "yes", "1"], ["dial", "no", "99"],
]
bad = [a for a in VALID if not cli.shape(a)]
L.check("every command shape is accepted", not bad, bad)

INVALID = [
    ["unlock", "forget"], ["unlock", "wake", "x"], ["unlock", "remember", "on"],
    ["app", "open"], ["app", "open", ID, "1.c1", "x"], ["app", "nope"],
    ["app", "open", "bad id"], ["camera", "again"], ["camera", "on", "off"],
    ["apk", "yes", "badkey"], ["apk", "yes", HEX.upper()], ["apk", "maybe", HEX],
    ["apk", "open", "nodot"], ["apk", "open", "a b.c"], ["apk", "forget"],
    ["look", "dark", "maybe"], ["look", "dark", "on", "x"], ["look", "text"],
    ["door"], ["door", "123456"], ["door", "abc"], ["door", "stop", "123456"], ["door", "stop", "1", "x"],
    ["applog", "--pause", "x"], ["applog", PKG, "extra"], ["applog", "open", "--pause"],
    ["applog", "open", PKG, "x"], ["applog", "nodot"],
    ["paper", "pick"], ["paper", "pick", "bad id"], ["paper", "make", ID], ["paper", "other"],
    ["media", "stop"], ["ring", "maybe"],
    ["dial", "number", "x"], ["dial", "link"], ["dial", "link", "a", "b"], ["dial", "link", "x" * 201],
    ["dial", "link", "tel:5\n5"], ["dial", "yes"], ["dial", "yes", "abc"], ["dial", "yes", "1234567890"],
    ["dial", "no", "-1"],
]
wrong = [a for a in INVALID if cli.shape(a)]
L.check("every near miss is refused", not wrong, wrong)
L.finish()
