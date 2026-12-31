# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Words the user types never stand in the arguments: a reply, an address, a search word go on standard input,
and the service receives them apart from the command words."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

SECRET = "my secret reply, with 'quotes' and $(echo no)"
box = L.Box(stand_ins={"screen": str(L.FAKE / "stand_in.py")}).start()
echo = box.fake_dir / "echo.log"


def last():
    lines = echo.read_text().splitlines() if echo.exists() else []
    return json.loads(lines[-1]) if lines else None


try:
    r = box.cli("alert", "reply", "ID1", "SEEN1", text=SECRET + "\n")
    got = last()
    L.check("alert reply: exit 0", r.returncode == 0, r.stdout)
    L.check("alert reply: the typed words reach the part as typed, not in the command",
            got and got["said"] == SECRET and SECRET not in json.dumps(got["cmd"]), got)
    L.check("alert reply: the command words are only the verb and the ids", got and got["cmd"] == ["alert", "reply",
            "ID1", "SEEN1"], got and got["cmd"])

    r = box.cli("alert", "reply", "ID1", text="first line\nsecond line\n")
    L.check("a reply of two lines is refused with exit 1 and nothing is sent", r.returncode == 1
            and "one line" in r.stdout and last()["cmd"] != ["alert", "reply", "ID1"], r.stdout)

    r = box.cli("page", "-", text="https://example.org/private?x=1\n")
    got = last()
    L.check("page -: the address comes on standard input", got and got["cmd"] == ["page"]
            and got["said"] == "https://example.org/private?x=1", got)

    before = last()
    r = box.cli("page", "example.org/argument")
    L.check("page with an address as an argument is refused: exit 2, and nothing reaches the service",
            r.returncode == 2 and last() == before, f"{r.returncode} {last()}")

    before = last()
    for words in (["ask", "yes"], ["ask", "no"], ["ask", "open"], ["ask", "copy"]):
        r = box.cli(*words)
        L.check(f"{' '.join(words)} without a number: exit 2, nothing sent", r.returncode == 2 and last() == before,
                f"{r.returncode} {last()}")
    r = box.cli("ask", "yes", "1")
    L.check("ask yes N reaches the service with its number", r.returncode != 2 and last() and last()["cmd"] == [
            "ask", "yes", "1"], f"{r.returncode} {last()}")

    r = box.cli("say", text="A sentence for the pop-up.\n")
    L.check("say: its sentence goes on standard input and exits 0", r.returncode == 0, r.stdout)
    r = box.cli("say", "A sentence as an argument")
    L.check("say with words as arguments is wrong use: exit 2, nothing sent",
            r.returncode == 2 and "A sentence" not in json.dumps(last() or {}), r.returncode)
finally:
    box.close()
L.finish()
