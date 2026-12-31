#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The failures of this computer's own steps: Tailscale not signed in or off, a missing program, and a scrcpy of another
version. Missing programs are named with the one command that installs them; setup waits for Enter, looks again, and
never runs that command itself."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

C = X.Cases()
box = C.box
MISSING = "These programs are missing here: scrcpy. The command that installs them is: omarchy pkg add scrcpy"

C.case("Tailscale not signed in",
       lambda: box.computer(tailscale="NeedsLogin"), "computer", "",
       ["isn't signed in yet"], lambda: box.computer(tailscale="Running"))
C.case("Tailscale off here",
       lambda: box.computer(tailscale="Stopped"), "computer", "",
       ["Tailscale is off on this computer"], lambda: box.computer(tailscale="Running"))
C.case("a program is missing: named with its command, and setup stops at the question",
       lambda: X.remove_scrcpy(C), "computer", "", [MISSING, "omarchy pkg add scrcpy"],
       lambda: X.link_scrcpy(C), only_bin=True)
S.check("a program is missing: setup never runs the install command", C.omarchy_never_run())

C.start()
X.remove_scrcpy(C)
code, text = C.run("computer", "\n", path=C.bin_only_path())
S.check("Enter, and the program is still missing: setup names it again and stops",
        code != 0 and "These programs are still missing here: scrcpy" in text, text.strip()[-300:])
S.check("Enter, and the program is still missing: the install command is not run", C.omarchy_never_run())

C.start()
X.remove_scrcpy(C)
code, text = C.wait_for_enter("computer", lambda: X.link_scrcpy(C))
S.check("the programs are installed while setup waits: Enter looks again and goes on",
        code == 0 and "The programs are there now." in text and "This computer: Done." in text, text.strip()[-300:])
S.check("the program was found without the install command ever being run", C.omarchy_never_run())

C.case("scrcpy of another version is said, and setup goes on",
       lambda: box.computer(scrcpy="5.1.0"), "computer", "",
       ["not the tested version"], fails=False)

box.cleanup()
S.finish()
