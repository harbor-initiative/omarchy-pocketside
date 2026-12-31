# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for service/bus.py where a file manager answers on the session bus: ShowItems is taken and written to
FAKE_DIR/showitems.log, and pop-ups are written to FAKE_DIR/notify.log instead of shown."""
import json
import os


def session_address():
    return "unix:path=/run/pocketside-test-bus"


class DBusError(Exception):
    pass


class Bus:
    def __init__(self, address):
        self.address = address

    async def connect(self):
        pass

    async def call(self, dest, path, iface, method, sig, args, *rest, **kw):
        with open(os.path.join(os.environ["FAKE_DIR"], "showitems.log"), "a") as f:
            f.write(json.dumps({"dest": dest, "method": method, "args": args}) + "\n")
        return None

    def close(self):
        pass


async def notify(address, summary, body="", **more):
    with open(os.path.join(os.environ["FAKE_DIR"], "notify.log"), "a") as f:
        f.write(json.dumps({"summary": summary, "body": body, **more}) + "\n")
    return 1
