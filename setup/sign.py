# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Sign an unsigned APK with APK Signature Scheme v2 and align it for Android.

Only v2 is written. Android 14 and later verify v2 alone, and the minimum
supported version is 14, so v1 (JAR) and v3 are left out. Keys and
certificates are made and used by the openssl command; no Java is needed.

Commands:
  sign.py key FOLDER [--encrypted] make the signing key once, if there is none
  sign.py sign FOLDER IN OUT      write a signed, aligned copy of IN to OUT
  sign.py digest FILE.apk         print the scheme and the certificate SHA-256

An encrypted key reads its passphrase from the file named by POCKETSIDE_KEY_PASSPHRASE_FILE;
the passphrase itself is never passed in argv or printed.
"""

import argparse
import hashlib
import os
import struct
import subprocess
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

KEY_NAME = "key.pem"
CERT_NAME = "cert.pem"
SUBJECT = "/CN=Pocketside app key made on this computer"
CERT_DAYS = 30 * 365 + 7  # thirty years, counting the leap days

ZIP_LOCAL = 0x04034B50
ZIP_CENTRAL = 0x02014B50
ZIP_EOCD = 0x06054B50
ZIP64_LOCATOR = 0x07064B50
EOCD_LEN = 22
PAD_FIELD_ID = 0xD935  # zipalign's padding extra field
MAGIC = b"APK Sig Block 42"
V2_BLOCK_ID = 0x7109871A
V3_BLOCK_IDS = (0xF05368C0, 0x1B93AD61)
ECDSA_SHA256 = 0x0201
CHUNK = 1 << 20

NOT_ZIP = "This file is not a complete zip archive (its end record is missing), so it cannot be signed. Build the APK again."
COMMENT = "This APK has a comment at its end. Build it without one, then sign it."
CUT_SHORT = "This APK is cut short: its contents do not fit in the file. Build it again."
DAMAGED = "This APK is damaged: its headers do not agree with each other. Build it again."
DATA_DAMAGED = "This APK has an entry whose compressed data is damaged. Build it again."
KEY_OPEN = "The key in {0} can be read by other users. Make it readable by you only (chmod 600) and run again."
TOO_LONG = "An entry in this APK needs more padding than a zip entry can hold. Build it again with smaller entries."
ZIP64 = "This APK uses zip64, which this tool does not sign. Build it without zip64."
SPLIT = "This APK is split over several files, which this tool does not sign."
ENCRYPTED = "This APK has encrypted entries, which this tool cannot sign."
DUPLICATE = "This APK has two entries with the same name. Remove one of them and build again."
METHOD = "This APK has an entry with an unsupported compression method. Build it with stored or deflated entries."
ALREADY_SIGNED = "This APK already has an APK signing block. Give this tool the unsigned APK."
OLD_SIGNED = "This APK has old-style (v1) signature files in META-INF. Give this tool the unsigned APK."
NO_KEY = "There is no complete signing key in {0}. Run setup again to make one."
KEY_MISMATCH = "The key and the certificate in {0} do not match. Move that folder away and run again to make a new key."
CERT_ONLY = "The folder has a certificate but no private key, so it cannot be used. Move the folder away and run again."
KEY_LOCKED = "The signing key in {0} is encrypted. Set POCKETSIDE_KEY_PASSPHRASE_FILE to a private file holding its passphrase and run again."
KEY_PLAIN = "The signing key in {0} is not encrypted. Move that folder away and run again to make an encrypted key."
PASS_NEEDED = "An encrypted key needs a passphrase. Set POCKETSIDE_KEY_PASSPHRASE_FILE to a private file holding it and run again."
PASS_BAD = "The passphrase file named by POCKETSIDE_KEY_PASSPHRASE_FILE cannot be read. Check that path and run again."
PASS_ENV = "POCKETSIDE_KEY_PASSPHRASE_FILE"


class Refusal(Exception):
    """Stops the tool with one plain sentence; nothing is written."""


def lp(data):
    return struct.pack("<I", len(data)) + data


def openssl(*args, data=None):
    try:
        done = subprocess.run(["openssl", *args], input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, check=False)
    except FileNotFoundError:
        raise Refusal("The openssl command is not installed. Install openssl and run again.")
    if done.returncode != 0:
        raise Refusal("openssl could not finish '%s'. Check the key folder and run again." % args[0])
    return done.stdout


def pass_file():
    """The passphrase file named by the environment, or None; the passphrase itself never goes in argv or logs."""
    path = os.environ.get(PASS_ENV, "").strip()
    if not path:
        return None
    if not os.path.isfile(path):
        raise Refusal(PASS_BAD)
    return path


def key_encrypted(key):
    try:
        with open(key, "rb") as f:
            head = f.read(128)
    except OSError:
        return False
    return b"ENCRYPTED PRIVATE KEY" in head.split(b"\n", 1)[0]


def passin_of(key):
    """openssl options that give a key's passphrase from the passphrase file, never from argv itself."""
    if not key_encrypted(key):
        return []
    path = pass_file()
    if path is None:
        raise Refusal(KEY_LOCKED.format(key.parent))
    return ["-passin", "file:" + path]


def spki_of_key(key):
    return openssl("pkey", "-in", str(key), *passin_of(key), "-pubout", "-outform", "DER")


def sign_data(key, data):
    return openssl("dgst", "-sha256", "-sign", str(key), *passin_of(key), data=data)


def spki_of_cert(cert):
    pem = openssl("x509", "-in", str(cert), "-noout", "-pubkey")
    return openssl("pkey", "-pubin", "-outform", "DER", data=pem)


def cert_der(cert):
    return openssl("x509", "-in", str(cert), "-outform", "DER")


def make_key(folder, subject=SUBJECT, encrypted=False):
    """Make the key and certificate, or finish a pair that an earlier run left half-made.

    The key is written first and renamed into place, so a key file that exists
    is always complete; a missing certificate beside it is then made from it.
    """
    key, cert = folder / KEY_NAME, folder / CERT_NAME
    if encrypted and key.exists() and not key_encrypted(key):
        raise Refusal(KEY_PLAIN.format(folder))
    pass_path = pass_file() if encrypted else None
    if encrypted and pass_path is None:
        raise Refusal(PASS_NEEDED)
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    if key.exists() and cert.exists():
        if spki_of_key(key) != spki_of_cert(cert):
            raise Refusal(KEY_MISMATCH.format(folder))
        os.chmod(key, 0o600)
        os.chmod(cert, 0o600)
        print("The signing key in %s is complete; nothing was changed." % folder)
        return
    if cert.exists():
        raise Refusal(CERT_ONLY)
    for stray in folder.iterdir():
        if stray.name.startswith(".") and ".tmp-" in stray.name:
            stray.unlink()
    pid = os.getpid()
    if key.exists():
        print("Finishing a signing key that an earlier run left half-made.")
    else:
        tmp = folder / ("." + KEY_NAME + ".tmp-%d" % pid)
        args = ["genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"]
        if encrypted:
            args += ["-aes-256-cbc", "-pass", "file:" + pass_path]
        openssl(*args, "-out", str(tmp))
        os.chmod(tmp, 0o600)
        os.replace(tmp, key)
        os.chmod(key, 0o600)
        print("Made a new signing key in %s; only your user can read it." % folder)
    tmp = folder / ("." + CERT_NAME + ".tmp-%d" % pid)
    openssl("req", "-new", "-x509", "-key", str(key), *passin_of(key), "-subj", subject,
            "-days", str(CERT_DAYS), "-sha256", "-out", str(tmp))
    os.chmod(tmp, 0o600)
    os.replace(tmp, cert)
    os.chmod(cert, 0o600)


def load_key(folder):
    key, cert = folder / KEY_NAME, folder / CERT_NAME
    if not (key.exists() and cert.exists()):
        raise Refusal(NO_KEY.format(folder))
    spki = spki_of_cert(cert)
    if spki != spki_of_key(key):
        raise Refusal(KEY_MISMATCH.format(folder))
    if key.stat().st_mode & 0o077:                 # another user could sign with it
        raise Refusal(KEY_OPEN.format(folder))
    if folder.stat().st_mode & 0o077:
        os.chmod(folder, 0o700)
    return key, cert_der(cert), spki


@dataclass
class Entry:
    name: bytes
    flags: int
    method: int
    dos_time: int
    dos_date: int
    crc: int
    made_by: int
    need: int
    int_attr: int
    ext_attr: int
    extra: bytes
    comment: bytes
    body: bytes  # uncompressed content
    raw: bytes  # content as it is stored in the file


def end_record(data):
    """Return (entry count, central directory offset, end record offset)."""
    size = len(data)
    if size < EOCD_LEN:
        raise Refusal(NOT_ZIP)
    pos = data.rfind(struct.pack("<I", ZIP_EOCD), max(0, size - EOCD_LEN - 0xFFFF))
    if pos < 0:
        raise Refusal(NOT_ZIP)
    if size - pos < EOCD_LEN:
        raise Refusal(CUT_SHORT)
    fields = struct.unpack_from("<IHHHHIIH", data, pos)
    _, disk, cd_disk, disk_entries, total, cd_size, cd_off, comment_len = fields
    if comment_len and pos + EOCD_LEN + comment_len == size:
        raise Refusal(COMMENT)
    if pos + EOCD_LEN != size:
        raise Refusal(CUT_SHORT)
    if pos >= 20 and data[pos - 20:pos - 16] == struct.pack("<I", ZIP64_LOCATOR):
        raise Refusal(ZIP64)
    if total == 0xFFFF or cd_size == 0xFFFFFFFF or cd_off == 0xFFFFFFFF:
        raise Refusal(ZIP64)
    if disk or cd_disk or disk_entries != total:
        raise Refusal(SPLIT)
    if cd_off + cd_size != pos:
        raise Refusal(CUT_SHORT)
    return total, cd_off, pos


def central_headers(data, total, cd_off, end):
    """Yield (fields, name, extra, comment) for every central directory record."""
    p = cd_off
    for _ in range(total):
        if p + 46 > end or data[p:p + 4] != struct.pack("<I", ZIP_CENTRAL):
            raise Refusal(DAMAGED)
        fields = struct.unpack_from("<IHHHHHHIIIHHHHHII", data, p)
        nlen, xlen, clen = fields[10], fields[11], fields[12]
        q = p + 46
        name = data[q:q + nlen]
        extra = data[q + nlen:q + nlen + xlen]
        comment = data[q + nlen + xlen:q + nlen + xlen + clen]
        p = q + nlen + xlen + clen
        if p > end:
            raise Refusal(DAMAGED)
        yield fields, name, extra, comment
    if p != end:
        raise Refusal(DAMAGED)


def is_old_signature(name):
    return name == b"META-INF/MANIFEST.MF" or (
        name.startswith(b"META-INF/") and name.endswith((b".RSA", b".DSA", b".EC", b".SF")))


def read_entries(data):
    total, cd_off, end = end_record(data)
    if cd_off >= 24 and data[cd_off - 16:cd_off] == MAGIC:
        raise Refusal(ALREADY_SIGNED)
    entries, seen = [], set()
    for fields, name, extra, comment in central_headers(data, total, cd_off, end):
        (_, made, need, flags, method, dos_time, dos_date, crc, csize, usize,
         _, _, _, _, int_attr, ext_attr, loff) = fields
        if is_old_signature(name):
            raise Refusal(OLD_SIGNED)
        if flags & 0x41:
            raise Refusal(ENCRYPTED)
        if method not in (0, 8):
            raise Refusal(METHOD)
        if 0xFFFFFFFF in (csize, usize, loff):
            raise Refusal(ZIP64)
        if name in seen:
            raise Refusal(DUPLICATE)
        seen.add(name)
        try:
            name.decode("utf-8")
        except UnicodeDecodeError:
            raise Refusal(DAMAGED)
        if loff + 30 > cd_off or data[loff:loff + 4] != struct.pack("<I", ZIP_LOCAL):
            raise Refusal(DAMAGED)
        lname_len, lextra_len = struct.unpack_from("<HH", data, loff + 26)
        if data[loff + 30:loff + 30 + lname_len] != name:
            raise Refusal(DAMAGED)
        start = loff + 30 + lname_len + lextra_len
        if start + csize > cd_off:
            raise Refusal(CUT_SHORT)
        raw = data[start:start + csize]
        if method == 8:                            # at most one byte past the size the entry claims: a bomb stops there
            inflater = zlib.decompressobj(-15)
            try:
                body = inflater.decompress(raw, usize + 1)
            except zlib.error:
                raise Refusal(DATA_DAMAGED)
            if not inflater.eof or len(body) != usize:
                raise Refusal(DATA_DAMAGED)
        else:
            body = raw
        if len(body) != usize:
            raise Refusal(DAMAGED)
        if zlib.crc32(body) != crc:
            raise Refusal(DATA_DAMAGED)
        entries.append(Entry(name, flags, method, dos_time, dos_date, crc, made, need,
                             int_attr, ext_attr, extra, comment, body, raw))
    return entries


def without_padding(extra):
    out, i = bytearray(), 0
    while i < len(extra):
        if i + 4 > len(extra):
            raise Refusal(DAMAGED)
        field_id, size = struct.unpack_from("<HH", extra, i)
        if i + 4 + size > len(extra):
            raise Refusal(DAMAGED)
        if field_id != PAD_FIELD_ID:
            out += extra[i:i + 4 + size]
        i += 4 + size
    return bytes(out)


def must_store(name):
    return name == b"resources.arsc" or name.endswith(b".so")


def alignment(name):
    return 16384 if name.endswith(b".so") else 4


def padded_extra(extra, start, name_len, align):
    """Extra field that puts the entry's data on an `align` boundary."""
    need = (-(start + 30 + name_len + len(extra))) % align
    if need == 0:
        return extra
    if need < 4:  # a padding field needs a 4-byte header
        need += align
    out = extra + struct.pack("<HH", PAD_FIELD_ID, need - 4) + bytes(need - 4)
    if len(out) > 0xFFFF:                          # the extra field's length is 16 bits
        raise Refusal(TOO_LONG)
    return out


def assemble(entries):
    """Return (local records, central directory, record count) in canonical form."""
    body, central = bytearray(), bytearray()
    for e in entries:
        stored = e.method == 0 or must_store(e.name)
        method = 0 if stored else 8
        data = e.body if stored else e.raw
        flags = e.flags & ~0x08  # sizes are written in the local header, no data descriptor
        common = without_padding(e.extra)
        start = len(body)
        local_extra = padded_extra(common, start, len(e.name), alignment(e.name)) if stored else common
        body += struct.pack("<IHHHHHIIIHH", ZIP_LOCAL, e.need, flags, method, e.dos_time, e.dos_date,
                            e.crc, len(data), len(e.body), len(e.name), len(local_extra))
        body += e.name + local_extra + data
        central += struct.pack("<IHHHHHHIIIHHHHHII", ZIP_CENTRAL, e.made_by, e.need, flags, method,
                               e.dos_time, e.dos_date, e.crc, len(data), len(e.body), len(e.name),
                               len(common), len(e.comment), 0, e.int_attr, e.ext_attr, start)
        central += e.name + common + e.comment
    return bytes(body), bytes(central), len(entries)


def eocd(count, cd_len, cd_off):
    return struct.pack("<IHHHHIIH", ZIP_EOCD, 0, 0, count, count, cd_len, cd_off, 0)


def v2_digest(sections):
    """SHA-256 over 1 MiB chunks of each section, as APK Signature Scheme v2 defines it."""
    chunk_hashes = []
    for section in sections:
        view = memoryview(section)
        for start in range(0, len(view), CHUNK):
            piece = view[start:start + CHUNK]
            h = hashlib.sha256(b"\xa5")
            h.update(struct.pack("<I", len(piece)))
            h.update(piece)
            chunk_hashes.append(h.digest())
    top = hashlib.sha256(b"\x5a" + struct.pack("<I", len(chunk_hashes)) + b"".join(chunk_hashes))
    return top.digest()


def v2_block(body, cd, count, key, cert, spki):
    """The APK Signing Block holding one v2 signer. The digest skips the block itself."""
    eocd_for_digest = eocd(count, len(cd), len(body))  # offset points at the block
    digest = v2_digest([body, cd, eocd_for_digest])
    digests = lp(lp(struct.pack("<I", ECDSA_SHA256) + lp(digest)))
    certs = lp(lp(cert))
    signed = digests + certs + lp(b"")
    # ECDSA signatures are random, so signing twice gives two valid files.
    # The release keeps the file it signed, so determinism is not needed here.
    signature = sign_data(key, signed)
    signatures = lp(lp(struct.pack("<I", ECDSA_SHA256) + lp(signature)))
    signer = lp(signed) + signatures + lp(spki)
    value = lp(lp(signer))
    pair = struct.pack("<QI", 4 + len(value), V2_BLOCK_ID) + value
    size = len(pair) + 24  # pairs, the second size field and the magic
    return struct.pack("<Q", size) + pair + struct.pack("<Q", size) + MAGIC


def signing_pairs(data, cd_off):
    """Map each ID in the APK Signing Block before cd_off to its value; empty if none."""
    if cd_off < 24 or data[cd_off - 16:cd_off] != MAGIC:
        return {}
    size = struct.unpack_from("<Q", data, cd_off - 24)[0]
    start = cd_off - 8 - size
    if start < 0:
        raise Refusal(DAMAGED)
    pairs, p, end = {}, start + 8, cd_off - 24
    while p < end:
        length = struct.unpack_from("<Q", data, p)[0]
        if length < 4 or p + 8 + length > end:
            raise Refusal(DAMAGED)
        block_id = struct.unpack_from("<I", data, p + 8)[0]
        if block_id in pairs:
            raise Refusal(DAMAGED)
        pairs[block_id] = data[p + 12:p + 8 + length]
        p += 8 + length
    return pairs


def first_cert(value):
    """Read the first certificate of the first signer from a v2 block value."""
    try:
        signers = value[4:4 + struct.unpack_from("<I", value, 0)[0]]
        signer = signers[4:4 + struct.unpack_from("<I", signers, 0)[0]]
        signed_len = struct.unpack_from("<I", signer, 0)[0]
        signed = signer[4:4 + signed_len]
        digests_len = struct.unpack_from("<I", signed, 0)[0]
        certs = signed[4 + digests_len:]
        cert_len = struct.unpack_from("<I", certs, 0)[0]
        cert_list = certs[4:4 + cert_len]
        return cert_list[4:4 + struct.unpack_from("<I", cert_list, 0)[0]]
    except struct.error:
        raise Refusal(DAMAGED)


def write_new(path, data):
    """Write to a partial file beside `path`, then rename it into place."""
    for old in path.parent.iterdir():
        if old.name.startswith("." + path.name + ".partial-"):
            old.unlink()
    tmp = path.with_name("." + path.name + ".partial-%d" % os.getpid())
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise


def cmd_sign(folder, src, dst):
    key, cert, spki = load_key(folder)
    src, dst = Path(src), Path(dst)
    if not src.is_file():
        raise Refusal("There is no file named %s. Check the path and run again." % src.name)
    if dst.resolve() == src.resolve():
        raise Refusal("The signed copy must be a new file, not the input file.")
    body, cd, count = assemble(read_entries(src.read_bytes()))
    block = v2_block(body, cd, count, key, cert, spki)
    signed = body + block + cd + eocd(count, len(cd), len(body) + len(block))
    write_new(dst, signed)
    print("Signed %s: %d bytes." % (dst.name, len(signed)))


def cmd_digest(path):
    data = Path(path).read_bytes()
    total, cd_off, end = end_record(data)
    pairs = signing_pairs(data, cd_off)
    if V2_BLOCK_ID in pairs:
        cert = first_cert(pairs[V2_BLOCK_ID])
        print("scheme: v2 (signature not verified)")
        print("certificate SHA-256: " + hashlib.sha256(cert).hexdigest())
        return 0
    if any(block in pairs for block in V3_BLOCK_IDS):
        print("scheme: v3 only (this tool does not read it)")
        return 1
    if any(is_old_signature(name) for _, name, _, _ in central_headers(data, total, cd_off, end)):
        print("scheme: v1 only (JAR signature files, not v2)")
        return 1
    print("scheme: none (the file has no signature)")
    return 1


def main(argv):
    parser = argparse.ArgumentParser(description="Sign an unsigned APK with APK Signature Scheme v2.")
    commands = parser.add_subparsers(dest="command", required=True)
    key_cmd = commands.add_parser("key", help="make the signing key once")
    key_cmd.add_argument("folder")
    key_cmd.add_argument("--encrypted", action="store_true", help="encrypt the private key at rest")
    sign = commands.add_parser("sign", help="write a signed, aligned copy")
    sign.add_argument("folder")
    sign.add_argument("src")
    sign.add_argument("dst")
    commands.add_parser("digest", help="print the scheme and certificate SHA-256").add_argument("apk")
    args = parser.parse_args(argv)
    try:
        if args.command == "key":
            old_mask = os.umask(0o077)
            try:
                make_key(Path(args.folder), encrypted=args.encrypted)
            finally:
                os.umask(old_mask)
            return 0
        if args.command == "sign":
            cmd_sign(Path(args.folder), args.src, args.dst)
            return 0
        return cmd_digest(args.apk)
    except Refusal as refusal:
        print(refusal, file=sys.stderr)
        return 2
    except OSError as error:
        print("Could not read or write a file: %s." % (error.strerror or error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
