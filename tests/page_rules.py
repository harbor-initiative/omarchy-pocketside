# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The address rules of the page part, checked on their own: only http and https; no user name; no line break or
invisible character; no computer of this network (localhost, loopback, the numeric forms of loopback); a port in
range; a length limit. A web address with letters of another alphabet goes as its ASCII (punycode) form."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import page  # noqa: E402

CASES = [
    ("javascript: is refused", "javascript:alert(1)", "not_web"),
    ("file: is refused", "file:///etc/hosts", "not_web"),
    ("a line break inside is refused", "https://example.test/\nx", "not_web"),
    ("a direction mark inside is refused", "https://example.test/\u202eevil", "not_web"),
    ("a user name is refused", "https://user@192.0.2.7/", "user"),
    ("localhost is refused as local", "http://localhost:8080/", "local"),
    ("127.0.0.1 is refused as local", "http://127.0.0.1/", "local"),
    ("the IPv6 loopback is refused as local", "http://[::1]/", "local"),
    ("the number 2130706433 (loopback) is refused as local", "http://2130706433/", "local"),
    ("a port out of range is refused", "http://example.test:99999/", "not_web"),
    ("a plain https address is sent", "https://example.test/a?b=1", None),
    ("a backslash reads as a slash, the way a browser reads it", "https://example.test\\evil.test/", None),
    ("a name in another alphabet is sent as its ASCII form", "https://b\u00fccher.example/", None),
    ("an address over 4000 characters is refused as too long", "https://example.test/" + "a" * 4100, "long"),
]

for what, text, want in CASES:
    url, host, bad = page.check_address(text)
    if want is None:
        L.check(what, bad is None and url is not None and " " not in url, (url or "")[:60])
    else:
        L.check(what, bad == want, bad)

L.check("the punycode of the name in another alphabet is xn--bcher-kva",
        page.check_address("https://b\u00fccher.example/")[1] == "xn--bcher-kva.example",
        page.check_address("https://b\u00fccher.example/")[1])
L.check("a space inside is never one address", not page.one_address("https://example.test/ b"))
L.check("one address: the whole text, spaces only at the ends",
        page.one_address("https://example.test/a") and not page.one_address("https://example.test/a\nhttps://b"))
L.finish()
