# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The shell's Copy-code button and our pop-ups. The shell reads a card's words (its Detect.js) and offers its own
Copy button when one of its code words stands near a number. This test reads that file as data, never changes it,
and checks: its code words are the ones service/alerts.py breaks in every card, so a card of ours never gets the
shell's button; a code's card has only our button; and an ordinary card is no concern of the shell. Where the shell
is not installed, one `skipped:` line says so."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import alerts  # noqa: E402
from _alerts_key import with_key  # noqa: E402

DETECT = Path("/usr/share/omarchy/shell/plugins/notifications/Detect.js")
if not DETECT.exists():
    print("skipped: the Omarchy shell's Detect.js is not installed here")
    sys.exit(0)

text = DETECT.read_text(encoding="utf-8", errors="replace")
line = next((x for x in text.splitlines() if x.startswith("var CODE_WORDS = /")), "")
m = re.fullmatch(r"var CODE_WORDS = /(.*)/([a-z]*)", line.strip())
SHELL_RE = (m[1], m[2]) if m else None
L.check("the shell's code words are found in its file", bool(m), line[:60])
if m:
    L.check("the file's code words are the ones our cards break, with the joiner written as the shell writes it",
            m[1] == alerts.SHELL_WORDS.pattern.replace(alerts.SEPARATOR, "[\\s-]") and "i" in m[2],
            (m[1][:60], alerts.SHELL_WORDS.pattern[:60]))

WORDS = ["code", "OTP", "one time", "one-time", "onetime", "verification", "verify", "passcode", "PIN", "2FA",
         "two factor", "two-factor", "security key", "confirm", "confirmation"]
for w in WORDS:
    raw = f"Your {w} 482913"
    broke = alerts.no_shell_code(raw)
    L.check(f"the shell would find '{w}' in a card's words", bool(alerts.SHELL_WORDS.search(raw)))
    L.check(f"'{w}' is broken in our card, and reads the same", not alerts.SHELL_WORDS.search(broke)
            and broke.replace("\u2060", "") == raw, broke)

m = alerts.Alerts(None, locked=False, codes_on=True, replies=False)
m.connected("boot-a")
m.feed({"type": "synced", "ids": []}, 10.0)
code = [d for d in m.feed(with_key({"type": "alert", "n": 1, "pkg": "com.example.bank", "app": "Bank", "title": "Bank",
                           "text": "Your login code is 482913. Do not share it.", "when": 5, "ver": 1, "chat": "c"}), 11.0)
        if d.get("do") == "popup"]
L.check("a code's card is one card", len(code) == 1)
if code:
    shown = code[0]["headline"] + "\n" + code[0]["body"]
    L.check("a code's card reads no shell code word", not alerts.SHELL_WORDS.search(shown), shown)
    L.check("a code's card has our button and no card click", code[0]["buttons"][0]["label"] == "Copy code"
            and code[0]["click"] is False)
    L.check("the shell's own button needs a word it finds: none in this card", not any(
        alerts.SHELL_WORDS.search(x) for x in [code[0]["headline"], code[0]["body"]]))

m = alerts.Alerts(None, locked=False, codes_on=False, replies=False)
m.connected("boot-a")
m.feed({"type": "synced", "ids": []}, 10.0)
off = [d for d in m.feed(with_key({"type": "alert", "n": 2, "pkg": "com.example.bank", "app": "Bank", "title": "Bank",
                          "text": "Your login code is 482913", "when": 6, "ver": 1, "chat": "c"}), 11.0)
       if d.get("do") == "popup"]
L.check("with codes off, the card has no words of the code at all", off and "482913" not in str(off[0])
        and not alerts.SHELL_WORDS.search(off[0]["headline"] + off[0]["body"]), off and off[0]["body"])
plain = [d for d in m.feed(with_key({"type": "alert", "n": 3, "pkg": "com.example.chat", "app": "Chat", "title": "Ana",
                            "text": "Verify it's you before lunch at 12:30", "when": 7, "ver": 1, "chat": "d"}), 12.0)
         if d.get("do") == "popup"]
L.check("a chat's card is broken in the same way, and reads the same", plain and alerts.SHELL_WORDS.search(
    plain[0]["body"]) is None and "Verify" in plain[0]["body"].replace("\u2060", ""), plain and plain[0]["body"])

# The shell's own regex, run by node: a shell word next to an accented or other-script letter is still the shell's
# word, and after our joiner it is not. Skipped with one line where node is not installed.
NODE = shutil.which("node")
if SHELL_RE and not NODE:
    print("skipped: node is not installed, so the shell's regex is not run")
if SHELL_RE and NODE:
    samples = ["éverify 482913", "verifyé 4821", "codeé 4821", "écode 4821", "Ö-OTP 4821", "OTPé 4821",
               "é2FA 4821", "pinß 4821", "Код: code 4821", "码code 4821", "कोडcode 4821", "confirmé 4821",
               "one-timeé 4821", "passcodeé 4821", "security keyé 4821", "ñverification 4821", "ـcode 4821",
               "verify it's you before lunch", "Your login code is 482913", "shopping list 4821"]
    broken = [alerts.no_shell_code(x) for x in samples]
    script = ("const re = new RegExp(" + json.dumps(SHELL_RE[0]) + ", " + json.dumps(SHELL_RE[1]) + ");"
              "const xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "process.stdout.write(JSON.stringify(xs.map(x => re.test(x))));")
    done = subprocess.run([NODE, "-e", script], input=json.dumps(samples + broken), capture_output=True,
                          text=True, timeout=60)
    got = json.loads(done.stdout or "[]") if done.returncode == 0 else []
    if len(got) == 2 * len(samples):
        raw, after = got[:len(samples)], got[len(samples):]
        L.check("node: the shell's regex finds its word in each sample, accented or not", all(raw[:-1])
                and raw[-1] is False, [s for s, g in zip(samples, raw) if not g])
        L.check("node: after our joiner the shell's regex finds no word in any card", not any(after),
                [b for b, g in zip(broken, after) if g])
    else:
        L.check("node ran the shell's regex", False, done.stderr[:200])

    # every character JavaScript's \s takes, between the parts of "one time" and "two factor": the shell finds each,
    # and after our joiner it finds none; the hyphen too
    listed = subprocess.run([NODE, "-e", (
        "const r = []; for (let c = 0; c < 0x10000; c++) if (/\\s/.test(String.fromCharCode(c))) r.push(c);"
        "process.stdout.write(JSON.stringify(r));")], capture_output=True, text=True, timeout=60)
    js_space = json.loads(listed.stdout or "[]") if listed.returncode == 0 else []
    ours = {c for c in range(0x10000) if re.fullmatch(alerts.SEPARATOR, chr(c))}
    L.check("our joiner takes every character JavaScript's \\s takes, and the hyphen, and no other",
            len(js_space) > 20 and ours == set(js_space) | {0x2d},
            sorted(set(js_space) ^ (ours - {0x2d}))[:12])
    seps = [chr(c) for c in js_space] + ["-"]
    words = [f"one{s}time 482913" for s in seps] + [f"two{s}factor 482913" for s in seps]
    broken = [alerts.no_shell_code(x) for x in words]
    done = subprocess.run([NODE, "-e", (
        "const re = new RegExp(" + json.dumps(SHELL_RE[0]) + ", " + json.dumps(SHELL_RE[1]) + ");"
        "const xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "process.stdout.write(JSON.stringify(xs.map(x => re.test(x))));")],
        input=json.dumps(words + broken), capture_output=True, text=True, timeout=60)
    got = json.loads(done.stdout or "[]") if done.returncode == 0 else []
    if len(got) == 2 * len(words):
        raw, after = got[:len(words)], got[len(words):]
        L.check("node: the shell finds one or two words split by any of those characters, and the hyphen",
                all(raw), [w for w, g in zip(words, raw) if not g][:5])
        L.check("node: after our joiner the shell finds none of them",
                not any(after), [b for b, g in zip(broken, after) if g][:5])
        L.check("our joiner finds each one, and the card reads the same without its joiner",
                all(alerts.SHELL_WORDS.search(w) for w in words)
                and all(b.replace("\u2060", "") == w for b, w in zip(broken, words)))
    else:
        L.check("node ran the shell's regex on the split words", False, done.stderr[:200])
L.finish()
