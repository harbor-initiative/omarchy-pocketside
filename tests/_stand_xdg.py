#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Stands in for `xdg-user-dir PICTURES|DOWNLOAD` and `xdg-mime query default MIME|default ENTRY MIME`, chosen by the
name it is started as. An unknown word or verb is refused, as the real programs refuse it; `xdg-mime default` follows
a symlinked mimeapps.list to its target and writes it through a new file, leaving the link and losing the mode, as the
real one does."""
import os
import sys
from pathlib import Path

NAMES = {"PICTURES": "Pictures", "DOWNLOAD": "Downloads"}


def mimeapps():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.environ.get("HOME", ""), ".config")
    return Path(base) / "mimeapps.list"


def query_default(mime):
    try:
        lines = mimeapps().read_text().splitlines()
    except OSError:
        return ""
    section = None
    for line in lines:
        if line.startswith("["):
            section = line.strip()
        elif section == "[Default Applications]" and line.startswith(mime + "="):
            return line[len(mime) + 1:].split(";")[0]
    return ""


def set_default(entry, mime):
    path = mimeapps()
    if path.is_symlink():
        path = Path(os.path.realpath(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        old = path.read_text()
    except OSError:
        old = ""
    out = []
    section = None
    found = False
    added = False
    for line in old.splitlines():
        if line.startswith("[Default Applications]"):
            section = "[Default Applications]"
            found = True
            out.append(line)
        elif line.startswith("["):
            if section == "[Default Applications]" and not added:
                out.append(f"{mime}={entry}")
                added = True
            section = line.strip()
            out.append(line)
        elif section == "[Default Applications]" and line.startswith(mime + "="):
            if not added:
                out.append(f"{mime}={entry}")
                added = True
        else:
            out.append(line)
    if section == "[Default Applications]" and not added:
        out.append(f"{mime}={entry}")
        added = True
    if not added:
        if not found:
            out.extend(["", "[Default Applications]"])
        out.append(f"{mime}={entry}")
    tmp = path.with_name(path.name + ".new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(out) + "\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def mime(argv):
    if argv[:1] == ["query"] and len(argv) == 3 and argv[1] == "default":
        print(query_default(argv[2]))
        return 0
    if argv[:1] == ["default"] and len(argv) == 3:
        set_default(argv[1], argv[2])
        return 0
    print("unknown xdg-mime verb", file=sys.stderr)
    return 2


def main():
    name = os.path.basename(sys.argv[0])
    if name == "xdg-mime":
        return mime(sys.argv[1:])
    if sys.argv[1:2] and sys.argv[1] in NAMES:
        print(os.path.join(os.environ["HOME"], NAMES[sys.argv[1]]))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
