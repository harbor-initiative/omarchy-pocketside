#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Installed-app certificate classification and migration wording: local computer key, publisher fingerprint, another
key and unreadable; the public download metadata is valid and, once signed, carries the publisher fingerprint;
switching a per-computer-signed 0.1.x app to the publisher-signed 0.2.0 app gives uninstall/reinstall/re-pair
guidance, never an in-place update promise."""
import contextlib
import copy
import hashlib
import io
import json
import shutil
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
sys.path[0:0] = [str(REPO / "setup"), str(REPO / "service")]
import phone  # noqa: E402
import placed  # noqa: E402
import setup as SU  # noqa: E402
import sign  # noqa: E402

# pure classification
S.check("local key classifies as local",
        phone.app_cert_kind("aa", "aa", "bb") == phone.CERT_LOCAL)
S.check("publisher fingerprint classifies as publisher",
        phone.app_cert_kind("bb", "aa", "bb") == phone.CERT_PUBLISHER)
S.check("missing certificate classifies as unknown",
        phone.app_cert_kind(None, "aa", "bb") == phone.CERT_UNKNOWN)
S.check("another certificate classifies as other",
        phone.app_cert_kind("cc", "aa", "bb") == phone.CERT_OTHER)
S.check("without a known local key another certificate is other",
        phone.app_cert_kind("aa", None, "bb") == phone.CERT_OTHER)
S.check("an unsigned placeholder publisher (None) matches no certificate",
        phone.app_cert_kind("bb", "aa", None) == phone.CERT_OTHER)

# public download.json (signed when the release is published, placeholder before)
public_meta = phone.load_download(REPO)
S.check("phone/download.json is valid schema-1 metadata for 0.2.0",
        public_meta is not None and public_meta["schema"] == 1
        and public_meta["version"] == "0.2.0" and public_meta["version_code"] == 200
        and public_meta["apk"] == "pocketside-0.2.0.apk"
        and ((public_meta["signed"] is True
              and isinstance(public_meta["bytes"], int) and public_meta["bytes"] > 0
              and isinstance(public_meta["sha256"], str) and len(public_meta["sha256"]) == 64
              and isinstance(public_meta["signer_sha256"], str) and len(public_meta["signer_sha256"]) == 64)
             or (public_meta["signed"] is False and public_meta["bytes"] is None
                 and public_meta["sha256"] is None and public_meta["signer_sha256"] is None)),
        public_meta)
S.check("download metadata addresses all use the public https host and no private data",
        all(public_meta[k].startswith("https://pocketside.porb.dev/") for k in
            ("url", "page_url", "latest_url", "certificate_url", "certificate_sha256_url",
             "checksums_url", "checksums_signature_url"))
        and "PRIVATE KEY" not in (REPO / "phone" / "download.json").read_text())
S.check("download metadata exposes the publisher fingerprint only when signed",
        phone.publisher_cert_sha(REPO) == (public_meta["signer_sha256"] if public_meta["signed"] else None))
public_pin = (REPO / "phone" / "publisher.sha256").read_text().strip()
S.check("phone/publisher.sha256 pins one lowercase 64-hex publisher fingerprint and agrees with signed metadata",
        len(public_pin) == 64 and all(c in "0123456789abcdef" for c in public_pin)
        and (not public_meta["signed"] or public_meta["signer_sha256"] == public_pin)
        and "PRIVATE KEY" not in (REPO / "phone" / "publisher.sha256").read_text())

# temp signed metadata root
tmp = box.root / "meta-root"
(tmp / "phone").mkdir(parents=True)
fake_fp = "a" * 64
signed_meta = copy.deepcopy(public_meta)
signed_meta.update({"signed": True, "bytes": 10, "sha256": "b" * 64, "signer_sha256": fake_fp})
(tmp / "phone" / "download.json").write_text(json.dumps(signed_meta))
(tmp / "phone" / "publisher.sha256").write_text(fake_fp + "\n")
(tmp / "phone" / "VERSION").write_text("0.2.0\n")
S.check("signed download metadata yields its publisher fingerprint",
        phone.publisher_cert_sha(tmp) == fake_fp, phone.publisher_cert_sha(tmp))

URL_FIELDS = ("url", "page_url", "latest_url", "certificate_url", "certificate_sha256_url",
              "checksums_url", "checksums_signature_url")
for label, mutate in (
    ("missing field", lambda d: d.pop("apk")),
    ("extra field", lambda d: d.update({"extra": 1})),
    ("signed with null values", lambda d: d.update({"sha256": None})),
    ("unsigned with values", lambda d: d.update({"signed": False})),
    ("non-https URL", lambda d: d.update({"url": d["url"].replace("https://", "http://")})),
    ("wrong host", lambda d: d.update({k: d[k].replace("https://pocketside.porb.dev/", "https://example.test/")
                                       for k in URL_FIELDS})),
    ("wrong APK name", lambda d: d.update({"apk": "other.apk"})),
    ("signer not pinned", lambda d: d.update({"signer_sha256": "c" * 64})),
):
    root = box.root / f"bad-{label.replace(' ', '-')}"
    (root / "phone").mkdir(parents=True)
    bad = copy.deepcopy(signed_meta)
    mutate(bad)
    (root / "phone" / "download.json").write_text(json.dumps(bad))
    (root / "phone" / "publisher.sha256").write_text(fake_fp + "\n")
    (root / "phone" / "VERSION").write_text("0.2.0\n")
    try:
        phone.load_download(root)
        S.check(f"damaged download metadata ({label}): refused", False)
    except placed.Refused as e:
        S.check(f"damaged download metadata ({label}): refused with its sentence",
                e.text == phone.DOWNLOAD_BAD and phone.publisher_cert_sha(root) is None, e.text[:60])
wrong_version = box.root / "bad-version-copy"
(wrong_version / "phone").mkdir(parents=True)
(wrong_version / "phone" / "download.json").write_text(json.dumps(signed_meta))
(wrong_version / "phone" / "publisher.sha256").write_text(fake_fp + "\n")
(wrong_version / "phone" / "VERSION").write_text("0.3.0\n")
try:
    phone.load_download(wrong_version)
    S.check("download metadata for another version than this copy: refused", False)
except placed.Refused as e:
    S.check("download metadata for another version than this copy: refused",
            e.text == phone.DOWNLOAD_BAD and phone.publisher_cert_sha(wrong_version) is None, e.text[:60])
missing_pin = box.root / "bad-missing-pin"
(missing_pin / "phone").mkdir(parents=True)
(missing_pin / "phone" / "download.json").write_text(json.dumps(signed_meta))
(missing_pin / "phone" / "VERSION").write_text("0.2.0\n")
try:
    phone.load_download(missing_pin)
    S.check("signed download metadata with no pinned fingerprint file: refused", False)
except placed.Refused as e:
    S.check("signed download metadata with no pinned fingerprint file: refused",
            e.text == phone.DOWNLOAD_BAD and phone.publisher_cert_sha(missing_pin) is None, e.text[:60])
empty = box.root / "no-meta"
empty.mkdir()
S.check("missing download.json is absent metadata, not an error",
        phone.load_download(empty) is None and phone.publisher_cert_sha(empty) is None)

# Phone.app_kind reads the installed APK's certificate and classifies it
own_dir = box.home / ".config/pocketside/sign"
pub_dir = box.root / "publisher-key"
other_dir = box.root / "other-key"
with contextlib.redirect_stdout(io.StringIO()):
    sign.make_key(own_dir)
    sign.make_key(pub_dir)
    sign.make_key(other_dir)
unsigned = box.root / "unsigned.apk"
with zipfile.ZipFile(unsigned, "w", zipfile.ZIP_STORED) as z:
    z.writestr("AndroidManifest.xml", b"<manifest/>")
    z.writestr("classes.dex", b"dex\n035\x00" + b"x" * 40)
signed = {}
for label, folder in (("local", own_dir), ("publisher", pub_dir), ("other", other_dir)):
    out = box.root / f"{label}.apk"
    with contextlib.redirect_stdout(io.StringIO()):
        sign.cmd_sign(folder, unsigned, out)
    signed[label] = out
pub_fp = hashlib.sha256(sign.cert_der(pub_dir / "cert.pem")).hexdigest()
own_fp = hashlib.sha256(sign.cert_der(own_dir / "cert.pem")).hexdigest()
pub_meta_root = box.root / "pub-meta"
(pub_meta_root / "phone").mkdir(parents=True)
pub_meta = copy.deepcopy(signed_meta)
pub_meta["signer_sha256"] = pub_fp
(pub_meta_root / "phone" / "download.json").write_text(json.dumps(pub_meta))
(pub_meta_root / "phone" / "publisher.sha256").write_text(pub_fp + "\n")
(pub_meta_root / "phone" / "VERSION").write_text("0.2.0\n")

S.check("an APK signed with the publisher key yields its certificate fingerprint",
        phone.apk_cert_sha(signed["publisher"]) == pub_fp)


def with_extra_pair(src, dst, pair_id):
    data = src.read_bytes()
    eocd = data.rfind(b"PK\x05\x06")
    cd_off = struct.unpack_from("<I", data, eocd + 16)[0]
    block_size = struct.unpack_from("<Q", data, cd_off - 24)[0]
    start = cd_off - 8 - block_size
    pairs = data[start + 8:cd_off - 24]
    extra = struct.pack("<QI", 4 + 16, pair_id) + b"\x00" * 16
    new_pairs = pairs + extra
    new_size = len(new_pairs) + 24
    new_block = struct.pack("<Q", new_size) + new_pairs + struct.pack("<Q", new_size) + b"APK Sig Block 42"
    out = bytearray(data[:start] + new_block + data[cd_off:])
    shift = len(out) - len(data)
    pos = out.rfind(b"PK\x05\x06")
    struct.pack_into("<I", out, pos + 16, cd_off + shift)
    dst.write_bytes(bytes(out))


for label, pair_id in (("v3", sign.V3_BLOCK_IDS[0]), ("unknown", 0x12345678)):
    mixed = box.root / f"publisher-{label}.apk"
    with_extra_pair(signed["publisher"], mixed, pair_id)
    S.check(f"an APK with an extra {label} signing block pair yields no readable certificate",
            phone.apk_cert_sha(mixed) is None, phone.apk_cert_sha(mixed))

box.stand_phone()
p = phone.Phone(S.SERIAL, box.home / ".config/pocketside/adb")
p.connect()
for label, expected in (("local", phone.CERT_LOCAL), ("publisher", phone.CERT_PUBLISHER),
                        ("other", phone.CERT_OTHER)):
    dest = box.stand / "apps" / S.PKG / "base.apk"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(signed[label].read_bytes())
    box.stand_phone(installed=S.PKG)
    S.check(f"installed app signed with {label} key classifies as {expected}",
            p.app_kind(root=pub_meta_root) == expected, p.app_kind(root=pub_meta_root))
box.stand_phone(installed=None)
S.check("no installed app classifies as unknown", p.app_kind(root=pub_meta_root) == phone.CERT_UNKNOWN)
p.close()

# setup helpers and migration sentences
class FakePhone:
    def __init__(self, cert):
        self.cert = cert

    def app_cert(self):
        return self.cert


S.check("setup.app_kind classifies local, publisher, other and unreadable",
        SU.app_kind(FakePhone(own_fp), root=pub_meta_root) == phone.CERT_LOCAL
        and SU.app_kind(FakePhone(pub_fp), root=pub_meta_root) == phone.CERT_PUBLISHER
        and SU.app_kind(FakePhone("f" * 64), root=pub_meta_root) == phone.CERT_OTHER
        and SU.app_kind(FakePhone(None), root=pub_meta_root) == phone.CERT_UNKNOWN)

mig = SU.app_migration(phone.CERT_LOCAL, "publisher")
S.check("per-computer 0.1.x app moved to publisher 0.2.0 needs uninstall/reinstall/re-pair guidance",
        mig is not None and mig[0] == "app_migrate" and mig[1] == phone.APP_MIGRATE_PUBLISHER
        and all(word in mig[1] for word in ("Uninstall", "install", "pair", "0.2.0", "publisher", "pocketside.porb.dev"))
        and "cannot update" in mig[1],
        mig)
other_mig = SU.app_migration(phone.CERT_OTHER, "publisher")
S.check("another computer's app moved to publisher 0.2.0 gets the other-key migration refusal",
        other_mig is not None and other_mig[0] == "other_key" and "another key" in other_mig[1]
        and all(word in other_mig[1] for word in ("Uninstall", "0.2.0", "pair")),
        other_mig)
pub_mig = SU.app_migration(phone.CERT_PUBLISHER, "local")
S.check("publisher-signed app vs a locally signed install needs uninstall/reinstall/re-pair",
        pub_mig is not None and pub_mig[0] == "app_publisher" and pub_mig[1] == phone.APP_PUBLISHER_KEY
        and all(word in pub_mig[1] for word in ("Uninstall", "install", "pair")),
        pub_mig)
S.check("a same-key path needs no migration guidance",
        SU.app_migration(phone.CERT_LOCAL, "local") is None
        and SU.app_migration(phone.CERT_PUBLISHER, "publisher") is None
        and SU.app_migration(phone.CERT_UNKNOWN, "publisher") is None)
S.check("the install-incompatible refusal carries migration wording too",
        all(word in phone.INSTALL_SENTENCE["other_key"] for word in ("another key", "Uninstall", "0.2.0", "pair"))
        and phone.APP_OTHER_KEY != phone.APP_UNKNOWN
        and SU.APP_OTHER_KEY and "another key" in SU.APP_OTHER_KEY
        and all(word in SU.APP_OTHER_KEY for word in ("Uninstall", "0.2.0", "pair")),
        phone.INSTALL_SENTENCE["other_key"][:100])

box.cleanup()
S.finish()
