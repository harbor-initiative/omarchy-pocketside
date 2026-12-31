# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the stand-in programs: each call is written to FAKE_DIR/<name>.log as one JSON list of its
arguments, so that a test can read what the service asked of the program."""
import json
import os
import sys


def record(name):
    folder = os.environ.get("FAKE_DIR")
    if folder:
        with open(os.path.join(folder, name + ".log"), "a") as f:
            f.write(json.dumps(sys.argv[1:]) + "\n")
