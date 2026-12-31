# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Which shared text opens by itself: only https, with a plain name that has a dot and a real ending, no user name,
no backslash, no invisible or line-break character, no local name, no IP address. Everything else waits for the user."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import share  # noqa: E402

CASES = [
    ("an https address with a plain name opens by itself", "https://example.test/a", True),
    ("an https address with a port opens by itself", "https://example.test:443/", True),
    ("http does not open by itself", "http://example.test/", False),
    ("javascript: does not open by itself", "javascript:alert(1)", False),
    ("file: does not open by itself", "file:///etc/hosts", False),
    ("a line break inside does not open by itself", "https://example.test/\nx", False),
    ("a user name does not open by itself", "https://user@192.0.2.7/", False),
    ("a backslash does not open by itself", "https://example.test\\x", False),
    ("an IP address does not open by itself", "https://127.0.0.1/", False),
    ("a numeric loopback does not open by itself", "https://2130706433/", False),
    ("a local name does not open by itself", "https://printer.local/", False),
    ("a single-label name does not open by itself", "https://localhost/", False),
]
for what, url, want in CASES:
    L.check(what, share.opens_by_itself(url) is want, share.opens_by_itself(url))

L.check("the name shown for a lookalike is its ASCII form",
        share.site_name("https://b\u00fccher.example/") == "xn--bcher-kva.example", share.site_name("https://b\u00fccher.example/"))
L.check("the name shown for a long host keeps its end and stays at 60 characters",
        len(share.site_name("https://" + "a" * 300 + ".example.test/")) <= 60
        and share.site_name("https://" + "a" * 300 + ".example.test/").endswith(".example.test"))
L.finish()
