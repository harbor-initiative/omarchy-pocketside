#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The `default` kind: our entry is the standard program for tel: links only where there was none. A person's own
default stays; mimeapps.list keeps its mode (600 stays 600); other lines stay byte for byte; a file this record made
with nothing but the section head goes. The xdg-mime stand-in refuses unknown verbs, as the real one does."""
import os
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
xdg_mime = box.bin / "xdg-mime"
xdg_mime.symlink_to(HERE / "_stand_xdg.py")
import placed  # noqa: E402

MIME = "x-scheme-handler/tel"
ENTRY = "pocketside-tel.desktop"
home = box.home
CONF = home / ".config"
LIST = CONF / "mimeapps.list"


def section():
    box.reset()
    return placed.Record()


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def query():
    done = subprocess.run([str(xdg_mime), "query", "default", MIME], capture_output=True, text=True,
                          env=dict(os.environ), timeout=20)
    return done.stdout.strip()


r = subprocess.run([str(xdg_mime), "svq"], capture_output=True, text=True, env=dict(os.environ), timeout=20)
S.check("the stand-in refuses an unknown xdg-mime verb", r.returncode != 0 and "unknown" in r.stderr, r.stderr)

# 1. no file at all: placed, recorded with had False, and taken back with the file we made
rec = section()
S.check("no file: the default is placed", rec.place_default(MIME, ENTRY) == "placed")
S.check("no file: xdg-mime answers with our entry", query() == ENTRY, query())
S.check("no file: the line is in mimeapps.list",
        f"{MIME}={ENTRY}" in LIST.read_text())
items = [it for it in rec.items() if it["kind"] == "default"]
S.check("no file: the record holds the file's path and that it did not exist",
        len(items) == 1 and items[0]["what"] == "~/.config/mimeapps.list" and items[0]["had"] is False
        and items[0]["side"] == "computer", items)
out = rec.take_back()
S.check("no file: take_back removes the line and the file we made, and drops the item",
        [o["status"] for o in out] == ["gone"] and not LIST.exists() and rec.items() == [], out)

# 2. the person's file with other lines, mode 600: mode stays 600, other lines byte for byte
rec = section()
CONF.mkdir(parents=True, exist_ok=True)
original = (b"[Default Applications]\n"
            b"text/html=example-browser.desktop\n"
            b"x-scheme-handler/http=example-browser.desktop\n"
            b"\n"
            b"[Added Associations]\n"
            b"application/pdf=example-viewer.desktop;\n")
LIST.write_bytes(original)
os.chmod(LIST, 0o600)
S.check("person's file: the default is placed", rec.place_default(MIME, ENTRY) == "placed")
S.check("person's file: the mode stays 600", mode(LIST) == 0o600, oct(mode(LIST)))
text = LIST.read_bytes()
without_ours = b"".join(line for line in text.splitlines(keepends=True)
                        if line.rstrip(b"\r\n") != f"{MIME}={ENTRY}".encode())
S.check("person's file: our line is there and every other line is byte for byte as before",
        f"{MIME}={ENTRY}".encode() in text and without_ours == original, (text, original))
items = [it for it in rec.items() if it["kind"] == "default"]
S.check("person's file: the record says it existed", len(items) == 1 and items[0]["had"] is True, items)
S.check("person's file: placed again says already, with no mode change or second item",
        rec.place_default(MIME, ENTRY) == "already" and mode(LIST) == 0o600
        and len([it for it in rec.items() if it["kind"] == "default"]) == 1)
out = rec.take_back()
after = LIST.read_bytes()
S.check("person's file: take_back removes only our line, the person's file and lines stay byte for byte",
        [o["status"] for o in out] == ["gone"] and LIST.exists() and after == original
        and mode(LIST) == 0o600, (out, after))
S.check("person's file: the record has no default item left", not [i for i in rec.items() if i["kind"] == "default"])

# 2b. a symlinked mimeapps.list: the link stays, its target keeps its mode and other lines, our line is taken back
rec = section()
CONF.mkdir(parents=True, exist_ok=True)
dots = home / "dotfiles"
dots.mkdir()
target = dots / "mimeapps.list"
original = (b"[Default Applications]\n"
            b"text/html=example-browser.desktop\n"
            b"\n"
            b"[Added Associations]\n"
            b"application/pdf=example-viewer.desktop;\n")
target.write_bytes(original)
os.chmod(target, 0o600)
LIST.symlink_to("../dotfiles/mimeapps.list")
S.check("symlink: the default is placed", rec.place_default(MIME, ENTRY) == "placed")
S.check("symlink: the link stays a link with the same target",
        LIST.is_symlink() and os.readlink(LIST) == "../dotfiles/mimeapps.list", LIST.is_symlink())
text = target.read_bytes()
without_ours = b"".join(line for line in text.splitlines(keepends=True)
                        if line.rstrip(b"\r\n") != f"{MIME}={ENTRY}".encode())
S.check("symlink: the target has our line, keeps every other line byte for byte and its mode 600",
        f"{MIME}={ENTRY}".encode() in text and without_ours == original and mode(target) == 0o600,
        (text, oct(mode(target))))
items = [it for it in rec.items() if it["kind"] == "default"]
S.check("symlink: the record holds the resolved target path and that it existed",
        len(items) == 1 and items[0]["what"] == "~/dotfiles/mimeapps.list" and items[0]["had"] is True, items)
S.check("symlink: query finds our entry through the link", query() == ENTRY, query())
S.check("symlink: placed again says already, the link and mode stay",
        rec.place_default(MIME, ENTRY) == "already" and LIST.is_symlink()
        and mode(target) == 0o600 and len([it for it in rec.items() if it["kind"] == "default"]) == 1)
out = rec.take_back()
S.check("symlink: take_back removes our line from the target, the link stays and the target equals the original",
        [o["status"] for o in out] == ["gone"] and LIST.is_symlink()
        and os.readlink(LIST) == "../dotfiles/mimeapps.list" and target.read_bytes() == original
        and mode(target) == 0o600 and rec.items() == [], (out, target.read_bytes()))

# 2c. a link whose target does not exist yet: placing makes the target, taking back removes it, the link stays
rec = section()
CONF.mkdir(parents=True, exist_ok=True)
dots = home / "dotfiles"
dots.mkdir()
target = dots / "new-mimeapps.list"
LIST.symlink_to("../dotfiles/new-mimeapps.list")
S.check("symlink missing target: placed", rec.place_default(MIME, ENTRY) == "placed")
items = [it for it in rec.items() if it["kind"] == "default"]
S.check("symlink missing target: the link stays, the target has our line, record says it did not exist",
        LIST.is_symlink() and target.is_file() and f"{MIME}={ENTRY}" in target.read_text()
        and len(items) == 1 and items[0]["what"] == "~/dotfiles/new-mimeapps.list" and items[0]["had"] is False,
        items)
out = rec.take_back()
S.check("symlink missing target: take_back removes the file we made, the link stays, our line is gone",
        [o["status"] for o in out] == ["gone"] and LIST.is_symlink() and not target.exists()
        and not (CONF / "mimeapps.list").exists(), out)

# 2d. the stand-in follows the link like the real xdg-mime: it writes the target, leaves the link, loses its mode
CONF.mkdir(parents=True, exist_ok=True)
dots = home / "dotfiles"
dots.mkdir(exist_ok=True)
target = dots / "stand-in.list"
target.write_bytes(b"[Default Applications]\n")
os.chmod(target, 0o600)
link = LIST
if link.exists() or link.is_symlink():
    link.unlink()
link.symlink_to("../dotfiles/stand-in.list")
done = subprocess.run([str(xdg_mime), "default", "example.desktop", "text/html"], capture_output=True, text=True,
                      env=dict(os.environ), timeout=20)
S.check("stand-in: xdg-mime default resolves a symlink, keeps the link, writes the target and loses its mode",
        done.returncode == 0 and link.is_symlink() and mode(target) == 0o644
        and b"text/html=example.desktop" in target.read_bytes(), (done.returncode, oct(mode(target))))

# 3. another program is the default for tel: nothing written, no item
rec = section()
CONF.mkdir(parents=True, exist_ok=True)
other = b"[Default Applications]\nx-scheme-handler/tel=example-dialer.desktop\n"
LIST.write_bytes(other)
os.chmod(LIST, 0o600)
before = (LIST.read_bytes(), mode(LIST))
S.check("person's own default: place_default says other",
        rec.place_default(MIME, ENTRY) == "other")
S.check("person's own default: nothing written and no item recorded",
        (LIST.read_bytes(), mode(LIST)) == before and not [i for i in rec.items() if i["kind"] == "default"]
        and query() == "example-dialer.desktop", (LIST.read_bytes(), mode(LIST)))

# 4. our line is already there (set by hand): already, recorded, and take_back removes only our line
rec = section()
CONF.mkdir(parents=True, exist_ok=True)
hand = b"[Default Applications]\nx-scheme-handler/tel=pocketside-tel.desktop\ntext/plain=example-editor.desktop\n"
LIST.write_bytes(hand)
os.chmod(LIST, 0o600)
S.check("already ours: place_default says already", rec.place_default(MIME, ENTRY) == "already")
S.check("already ours: mode stays 600 and the lines stay",
        mode(LIST) == 0o600 and LIST.read_bytes() == hand, (oct(mode(LIST)), LIST.read_bytes()))
out = rec.take_back()
S.check("already ours: take_back removes our line, keeping the other line",
        [o["status"] for o in out] == ["gone"] and LIST.read_bytes() ==
        b"[Default Applications]\ntext/plain=example-editor.desktop\n", (out, LIST.read_bytes()))

# 5. a file we made that later holds another line stays when our line goes
rec = section()
S.check("made by us: placed", rec.place_default(MIME, ENTRY) == "placed")
with LIST.open("ab") as f:
    f.write(b"[Added Associations]\napplication/zip=example-archiver.desktop;\n")
out = rec.take_back()
S.check("made by us: a file that now holds more than the section head stays, without our line",
        [o["status"] for o in out] == ["gone"] and LIST.exists()
        and f"{MIME}={ENTRY}".encode() not in LIST.read_bytes()
        and b"[Added Associations]" in LIST.read_bytes(), (out, LIST.read_bytes()))

# 6. the pair is fixed: another mime and entry is refused
rec = section()
try:
    rec.place_default("text/html", "example-browser.desktop")
    refused = False
except ValueError:
    refused = True
S.check("the pair is fixed: another mime or entry is refused and nothing is written",
        refused and not LIST.exists() and rec.items() == [], LIST.exists())

S.finish()
