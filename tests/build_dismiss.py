#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The build looks for the keyguard dismissal in every dex it builds and allows it in option-lock.dex only."""
import shutil
import sys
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


def tree(name, app=None):
    """A build tree with only the template option, so another option folder cannot decide the build."""
    root = B.tree(name, app=app)
    for d in (root / "options").iterdir():
        if d.name not in ("_template", "tmplx"):
            shutil.rmtree(d)
    return root


def main():
    shutil.rmtree(B.SCRATCH, ignore_errors=True)
    B.TMP.mkdir(parents=True)
    try:
        root = tree("pk-dismiss-bridge")
        (root / "phone/bridge/Planted.java").write_text(
            "final class Planted { static String name() { return \"dismiss-keyguard\"; } }\n")
        out = B.SCRATCH / "out-dismiss-bridge"
        p = B.run_build(root, out, check=False)
        L.check("a dismiss-keyguard word planted in bridge.dex stops the build, and no archive is made",
                p.returncode != 0 and "bridge.dex names the keyguard dismissal" in p.stderr and not any(out.glob("*.zip")),
                (p.returncode, p.stderr[-240:]))

        root = tree("pk-dismiss-opt")
        opt = root / "options/tmplx/phone/Option_template.java"
        opt.write_text(opt.read_text().replace("public void stop() {",
            "static String planted() { return \"dismissKeyguard\"; }\n\n    public void stop() {"), encoding="utf-8")
        out = B.SCRATCH / "out-dismiss-opt"
        p = B.run_build(root, out, check=False)
        L.check("a dismissKeyguard word planted in another option's dex stops the build, and no archive is made",
                p.returncode != 0 and "option-tmplx.dex names the keyguard dismissal" in p.stderr
                and not any(out.glob("*.zip")), (p.returncode, p.stderr[-240:]))

        root = tree("pk-dismiss-lock")
        lock = root / "options/lock/phone"
        lock.mkdir(parents=True)
        (lock / "Option_lock.java").write_text(
            "public class Option_lock { static String ask() { return \"dismissKeyguard\"; } }\n")
        out = B.SCRATCH / "out-dismiss-lock"
        p = B.run_build(root, out, check=False)
        L.check("the same call in option-lock.dex is allowed, and the archive holds it",
                p.returncode == 0 and "option-lock.dex" in p.stdout, (p.returncode, (p.stdout + p.stderr)[-240:]))

        app = B.SCRATCH / "apps" / "dismiss" / "app"
        shutil.rmtree(app.parent, ignore_errors=True)
        (app / "src" / "io" / "github" / "harbor_initiative" / "pocketside").mkdir(parents=True)
        (app / "AndroidManifest.xml").write_text(
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android"'
            ' package="io.github.harbor_initiative.pocketside" android:versionCode="1" android:versionName="0.0">\n'
            '  <application android:label="test" />\n</manifest>\n')
        (app / "src" / "io" / "github" / "harbor_initiative" / "pocketside" / "Main.java").write_text(
            "package io.github.harbor_initiative.pocketside;\n"
            "final class Main { static String ask() { return \"dismissKeyguard\"; } }\n")
        root = tree("pk-dismiss-app", app=app)
        out = B.SCRATCH / "out-dismiss-app"
        p = B.run_build(root, out, check=False)
        L.check("a dismissKeyguard word planted in the app's dex stops the build, and no archive is made",
                p.returncode != 0 and "the app names the keyguard dismissal" in p.stderr
                and not any(out.glob("*.zip")), (p.returncode, p.stderr[-240:]))
    finally:
        shutil.rmtree(B.SCRATCH, ignore_errors=True)


main()
L.finish()
