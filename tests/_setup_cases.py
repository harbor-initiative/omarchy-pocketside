# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The shared part of the failure cases of setup. Each stage of a run (the state before a step) is built once and kept
in the box, and every case starts from the stage it needs. A case breaks one thing, checks the sentence the person
sees and the code the run ends with, then puts the thing right and checks that the step runs on past it."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

ORDER = ["computer", "pair", "tailscale", "keys", "bridge", "connected", "app"]
PHONE_AT = {"pairing": [{"address": "192.0.2.10:37003"}]}
WAIT_ENTER = "Run that command in a terminal, then press Enter here and setup looks again."
OMARCHY_LOG = "omarchy.calls"


class Cases:
    def __init__(self):
        self.box = B.SetupBox()
        self.src = self.box.src
        self.kept = set()
        stub = self.box.bin / "omarchy"           # records any call; setup must never make one
        stub.write_text(f"#!/bin/sh\necho \"$@\" >> \"{self.box.stand / OMARCHY_LOG}\"\nexit 0\n")
        stub.chmod(0o755)

    def run(self, step, stdin="", path=None):
        return B.child(self.src, step, 0, stdin=stdin, path=path)

    def bin_only_path(self):
        """A PATH with the stand-ins and openssl, and no other folder: a program that is only in /usr/bin is then
        missing here, as it would be on a computer without it."""
        tools = self.box.root / "tools"
        tools.mkdir(exist_ok=True)
        for name, target in (("openssl", shutil.which("openssl")), ("python3", sys.executable)):
            if not (tools / name).exists():
                os.symlink(target, tools / name)        # the stand-ins start with env, which looks up python3
        return f"{self.box.bin}:{tools}"

    def start(self):
        """The state before the first step: a fresh home and phone, kept once."""
        if "computer" in self.kept:
            self.box.restore("computer")
            return
        self.box.fresh()
        self.box.phone_set(**PHONE_AT)
        self.box.snapshot("computer")
        self.kept.add("computer")

    def ready(self, step):
        """The state before `step`, with every step before it passed. Each state is kept once and restored after."""
        if step in self.kept:
            self.box.restore(step)
            return
        k = ORDER.index(step)
        base = max(ORDER.index(s) for s in self.kept if ORDER.index(s) <= k)
        self.box.restore(ORDER[base])
        for i in range(base, k):
            name = ORDER[i]
            code, text = self.run(name, "123456\n" if name == "pair" else "")
            assert code == 0, (name, text[-300:])
            nxt = ORDER[i + 1]
            self.box.snapshot(nxt)
            self.kept.add(nxt)

    def case(self, name, prepare, step, stdin, says, fix=None, fix_stdin="", fix_step=None, fails=True,
             only_bin=False, chain=None):
        """Start, put the steps before `chain` in place, break the thing, run `step` into it, check the sentence and
        the code; then put it right and run `fix_step` (or `step`) again. With fails=False the sentence is said and
        the run goes on to the end."""
        self.start()
        if chain:
            self.ready(chain)
        prepare()
        code, text = self.run(step, stdin, path=self.bin_only_path() if only_bin else None)
        if not fails:
            S.check(f"{name}: the sentence is said and the run goes on to the end",
                    code == 0 and any(x in text for x in says), text.strip()[-400:])
            return
        S.check(f"{name}: the sentence says what happened", any(x in text for x in says), text.strip()[-400:])
        S.check(f"{name}: the run ends with a failure code", code != 0, code)
        if fix is not None:
            fix()
            code2, text2 = self.run(fix_step or step, fix_stdin)
            S.check(f"{name}: a second run goes on past it", code2 == 0, text2.strip()[-400:])

    def omarchy_never_run(self):
        return not (self.box.stand / OMARCHY_LOG).exists()

    def wait_for_enter(self, step, install):
        """Run `step` with the programs missing, read its question, install (`install()`), then press Enter. Returns
        (code, the whole text). The child's output is not buffered, so the question is read as it is written."""
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PATH=self.bin_only_path())
        cmd = [sys.executable, "-I", str(B.CHILD), str(self.src), step, "0"]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, env=env)
        seen = ""
        while WAIT_ENTER not in seen:
            chunk = os.read(p.stdout.fileno(), 4096)
            if not chunk:
                break
            seen += chunk.decode(errors="replace")
        install()
        p.stdin.write("\n")
        p.stdin.flush()
        out, err = p.communicate(timeout=120)
        return p.returncode, seen + out + err


def remove_scrcpy(C):
    """The program is missing here: its stand-in is taken away, if it is there."""
    link = C.box.bin / "scrcpy"
    if link.is_symlink() or link.exists():
        link.unlink()


def link_scrcpy(C):
    os.symlink(B.SS.HERE / "_stand_setup.py", C.box.bin / "scrcpy")


def other_key_app(C):
    """An app signed with another computer's key, installed on the phone at the path the stand reports."""
    sys.path.insert(0, str(C.src / "setup"))
    import sign
    keys = C.box.root / "other-key"
    keys.mkdir(exist_ok=True)
    sign.make_key(keys)
    unsigned = C.box.root / "other-unsigned.apk"
    unsigned.write_bytes(B._app_unsigned())
    signed = C.box.root / "other-signed.apk"
    sign.cmd_sign(keys, unsigned, signed)
    dest = C.box.stand / "apps" / S.PKG / "base.apk"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(signed.read_bytes())
    C.box.phone_set(installed=S.PKG)


def our_certificate(C):
    """This computer's certificate, as the app receives it: base64 of its DER."""
    import base64
    import ssl
    pem = (C.box.home / ".config/pocketside/link/computer.crt").read_text()
    return base64.b64encode(ssl.PEM_cert_to_DER_cert(pem)).decode()
