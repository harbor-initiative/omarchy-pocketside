# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""service/screen.py during a call: the sentence the user sees is exact, and the window counts a call only while the
alerts app says one is ringing or up. Makes no network or file access."""
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import screen  # noqa: E402


class App:
    def __init__(self, calling):
        self.calling = calling

    def in_call(self):
        return self.calling


def part_of(app):
    return SimpleNamespace(svc=SimpleNamespace(part=lambda name: app if name == "alerting" else None))


L.check("the call sentence is exactly the one the brief gives",
        screen.CALL_SILENT == "No phone sound during a call. Reopen the window afterwards.", screen.CALL_SILENT)
L.check("a call up on the phone counts", screen.Part.in_call(part_of(App(True))) is True)
L.check("no call counts as no call", screen.Part.in_call(part_of(App(False))) is False)
L.check("no alerts app counts as no call", screen.Part.in_call(part_of(None)) is False)
L.finish()
