# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The report's adb version is read in the service's own adb environment: the keys folder of this computer's adb,
never the user's own."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

box = L.Box()
fake = Path(tempfile.mkdtemp(prefix="pocketside-adb-"))
(fake / "adb").write_text(
    "#!/bin/sh\n"
    "printf '%s' \"$ADB_VENDOR_KEYS\" > \"$FAKE_DIR/adb_env.txt\"\n"
    "echo 'Android Debug Bridge version 1.0.41'\n")
os.chmod(fake / "adb", 0o755)
box.env["PATH"] = f"{fake}:{box.env['PATH']}"
box.start()
try:
    r = box.cli("report")
    seen = (box.fake_dir / "adb_env.txt").read_text() if (box.fake_dir / "adb_env.txt").exists() else None
    L.check("the report's adb runs with this computer's own adb keys folder",
            seen == str(box.config / "adb"), seen)
    L.check("the report shows the adb version as the number only", "adb: 1.0.41" in r.stdout, r.stdout[-200:])
finally:
    box.close()
L.finish()
