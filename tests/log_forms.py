# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Every line the service writes is one of common.FORMS, with as many values as the form has places: a walk over the
source of service/ finds each log("name", ...) call and checks it. log() never raises: a form that is not there, or
values that do not fit it, writes the one fixed sentence (common.UNKNOWN_FORM) and no value; the report keeps that
sentence. The events file is a temporary one."""
import ast
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

sys.path.insert(0, str(L.SERVICE))
import common  # noqa: E402
import report  # noqa: E402

calls, bad, dynamic = [], [], []
for path in sorted(L.SERVICE.glob("*.py")):
    for node in ast.walk(ast.parse(path.read_text())):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "log"):
            continue
        if not node.args or any(isinstance(a, ast.Starred) for a in node.args):
            dynamic.append(f"{path.name}:{node.lineno}")
            continue
        first = node.args[0]
        if isinstance(first, ast.IfExp):          # log("a" if cond else "b"): both names are checked
            names = [first.body, first.orelse]
        else:
            names = [first]
        if not all(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in names):
            dynamic.append(f"{path.name}:{node.lineno}")
            continue
        for n in names:
            calls.append((path.name, node.lineno, n.value, len(node.args) - 1))
            if n.value not in common.FORMS or common.places(common.FORMS[n.value]) != len(node.args) - 1:
                bad.append(f"{path.name}:{node.lineno} log({n.value!r}, {len(node.args) - 1} values)")
L.check("every log(\"name\", ...) call in service/ names a form with as many places as it has values",
        bool(calls) and not bad and not dynamic, f"{len(calls)} calls; wrong: {bad}; not checkable: {dynamic}")
L.check("every form in common.FORMS is a sentence with plain places ({} or nothing)",
        all(common.places(t) == t.count("{}") for t in common.FORMS.values()),
        [k for k, t in common.FORMS.items() if common.places(t) != t.count("{}")])

with tempfile.TemporaryDirectory(prefix="pk-w2e-log-") as tmp:
    tmp = Path(tmp)
    common.STATE = tmp / "state"
    common.EVENTS = common.STATE / "events.log"
    tries = [
        ("no_such_form", ("made-up",)),
        ("sent", (1,)),
        ("sent", (1, 2, 3)),
        (None, ()),
        ("sent", ("made-up secret", 2)),
    ]
    for form, values in tries:
        try:
            common.log(form, *values)
            raised = None
        except Exception as e:             # any raise is a failure of this test
            raised = repr(e)
        if raised:
            L.check(f"log({form!r}) does not raise", False, raised)
            break
    else:
        L.check("log() never raises on an unknown form or the wrong number of values", True)
    text = common.EVENTS.read_text() if common.EVENTS.exists() else ""
    L.check("the unknown form and the wrong values each write the one fixed sentence, and no value",
            text.count(common.UNKNOWN_FORM) == 4 and "made-up" not in text and "secret" not in text, text[:200])
    common.log("sent", 68000, 12)
    L.check("a form with its values is written as before",
            common.EVENTS.read_text().endswith("a file went to the phone: 68000 bytes in 12 ms\n"))
    L.check("the report keeps the fixed sentence and the file lines it may keep",
            report.keep_log([f"2026-12-30 10:00:00 {common.UNKNOWN_FORM}"]) != []
            and report.keep_log([f"2026-12-30 10:00:00 {common.FORMS['sent'].format(68000, 12)}"]) != [])
L.finish()
