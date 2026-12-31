# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A file the service writes is flushed to disk before it takes its name: the order of the two calls is checked."""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import common  # noqa: E402

order = []
real_fsync, real_replace = os.fsync, os.replace
os.fsync = lambda fd: (order.append("fsync"), real_fsync(fd))[1]
os.replace = lambda a, b: (order.append("replace"), real_replace(a, b))[1]
try:
    folder = Path(tempfile.mkdtemp(prefix="pocketside-write-"))
    common.write_file(folder / "state.json", "{}\n")
finally:
    os.fsync, os.replace = real_fsync, real_replace
L.check("a written file is flushed before it is renamed into place",
        order == ["fsync", "replace"] and (folder / "state.json").read_text() == "{}\n", order)
L.finish()
