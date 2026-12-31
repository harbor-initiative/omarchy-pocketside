#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Files that Pocketside put into the system are listed in the record: uninstall says so first, with their full paths
and the undo command of each recorded system part, and ends without removing anything, even with --yes."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
from _w8_check import check, end  # noqa: E402

box = W.world()
W.heavy()
copy = W.make_copy(box.root / "copy")
shutil.copytree(W.REPO / "system", copy / "system")
W.install_copy(copy, "0.1.0")
import placed  # noqa: E402
import system  # noqa: E402
calls_dest = next(iter(system.destinations("calls")))
internet_dest = next(iter(system.destinations("internet")))
rec = placed.Record()
rec.add("root", calls_dest, side="computer")
rec.add("root", internet_dest, side="computer")
code, out, err = W.run_cmd("uninstall", copy, None, {"yes": True})
lines = W.sentences(out)
cmd = W.command_path()
check("ends with 1", code == 1, code)
check("the first sentence names the full paths first, then each recorded system part's own undo command with its full path",
      lines[:1] == [f"Pocketside put files into the system, and this command does not take them out: {calls_dest}, "
                    f"{internet_dest}. Nothing was removed. Take them out first with: sudo {cmd} system calls --undo and "
                    f"sudo {cmd} system internet --undo, then run uninstall again."], lines[:1])
check("no bare system --undo is named", "system --undo" not in lines[0] if lines else False)
check("nothing else is said: nothing was removed", len(lines) == 1, lines)
check("the command, the program and the record are still there",
      W.command_path().is_symlink() and (W.data() / "current").exists() and (W.state() / "placed.json").exists())
W.finish(box)
end()
