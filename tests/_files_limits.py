# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Loaded by the tests as the module named files, share or page (the name is the key the test gives). It runs the real
file from service/ and then sets the constants named in the environment variable PK_LIMITS (a JSON object), so that a
test can meet a full disk or a short wait without filling a disk or waiting ten minutes. Nothing else is changed."""
import importlib.util
import json
import os
import sys
from pathlib import Path

_name = __name__
_path = Path(__file__).resolve().parent.parent / "service" / f"{_name}.py"
_spec = importlib.util.spec_from_file_location(f"{_name}_real", _path)
_real = importlib.util.module_from_spec(_spec)
sys.modules[f"{_name}_real"] = _real
_spec.loader.exec_module(_real)
for _key, _value in json.loads(os.environ.get("PK_LIMITS", "{}")).items():
    setattr(_real, _key, _value)
globals().update({k: v for k, v in vars(_real).items() if not k.startswith("__")})
