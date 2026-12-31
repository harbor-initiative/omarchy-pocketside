# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's own key, on a computer: keys makes it once and prints its certificate, keeps it when asked again,
makes a new pair when the certificate is missing, keeps the key private; forget erases it and ends the program."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def run_keys(core, loader, folder):
    env = {**os.environ, "POCKETSIDE_DIR": str(folder)}
    return subprocess.run(J.java(core, loader, "keys"), env=env, capture_output=True, text=True, timeout=60)


def openssl(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, capture_output=True, text=True).stdout


def main():
    root = Path(tempfile.mkdtemp(prefix="keys-", dir=J.scratch()))
    try:
        core, loader = J.build(root / "build")
        folder = root / "bridge"
        folder.mkdir()

        first = run_keys(core, loader, folder)
        L.check("keys answers with the certificate and exit 0",
                first.returncode == 0 and first.stdout.startswith("-----BEGIN CERTIFICATE-----")
                and first.stdout.rstrip().endswith("-----END CERTIFICATE-----"), first.stderr[-300:])
        L.check("keys makes bridge.key and bridge.crt", (folder / "bridge.key").exists() and (folder / "bridge.crt").exists())
        mode = (folder / "bridge.key").stat().st_mode & 0o777
        L.check("the key is readable and writable by its owner only", mode & 0o077 == 0 and mode & 0o600 == 0o600,
                oct(mode))
        L.check("the certificate printed is the one kept", first.stdout == (folder / "bridge.crt").read_text("ascii"))
        subject = openssl("x509", "-noout", "-subject", data=first.stdout)
        L.check("the certificate is named pocketside-bridge", "CN = pocketside-bridge" in subject or "CN=pocketside-bridge" in subject,
                subject.strip())
        key_text = subprocess.run(["openssl", "pkey", "-inform", "DER", "-in", str(folder / "bridge.key"), "-noout", "-text"],
                                  capture_output=True, text=True).stdout
        L.check("the key is a P-256 elliptic-curve key", "prime256v1" in key_text, key_text[:120])

        key_bytes = (folder / "bridge.key").read_bytes()
        second = run_keys(core, loader, folder)
        L.check("keys asked again prints the same certificate and keeps the key",
                second.returncode == 0 and second.stdout == first.stdout
                and (folder / "bridge.key").read_bytes() == key_bytes)

        (folder / "bridge.crt").unlink()
        third = run_keys(core, loader, folder)
        L.check("a missing certificate is made again with a new key, and printed",
                third.returncode == 0 and third.stdout != first.stdout
                and (folder / "bridge.key").read_bytes() != key_bytes, third.stderr[-300:])
        L.check("the new certificate is the one printed", third.stdout == (folder / "bridge.crt").read_text("ascii"))

        h = hub.Hub().start()
        try:
            h.ask("newest")                              # an id that has been used: the id list is written
            names = ["bridge.key", "bridge.crt", "computer.crt", "config", "ids"]
            L.check("the link's own files are there before forget", all((h.bridge / n).exists() for n in names),
                    [n for n in names if not (h.bridge / n).exists()])
            r = h.ask("forget")
            L.check("forget is answered ok", r and r.get("ok") is True, r)
            code = None
            try:
                code = h.proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
            L.check("forget ends the program with code 0", code == 0, code)
            left = [n for n in names if (h.bridge / n).exists()]
            L.check("forget erases the key, the certificates, the config and the id list", not left, left)
        finally:
            h.close()
    finally:
        shutil.rmtree(root, ignore_errors=True)


main()
L.finish()
