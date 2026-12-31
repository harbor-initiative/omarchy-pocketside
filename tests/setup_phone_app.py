#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The app on the phone: installed over the one there with the same key, each refusal the phone gives with its
own sentence, and taken away again with what it was allowed."""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stand as S  # noqa: E402

box = S.Box()
box.stand_phone()
import phone  # noqa: E402

home = box.home / ".config/pocketside/adb"
src = box.root / "src"
src.mkdir()
apk = src / "app-signed.apk"
apk.write_bytes(b"signed app bytes\n" * 100)
p = phone.Phone(S.SERIAL, home)
p.connect()

S.check("app: not installed at first", p.installed_path() == "")
p.install(apk)
path = p.installed_path()
S.check("app: installed, and the phone has the same bytes",
        path.endswith("base.apk") and hashlib.sha256(Path(path).read_bytes()).hexdigest()
        == hashlib.sha256(apk.read_bytes()).hexdigest())
p.install(apk)
S.check("app: installed again over itself, with the same key, without an error", p.installed_path() == path)

refusals = (
    ("INSTALL_FAILED_UPDATE_INCOMPATIBLE", "install_other_key", "another key"),
    ("INSTALL_FAILED_VERSION_DOWNGRADE", "install_older", "newer copy"),
    ("INSTALL_FAILED_INSUFFICIENT_STORAGE", "install_no_space", "no room"),
    ("INSTALL_FAILED_USER_RESTRICTED", "install_user", "main user"),
    ("INSTALL_FAILED_VERIFICATION_FAILURE", "install_blocked", "blocked"),
    ("Auto Blocker stopped this install", "install_blocked", "Auto Blocker"),
    ("INSTALL_FAILED_SOMETHING_NEW", "install_install", "Couldn't install"),
)
for token, code, words in refusals:
    box.stand_phone(install_result=token)
    try:
        p.install(apk)
        S.check(f"refused ({token}): refused", False)
    except phone.Refused as e:
        S.check(f"refused ({token}): refused with its own code and sentence",
                e.code == code and words in e.text, f"{e.code}: {e.text[:50]}")
box.stand_phone(install_result="Success")

# the app is taken away only when it is signed with this computer's key, read from its apk (sign.py makes the key)
import sign  # noqa: E402
import zipfile  # noqa: E402

own_key = box.home / ".config/pocketside/sign"
sign.make_key(own_key)
unsigned = box.root / "unsigned.apk"
with zipfile.ZipFile(unsigned, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("AndroidManifest.xml", b"<manifest package='io.github.harbor_initiative.pocketside'/>")
ours = box.root / "ours.apk"
sign.cmd_sign(own_key, unsigned, ours)
other_key = box.root / "other-key"
sign.make_key(other_key)
theirs = box.root / "theirs.apk"
sign.cmd_sign(other_key, unsigned, theirs)

box.stand_phone(listeners=[phone.LISTENER], whitelist=[phone.PKG])
p.install(theirs)
status, text = p.uninstall_app()
S.check("uninstall: signed with another key, so left and named, and still installed",
        status == "left" and phone.APP_OTHER_KEY == text and p.installed_path() != "", (status, text[:60]))
p.install(apk)
status, text = p.uninstall_app()
S.check("uninstall: a key that cannot be read (no answer), so left and named",
        status == "left" and text == phone.APP_UNKNOWN, (status, text[:60]))
p.install(ours)
box.stand_phone(listeners=[phone.LISTENER], whitelist=[phone.PKG])
S.check("uninstall: signed with this computer's key, so taken away", p.uninstall_app() == ("removed", "")
        and p.installed_path() == "")
script = "\n".join(c["stdin"] or "" for c in box.calls() if c.get("stdin"))
S.check("uninstall: the app is told to end its quiet mode first", ".END" in script)
S.check("uninstall: the listener and the battery exemption are given back",
        "disallow_listener" in script and "whitelist '-io.github.harbor_initiative.pocketside'" in script)
S.check("uninstall: nothing installed, so nothing to do the second time", p.uninstall_app() == ("absent", ""))

p.close()
S.finish()
