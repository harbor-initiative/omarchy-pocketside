# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The signing tool (setup/sign.py) and the app's build (phone/build.sh with an app folder), with the official
verifier of the Android build-tools: the signed APK verifies and is aligned, the digest is the one the verifier
prints, a key is made once and kept private, an interrupted run leaves nothing broken, every malformed input is
refused with its reason, and any one changed byte of a signed APK makes it fail to verify.
Needs a JDK and the SDK; without them the test says so and stops."""
import io
import os
import shutil
import signal
import struct
import subprocess
import sys
import time
import warnings
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

REPO = HERE.parent
SIGN = REPO / "setup/sign.py"
BUILD = REPO / "phone/build.sh"
PHRASE = {
    "not zip": "not a complete zip archive",
    "cut": "cut short",
    "zip64": "zip64",
    "signed": "already has an APK signing block",
    "encrypted": "encrypted entries",
    "method": "unsupported compression method",
    "comment": "comment at its end",
    "duplicate": "two entries with the same name",
    "old": "old-style (v1) signature files",
    "damaged": "compressed data is damaged",
    "padding": "more padding than a zip entry can hold",
    "mismatch": "do not match",
    "key open": "can be read by other users",
    "same file": "must be a new file",
}


def sdk():
    p = Path(os.environ.get("ANDROID_SDK", ""))
    return p if (p / "build-tools" / "37.0.0" / "apksigner").exists() else None


if J.jdk_bin() is None:
    print("skipped: no JDK (JAVA_HOME names no JDK here)", flush=True)
    sys.exit(0)
if sdk() is None:
    print("skipped: no Android SDK (ANDROID_SDK names no SDK here)", flush=True)
    sys.exit(0)

BT = sdk() / "build-tools" / "37.0.0"
SCRATCH = J.scratch() / "sign"
WORK = SCRATCH / "work"
FAILED_CASES = []


def case(name, fn):
    """Runs one check; an exception is a failed check, and the others still run."""
    try:
        fn()
    except Exception as e:                       # noqa: BLE001 - reported as the check's failure
        L.check(name, False, repr(e)[:300])


def tool_env():
    env = dict(os.environ)
    env["PATH"] = str(J.jdk_bin()) + os.pathsep + env.get("PATH", "")
    env["JAVA_HOME"] = str(J.jdk_bin().parent)
    env["ANDROID_SDK"] = str(sdk())
    return env


def sh(args, env=None):
    return subprocess.run([str(a) for a in args], env=env or tool_env(), capture_output=True)


def run_sign(*args):
    return sh([sys.executable, "-I", SIGN, *args])


def make_key(folder):
    done = run_sign("key", folder)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.decode())
    return done


def sign_apk(folder, src, dst):
    done = run_sign("sign", folder, src, dst)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.decode())
    return Path(dst).read_bytes()


def digest_of(path):
    return sh([sys.executable, "-I", SIGN, "digest", path]).stdout


def apk_signer(path):
    return sh([BT / "apksigner", "verify", "--verbose", "--print-certs", "--min-sdk-version", "34", path])


def zipalign_check(path, *extra):
    return sh([BT / "zipalign", *extra, "-c", "-v", "4", path])


def entries_of(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return [(info.filename, z.read(info)) for info in z.infolist()]


def zip_of(entries, comment=b""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as z:
        for name, data in entries:
            z.writestr(name, data)
        z.comment = comment
    return buf.getvalue()


def end_fields(data):
    """(end record offset, entry count, central directory offset, central directory size)."""
    pos = data.rfind(b"PK\x05\x06")
    _, _, _, _, total, cd_size, cd_off, _ = struct.unpack_from("<IHHHHIIH", data, pos)
    return pos, total, cd_off, cd_size


def patch_central(data, change):
    """Apply change(buffer, central record offset, local header offset) to every entry."""
    buf = bytearray(data)
    _, total, p, _ = end_fields(bytes(buf))
    for _ in range(total):
        name_len, extra_len, comment_len = struct.unpack_from("<HHH", buf, p + 28)
        local = struct.unpack_from("<I", buf, p + 42)[0]
        change(buf, p, local)
        p += 46 + name_len + extra_len + comment_len
    return bytes(buf)


def set_flag_bit(bit):
    def change(buf, central, local):
        buf[central + 8] |= bit
        buf[local + 6] |= bit
    return change


def set_method(method):
    def change(buf, central, local):
        struct.pack_into("<H", buf, central + 10, method)
        struct.pack_into("<H", buf, local + 8, method)
    return change


def as_zip64(data):
    end, total, cd_off, cd_size = end_fields(data)
    record = struct.pack("<IQHHIIQQQQ", 0x06064B50, 44, 45, 45, 0, 0, total, total, cd_size, cd_off)
    locator = struct.pack("<IIQI", 0x07064B50, 0, end, 1)
    return data[:end] + record + locator + data[end:]


def inflate_cd_size(data):
    pos, _, _, cd_size = end_fields(data)
    buf = bytearray(data)
    struct.pack_into("<I", buf, pos + 12, cd_size + 10)
    return bytes(buf)


def duplicate_zip(data):
    entries = entries_of(data)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return zip_of(entries + [entries[0]])


def data_offset(data, info):
    name_len, extra_len = struct.unpack_from("<HH", data, info.header_offset + 26)
    return info.header_offset + 30 + name_len + extra_len


def flip_inside(data, name):
    buf = bytearray(data)
    info = zipfile.ZipFile(io.BytesIO(data)).getinfo(name)
    buf[data_offset(data, info) + 5] ^= 0x01
    return bytes(buf)


def layout(signed):
    """(signing block start, central directory offset, end record offset) of a signed APK."""
    eocd = signed.rfind(b"PK\x05\x06")
    cd_off = struct.unpack_from("<I", signed, eocd + 16)[0]
    block_size = struct.unpack_from("<Q", signed, cd_off - 24)[0]
    return cd_off - 8 - block_size, cd_off, eocd


def mutation_offsets(signed):
    block, cd_off, eocd = layout(signed)
    spots = set(range(0, len(signed), max(1, len(signed) // 200)))
    spots |= {0, 1, block, block + 8, block + 12, cd_off - 24, cd_off - 16, cd_off - 1,
              cd_off, cd_off + 16, cd_off + 42, eocd, eocd + 12, eocd + 16, eocd + 20, len(signed) - 1}
    return sorted(spots)


def region_of(offset, signed):
    block, cd_off, eocd = layout(signed)
    if offset < block:
        return "entries"
    if offset < cd_off:
        return "signing block"
    if offset < eocd:
        return "central directory"
    return "end record"


def set_usize(delta):
    def change(buf, central, local):
        struct.pack_into("<I", buf, central + 24, struct.unpack_from("<I", buf, central + 24)[0] + delta)
    return change


def set_offset_max(buf, central, local):
    struct.pack_into("<I", buf, central + 42, 0xFFFFFFFF)


WRAP = ("import resource, subprocess, sys\n"
        "p = subprocess.run(sys.argv[1:], capture_output=True, text=True)\n"
        "sys.stderr.write(p.stderr)\n"
        "print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)\n"
        "sys.exit(p.returncode)\n")


def max_rss_of(args):
    """Runs a command in a fresh process, so that the peak memory it reports is its own child's alone:
    returns (its exit code, its peak memory in KB, its error output)."""
    proc = subprocess.run([sys.executable, "-I", "-c", WRAP, *args], capture_output=True, text=True)
    return proc.returncode, int(proc.stdout.strip().splitlines()[-1]), proc.stderr


def big_zip(name, size, extra=b""):
    """A zip with one deflated entry of `size` zero bytes, and the extra field given."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo(name)
        info.extra = extra
        z.writestr(info, bytes(size), compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


VERIFY_JAVA = """\
import com.android.apksig.ApkVerifier;
import java.io.File;

public class VerifyMany {
    public static void main(String[] paths) {
        for (String path : paths) {
            String verdict;
            try {
                ApkVerifier.Result result = new ApkVerifier.Builder(new File(path))
                        .setMinCheckedPlatformVersion(34)
                        .build()
                        .verify();
                verdict = result.isVerified() ? "ok" : "fail";
            } catch (Throwable error) {
                verdict = "fail " + error.getClass().getSimpleName();
            }
            System.out.println(verdict + "\\t" + path);
        }
    }
}
"""

KILL_WRAPPER = """\
import os, runpy, signal, sys
calls = []
real_replace = os.replace
def replace(src, dst):
    calls.append(dst)
    if len(calls) == {kill_at}:
        os.kill(os.getpid(), signal.SIGKILL)
    return real_replace(src, dst)
os.replace = replace
sys.argv = {argv!r}
runpy.run_path({sign!r}, run_name="__main__")
"""


def verify_many(folder, paths):
    """One JVM runs the verifier library of apksigner on every file: the verdict of each, in order."""
    source = folder / "VerifyMany.java"
    source.write_text(VERIFY_JAVA)
    classes = folder / "classes"
    classes.mkdir()
    lib = str(BT / "lib" / "apksigner.jar")
    done = sh([J.jdk_bin() / "javac", "-nowarn", "-cp", lib, "-d", classes, source])
    if done.returncode != 0:
        raise RuntimeError(done.stderr.decode())
    done = sh([J.jdk_bin() / "java", "-Xmx700m", "-cp", os.pathsep.join([str(classes), lib]), "VerifyMany", *paths])
    if done.returncode != 0:
        raise RuntimeError(done.stderr.decode())
    return [line.split("\t", 1) for line in done.stdout.decode().splitlines()]


def run_killed(kill_at, args):
    """Runs sign.py and sends SIGKILL at its kill_at-th rename, as a power cut would."""
    code = KILL_WRAPPER.format(kill_at=kill_at, argv=["sign.py", *map(str, args)], sign=str(SIGN))
    done = sh([sys.executable, "-I", "-c", code])
    if done.returncode != -signal.SIGKILL:
        raise AssertionError("the run was not killed as planned: " + done.stderr.decode())


def listing(folder):
    return sorted(p.name for p in folder.iterdir())


def sample(name, text, mtime_base, reverse=False):
    """A tiny app: a manifest and one class. The files are written in a chosen order, with chosen times."""
    root = WORK / name
    files = {
        "app/AndroidManifest.xml": ('<?xml version="1.0" encoding="utf-8"?>\n'
                                    '<manifest xmlns:android="http://schemas.android.com/apk/res/android" '
                                    'package="example.sample" android:versionCode="1" android:versionName="0.0.0">\n'
                                    '    <uses-sdk android:minSdkVersion="34" android:targetSdkVersion="34"/>\n'
                                    '    <application android:label="Sample"/>\n</manifest>\n'),
        "app/src/example/sample/Main.java": ("package example.sample;\n\npublic final class Main {\n"
                                             "    private Main() { }\n\n"
                                             "    public static String text() { return \"%s\"; }\n}\n" % text),
    }
    order = sorted(files, reverse=reverse)
    for i, rel in enumerate(order):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(files[rel])
        os.utime(target, (mtime_base + i * 1000, mtime_base + 7))
    return root / "app"


def build_app(app, out, umask, env_extra):
    """The phone's build with this app: returns the unsigned APK it puts in the archive."""
    out.mkdir(parents=True, exist_ok=True)
    env = {**tool_env(), "TMPDIR": str(SCRATCH / "tmp"), **env_extra}
    done = subprocess.run(["bash", str(BUILD), "--root", str(REPO), "--out", str(out), "--app", str(app)],
                          env=env, capture_output=True, text=True, timeout=600,
                          preexec_fn=lambda: os.umask(umask))
    if done.returncode != 0:
        raise RuntimeError("build.sh failed: " + (done.stdout + done.stderr)[-1500:])
    z = out / f"pocketside-phone-{(REPO / 'phone/VERSION').read_text().strip()}.zip"
    with zipfile.ZipFile(z) as archive:
        return archive.read("app-unsigned.apk")


def main():
    shutil.rmtree(SCRATCH, ignore_errors=True)
    WORK.mkdir(parents=True)
    (SCRATCH / "tmp").mkdir()

    # two app folders with other names, times and umask: the same unsigned APK, as the build makes it
    a = sample("alpha-source", "Sample command line", 1_000_000_000, reverse=True)
    b = sample("beta-source-with-another-name", "Sample command line", 1_600_000_000)
    base = build_app(a, SCRATCH / "out-a", 0o077, {"TZ": "UTC", "LANG": "C", "LC_ALL": "C"})
    other = build_app(b, SCRATCH / "out-b", 0o022, {"TZ": "Asia/Kolkata", "LANG": "en_US.UTF-8"})
    L.check("the app is the same unsigned APK from two folders, times and umask", base == other,
            (len(base), len(other)))
    (WORK / "alpha.apk").write_bytes(base)

    v2_app = sample("v2-source", "Sample command line, version two", 1_000_000_000)
    v2 = build_app(v2_app, SCRATCH / "out-v2", 0o022, {})
    (WORK / "v2.apk").write_bytes(v2)

    key_a, key_b = WORK / "key-a", WORK / "key-b"
    make_key(key_a)
    make_key(key_b)
    signed_a = sign_apk(key_a, WORK / "alpha.apk", WORK / "signed-a.apk")
    sign_apk(key_b, WORK / "alpha.apk", WORK / "signed-b.apk")
    v2_signed = sign_apk(key_a, WORK / "v2.apk", WORK / "v2-signed.apk")

    # ---- TestSigning
    def official_verifier():
        done = apk_signer(WORK / "signed-a.apk")
        out = done.stdout.decode()
        L.check("the official verifier accepts the signed APK", done.returncode == 0 and "Verifies" in out,
                done.stderr.decode()[-200:])
        L.check("the official verifier checks the v2 scheme", "Verified using v2 scheme (APK Signature Scheme v2): true" in out)
    case("the official verifier accepts the signed APK", official_verifier)

    case("zipalign accepts the signed APK", lambda: L.check(
        "zipalign accepts the signed APK", zipalign_check(WORK / "signed-a.apk").returncode == 0))

    def digest_matches():
        ours = digest_of(WORK / "signed-a.apk").decode()
        L.check("the digest names scheme v2", "scheme: v2" in ours, ours[:120])
        ours_hex = [x.split(": ", 1)[1] for x in ours.splitlines() if x.startswith("certificate SHA-256")]
        official = [x.rsplit(": ", 1)[1] for x in apk_signer(WORK / "signed-a.apk").stdout.decode().splitlines()
                    if "certificate SHA-256 digest" in x]
        L.check("the digest is the certificate digest the official verifier prints", ours_hex == official and len(official) == 1,
                (ours_hex, official))
    case("the digest is the certificate digest the official verifier prints", digest_matches)

    case("another key gives another certificate digest", lambda: L.check(
        "another key gives another certificate digest", digest_of(WORK / "signed-a.apk") != digest_of(WORK / "signed-b.apk")))

    case("a second version with the same key has the same certificate digest", lambda: L.check(
        "a second version with the same key has the same certificate digest",
        digest_of(WORK / "signed-a.apk") == digest_of(WORK / "v2-signed.apk")
        and apk_signer(WORK / "v2-signed.apk").returncode == 0))

    def input_kept():
        before = (WORK / "alpha.apk").read_bytes()
        sign_apk(key_a, WORK / "alpha.apk", WORK / "signed-again.apk")
        L.check("the input is never changed", (WORK / "alpha.apk").read_bytes() == before)
    case("the input is never changed", input_kept)

    def no_key():
        empty = WORK / "no-key-here"
        empty.mkdir()
        done = run_sign("sign", empty, WORK / "alpha.apk", WORK / "never-nokey.apk")
        L.check("signing without a key is refused with code 2, and no file is made",
                done.returncode == 2 and b"no complete signing key" in done.stderr and not (WORK / "never-nokey.apk").exists(),
                done.stderr[-160:])
    case("signing without a key is refused", no_key)

    def key_once_private():
        folder = WORK / "key-once"
        first = make_key(folder)
        L.check("the key folder is owner-only", oct(folder.stat().st_mode & 0o777) == "0o700", oct(folder.stat().st_mode & 0o777))
        L.check("the key and the certificate are owner-only",
                oct((folder / "key.pem").stat().st_mode & 0o777) == "0o600"
                and oct((folder / "cert.pem").stat().st_mode & 0o777) == "0o600")
        L.check("making the key does not print the key", b"PRIVATE KEY" not in first.stdout + first.stderr)
        before = [(folder / n).read_bytes() for n in ("key.pem", "cert.pem")]
        second = make_key(folder)
        L.check("a key that is there is kept, and the tool says so",
                b"nothing was changed" in second.stdout and before == [(folder / n).read_bytes() for n in ("key.pem", "cert.pem")])
    case("a key is made once, kept, and private", key_once_private)

    def killed_key_first():
        folder = WORK / "key-killed-1"
        run_killed(1, ["key", folder])
        L.check("a run killed before the key is renamed leaves no key", not (folder / "key.pem").exists())
        make_key(folder)
        L.check("the next run makes a complete key", listing(folder) == ["cert.pem", "key.pem"], listing(folder))
        sign_apk(folder, WORK / "alpha.apk", WORK / "from-key-killed-1.apk")
    case("a key run killed before its key is renamed leaves nothing broken", killed_key_first)

    def killed_key_second():
        folder = WORK / "key-killed-2"
        run_killed(2, ["key", folder])
        L.check("a run killed before the certificate is renamed leaves a key and no certificate",
                (folder / "key.pem").exists() and not (folder / "cert.pem").exists())
        key_before = (folder / "key.pem").read_bytes()
        done = make_key(folder)
        L.check("the next run finishes the half-made key without a new one",
                b"half-made" in done.stdout and (folder / "key.pem").read_bytes() == key_before
                and listing(folder) == ["cert.pem", "key.pem"])
    case("a key run killed before its certificate is finished without a new key", killed_key_second)

    def cert_without_key():
        folder = WORK / "cert-only"
        folder.mkdir()
        (folder / "cert.pem").write_bytes((key_a / "cert.pem").read_bytes())
        done = run_sign("key", folder)
        L.check("a certificate without its key is refused", done.returncode == 2
                and b"has a certificate but no private key" in done.stderr, done.stderr[-160:])
    case("a certificate without its key is refused", cert_without_key)

    def interrupted_sign():
        target = WORK / "killed-signed.apk"
        run_killed(1, ["sign", key_a, WORK / "alpha.apk", target])
        L.check("an interrupted signing leaves no APK under the target name", not target.exists())
        L.check("an interrupted signing leaves only its own partial file",
                [p for p in WORK.iterdir() if p.name.startswith(".killed-signed.apk.partial-")] != [])
        sign_apk(key_a, WORK / "alpha.apk", target)
        L.check("the next signing removes the partial file and the APK verifies",
                [p for p in WORK.iterdir() if p.name.startswith(".killed-signed.apk.partial-")] == []
                and apk_signer(target).returncode == 0)
    case("an interrupted signing leaves no broken file", interrupted_sign)

    def unsigned_digest():
        done = sh([sys.executable, "-I", SIGN, "digest", WORK / "alpha.apk"])
        L.check("the digest of an unsigned APK reports no scheme, with code 1",
                done.returncode == 1 and b"scheme: none" in done.stdout, (done.returncode, done.stdout[:80]))
    case("the digest of an unsigned APK reports no scheme", unsigned_digest)

    def digest_not_zip():
        text = WORK / "digest-text.apk"
        text.write_text("not a zip")
        done = run_sign("digest", text)
        L.check("the digest of a text file is refused with code 2",
                done.returncode == 2 and PHRASE["not zip"].encode() in done.stderr, done.stderr[-160:])
    case("the digest of a text file is refused", digest_not_zip)

    def refusals():
        cases = {
            "text file": (b"just some text, not an archive\n", PHRASE["not zip"]),
            "cut in half": (base[:len(base) // 2], PHRASE["not zip"]),
            "last bytes missing": (base[:-5], PHRASE["cut"]),
            "end record points past the data": (inflate_cd_size(base), PHRASE["cut"]),
            "zip64": (as_zip64(base), PHRASE["zip64"]),
            "already signed": (signed_a, PHRASE["signed"]),
            "encrypted entry": (patch_central(base, set_flag_bit(0x01)), PHRASE["encrypted"]),
            "unsupported compression": (patch_central(base, set_method(12)), PHRASE["method"]),
            "comment at the end": (zip_of(entries_of(base), comment=b"a note"), PHRASE["comment"]),
            "duplicate names": (duplicate_zip(base), PHRASE["duplicate"]),
            "old JAR signature": (zip_of(entries_of(base) + [("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\r\n")]),
                                  PHRASE["old"]),
            "damaged data": (flip_inside(base, "classes.dex"), PHRASE["damaged"]),
        }
        for label, (data, phrase) in cases.items():
            bad = WORK / ("refused-%s.apk" % label.replace(" ", "-"))
            bad.write_bytes(data)
            target = WORK / ("never-%s.apk" % label.replace(" ", "-"))
            done = run_sign("sign", key_a, bad, target)
            L.check(f"a {label} is refused with its reason and code 2",
                    done.returncode == 2 and phrase.encode() in done.stderr and not target.exists()
                    and bad.read_bytes() == data, (done.returncode, done.stderr[-160:]))
    case("malformed inputs are refused with their reasons", refusals)

    def more_refusals():
        """Each check changes one thing the tool reads, and must be refused with its reason."""
        cases = {
            "encrypted bit 0x40 alone": (patch_central(base, set_flag_bit(0x40)), PHRASE["encrypted"]),
            "size of the central record wrong": (patch_central(base, set_usize(1)), "is damaged"),
            "offset of a local header that claims zip64": (patch_central(base, set_offset_max), PHRASE["zip64"]),
        }
        for label, (data, phrase) in cases.items():
            bad = WORK / ("more-%s.apk" % label.replace(" ", "-"))
            bad.write_bytes(data)
            target = WORK / ("never-more-%s.apk" % label.replace(" ", "-"))
            done = run_sign("sign", key_a, bad, target)
            L.check(f"a {label} is refused with its reason and code 2",
                    done.returncode == 2 and phrase.encode() in done.stderr and not target.exists(),
                    (done.returncode, done.stderr[-160:]))

        # a key and a certificate from two pairs: refused, and the key folder is not changed
        pair_b = SCRATCH / "pair-b"
        make_key(pair_b)
        mixed = SCRATCH / "mixed"
        shutil.rmtree(mixed, ignore_errors=True)
        mixed.mkdir()
        shutil.copy(key_a / "key.pem", mixed / "key.pem")
        shutil.copy(pair_b / "cert.pem", mixed / "cert.pem")
        done = run_sign("sign", mixed, WORK / "alpha.apk", WORK / "mixed-out.apk")
        L.check("a key and a certificate that do not match are refused, with code 2 and no APK",
                done.returncode == 2 and PHRASE["mismatch"].encode() in done.stderr and not (WORK / "mixed-out.apk").exists(),
                (done.returncode, done.stderr[-160:]))

        # the input is never the output
        same = WORK / "same.apk"
        same.write_bytes(base)
        done = run_sign("sign", key_a, same, same)
        L.check("signing a file onto itself is refused with code 2, and the file is unchanged",
                done.returncode == 2 and PHRASE["same file"].encode() in done.stderr and same.read_bytes() == base,
                (done.returncode, done.stderr[-160:]))

        # the key is readable by its owner only, whatever the umask of the shell
        key_wide = SCRATCH / "key-wide"
        shutil.rmtree(key_wide, ignore_errors=True)
        key_wide.mkdir()
        proc = subprocess.run([sys.executable, "-I", str(SIGN), "key", str(key_wide)], capture_output=True,
                              preexec_fn=lambda: os.umask(0o022), env=tool_env())
        mode_key = (key_wide / "key.pem").stat().st_mode & 0o777
        mode_cert = (key_wide / "cert.pem").stat().st_mode & 0o777
        L.check("a key made under umask 022 is still owner-only, and so is the certificate",
                proc.returncode == 0 and mode_key == 0o600 and mode_cert & 0o077 == 0, (oct(mode_key), oct(mode_cert)))
        os.chmod(key_wide / "key.pem", 0o644)
        done = run_sign("sign", key_wide, WORK / "alpha.apk", WORK / "key-open-out.apk")
        L.check("a key that other users can read is refused with code 2, and no APK is made",
                done.returncode == 2 and PHRASE["key open"].encode() in done.stderr and not (WORK / "key-open-out.apk").exists(),
                (done.returncode, done.stderr[-160:]))

        # the certificate lasts a long time: about thirty years, not a day
        end = subprocess.run(["openssl", "x509", "-enddate", "-noout", "-in", str(key_a / "cert.pem")],
                             capture_output=True, text=True).stdout.strip().split("=", 1)[-1]
        import datetime
        until = datetime.datetime.strptime(end, "%b %d %H:%M:%S %Y %Z")
        years = (until - datetime.datetime.utcnow()).days / 365.25
        L.check(f"the certificate is valid for about thirty years (here {years:.1f})", 25 <= years <= 35, years)

        # the digest says it does not verify the signature
        ours = subprocess.run([sys.executable, "-I", str(SIGN), "digest", str(WORK / "signed-a.apk")],
                              capture_output=True, text=True).stdout
        L.check("the digest says that the signature is not verified", "signature not verified" in ours, ours[:120])

        # a zip with a long extra field: refused with its reason, never a traceback, and never signed short of room
        extra = b"\xfe\xca" + struct.pack("<H", 65530 - 4) + b"x" * (65530 - 4)
        long_extra = big_zip("lib/arm64-v8a/libshort.so", 4096, extra=extra)
        long_bad = WORK / "long-extra.apk"
        long_bad.write_bytes(long_extra)
        done = run_sign("sign", key_a, long_bad, WORK / "long-extra-out.apk")
        L.check("an entry whose padding would not fit the zip's extra field is refused with code 2 and its reason, not a traceback",
                b"Traceback" not in done.stderr and done.returncode == 2 and PHRASE["padding"].encode() in done.stderr
                and not (WORK / "long-extra-out.apk").exists(), (done.returncode, done.stderr[-160:]))
        # a deflated entry that expands far past its size: refused, and the tool stays small
        bomb = big_zip("classes.dex", 200 * 1024 * 1024)
        end_at = zipfile.ZipFile(io.BytesIO(bomb)).getinfo("classes.dex")
        bomb = patch_central(bomb, set_usize(10 - end_at.file_size))
        bomb_path = WORK / "bomb.apk"
        bomb_path.write_bytes(bomb)
        code, rss_kb, err = max_rss_of([sys.executable, "-I", str(SIGN), "sign", str(key_a), str(bomb_path),
                                        str(WORK / "bomb-out.apk")])
        L.check("a deflated entry that expands far past its size is refused, and the tool stays under 150 MB",
                code == 2 and PHRASE["damaged"] in err and rss_kb < 150 * 1024, (code, rss_kb, err[-120:]))
    case("the signing tool refuses what it cannot check, and says why", more_refusals)

    def deflated():
        native = bytes(range(256)) * 40
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, data in entries_of(base):
                z.writestr(name, data)
            z.writestr("lib/arm64-v8a/libdemo.so", native)
        (WORK / "deflated.apk").write_bytes(buf.getvalue())
        signed = sign_apk(key_a, WORK / "deflated.apk", WORK / "deflated-signed.apk")
        with zipfile.ZipFile(io.BytesIO(signed)) as z:
            infos = {info.filename: info for info in z.infolist()}
        L.check("the resources and the native library are stored, not deflated",
                all(infos[n].compress_type == zipfile.ZIP_STORED for n in ("resources.arsc", "lib/arm64-v8a/libdemo.so")))
        L.check("a native library starts on a 16 KB boundary",
                data_offset(signed, infos["lib/arm64-v8a/libdemo.so"]) % 16384 == 0)
        L.check("every stored entry starts on a 4-byte boundary",
                all(data_offset(signed, i) % 4 == 0 for i in infos.values() if i.compress_type == zipfile.ZIP_STORED))
        done = zipalign_check(WORK / "deflated-signed.apk", "-P", "16")
        L.check("zipalign with 16 KB pages accepts it", done.returncode == 0, done.stdout[-200:])
        L.check("the official verifier accepts it", apk_signer(WORK / "deflated-signed.apk").returncode == 0)
    case("deflated inputs become stored and aligned", deflated)

    # ---- TestOneChangedByte
    def one_byte():
        offsets = mutation_offsets(signed_a)
        L.check("there are at least 200 places to change in a signed APK", len(offsets) >= 200, len(offsets))
        mutants = WORK / "mutants"
        mutants.mkdir()
        control = mutants / "control.apk"
        control.write_bytes(signed_a)
        paths = []
        for k, offset in enumerate(offsets):
            buf = bytearray(signed_a)
            buf[offset] ^= 0x01
            path = mutants / ("%03d.apk" % k)
            path.write_bytes(buf)
            paths.append(path)
        rows = verify_many(mutants, [control, *paths])
        verdicts = {path: verdict for verdict, path in rows}
        L.check("the untouched file verifies", verdicts.get(str(control)) == "ok", verdicts.get(str(control)))
        passed = [offsets[k] for k, path in enumerate(paths) if verdicts.get(str(path)) == "ok"]
        L.check("no one changed byte of the signed APK still verifies", not passed,
                sorted({region_of(o, signed_a) for o in passed}))
        for k in (0, len(paths) // 2, len(paths) - 1):
            L.check(f"the official verifier refuses the file with byte {offsets[k]} changed",
                    apk_signer(paths[k]).returncode != 0)
    case("one changed byte of a signed APK fails verification", one_byte)


started = time.monotonic()
try:
    main()
finally:
    shutil.rmtree(SCRATCH, ignore_errors=True)
print(f"time {time.monotonic() - started:.0f} s", flush=True)
L.finish()
