# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""phone/build.sh refuses what it cannot check: a tool whose hash is not in phone/versions, or that is not the file the
hash names; a d8 that writes more than one dex file for the bridge; an app that uses a class android.jar does not have
(javac of the app is the core's); and an option copy into the archive that fails, which stops the build before the zip."""
import os
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()
import _buildlib as B  # noqa: E402

if B.sdk() is None:
    print("skipped: no Android SDK (ANDROID_SDK names no SDK here)", flush=True)
    sys.exit(0)


def hash_refused():
    """The tree's own phone/build.sh reads the tree's phone/versions: a missing line and a wrong hash both stop it."""
    root = B.tree("pk-hash")
    versions = root / "phone" / "versions"
    original = versions.read_text()
    versions.write_text("".join(x for x in original.splitlines(True) if not x.startswith("sha256-aapt2:")))
    p = B.run_build(root, B.SCRATCH / "out-hash", check=False)
    L.check("a tool whose hash is not in phone/versions stops the build with code 3, and the message says why",
            p.returncode == 3 and "aapt2" in p.stderr and "not checked" in p.stderr, (p.returncode, p.stderr[-200:]))
    versions.write_text("".join("sha256-aapt2: " + "0" * 64 + "\n" if x.startswith("sha256-aapt2:") else x
                                for x in original.splitlines(True)))
    p = B.run_build(root, B.SCRATCH / "out-hash2", check=False)
    L.check("a tool whose hash does not match the one in phone/versions stops the build with code 3",
            p.returncode == 3 and "is not the file this build was checked with" in p.stderr, (p.returncode, p.stderr[-200:]))


def farm_sdk(name, only=None):
    """An SDK whose d8 also writes a second dex file: everything else is a link to the real SDK. With only, the second
    file is written for the d8 calls whose output folder matches that case pattern, and for no other."""
    real = B.sdk()
    farm = B.SCRATCH / name / "sdk"                   # its own folder: never the folder of a tree
    shutil.rmtree(farm.parent, ignore_errors=True)
    farm.mkdir(parents=True)
    for item in real.iterdir():
        (farm / item.name).symlink_to(item)
    (farm / "build-tools").unlink()
    (farm / "build-tools").mkdir()
    bt = real / "build-tools" / build_tools_version()
    (farm / "build-tools" / bt.name).mkdir()
    for item in bt.iterdir():
        if item.name != "d8":
            (farm / "build-tools" / bt.name / item.name).symlink_to(item)
    wrapper = farm / "build-tools" / bt.name / "d8"
    guard = ('[ -n "$out" ] && : > "$out/classes2.dex"\n' if only is None
             else f'case "$out" in {only}) : > "$out/classes2.dex" ;; esac\n')
    wrapper.write_text(
        "#!/bin/sh\n"
        f'"{bt / "d8"}" "$@" || exit $?\n'
        'out=""; prev=""\n'
        'for a in "$@"; do [ "$prev" = "--output" ] && out=$a; prev=$a; done\n'
        + guard
        + "exit 0\n")
    wrapper.chmod(0o755)
    return farm


def build_tools_version():
    """The build-tools version that phone/versions names."""
    for line in (B.REPO / "phone" / "versions").read_text().splitlines():
        if line.startswith("build-tools: "):
            return line.split(": ", 1)[1].strip()
    raise RuntimeError("phone/versions names no build-tools")


def second_dex_refused():
    root = B.tree("pk-dex")
    p = B.run_build(root, B.SCRATCH / "out-dex", sdk_dir=farm_sdk("farm-dex"), check=False)
    L.check("a d8 that writes a second dex file for the bridge stops the build, and the message says so",
            p.returncode != 0 and "more than one dex file" in p.stderr and not any((B.SCRATCH / "out-dex").glob("*.zip")),
            (p.returncode, p.stderr[-240:]))


def app_with_other_classes_refused():
    app = B.SCRATCH / "apps" / "bad" / "app"          # not under the tree's own folder: tree() clears that
    shutil.rmtree(app.parent, ignore_errors=True)
    (app / "src" / "io" / "github" / "harbor_initiative" / "pocketside").mkdir(parents=True)
    (app / "AndroidManifest.xml").write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="io.github.harbor_initiative.pocketside"'
        ' android:versionCode="1" android:versionName="0.0">\n'
        '  <application android:label="test" />\n</manifest>\n')
    (app / "src" / "io" / "github" / "harbor_initiative" / "pocketside" / "Main.java").write_text(
        "package io.github.harbor_initiative.pocketside;\n"
        "import java.net.http.HttpClient;\n"
        "final class Main { HttpClient client; }\n")
    root = B.tree("pk-app-bad", app=app)
    p = B.run_build(root, B.SCRATCH / "out-app-bad", check=False)
    L.check("an app that uses a class android.jar does not have stops the build (the core's javac line)",
            p.returncode != 0 and "does not exist" in p.stderr, (p.returncode, p.stderr[-240:]))


def copy_refused():
    """The option copy into the archive folder (build.sh: cp into pkg/) is not allowed to fail: a cp that fails there
    stops the build, and no archive is made. Only the option copies into pkg/ fail; the bridge's copy before them and
    every other copy are the real cp."""
    root = B.tree("pk-copy")
    real = shutil.which("cp")
    shim = B.SCRATCH / "shim-copy"
    shim.mkdir(parents=True)
    (shim / "cp").write_text(
        "#!/bin/sh\n"
        'for a in "$@"; do last=$a; done\n'
        'case "$1" in */option-*.dex) case "$last" in */pkg/) echo "cp: refused by the test" >&2; exit 1 ;; esac ;; esac\n'
        f'exec "{real}" "$@"\n')
    (shim / "cp").chmod(0o755)
    out = B.SCRATCH / "out-copy"
    p = B.run_build(root, out, path=f"{shim}:{os.environ.get('PATH', '')}", check=False)
    L.check("an option copy into the archive that fails stops the build, and no archive is made",
            p.returncode != 0 and "refused by the test" in p.stderr and not any(out.glob("*.zip")),
            (p.returncode, p.stderr[-240:]))


def option_second_dex_refused():
    """An option whose d8 writes a second dex file stops the build: a phone loads only the first file of a dex."""
    root = B.tree("pk-odex")
    out = B.SCRATCH / "out-odex"
    p = B.run_build(root, out, sdk_dir=farm_sdk("farm-odex", only="*/option-*/dex"), check=False)
    L.check("an option whose d8 writes a second dex file stops the build, and the message names the option",
            p.returncode != 0 and "more than one dex file for the option" in p.stderr and not any(out.glob("*.zip")),
            (p.returncode, p.stderr[-240:]))


def underscore_options_left_out():
    """A folder of an option whose name begins with _ is an example: it is never compiled and never in an archive. Its
    file here does not compile, so a build that did compile it would stop."""
    root = B.tree("pk-under")
    bad = root / "options" / "_sample" / "phone"
    bad.mkdir(parents=True)
    (bad / "Option_sample.java").write_text("this is not java\n")
    out = B.SCRATCH / "out-under"
    p = B.run_build(root, out, check=False)
    zips = list(out.glob("*.zip"))
    names = zipfile.ZipFile(zips[0]).namelist() if zips else []
    L.check("an example folder of an option (its name begins with _) is left out: the build passes and the archive has none of it",
            p.returncode == 0 and bool(names) and not any("sample" in n for n in names), (p.returncode, p.stderr[-200:], names))


def main():
    shutil.rmtree(B.SCRATCH, ignore_errors=True)
    B.TMP.mkdir(parents=True)
    try:
        hash_refused()
        second_dex_refused()
        option_second_dex_refused()
        copy_refused()
        underscore_options_left_out()
        app_with_other_classes_refused()
    finally:
        shutil.rmtree(B.SCRATCH, ignore_errors=True)


main()
L.finish()
