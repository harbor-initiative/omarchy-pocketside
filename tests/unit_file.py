# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Nothing that the service's unit runs clears the clipboard, and nothing in service/ clears it either: wl-copy is given
--clear only together with --primary, and only in page.py, which empties the selection while it reads an address
(as documented). A stop or a restart leaves the user's clipboard as it is."""
import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

HERE = Path(__file__).resolve().parent.parent / "service"
unit = (HERE / "pocketside.service.in").read_text()
stops = [line for line in unit.splitlines() if line.startswith("ExecStopPost=")]
L.check("the unit runs no clipboard command at all", "wl-copy" not in unit and "clip" not in unit.lower())


def wl_copy_calls(path):
    """For each call in one file that runs wl-copy (by its variable or by its name): the string arguments of that call."""
    out = []
    for call in ast.walk(ast.parse(path.read_text())):
        if not isinstance(call, ast.Call):
            continue
        runs = any((isinstance(n, ast.Name) and n.id == "WL_COPY")
                   or (isinstance(n, ast.Constant) and n.value == "wl-copy") for n in ast.walk(call))
        if runs:
            out.append([c.value for a in call.args for c in ast.walk(a) if isinstance(c, ast.Constant)
                        and isinstance(c.value, str)])
    return out


def clears(args):
    return any(a in ("-c", "--clear") or a.startswith("--clear=") for a in args)


def primary(args):
    return any(a in ("-p", "--primary") for a in args)


calls = [(p.name, args) for p in sorted(HERE.glob("*.py")) for args in wl_copy_calls(p)]
clearing = [(name, args) for name, args in calls if clears(args)]
bare = [(name, args) for name, args in clearing if not primary(args)]
L.check("wl-copy is never given --clear without --primary: the clipboard is not cleared",
        bool(calls) and not bare, f"{len(calls)} calls checked, clearing without --primary: {bare}")
emptied = sorted({name for name, args in clearing if primary(args)})
L.check("the selection is emptied only by page.py, and there at least once", emptied == ["page.py"], emptied)
L.check("the two other stop steps stay: the state file, and our adb server",
        len(stops) == 2 and "rm -f %t/pocketside/state.json" in stops[0] and "adb kill-server" in stops[1], stops)
L.finish()
