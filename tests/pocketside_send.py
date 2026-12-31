# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""`pocketside send` with a long list of names that are long in bytes: each command line the CLI sends stays under the
service's line limit of 12,000 bytes, and every name goes once, in order."""
import importlib.machinery
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

cli = importlib.machinery.SourceFileLoader("pocketside_cli", str(HERE.parent / "service" / "pocketside")).load_module()
LINE_MAX = 12_000                      # service/service.py: LINE_MAX, bytes of one command line
sent = []


def recording(cmd, said=None):
    line = json.dumps({"cmd": cmd, "input": said}, ensure_ascii=False).encode() + b"\n"
    sent.append((len(line), cmd[1:]))
    return 0, "ok"


cli.ask = recording
names = [f"/srv/example/{'e' * 3}{i:04d}-" + "\u00e9" * 300 + ".bin" for i in range(120)]    # 2 bytes a letter
cli.send(names)
got = [p for _, batch in sent for p in batch]
L.check("every line the CLI sends is under the service's line limit",
        sent and all(n <= LINE_MAX for n, _ in sent), [n for n, _ in sent][:5])
L.check("every name goes once, in order, over however many lines", got == [os.path.abspath(p) for p in names],
        (len(got), len(names)))
L.check("the lines are long enough to need several: the names do not fit in one", len(sent) > 1, len(sent))
L.finish()
