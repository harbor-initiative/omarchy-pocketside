#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What goes into the phone's shell is quoted by one function: each word comes back from a real sh as it went in,
however it is written. Also: the phone's text is cleaned before it is shown, and the MD5 form of a key."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

S.Box()
import phone  # noqa: E402

WORDS = ["", "plain", "it's", "a b", "$HOME", "`id`", "x;y", "new\nline", "back\\slash", "*", "'", "''", "\"",
         "é ü", "$(echo hi)", "-", "--x", "a\tb", "&& echo no", "#comment", "%s%d", "\\'", "'\"'\"'",
         "/data/local/tmp/pocketside/bridge.dex", "io.github.harbor_initiative.pocketside/.Listener"]
bad = []
for word in WORDS:
    out = subprocess.run(["sh", "-c", f"printf '%s' {phone.sh_quote(word)}"], capture_output=True, timeout=10)
    if out.stdout != word.encode():
        bad.append((word, out.stdout))
S.check(f"quote: {len(WORDS)} words come back from sh as they went in", not bad, bad[:2])

try:
    phone.sh_quote("a\x00b")
    S.check("quote: a NUL is refused", False)
except ValueError:
    S.check("quote: a NUL is refused", True)
try:
    phone.sh_quote(None)
    S.check("quote: a non-text word is refused", False)
except ValueError:
    S.check("quote: a non-text word is refused", True)

try:
    phone.sh_assign("1X", "value")
    S.check("assign: a name that is not plain is refused", False)
except ValueError:
    S.check("assign: a name that is not plain is refused", True)
out = subprocess.run(["sh", "-c", phone.sh_assign("CLASSPATH", "/a b/c'd") + ' sh -c \'printf %s "$CLASSPATH"\''],
                     capture_output=True, timeout=10)
S.check("assign: the value arrives whole in the variable", out.stdout == b"/a b/c'd", out.stdout)

# the start line and the other scripts with a value in them parse in sh
for label, line in (("start", phone._start_line()),
                    ("unpair", f"{phone.sh_assign('CLASSPATH', '/data/x y/bridge.dex')} app_process / Unpair "
                               f"{phone.sh_quote('AAA== me')} {phone.sh_quote('AA:BB')}")):
    syntax = subprocess.run(["sh", "-n", "-c", line], capture_output=True, timeout=10)
    S.check(f"quote: the {label} line is valid sh", syntax.returncode == 0, syntax.stderr[:80])

# the phone's text: no carriage return, no control character, bounded
text = "Example-One\r\n\x1b[31mred\x07\x00 end\r\n"
shown = phone.clean(text)
S.check("clean: carriage returns and control characters are removed",
        "\r" not in shown and "\x1b" not in shown and "\x07" not in shown and "\x00" not in shown and "red end" in shown,
        repr(shown))
S.check("clean: the text is bounded", len(phone.clean("x" * 5000)) == 300 and len(phone.clean("x" * 50, limit=10)) == 10)
S.check("clean: tabs and new lines stay", phone.clean("a\tb\nc") == "a\tb\nc")

# the MD5 form of a public key, with a published test vector: MD5("abc")
vector = phone.md5_colon("YWJj")                       # base64 of b"abc"
S.check("md5: the MD5 form is upper case with colons",
        vector == "90:01:50:98:3C:D2:4F:B0:D6:96:3F:7D:28:E1:7F:72", vector)

# one class of refusal for the phone's steps, and the names that were removed are gone
import placed as _placed  # noqa: E402
S.check("refusal: the phone's class is the one the record uses", phone.Refused is _placed.Refused)
S.check("reads: the two sentences that were not used are gone",
        not hasattr(phone, "PHONE_READ") and not hasattr(phone, "CONTROL_TEXT"))

S.finish()
