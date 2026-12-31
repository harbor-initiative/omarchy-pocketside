# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for the session bus module: a session is there, and a pop-up never gets an answer."""
import asyncio


def session_address():
    return "unix:path=/run/user/example/bus"


async def notify(address, summary, body="", **more):
    await asyncio.sleep(60)
