#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for `hyprctl`: every call is written to hyprctl.log in the test's fake folder, and a `reload` succeeds. The
file RUN/stand-hypr-fail in the runtime folder makes `reload` fail."""
import json
import os
import sys
from pathlib import Path


def main(args):
    with open(Path(os.environ["FAKE_DIR"]) / "hyprctl.log", "a") as f:
        f.write(json.dumps(args) + "\n")
    fail = Path(os.environ["XDG_RUNTIME_DIR"]) / "stand-hypr-fail"
    if args[-1:] == ["reload"] and fail.exists():
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
