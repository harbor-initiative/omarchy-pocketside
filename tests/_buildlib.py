# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Shared by the build tests: a copy of the parts that phone/build.sh reads, and a run of it in a scratch folder."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

BUILD = REPO / "phone" / "build.sh"
SCRATCH = J.scratch() / "build"
TMP = SCRATCH / "tmp"


def sdk():
    p = Path(os.environ.get("ANDROID_SDK", ""))
    return p if (p / "build-tools").is_dir() and (p / "platforms").is_dir() else None


def env(**extra):
    base = {**os.environ, "TMPDIR": str(TMP)}
    base.update(extra)
    return base


def tree(name, app=None):
    """A copy of the parts the build reads, in a folder with the given name. The app is left out unless a folder
    of an app is given: then that folder is the phone's app of this copy. An option folder tmplx is a copy of the
    template, under a name that is not an example's."""
    root = SCRATCH / name / f"tree-{name}"
    shutil.rmtree(root.parent, ignore_errors=True)
    root.mkdir(parents=True)
    top = REPO / "phone"
    shutil.copytree(top, root / "phone", ignore=lambda d, names: [n for n in names if n in ("app", "build")]
                    if Path(d) == top else [])
    shutil.copytree(REPO / "options", root / "options", ignore=shutil.ignore_patterns("*.qml"))
    shutil.copytree(REPO / "options" / "_template", root / "options" / "tmplx", ignore=shutil.ignore_patterns("*.qml"))
    shutil.copy(REPO / "LICENSE", root / "LICENSE")
    shutil.copy(REPO / "manifest.json", root / "manifest.json")
    if app is not None:
        shutil.copytree(app, root / "phone" / "app")
    return root


def run_build(root, out, sdk_dir=None, path=None, check=True):
    """Runs phone/build.sh; returns the process. With check, a failing build is a named FAIL and the run ends."""
    out.mkdir(parents=True, exist_ok=True)
    extra = {"JAVA_HOME": str(J.jdk_bin().parent), "ANDROID_SDK": str(sdk_dir or sdk())}
    if path is not None:
        extra["PATH"] = path
    started = time.monotonic()
    script = root / "phone" / "build.sh"              # the copy in the tree: it reads the tree's phone/versions
    p = subprocess.run(["bash", str(script), "--root", str(root), "--out", str(out)], capture_output=True, text=True,
                       env=env(**extra), timeout=600)
    p.took = time.monotonic() - started
    if check and p.returncode != 0:
        L.check("the phone's build works", False, (p.stdout + p.stderr)[-400:].strip())
        L.finish()
    return p
