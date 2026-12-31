# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What the link keeps of one connection and hands back: the helper's control connection, what a side says it can
do, the sentence a failure gives the user, and where in the code a failure happened (never its words)."""
import asyncio

import common


def error(code, text=None):
    return {"code": code, "text": text or common.LINK_TEXT.get(code, "Something went wrong.")}


def where(e):
    """The kind of a failure and its line. Never its words: they could hold the phone's."""
    at = e.__traceback__
    while at and at.tb_next:
        at = at.tb_next
    return f"{type(e).__name__} at line {at.tb_lineno if at else 0}"


class Bridge:
    """A control connection of the phone's helper."""

    def __init__(self, reader, writer, boot, version_, proto):
        self.reader, self.writer, self.boot = reader, writer, boot
        self.version, self.proto = version_, proto
        self.kick = asyncio.Event()     # set: ping now

    def abort(self):
        self.writer.transport.abort()


def said_can(m):
    """The list of what a side can do, from its answer: names only."""
    names = m.get("can")
    return frozenset(x for x in names if isinstance(x, str) and len(x) <= 20) if isinstance(names, list) else frozenset()
