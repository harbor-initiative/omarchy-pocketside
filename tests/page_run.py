# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A short program's output is read only up to its limit: a program that never ends gives what it printed
up to that limit, and is stopped there; a program that fails gives nothing."""
import asyncio
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

import page  # noqa: E402


async def main():
    yes = shutil.which("yes")
    false = shutil.which("false")
    got = await page.run(yes, "made", limit=3, most=16)
    L.check("a program that never ends gives what it printed up to the limit, and is stopped there",
            got == ("made\n" * 4)[:16], got)
    L.check("a program that fails gives nothing", await page.run(false) is None)


asyncio.run(main())
L.finish()
