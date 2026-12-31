# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Forty random orders of the window's operations (seed 4); the five files together make 200 orders."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _orders  # noqa: E402
import _lib as L  # noqa: E402

_orders.run(seed=4, orders=40)
L.finish()
