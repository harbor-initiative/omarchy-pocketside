#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for `omarchy`, for the three verbs the product uses: `restart shell`, `plugin remove ID [--yes]` and
`dock pin|unpin ID`. The real command takes more; any other words are refused as the real one refuses words it does
not know (exit 2). Every call is written to omarchy.log in the test's fake folder. The file RUN/stand-dock-fail makes
the dock verbs fail."""
import json
import os
import sys
from pathlib import Path


def main(args):
    with open(Path(os.environ["FAKE_DIR"]) / "omarchy.log", "a") as f:
        f.write(json.dumps(args) + "\n")
    if args == ["restart", "shell"]:
        return 0
    if len(args) >= 2 and args[0] == "plugin" and args[1] == "remove" and len(args) in (3, 4):
        return 0 if args[2] == "harbor-initiative.pocketside" and args[3:] in ([], ["--yes"]) else 2
    if len(args) == 3 and args[:2] in (["dock", "pin"], ["dock", "unpin"]):
        fail = Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-dock-fail"
        return 1 if fail.exists() else 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
