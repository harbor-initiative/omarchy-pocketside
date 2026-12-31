#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Checks the bar's texts in bar/i18n/en.json against the code: every key the QML asks for exists, and every key in
the file is asked for, either by its whole name or by a prefix the code builds at run time. Also: no exclamation
mark, no markup, and every value is a string, or the forms of a counted one. A text has a place (%1, %2) for each
value the code puts into it and no other, and the texts that say what setup does still say all of it.
Usage: python3 -I tests/bar_texts.py"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

I18N = quick.ROOT / "bar" / "i18n" / "en.json"
catalog = json.loads(I18N.read_text(encoding="utf-8"))
failed = []

QUOTED = re.compile(r'"([^"\n]*)"')


def closing(text, i):
    """The place after the parenthesis that closes the one just before i."""
    depth = 1
    while i < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        i += 1
    return i


def calls(text):
    """Every t( and tn( call in a file: its name, its argument text, and how many .arg( calls follow it."""
    out = []
    for m in re.finditer(r"\b(tn?)\(", text):
        end = closing(text, m.end())
        inside, filled = text[m.end():end - 1], 0
        while True:
            more = re.match(r"\s*\.arg\(", text[end:])
            if not more:
                break
            end = closing(text, end + more.end())
            filled += 1
        out.append((m.group(1), inside, filled))
    return out


filled_with = {}    # key -> the numbers of values the code puts into it

literal = set()     # keys the code asks for by a whole name, inside t(
prefixes = set()    # keys the code builds: "switch." + name + ".title"
anywhere = set()    # every quoted string in the code: a key kept in a list or a ternary is still used
# a string that is compared with is no key: t(state === "open" ? "a" : "b")
COMPARED = re.compile(r'[=!]==\s*"[^"\n]*"')

for path in sorted(list((quick.ROOT / "bar").rglob("*.qml")) + list((quick.ROOT / "bar").rglob("*.js"))):
    text = path.read_text(encoding="utf-8")
    anywhere.update(QUOTED.findall(text))
    for function, arg, filled in calls(text):
        arg = COMPARED.sub("", arg)
        if "+" in arg:
            for head in re.findall(r'"([^"]*)"\s*\+', arg):
                prefixes.add(head)
        else:
            for key in QUOTED.findall(arg):
                literal.add(key)
                # a counted text gets its number from tn itself
                if function == "t":
                    filled_with.setdefault(key, set()).add(filled)

for key in sorted(literal):
    if key not in catalog:
        failed.append("the code asks for a text that is not in en.json: " + key)


def used_by_prefix(key):
    return any(key.startswith(p) for p in prefixes if p)


for key in sorted(catalog):
    if key not in anywhere and not used_by_prefix(key):
        failed.append("en.json has a text no code asks for: " + key)

for key, value in catalog.items():
    forms = value if isinstance(value, dict) else {"other": value}
    if "other" not in forms or not all(isinstance(v, str) for v in forms.values()):
        failed.append("not a string, nor the forms of one: " + key)
        continue
    if any("!" in v for v in forms.values()):
        failed.append("exclamation mark: " + key)
    if any(re.search(r"[<>&]", v) for v in forms.values()):
        failed.append("markup-like character: " + key)

for key, counts in sorted(filled_with.items()):
    value = catalog.get(key)
    if not isinstance(value, str):
        continue
    places = set(int(n) for n in re.findall(r"%([1-9])", value))
    for count in counts:
        if places != set(range(1, count + 1)):
            failed.append("%s: the code puts %d values in, the text has places %s" % (key, count, sorted(places)))

# What setup is about to do, and what Pocketside reads: each of these must be said.
SAYS = {
    "setup.what": ["battery", "alerts", "screen"],
    "setup.puts": ["~/.local/bin", "background service", "desktop entry", "window rule", "helper", "app on your phone"],
    "setup.reads": ["notifications", "photos", "clipboard", "only once you switch those on", "battery", "screen",
                    "only to this computer", "Tailscale"],
    "setup.asks": ["says what each step does", "names the programs that are missing and the command that installs them",
                   "pairing code"],
}
for key, words in SAYS.items():
    for word in words:
        if word not in str(catalog.get(key, "")):
            failed.append("%s no longer says: %s" % (key, word))

print("keys in en.json: %d; asked by name: %d; by prefix: %s" % (len(catalog), len(literal), ", ".join(sorted(prefixes))))
for f in failed:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "every text the bar asks for is in en.json, and every text in it is used"))
