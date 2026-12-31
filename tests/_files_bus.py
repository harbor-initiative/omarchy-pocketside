# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for service/bus.py for the files, share and page tests: a session address with no bus behind it (so no file
manager answers and a folder is opened instead), and pop-ups written to FAKE_DIR/notify.log instead of shown."""
import json
import os


def session_address():
    return "unix:path=/nonexistent/pocketside-test-bus"


class DBusError(Exception):
    pass


class Bus:
    """No session bus here: the connection cannot be made, as on a computer without a file manager on the bus."""

    def __init__(self, address):
        self.address = address

    async def connect(self):
        raise OSError("no session bus in the test")

    def close(self):
        pass


async def notify(address, summary, body="", **more):
    with open(os.path.join(os.environ["FAKE_DIR"], "notify.log"), "a") as f:
        f.write(json.dumps({"summary": summary, "body": body, **more}) + "\n")
    return 1
