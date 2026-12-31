# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Reporting of the update and uninstall tests: one line a check, and the failures counted at the end. Not a test
itself (its name starts with _)."""
import sys

FAILED = []


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


def end():
    """Prints the total and exits with 1 when a check failed."""
    print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
    sys.exit(1 if FAILED else 0)
