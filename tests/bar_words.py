#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The bar in two made-up languages, on a hidden desktop, all cases in one Quickshell. One has every word 40 % longer
than en.json; the other is written in Arabic letters and runs from right to left, and so do the names and texts the
phone sends. No text may be cut, overlap another or stand outside its part, none of the bar's own words may be cut off,
and each case shows words of its language.
Usage: python3 -I tests/bar_words.py
With PK_PROOFS set to a folder it also draws each case there, dark."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

EN = json.loads((quick.ROOT / "bar" / "i18n" / "en.json").read_text(encoding="utf-8"))
ARABIC = dict(zip("abcdefghijklmnopqrstuvwxyz", "ابكديفغهيجكلمنوبقرستوفوخيز"))
# the fields of a state that hold words a person reads
WORDS = ("name", "app", "title", "text", "error", "label")
STATES = ["alerts-out", "ask", "bar-setup", "broken-option", "code", "eight-tiles", "finish-setup", "first-run", "keys-page", "locked",
          "many-alerts", "menu", "menu-paused", "newer", "old-state", "options-page", "paused-long", "quiet", "phone-old",
          "photos", "photos-error", "reply", "service-old", "silenced", "transfer"]


def longer(text):
    """Every word 40 % longer."""
    return re.sub(r"(?<!%)[A-Za-z]{2,}", lambda m: m[0] + ("en" * len(m[0]))[:math.ceil(len(m[0]) * 0.4)], text)


def arabic(text):
    return re.sub(r"[A-Za-z]", lambda m: ARABIC[m[0].lower()], text)


def translated(value, change):
    if isinstance(value, dict):
        return {k: change(v) for k, v in value.items()}
    return change(value)


def their_words(value, change, key=""):
    """A state with the words the phone sends changed as well; ids and codes stay."""
    if isinstance(value, dict):
        return {k: their_words(v, change, k) for k, v in value.items()}
    if isinstance(value, list):
        return [their_words(v, change, key) for v in value]
    return change(value) if isinstance(value, str) and key in WORDS else value


LANGUAGES = {"de": longer, "ar": arabic}
CATALOGS = {code: {k: translated(v, change) for k, v in EN.items()} for code, change in LANGUAGES.items()}
proofs = Path(os.environ["PK_PROOFS"]) if os.environ.get("PK_PROOFS") else None

failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work, "words", catalogs=CATALOGS)
        cases = []
        for code, change in LANGUAGES.items():
            own = sorted({v for v in CATALOGS[code].values() if isinstance(v, str) and "%" not in v})
            for name in STATES:
                fx = quick.load_state(name)
                fx["knobs"] = dict(fx["knobs"], language=code)
                # what a fixture types is in this language too
                typed = [[s[0], change(s[1])] for s in fx["knobs"].pop("steps", []) if s[0] == "type"]
                if code == "ar" and fx.get("state") is not None:
                    fx["state"] = their_words(fx["state"], change)
                label = code + "-" + name
                case = quick.prepare(work, desk, top, label, fx, steps=typed + [["speaks"]],
                                     out=Path(work, label + ".png") if proofs else None)
                case["own"] = own
                cases.append(case)
        rc, log, _ = 0, "", None
        for batch in (cases[:len(STATES)], cases[len(STATES):]):
            rc, log, _ = quick.run_cases(work, desk, batch, drawn=bool(proofs))
            failed += quick.complaints(rc, log, batch)
    finally:
        quick.stop_desktop(desk)
    if proofs:
        proofs.mkdir(parents=True, exist_ok=True)
        for case in cases:
            raw = Path(case["out"])
            if not raw.exists() or raw.stat().st_size == 0:
                failed.append(case["name"] + ": no picture was drawn")
                continue
            back = [l.split('"')[1] for l in case["colors"].splitlines() if l.startswith("background ")][0]
            subprocess.run(["magick", str(raw), "-background", back, "-flatten", str(proofs / raw.name)],
                           check=True, timeout=60)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:60]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "%d states fit in %d made-up languages" % (len(STATES), len(LANGUAGES))))
