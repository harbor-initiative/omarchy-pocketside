#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The publisher release tool with throwaway keys: key and certificate stay private, release writes the signed APK,
certificate, fingerprint, checksum manifest and detached signature, and verify checks all of them. An altered APK
(even with rewritten checksums and metadata), a mismatched signer certificate and a damaged signature are refused.
No key material is printed or copied into the release folder."""
import atexit
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

REPO = HERE.parent
TOOL = REPO / "setup" / "publisher.py"
TMP = Path(tempfile.mkdtemp(prefix="pk-publisher-"))
atexit.register(shutil.rmtree, TMP, ignore_errors=True)


def run(*args):
    return subprocess.run([sys.executable, "-I", str(TOOL), *map(str, args)],
                          capture_output=True, text=True, timeout=120)


def unsigned_apk(path, salt=b"one"):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("AndroidManifest.xml", b"<manifest package='io.github.harbor_initiative.pocketside'/>")
        z.writestr("classes.dex", b"dex\n035\x00" + salt * 64)
    return path


def openssl(*args):
    return subprocess.run(["openssl", *map(str, args)], capture_output=True, timeout=60)


def fingerprint(cert):
    der = openssl("x509", "-in", cert, "-outform", "DER").stdout
    return hashlib.sha256(der).hexdigest()


def copy_site(src, name):
    dst = TMP / name
    shutil.copytree(src, dst)
    return dst


def sign_sums(key_folder, sums_path, out_path):
    done = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key_folder / "key.pem")],
                          input=sums_path.read_bytes(), capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out_path.write_bytes(done.stdout)


key_a, key_b = TMP / "keys-a", TMP / "keys-b"
done = run("key", key_a)
key_pem = key_a / "key.pem"
cert_pem = key_a / "cert.pem"
L.check("key command makes a private key and certificate",
        done.returncode == 0 and key_pem.is_file() and cert_pem.is_file()
        and stat.S_IMODE(key_pem.stat().st_mode) == 0o600
        and stat.S_IMODE(key_a.stat().st_mode) == 0o700,
        (done.returncode, done.stderr[-200:]))
L.check("key command prints no private key material", "PRIVATE KEY" not in done.stdout + done.stderr)
subject = openssl("x509", "-in", cert_pem, "-noout", "-subject").stdout.decode()
L.check("publisher certificate names the publisher key, not a computer key",
        "Pocketside publisher key" in subject and "this computer" not in subject, subject)
done = run("key", key_b)
L.check("second throwaway publisher key made", done.returncode == 0, done.stderr[-200:])
done = run("key", REPO / "build" / "publisher-key")
L.check("key command refuses a key folder inside the public repository",
        done.returncode == 2 and "inside the public repository" in done.stderr
        and not (REPO / "build" / "publisher-key").exists(),
        (done.returncode, done.stderr[-200:]))

unsigned = unsigned_apk(TMP / "app-unsigned.apk")
site_a = TMP / "site-a"
done = run("release", key_a, unsigned, "0.2.0", "200", site_a, "--base-url", "https://pocketside.porb.dev")
L.check("release signs the APK and writes the site", done.returncode == 0, done.stderr[-300:])
rel = site_a / "releases" / "0.2.0"
names = {p.name for p in rel.iterdir()} if rel.is_dir() else set()
L.check("release folder holds exactly the public artifacts",
        names == {"pocketside-0.2.0.apk", "publisher-cert.pem", "publisher-cert.sha256",
                  "SHA256SUMS", "SHA256SUMS.sig"},
        sorted(names))
meta = json.loads((site_a / "latest.json").read_text())
fp = fingerprint(rel / "publisher-cert.pem")
apk_bytes = (rel / "pocketside-0.2.0.apk").read_bytes()
L.check("latest.json has the signed schema fields",
        meta.get("schema") == 1 and meta.get("signed") is True and meta.get("version") == "0.2.0"
        and meta.get("version_code") == 200 and meta.get("apk") == "pocketside-0.2.0.apk"
        and meta.get("url") == "https://pocketside.porb.dev/releases/0.2.0/pocketside-0.2.0.apk"
        and meta.get("bytes") == len(apk_bytes)
        and meta.get("sha256") == hashlib.sha256(apk_bytes).hexdigest()
        and meta.get("signer_sha256") == fp and len(fp) == 64,
        meta)
L.check("publisher-cert.sha256 equals the certificate fingerprint",
        (rel / "publisher-cert.sha256").read_text().strip() == fp, (rel / "publisher-cert.sha256").read_text()[:70])
sums_lines = (rel / "SHA256SUMS").read_text().splitlines()
sums_map = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in sums_lines}
L.check("SHA256SUMS covers the APK and certificate files",
        set(sums_map) == {"pocketside-0.2.0.apk", "publisher-cert.pem", "publisher-cert.sha256"}
        and all(hashlib.sha256((rel / n).read_bytes()).hexdigest() == h for n, h in sums_map.items()),
        sums_map)
pub = TMP / "pub.pem"
pub.write_bytes(openssl("x509", "-in", rel / "publisher-cert.pem", "-pubkey", "-noout").stdout)
sig_check = openssl("dgst", "-sha256", "-verify", pub, "-signature", rel / "SHA256SUMS.sig", rel / "SHA256SUMS")
L.check("SHA256SUMS.sig verifies over SHA256SUMS with the publisher public key",
        sig_check.returncode == 0, sig_check.stderr.decode()[-160:])
secret_marker = b"PRIVATE KEY"
leak = [p.name for p in rel.iterdir() if secret_marker in p.read_bytes()] + \
       (["latest.json"] if secret_marker in (site_a / "latest.json").read_bytes() else [])
L.check("no private key material in the release folder or metadata", not leak, leak)

done = run("verify", site_a)
L.check("verify accepts the untouched release",
        done.returncode == 0 and "Verified pocketside-0.2.0.apk" in done.stdout and fp in done.stdout,
        (done.returncode, done.stderr[-200:]))
done = run("verify", site_a, "--version", "0.2.0")
L.check("verify accepts the expected version", done.returncode == 0, done.stderr[-200:])
done = run("verify", site_a, "--version", "0.2.1")
L.check("verify refuses a different version", done.returncode == 2, (done.returncode, done.stderr[-120:]))
done = run("release", key_a, unsigned, "0.2.0", "200", site_a)
L.check("release refuses to overwrite an existing version folder",
        done.returncode == 2 and "never overwritten" in done.stderr, (done.returncode, done.stderr[-160:]))

# a key/certificate pair that does not match is refused before anything is published
mismatch_key = TMP / "keys-mismatch"
shutil.copytree(key_a, mismatch_key)
shutil.copyfile(key_b / "cert.pem", mismatch_key / "cert.pem")
site_bad = TMP / "site-bad"
done = run("release", mismatch_key, unsigned, "0.2.1", "201", site_bad)
L.check("release refuses a key and certificate that do not match",
        done.returncode == 2 and "do not match" in done.stderr
        and not (site_bad / "releases" / "0.2.1").exists(),
        (done.returncode, done.stderr[-200:]))

# altered APK: checksum alone catches it
tampered = copy_site(site_a, "site-tampered")
tampered_apk = tampered / "releases" / "0.2.0" / "pocketside-0.2.0.apk"
raw = bytearray(tampered_apk.read_bytes())
at = raw.find(b"dex\n035")
raw[at + 8] ^= 0x01
tampered_apk.write_bytes(bytes(raw))
done = run("verify", tampered)
L.check("verify refuses an altered APK", done.returncode == 2 and "does not match" in done.stderr,
        (done.returncode, done.stderr[-200:]))

# altered APK with rewritten checksums, metadata and freshly signed manifest: only the v2 APK signature catches it
coherent = copy_site(site_a, "site-coherent")
rel_c = coherent / "releases" / "0.2.0"
apk_c = rel_c / "pocketside-0.2.0.apk"
raw = bytearray(apk_c.read_bytes())
raw[at + 8] ^= 0x02
apk_c.write_bytes(bytes(raw))
new_sha = hashlib.sha256(apk_c.read_bytes()).hexdigest()
meta_c = json.loads((coherent / "latest.json").read_text())
meta_c["bytes"] = apk_c.stat().st_size
meta_c["sha256"] = new_sha
(coherent / "latest.json").write_text(json.dumps(meta_c, indent=2) + "\n")
sums = [f"{new_sha}  pocketside-0.2.0.apk"]
for name in ("publisher-cert.pem", "publisher-cert.sha256"):
    sums.append(f"{hashlib.sha256((rel_c / name).read_bytes()).hexdigest()}  {name}")
(rel_c / "SHA256SUMS").write_text("\n".join(sorted(sums)) + "\n")
sign_sums(key_a, rel_c / "SHA256SUMS", rel_c / "SHA256SUMS.sig")
done = run("verify", coherent)
L.check("verify refuses an altered APK even when checksums, metadata and manifest signature are rewritten",
        done.returncode == 2 and ("digest" in done.stderr or "signature" in done.stderr),
        (done.returncode, done.stderr[-220:]))

# signer mismatch: a different publisher certificate and manifest signature cannot vouch for an APK signed with key A
mismatch = copy_site(site_a, "site-signer")
rel_m = mismatch / "releases" / "0.2.0"
shutil.copyfile(key_b / "cert.pem", rel_m / "publisher-cert.pem")
fp_b = fingerprint(key_b / "cert.pem")
(rel_m / "publisher-cert.sha256").write_text(fp_b + "\n")
meta_m = json.loads((mismatch / "latest.json").read_text())
meta_m["signer_sha256"] = fp_b
(mismatch / "latest.json").write_text(json.dumps(meta_m, indent=2) + "\n")
sums_m = []
for name in ("pocketside-0.2.0.apk", "publisher-cert.pem", "publisher-cert.sha256"):
    sums_m.append(f"{hashlib.sha256((rel_m / name).read_bytes()).hexdigest()}  {name}")
(rel_m / "SHA256SUMS").write_text("\n".join(sorted(sums_m)) + "\n")
sign_sums(key_b, rel_m / "SHA256SUMS", rel_m / "SHA256SUMS.sig")
done = run("verify", mismatch)
L.check("verify refuses an APK signed with a certificate other than the publisher certificate",
        done.returncode == 2 and "other than the publisher certificate" in done.stderr,
        (done.returncode, done.stderr[-200:]))

# damaged detached signature
badsig = copy_site(site_a, "site-badsig")
sig = badsig / "releases" / "0.2.0" / "SHA256SUMS.sig"
sraw = bytearray(sig.read_bytes())
sraw[5] ^= 0x40
sig.write_bytes(bytes(sraw))
done = run("verify", badsig)
L.check("verify refuses a damaged SHA256SUMS.sig",
        done.returncode == 2 and "signature does not verify" in done.stderr,
        (done.returncode, done.stderr[-200:]))

# extra stray file in a release folder
extra = copy_site(site_a, "site-extra")
(extra / "releases" / "0.2.0" / "extra.txt").write_text("not part of the release\n")
done = run("verify", extra)
L.check("verify refuses a release folder with an unexpected file",
        done.returncode == 2 and "extra.txt" in done.stderr, (done.returncode, done.stderr[-200:]))

# placeholder metadata is not a signed release
placeholder = TMP / "site-placeholder"
placeholder.mkdir()
shutil.copyfile(REPO / "phone" / "download.json", placeholder / "latest.json")
done = run("verify", placeholder)
L.check("verify refuses the unsigned placeholder metadata",
        done.returncode == 2 and "placeholder" in done.stderr, (done.returncode, done.stderr[-200:]))

L.check("private key never sits in the public repository download metadata",
        "PRIVATE KEY" not in (REPO / "phone" / "download.json").read_text())
L.finish()
