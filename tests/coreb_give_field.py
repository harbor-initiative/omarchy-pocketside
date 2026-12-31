#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""files.give returns the phone's answer name: for Downloads the `name` field, for an option folder the 16-hex
`file` key. A missing or malformed key fails instead of being passed on."""
import asyncio
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE.parent / "service"), str(HERE)]
import _lib as L  # noqa: E402
import files  # noqa: E402


async def case(to, code, answer):
    part = files.Part.__new__(files.Part)
    part.giving = None
    part.progress = {}
    part.publish = lambda: None

    async def put(path, where):
        return code, answer
    part.put = put
    done = asyncio.get_running_loop().create_future()
    await part.given("app.apk", to, done)
    if done.exception() is not None:
        return ("fail", done.exception().code)
    return ("ok", done.result())


L.check("Downloads keeps using the answer's name",
        asyncio.run(case("downloads", None, {"ok": True, "name": "my-file.apk", "listed": True}))
        == ("ok", "my-file.apk"))
L.check("an option folder uses its 16-hex file key",
        asyncio.run(case("kit", None, {"ok": True, "file": "0123456789abcdef"}))
        == ("ok", "0123456789abcdef"))
L.check("an option folder answer without file fails, even if it has name",
        asyncio.run(case("kit", None, {"ok": True, "name": "my-file.apk"}))
        == ("fail", "failed"))
L.check("an option folder file key that is not 16 lowercase hex fails",
        all(asyncio.run(case("kit", None, {"ok": True, "file": bad})) == ("fail", "failed")
            for bad in ("0123456789abcde", "0123456789abcdef0", "0123456789ABCDEF", "0123456789abcdeg",
                        "0123456789abcdef.apk", "", None)))
L.check("Downloads answer without name fails, even if it has file",
        asyncio.run(case("downloads", None, {"ok": True, "file": "0123456789abcdef"}))
        == ("fail", "failed"))
L.check("the phone's failure code is kept for an option folder",
        asyncio.run(case("kit", "checksum", {})) == ("fail", "checksum"))
L.finish()
