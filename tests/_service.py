#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Starts the real service for a test. Nothing in service/ knows this file. It takes one JSON argument:
  "stand_ins": {"screen": "<file>"}   modules put in place of core names, before the service loads its parts
  "broken": ["screen"]                modules that raise on import, as a file with a fault would
  "common.ALLOWED_NETS": ["127.0.0.0/8"]  and any other "module.NAME": value, set from outside before service.main()
Values for NAME ending in DIR become paths; ALLOWED_NETS becomes networks; {"returns": X} replaces a function
with one that gives X. APP and NAME ending in DIR become paths."""
import builtins
import importlib.abc
import importlib.util
import ipaddress
import json
import sys
from pathlib import Path

SERVICE = Path(__file__).resolve().parent.parent / "service"
sys.path[0:0] = [str(SERVICE), str(Path(__file__).resolve().parent)]
import _trace  # noqa: E402


class Broken(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Makes the named modules fail on import, as a file with a fault in it does."""

    def __init__(self, names):
        self.names = set(names)

    def find_spec(self, name, path, target=None):
        return importlib.util.spec_from_loader(name, self) if name in self.names else None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        raise ValueError("made to fail on import")


def main():
    _trace.install()
    patch = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    sys.meta_path.insert(0, Broken(patch.pop("broken", [])))
    for name, path in patch.pop("stand_ins", {}).items():
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    import common
    import link
    import parts
    import service
    import settings
    targets = {"common": common, "link": link, "parts": parts, "service": service, "settings": settings}
    for key, value in patch.items():
        module, _, attr = key.partition(".")
        if attr == "ALLOWED_NETS":
            value = [ipaddress.ip_network(v) for v in value]
        elif attr.endswith("DIR") or attr == "APP":
            value = Path(value)
        elif isinstance(value, dict) and set(value) == {"returns"}:     # a function replaced by a fixed answer
            answer = value["returns"]
            value = lambda *a, **k: answer
        elif isinstance(value, dict) and set(value) == {"raises"}:      # a function that fails with that exception class
            failure = getattr(builtins, value["raises"])
            def value(*a, **k):
                raise failure("patched")
        setattr(targets[module], attr, value)
    return service.main()


if __name__ == "__main__":
    sys.exit(main())
