# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone program for the tests on a computer: the core of phone/bridge, compiled with the stand-ins of this
folder in place of the phone's own classes, and an option's dex loaded by its path, as the phone loads it.
Nothing built here is a product: the product's build is phone/build.sh."""
import time
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BRIDGE = REPO / "phone/bridge"
VERSION = (REPO / "phone/VERSION").read_text().strip()


def scratch():
    root = Path(os.environ.get("PK_SCRATCH") or Path.home() / ".cache/pk-w4")
    root.mkdir(parents=True, exist_ok=True)
    return root


def jdk_bin():
    """The JDK's bin folder, or None when JAVA_HOME names none."""
    p = Path(os.environ.get("JAVA_HOME", ""), "bin")
    return p if all((p / t).exists() for t in ("javac", "java", "jar")) else None


_heavy = None


def skip_without_jdk():
    """Exits 0 with a line when no JDK is here. Otherwise takes the heavy lock, so one Java program runs at a time on
    this machine: a test calls this once, first, and the lock is kept until the test process ends."""
    global _heavy
    if jdk_bin() is None:
        print("skipped: no JDK (JAVA_HOME names no JDK here)", flush=True)
        sys.exit(0)
    if _heavy is None:
        import fcntl
        _heavy = open("/tmp/pk-heavy.lock", "a")
        began = time.monotonic()
        fcntl.flock(_heavy, fcntl.LOCK_EX)
        if time.monotonic() - began >= 1:
            print("heavy lock: waited %d s for another test" % (time.monotonic() - began), flush=True)


def run(cmd, **kw):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if p.returncode != 0:
        raise RuntimeError(f"{Path(cmd[0]).name} failed:\n{p.stdout}{p.stderr}"[-3000:])
    return p.stdout


def build(out, src=None):
    """The core jar and the loader jar, in the folder out. The sources are src (phone/bridge by default) without its
    own AndroidDevice.java, which tests/_java/fake replaces."""
    j = jdk_bin()
    src = Path(src or os.environ.get("PK_CORE_SRC") or BRIDGE)
    out.mkdir(parents=True, exist_ok=True)
    gen = out / "gen"
    gen.mkdir(exist_ok=True)
    (gen / "Version.java").write_text(f'final class Version {{\n    static final String NAME = "{VERSION}";\n}}\n')
    core = sorted(p for p in src.glob("*.java") if p.name != "AndroidDevice.java")
    stand_ins = sorted((HERE / "android").rglob("*.java")) + sorted((HERE / "org").rglob("*.java"))
    classes, loader = out / "classes", out / "loader"
    javac = [j / "javac", "--release", "8", "-nowarn", "-Xlint:-options", "-proc:none"]
    run([*javac, "-d", classes, *core, *stand_ins, HERE / "fake/AndroidDevice.java", gen / "Version.java"])
    run([j / "jar", "cf", out / "core.jar", "-C", classes, "."])
    run([*javac, "-d", loader, HERE / "loader/PathLoader.java"])
    run([j / "jar", "cf", out / "loader.jar", "-C", loader, "."])
    return out / "core.jar", out / "loader.jar"


def java(core, loader, *args):
    """The command that runs the program's main class (Bridge) with the given arguments."""
    # -Xshare:off: the JVM would print a warning on stdout about its shared classes with a loader of our own
    return [jdk_bin() / "java", "-Xmx64m", "-Xshare:off", "-Djava.system.class.loader=PathLoader", f"-Dpk.core={core}",
            "-cp", loader, "Bridge", *args]


def option_dex(out, name, sources, core):
    """Compiles an option's sources against the core and packs them into a dex-named jar, as the phone's option dex.
    The sources must be the option's own classes: a stand-in or the core is never packed in."""
    j = jdk_bin()
    classes = out / f"opt-{name}"
    shutil.rmtree(classes, ignore_errors=True)
    classes.mkdir(parents=True)
    run([j / "javac", "--release", "8", "-nowarn", "-Xlint:-options", "-proc:none", "-cp", core, "-d", classes, *sources])
    dex = out / f"option-{name}.dex"
    run([j / "jar", "cf", dex, "-C", classes, "."])
    return dex
