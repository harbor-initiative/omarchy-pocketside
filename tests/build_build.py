# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's build (phone/build.sh), with the real tools: the same sources give the same archive from two folders
with other names, times and umask; a changed source gives other bytes; no private text is in the archive; no stub and
no option class is in the bridge's dex; the hidden members of the core are the ones in tests/_java/hidden-core.txt;
a JDK or an SDK tool that is not the checked one is refused. Skipped, and said so, without a JDK or an SDK."""
import hashlib
import importlib.util
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

REPO = HERE.parent
BUILD = REPO / "phone/build.sh"
VERSION = (REPO / "phone/VERSION").read_text().strip()
ARCHIVE = f"pocketside-phone-{VERSION}.zip"


def sdk():
    p = Path(os.environ.get("ANDROID_SDK", ""))
    return p if (p / "build-tools").is_dir() and (p / "platforms").is_dir() else None


J.skip_without_jdk()                              # and takes the heavy lock: this runs javac and d8
if sdk() is None:
    print("skipped: no Android SDK (ANDROID_SDK names no SDK here)", flush=True)
    sys.exit(0)

SCRATCH = J.scratch() / "build"
TMP = SCRATCH / "tmp"


def env(**extra):
    base = {**os.environ, "TMPDIR": str(TMP)}
    base.update(extra)
    return base


def tree(name):
    """A copy of the parts the build reads, in a folder with the given name."""
    root = SCRATCH / name / f"tree-{name}"
    shutil.rmtree(root.parent, ignore_errors=True)
    root.mkdir(parents=True)
    top = REPO / "phone"
    shutil.copytree(top, root / "phone", ignore=lambda d, names: [n for n in names if n in ("app", "build")]
                    if Path(d) == top else [])
    shutil.copytree(REPO / "options", root / "options", ignore=shutil.ignore_patterns("*.qml"))
    # the template, under a name of its own: built and archived like a real option (its folder is not an example)
    shutil.copytree(REPO / "options" / "_template", root / "options" / "tmplx", ignore=shutil.ignore_patterns("*.qml"))
    shutil.copy(REPO / "LICENSE", root / "LICENSE")
    shutil.copy(REPO / "manifest.json", root / "manifest.json")
    return root


def build(root, out, umask=None, check=True):
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    p = subprocess.run(["bash", str(BUILD), "--root", str(root), "--out", str(out)], capture_output=True, text=True,
                       env=env(JAVA_HOME=str(J.jdk_bin().parent), ANDROID_SDK=str(sdk())),
                       preexec_fn=(lambda: os.umask(umask)) if umask is not None else None, timeout=600)
    took = time.monotonic() - started
    if check and p.returncode != 0:
        L.check("the phone's build works", False, (p.stdout + p.stderr)[-400:].strip())
        L.finish()                                # nothing after this can be checked without the build
    return p, took


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(archive, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    return folder


def dex_classes(dex):
    out = subprocess.run([sdk() / "build-tools" / "37.0.0" / "dexdump", "-f", str(dex)], capture_output=True, text=True)
    names = set()
    for line in out.stdout.splitlines():
        if "Class descriptor" in line and "'" in line:
            names.add(line.split("'")[1])
    return names


def stub_descriptors():
    """The class names the stand-ins declare, as dex descriptors."""
    out = set()
    for f in (REPO / "phone/stubs").rglob("*.java"):
        rel = f.relative_to(REPO / "phone/stubs").with_suffix("")
        out.add("L" + "/".join(rel.parts) + ";")
        text = f.read_text()
        for inner in re.findall(r"(?:abstract\s+)?(?:class|interface)\s+(\w+)", text):
            if inner != rel.name:
                out.add("L" + "/".join(rel.parts[:-1] + (rel.name,)) + "$" + inner + ";")
    return out


def hidden_lines(dex, src):
    out = subprocess.run([sys.executable, "-I", str(HERE / "_java/hidden.py"), "--jar",
                          str(sdk() / "platforms/android-37.0/android.jar"), "--dex", str(dex), "--src", str(src)],
                         capture_output=True, text=True, timeout=600)
    if out.returncode != 0:
        raise RuntimeError("hidden.py failed: " + out.stderr[-800:])
    return [x.split("  ")[0] for x in out.stdout.splitlines() if x[:2] in ("C ", "F ", "K ", "M ")]


def expected_hidden():
    return [x for x in (HERE / "_java/hidden-core.txt").read_text().splitlines()
            if x and not x.startswith("#")]


def pack_names():
    """pack.py refuses an entry name that is not a plain path: a backslash, a leading ./, a ./ in the middle, the
    empty name, a path that goes up, an absolute path, or a name that is not ASCII. A plain name is taken."""
    spec = importlib.util.spec_from_file_location("pk_pack", REPO / "phone" / "pack.py")
    pack = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pack)
    bad = ["a\\b.txt", "./x.txt", "d/./x.txt", "", "../up.txt", "/abs.txt", "caf\u00e9.txt"]
    refused = []
    for name in bad:
        try:
            pack.add_file({}, name, b"")
            refused.append(False)
        except pack.Refusal:
            refused.append(True)
    L.check("pack.py refuses a backslash, a leading ./, a ./ inside, an empty name, a way up, an absolute name and non-ASCII",
            all(refused), [n for n, r in zip(bad, refused) if not r])
    files = {}
    pack.add_file(files, "lib/a.txt", b"x")
    L.check("pack.py takes a plain name", files == {"lib/a.txt": b"x"}, files)


def readme_states_later():
    """The README says that the release file names the published archive, and that the archive has the app made
    from phone/app."""
    text = " ".join((REPO / "phone" / "README.md").read_text(encoding="utf-8").split())   # one line of words
    L.check("the README says the release file names the published archive, and the archive has the app",
            "The release file `release.json` in this folder names the published archive" in text
            and "`app-unsigned.apk`" in text and "app is not" not in text.lower(), "")


def main():
    shutil.rmtree(SCRATCH, ignore_errors=True)
    TMP.mkdir(parents=True)

    # two folders with other names, other times, another umask: the same archive
    a = tree("pk-a")
    _, took_a = build(a, SCRATCH / "out-a")
    b = tree("pk-other-name")
    for p in b.rglob("*"):
        os.utime(p, (946684800, 946684800))           # a fixed time in the past: the copies differ in time
    _, took_b = build(b, SCRATCH / "out-b", umask=0o077)
    za, zb = SCRATCH / "out-a" / ARCHIVE, SCRATCH / "out-b" / ARCHIVE
    L.check("the archive is made from the sources", za.exists() and zb.exists(), str(za))
    L.check("the same sources in another folder, time and umask give the same bytes", sha(za) == sha(zb), (sha(za)[:12], sha(zb)[:12]))
    L.check(f"the build takes less than five minutes (here {took_a:.0f} s and {took_b:.0f} s)", max(took_a, took_b) < 300)

    # a changed source gives other bytes
    c = tree("pk-changed")
    bridge = c / "phone/bridge/Bridge.java"
    text = bridge.read_text()
    assert text.count('"stopped on request"') == 1
    bridge.write_text(text.replace('"stopped on request"', '"stopped by request"'))
    build(c, SCRATCH / "out-c")
    L.check("a changed source gives other bytes", sha(SCRATCH / "out-c" / ARCHIVE) != sha(za))

    # the archive holds the four files, the sums and nothing private
    with zipfile.ZipFile(za) as z:
        names = sorted(z.namelist())
        blob = b"".join(z.read(n) for n in names)
    options_in_tree = sorted(d.name for d in (a / "options").iterdir()
                             if d.is_dir() and not d.name.startswith("_") and (d / "phone").is_dir()
                             and any((d / "phone").rglob("*.java")))
    expected_names = sorted(["LICENSE", "SHA256SUMS", "bridge.dex",
                             *(f"option-{n}.dex" for n in options_in_tree)])
    L.check("the archive holds bridge.dex, one dex for each real option folder, LICENSE and SHA256SUMS",
            names == expected_names and "option-tmplx.dex" in names, (names, expected_names))
    L.check("the example folder (its name begins with _) is in no archive", "option-template.dex" not in names, names)
    sums = dict((line.split()[1], line.split()[0]) for line in zipfile.ZipFile(za).read("SHA256SUMS").decode().splitlines())
    L.check("SHA256SUMS lists each file in the archive with its hash",
            all(hashlib.sha256(zipfile.ZipFile(za).read(n)).hexdigest() == sums.get(n) for n in names if n != "SHA256SUMS"))
    private = [os.environ.get("USER", ""), os.path.expanduser("~"), "/home/", str(SCRATCH), str(REPO), "pk-a",
               "pk-other-name", socket.gethostname(), "/Work/"]
    leaks = [p for p in private if p and p.encode() in blob]
    L.check("no private name, path, folder or host is in the archive", not leaks, leaks)

    # the stand-ins and the option classes stay out of the core
    extracted = extract(za, SCRATCH / "unpacked")
    core = dex_classes(extracted / "bridge.dex")
    stand_ins = stub_descriptors()
    clash = sorted(core & stand_ins)
    L.check("no stub class is in bridge.dex", not clash, clash[:5])
    L.check("no option class is in bridge.dex", not any(x.startswith("LOption_") for x in core), sorted(core)[:3])
    option = dex_classes(extracted / "option-tmplx.dex")
    L.check("the option dex holds only its own class", option == {"LOption_template;"}, sorted(option))
    L.check("the option dex holds no class of the core or the stand-ins", not (option & (core | stand_ins)))

    # the members that the core reaches and android.jar does not have: the pinned list
    got = hidden_lines(extracted / "bridge.dex", c / "phone/bridge")
    want = expected_hidden()
    L.check("the hidden members of the core are the ones in tests/_java/hidden-core.txt", got == want,
            [x for x in got if x not in want] + ["missing: " + x for x in want if x not in got])

    # a JDK and an SDK tool that are not the checked ones are refused before anything is built
    fake_jdk = SCRATCH / "fake-jdk"
    (fake_jdk / "bin").mkdir(parents=True)
    for tool in ("javac", "java", "jar"):
        p = fake_jdk / "bin" / tool
        p.write_text('#!/bin/sh\necho \'openjdk version "17.0.1" 2021-10-19\' >&2\necho \'OpenJDK Runtime Environment (build 17.0.1)\' >&2\n')
        p.chmod(0o755)
    refused = subprocess.run(["bash", str(BUILD), "--root", str(a), "--out", str(SCRATCH / "out-refused")],
                             capture_output=True, text=True, env=env(JAVA_HOME=str(fake_jdk), ANDROID_SDK=str(sdk())))
    L.check("a JDK that is not the checked one is refused with code 3", refused.returncode == 3 and "JAVA_HOME" in refused.stderr,
            (refused.returncode, refused.stderr[-200:]))

    fake_sdk = SCRATCH / "fake-sdk"                       # the real tools by link, and one that is not the checked aapt2
    bt = fake_sdk / "build-tools/37.0.0"
    bt.mkdir(parents=True)
    for f in (sdk() / "build-tools/37.0.0").iterdir():
        if f.name != "aapt2":
            (bt / f.name).symlink_to(f)
    (bt / "aapt2").write_text("#!/bin/sh\nexit 0\n")
    (bt / "aapt2").chmod(0o755)
    (fake_sdk / "platforms").symlink_to(sdk() / "platforms")
    refused = subprocess.run(["bash", str(BUILD), "--root", str(a), "--out", str(SCRATCH / "out-refused")],
                             capture_output=True, text=True, env=env(JAVA_HOME=str(J.jdk_bin().parent), ANDROID_SDK=str(fake_sdk)))
    L.check("an SDK tool that is not the checked one is refused with code 3",
            refused.returncode == 3 and "aapt2" in refused.stderr, (refused.returncode, refused.stderr[-200:]))

    build_text = BUILD.read_text()
    L.check("the build runs d8 with a heap of 700 MB and one thread",
            "-JXmx700m" in build_text and "--thread-count 1" in build_text)


try:
    main()
finally:
    shutil.rmtree(SCRATCH, ignore_errors=True)
pack_names()
readme_states_later()
L.finish()
