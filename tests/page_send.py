# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""An address typed on standard input (page -) opens on the phone when it is a plain https or http address; the address
is never a command argument; a refused address opens nothing and says why in one sentence."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402
import _files_phone as P  # noqa: E402

b = P.box()
try:
    ph = P.connect(b)
    r = b.cli("page", "https://example.test/as-argument")
    L.check("an address as an argument is a wrong use: exit 2, nothing opened", r.returncode == 2 and ph.opened == [],
            (r.returncode, r.stdout[:60]))
    r = b.cli("page", "-", text="https://example.test/made-up?x=1")
    L.check("an address on standard input opens on the phone", r.returncode == 0
            and bool(L.until(5, lambda: ph.opened == ["https://example.test/made-up?x=1"])), (r.returncode, ph.opened))
    refused = [
        ("javascript:", "javascript:alert(1)", "That isn't a web address."),
        ("file:", "file:///etc/hosts", "That isn't a web address."),
        ("a line break", "https://example.test/\nx", "That is more than one line. Nothing was sent."),
        ("localhost", "http://localhost/", "That page lives only on this computer."),
    ]
    for what, text, sentence in refused:
        r = b.cli("page", "-", text=text)
        L.check(f"{what} is refused: exit 1 with one sentence, nothing opened",
                r.returncode == 1 and r.stdout.strip() == sentence and len(ph.opened) == 1, r.stdout.strip()[:60])
finally:
    b.close()
L.finish()
