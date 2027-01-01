# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Make and check publisher-signed phone releases.

The publisher key is separate from the per-computer key under ~/.config/pocketside/sign: it signs the downloadable
APK and the checksum manifest, and is kept offline by its owner. This tool reuses setup/sign.py's APK Signature
Scheme v2 signer and never copies a private key anywhere: only public artifacts are written to the release folder.

Commands:
  publisher.py key FOLDER [--encrypted]       make the publisher key and certificate once
  publisher.py release KEY_FOLDER APK VERSION VERSION_CODE SITE [--base-url URL]
                                              sign APK and write releases/<version>/ and latest.json under SITE
  publisher.py verify SITE [--version VERSION] [--pinned PATH]
                                              check latest.json, its signature, checksums, pinned certificate and APK
  publisher.py fingerprint CERT               print a certificate's SHA-256 fingerprint

The trusted anchor is the public file phone/publisher.sha256: the SHA-256 fingerprint of the publisher certificate.
A signed latest.json has a detached latest.json.sig beside it signed by the publisher key.
An encrypted publisher key reads its passphrase file from POCKETSIDE_KEY_PASSPHRASE_FILE, never from argv or logs.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sign  # noqa: E402

SCHEMA = 1
SUBJECT = "/CN=Pocketside publisher key"
BASE_URL = "https://pocketside.porb.dev"
EXPECTED_HOST = urllib.parse.urlsplit(BASE_URL).netloc
CERT_NAME = "publisher-cert.pem"
CERT_SHA_NAME = "publisher-cert.sha256"
SUMS_NAME = "SHA256SUMS"
SIG_NAME = "SHA256SUMS.sig"
LATEST_NAME = "latest.json"
LATEST_SIG_NAME = "latest.json.sig"
PINNED_NAME = "publisher.sha256"
PINNED_PATH = Path(__file__).resolve().parent.parent / "phone" / PINNED_NAME
APK_NAME = "pocketside-{version}.apk"
VERSION = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}")
SHA = re.compile(r"[0-9a-f]{64}")
FIELDS = ("schema", "signed", "version", "version_code", "apk", "url", "bytes", "sha256", "signer_sha256",
          "page_url", "latest_url", "certificate_url", "certificate_sha256_url", "checksums_url",
          "checksums_signature_url")
REQUIRED_SUMS = lambda apk: {apk, CERT_NAME, CERT_SHA_NAME}

META_BAD = "The download metadata is damaged or has a field it should not have."
META_UNSIGNED = "The download metadata is still a placeholder; the release has not been signed yet."
URL_BAD = "A download address in the metadata is not an https address for this release."
RELEASE_EXISTS = "The release folder for {version} is there already; versioned files are never overwritten."
RELEASE_BAD = "The release folder is missing a file or has a file it should not have: {name}."
SUMS_BAD = "The SHA256SUMS file is damaged or does not cover exactly the release files."
BYTES_BAD = "The file {name} does not match the size or SHA-256 its metadata names."
SIG_BAD = "The checksum manifest signature does not verify with the publisher certificate."
CERT_BAD = "The publisher certificate fingerprint does not match publisher-cert.sha256."
CERT_SHA_BAD = "The publisher certificate's fingerprint does not match the signer fingerprint in latest.json."
PINNED_BAD = "The pinned publisher fingerprint in phone/publisher.sha256 is missing or damaged."
PINNED_MISMATCH = "The publisher signer fingerprint does not match the pinned fingerprint in phone/publisher.sha256."
LATEST_SIG_BAD = "The latest.json signature does not verify with the publisher certificate."
APK_BLOCKS_BAD = "The APK has a signing block other than v2 (v3 or unknown), which this tool does not accept."
APK_UNSIGNED = "The APK has no APK Signature Scheme v2 block this tool can read."
APK_SIGNATURE_BAD = "The APK's v2 signature does not verify."
APK_DIGEST_BAD = "The APK's v2 content digest does not match the file."
APK_CERT_BAD = "The APK is signed with a certificate other than the publisher certificate."
KEY_IN_PUBLIC = "The publishing key folder is inside the public repository. Keep the publisher key outside it."


class Refusal(sign.Refusal):
    """Stops the tool with one plain sentence; nothing is written."""


def pinned_fingerprint(path=None):
    """The pinned publisher certificate fingerprint from phone/publisher.sha256 (or an explicit file)."""
    path = Path(path) if path is not None else PINNED_PATH
    try:
        text = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        raise Refusal(PINNED_BAD) from None
    if not SHA.fullmatch(text):
        raise Refusal(PINNED_BAD)
    return text


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def cert_fingerprint(cert):
    """The SHA-256 of a certificate's DER bytes."""
    return sha256_bytes(sign.cert_der(Path(cert)))


def _https_ends(url, suffix):
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.netloc or parts.query or parts.fragment:
        return None
    if not parts.path.endswith(suffix):
        return None
    return parts


def validate_meta(data):
    """Check the download/download-page metadata schema; signed entries carry all values, placeholders carry null."""
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        raise Refusal(META_BAD)
    if type(data["schema"]) is not int or data["schema"] != SCHEMA or type(data["signed"]) is not bool:
        raise Refusal(META_BAD)
    version = data["version"]
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise Refusal(META_BAD)
    if type(data["version_code"]) is not int or data["version_code"] <= 0:
        raise Refusal(META_BAD)
    apk = APK_NAME.format(version=version)
    if data["apk"] != apk:
        raise Refusal(META_BAD)
    suffixes = {
        "url": f"/releases/{version}/{apk}",
        "page_url": "/",
        "latest_url": f"/{LATEST_NAME}",
        "certificate_url": f"/releases/{version}/{CERT_NAME}",
        "certificate_sha256_url": f"/releases/{version}/{CERT_SHA_NAME}",
        "checksums_url": f"/releases/{version}/{SUMS_NAME}",
        "checksums_signature_url": f"/releases/{version}/{SIG_NAME}",
    }
    hosts = set()
    for field, suffix in suffixes.items():
        url = data[field]
        if not isinstance(url, str):
            raise Refusal(URL_BAD)
        parts = _https_ends(url, suffix)
        if parts is None:
            raise Refusal(URL_BAD)
        hosts.add(parts.netloc)
    if hosts != {EXPECTED_HOST}:
        raise Refusal(URL_BAD)
    if not data["signed"]:
        if data["bytes"] is not None or data["sha256"] is not None or data["signer_sha256"] is not None:
            raise Refusal(META_BAD)
        return data
    if type(data["bytes"]) is not int or data["bytes"] <= 0:
        raise Refusal(META_BAD)
    for field in ("sha256", "signer_sha256"):
        if not isinstance(data[field], str) or not SHA.fullmatch(data[field]):
            raise Refusal(META_BAD)
    return data


def metadata(version, version_code, apk, size, sha256, signer, base_url=BASE_URL):
    """The latest.json/download.json object for one signed release."""
    base = base_url.rstrip("/")
    prefix = f"{base}/releases/{version}"
    return {
        "schema": SCHEMA,
        "signed": True,
        "version": version,
        "version_code": version_code,
        "apk": apk,
        "url": f"{prefix}/{apk}",
        "bytes": size,
        "sha256": sha256,
        "signer_sha256": signer,
        "page_url": f"{base}/",
        "latest_url": f"{base}/{LATEST_NAME}",
        "certificate_url": f"{prefix}/{CERT_NAME}",
        "certificate_sha256_url": f"{prefix}/{CERT_SHA_NAME}",
        "checksums_url": f"{prefix}/{SUMS_NAME}",
        "checksums_signature_url": f"{prefix}/{SIG_NAME}",
    }


def _key_folder(folder):
    """The publisher key folder must stay outside the public repository."""
    resolved = Path(os.path.realpath(folder))
    repo = Path(os.path.realpath(Path(__file__).resolve().parent.parent))
    if resolved == repo or repo in resolved.parents:
        raise Refusal(KEY_IN_PUBLIC)
    return Path(folder)


def cmd_key(folder, encrypted=False):
    folder = _key_folder(folder)
    old_mask = os.umask(0o077)
    try:
        sign.make_key(folder, subject=SUBJECT, encrypted=encrypted)
    finally:
        os.umask(old_mask)


def _write(path, data, mode=0o644):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _sums_text(folder, names):
    return "".join(f"{sha256_file(folder / name)}  {name}\n" for name in sorted(names))


def publish(key_folder, apk, version, version_code, site, base_url=BASE_URL):
    """Sign `apk` with the publisher key and write releases/<version>/ and latest.json under `site`."""
    key_folder, apk, site = _key_folder(key_folder), Path(apk), Path(site)
    if not VERSION.fullmatch(str(version)):
        raise Refusal("The version must be three numbers, like 0.2.0.")
    if type(version_code) is not int or version_code <= 0:
        raise Refusal("The version code must be a positive number.")
    parts = _https_ends(base_url.rstrip("/") + "/", "/")
    if parts is None:
        raise Refusal("The base address must be an https address.")
    if not apk.is_file():
        raise Refusal(f"There is no APK named {apk.name}.")
    releases = site / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    final = releases / version
    if final.exists():
        raise Refusal(RELEASE_EXISTS.format(version=version))
    apk_name = APK_NAME.format(version=version)
    tmp = releases / f".{version}.partial-{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(mode=0o755)
    try:
        signed_apk = tmp / apk_name
        with contextlib.redirect_stdout(__import__("io").StringIO()):
            sign.cmd_sign(key_folder, apk, signed_apk)
        cert_pem = sign.openssl("x509", "-in", str(key_folder / sign.CERT_NAME), "-outform", "PEM")
        _write(tmp / CERT_NAME, cert_pem)
        fingerprint = cert_fingerprint(key_folder / sign.CERT_NAME)
        _write(tmp / CERT_SHA_NAME, (fingerprint + "\n").encode())
        sums = _sums_text(tmp, REQUIRED_SUMS(apk_name)).encode()
        _write(tmp / SUMS_NAME, sums)
        signature = sign.sign_data(key_folder / sign.KEY_NAME, sums)
        _write(tmp / SIG_NAME, signature)
        for name in (apk_name, CERT_NAME, CERT_SHA_NAME, SUMS_NAME, SIG_NAME):
            os.chmod(tmp / name, 0o644)
        os.chmod(tmp, 0o755)
        apk_bytes = signed_apk.read_bytes()
        meta = metadata(version, version_code, apk_name, len(apk_bytes), sha256_bytes(apk_bytes),
                        fingerprint, base_url)
        validate_meta(meta)
        os.replace(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    latest = (json.dumps(meta, indent=2) + "\n").encode()
    latest_sig = sign.sign_data(key_folder / sign.KEY_NAME, latest)
    sign.write_new(site / LATEST_SIG_NAME, latest_sig)
    sign.write_new(site / LATEST_NAME, latest)
    return meta


def _parse_sums(text):
    found = {}
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  ([^/\s]+)", line)
        if not m or m.group(2) in found:
            raise Refusal(SUMS_BAD)
        found[m.group(2)] = m.group(1)
    if not found:
        raise Refusal(SUMS_BAD)
    return found


def _openssl(args, data=None):
    try:
        done = subprocess.run(["openssl", *args], input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, check=False)
    except FileNotFoundError:
        raise Refusal("The openssl command is not installed. Install openssl and run again.") from None
    return done.returncode == 0, done.stdout


def _verify_signature(pubkey_pem, data, signature):
    with tempfile.TemporaryDirectory(prefix="pocketside-publisher-") as tmp:
        folder = Path(tmp)
        os.chmod(folder, 0o700)
        pub = folder / "pub.pem"
        sig = folder / "sig.bin"
        _write(pub, pubkey_pem, 0o600)
        _write(sig, signature, 0o600)
        ok, _ = _openssl(["dgst", "-sha256", "-verify", str(pub), "-signature", str(sig)], data=data)
        return ok


def _verify_detached(cert, sums_bytes, signature):
    ok, pub = _openssl(["x509", "-in", str(cert), "-noout", "-pubkey"])
    return ok and _verify_signature(pub, sums_bytes, signature)


def _u32(data, off):
    if off < 0 or off + 4 > len(data):
        raise Refusal(APK_SIGNATURE_BAD)
    return struct.unpack_from("<I", data, off)[0]


def _lp_one(data):
    """One length-prefixed record that must fill the buffer."""
    size = _u32(data, 0)
    if 4 + size != len(data):
        raise Refusal(APK_SIGNATURE_BAD)
    return data[4:4 + size]


def _signed_data(data):
    """Pull (cert_der, spki, digest, signature, signed_bytes) out of the single v2 signer."""
    total, cd_off, end = sign.end_record(data)
    pairs = sign.signing_pairs(data, cd_off)
    if not pairs:
        raise Refusal(APK_UNSIGNED)
    if set(pairs) != {sign.V2_BLOCK_ID}:
        raise Refusal(APK_BLOCKS_BAD)
    block = pairs[sign.V2_BLOCK_ID]
    signers = _lp_one(block)
    signer = _lp_one(signers)
    signed_len = _u32(signer, 0)
    if 4 + signed_len > len(signer):
        raise Refusal(APK_SIGNATURE_BAD)
    signed = signer[4:4 + signed_len]
    rest = signer[4 + signed_len:]
    sigs_len = _u32(rest, 0)
    sigs = rest[4:4 + sigs_len]
    after = rest[4 + sigs_len:]
    sig_list = _lp_one(sigs)
    if _u32(sig_list, 0) != sign.ECDSA_SHA256:
        raise Refusal(APK_SIGNATURE_BAD)
    sig = _lp_one(sig_list[4:])
    spki = _lp_one(after)
    digests_len = _u32(signed, 0)
    if 4 + digests_len > len(signed):
        raise Refusal(APK_SIGNATURE_BAD)
    digests = signed[4:4 + digests_len]
    after_digests = signed[4 + digests_len:]
    certs_len = _u32(after_digests, 0)
    certs = after_digests[4:4 + certs_len]
    if after_digests[4 + certs_len:] != b"\x00\x00\x00\x00":
        raise Refusal(APK_SIGNATURE_BAD)
    digest_list = _lp_one(digests)
    if _u32(digest_list, 0) != sign.ECDSA_SHA256:
        raise Refusal(APK_SIGNATURE_BAD)
    digest = _lp_one(digest_list[4:])
    cert_der = _lp_one(certs)
    size = struct.unpack_from("<Q", data, cd_off - 24)[0]
    block_start = cd_off - 8 - size
    if block_start < 0 or struct.unpack_from("<Q", data, block_start)[0] != size:
        raise Refusal(APK_SIGNATURE_BAD)
    sections = [data[:block_start], data[cd_off:end], sign.eocd(total, end - cd_off, block_start)]
    if sign.v2_digest(sections) != digest:
        raise Refusal(APK_DIGEST_BAD)
    return cert_der, spki, signed, sig


def verify_apk_v2(apk):
    """Verify the v2 signature over the whole APK and return the signer certificate's SHA-256 fingerprint."""
    data = Path(apk).read_bytes()
    try:
        cert_der, spki, signed, signature = _signed_data(data)
    except struct.error:
        raise Refusal(APK_SIGNATURE_BAD) from None
    ok, pem = _openssl(["x509", "-inform", "DER", "-outform", "PEM"], data=cert_der)
    if not ok:
        raise Refusal(APK_CERT_BAD)
    ok, cert_spki = _openssl(["x509", "-inform", "DER", "-pubkey", "-noout"], data=cert_der)
    if not ok:
        raise Refusal(APK_CERT_BAD)
    ok, cert_spki_der = _openssl(["pkey", "-pubin", "-outform", "DER"], data=cert_spki)
    if not ok or cert_spki_der != spki:
        raise Refusal(APK_SIGNATURE_BAD)
    if not _verify_signature(cert_spki, signed, signature):
        raise Refusal(APK_SIGNATURE_BAD)
    return sha256_bytes(cert_der)


def verify(site, version=None, pinned=None):
    """Check a published site folder's latest.json and release files; return the verified metadata."""
    pinned_fp = pinned_fingerprint(pinned)
    site = Path(site)
    latest = site / LATEST_NAME if site.is_dir() else site
    try:
        latest_bytes = latest.read_bytes()
        data = json.loads(latest_bytes.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        raise Refusal(META_BAD) from None
    validate_meta(data)
    if not data["signed"]:
        raise Refusal(META_UNSIGNED)
    if version is not None and data["version"] != version:
        raise Refusal("The published version is not the version asked for.")
    base = latest.parent
    release = base / "releases" / data["version"]
    apk_name = data["apk"]
    for name in (apk_name, CERT_NAME, CERT_SHA_NAME, SUMS_NAME, SIG_NAME):
        if not (release / name).is_file():
            raise Refusal(RELEASE_BAD.format(name=name))
    extra = {p.name for p in release.iterdir() if p.is_file()}
    expected = REQUIRED_SUMS(apk_name) | {SUMS_NAME, SIG_NAME}
    if extra != expected:
        raise Refusal(RELEASE_BAD.format(name=sorted(extra ^ expected)[0]))
    cert_path = release / CERT_NAME
    fingerprint = cert_fingerprint(cert_path)
    try:
        written = (release / CERT_SHA_NAME).read_text().strip()
    except (OSError, UnicodeDecodeError):
        raise Refusal(CERT_BAD) from None
    if fingerprint != pinned_fp:
        raise Refusal(PINNED_MISMATCH)
    if written != fingerprint:
        raise Refusal(CERT_BAD)
    if data["signer_sha256"] != fingerprint:
        raise Refusal(CERT_SHA_BAD)
    try:
        latest_sig = latest.with_name(LATEST_SIG_NAME).read_bytes()
    except OSError:
        raise Refusal(LATEST_SIG_BAD) from None
    if not _verify_detached(cert_path, latest_bytes, latest_sig):
        raise Refusal(LATEST_SIG_BAD)
    try:
        sums_bytes = (release / SUMS_NAME).read_bytes()
        sums = _parse_sums(sums_bytes.decode("ascii"))
    except (OSError, UnicodeDecodeError):
        raise Refusal(SUMS_BAD) from None
    if set(sums) != REQUIRED_SUMS(apk_name):
        raise Refusal(SUMS_BAD)
    for name, digest in sums.items():
        try:
            actual = sha256_file(release / name)
        except OSError:
            raise Refusal(RELEASE_BAD.format(name=name)) from None
        if actual != digest:
            raise Refusal(BYTES_BAD.format(name=name))
    apk_bytes = (release / apk_name).read_bytes()
    if len(apk_bytes) != data["bytes"] or sha256_bytes(apk_bytes) != data["sha256"]:
        raise Refusal(BYTES_BAD.format(name=apk_name))
    if sums[apk_name] != data["sha256"]:
        raise Refusal(BYTES_BAD.format(name=apk_name))
    signature = (release / SIG_NAME).read_bytes()
    if not _verify_detached(cert_path, sums_bytes, signature):
        raise Refusal(SIG_BAD)
    if verify_apk_v2(release / apk_name) != fingerprint:
        raise Refusal(APK_CERT_BAD)
    return data


def main(argv):
    parser = argparse.ArgumentParser(description="Make and check publisher-signed Pocketside releases.")
    commands = parser.add_subparsers(dest="command", required=True)
    key = commands.add_parser("key", help="make the publisher signing key once")
    key.add_argument("folder")
    key.add_argument("--encrypted", action="store_true", help="encrypt the private key at rest")
    rel = commands.add_parser("release", help="sign an APK and write a release folder")
    rel.add_argument("folder")
    rel.add_argument("apk")
    rel.add_argument("version")
    rel.add_argument("version_code", type=int)
    rel.add_argument("site")
    rel.add_argument("--base-url", default=BASE_URL)
    ver = commands.add_parser("verify", help="verify a published release folder")
    ver.add_argument("site")
    ver.add_argument("--version")
    ver.add_argument("--pinned", help="pinned publisher fingerprint file (default phone/publisher.sha256)")
    fp = commands.add_parser("fingerprint", help="print a certificate's SHA-256 fingerprint")
    fp.add_argument("certificate")
    args = parser.parse_args(argv)
    try:
        if args.command == "key":
            cmd_key(args.folder, encrypted=args.encrypted)
            return 0
        if args.command == "fingerprint":
            print(cert_fingerprint(args.certificate))
            return 0
        if args.command == "release":
            meta = publish(args.folder, args.apk, args.version, args.version_code, args.site, args.base_url)
            print(f"Published {meta['apk']} ({meta['bytes']} bytes) for version {meta['version']} "
                  f"({meta['version_code']}), signer {meta['signer_sha256']}.")
            return 0
        meta = verify(args.site, args.version, args.pinned)
        print(f"Verified {meta['apk']} ({meta['bytes']} bytes) for version {meta['version']} "
              f"({meta['version_code']}), signer {meta['signer_sha256']}.")
        return 0
    except sign.Refusal as refusal:
        print(refusal, file=sys.stderr)
        return 2
    except OSError as error:
        print("Could not read or write a file: %s." % (error.strerror or error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
