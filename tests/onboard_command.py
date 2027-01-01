# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The `pocketside onboard` command: usage/shape, overlay summon, standalone fallback, the terminal sentence when
neither works, no terminal/sudo/setup execution and no secrets in argv."""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_box as B  # noqa: E402
import _stand as S  # noqa: E402

box = B.SetupBox()
src = box.src


def env():
    return dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")


def run_cli(*args):
    return subprocess.run([sys.executable, "-B", "-I", str(src / "service" / "pocketside"), *args],
                          env=env(), cwd=str(box.root), input="", capture_output=True, text=True, timeout=20)


def fake_tool(name, code, log=None, message=""):
    path = box.bin / name
    text = "#!/bin/sh\n"
    if log is not None:
        text += f"printf '%s\\n' \"$*\" >> {str(log)!r}\n"
    if message:
        text += f"printf '%s\\n' {message!r}\n"
    text += f"exit {code}\n"
    path.write_text(text)
    path.chmod(0o755)


box.fresh()
marker = box.root / "forbidden.txt"
for name in ("sudo", "x-terminal-emulator", "alacritty", "kitty", "foot", "omarchy-launch-terminal",
             "omarchy-launch-floating-terminal-with-presentation"):
    path = box.bin / name
    path.write_text(f"#!/bin/sh\nprintf '%s %s\\n' {name!r} \"$*\" >> {str(marker)!r}\n")
    path.chmod(0o755)

r = run_cli("onboard", "bogus")
S.check("onboard with a wrong argument exits 2 and prints the usage with onboard",
        r.returncode == 2 and "onboard [session | standalone]" in r.stderr, (r.returncode, r.stderr))
r = run_cli("help")
S.check("help lists the onboard command", r.returncode == 0 and "onboard [session | standalone]" in r.stdout, r.stdout)

summon_log = box.root / "summon.log"
fake_tool("omarchy-shell", 0, summon_log)
r = run_cli("onboard")
S.check("onboard summons the running overlay plugin with the fixed non-secret payload",
        r.returncode == 0 and r.stdout == "" and r.stderr == ""
        and summon_log.read_text().splitlines() == ["shell summon harbor-initiative.pocketside {}"],
        (r.returncode, r.stdout, r.stderr, summon_log.read_text() if summon_log.exists() else ""))

# Standalone fallback when the summon fails and the window file is in the copy.
box.src.joinpath("desktop").mkdir(exist_ok=True)
qml = box.src / "desktop" / "OnboardWindow.qml"
qml.write_text("// stand-in\n")
quick_log = box.root / "quickshell.log"
fake_tool("quickshell", 0, quick_log)
fake_tool("omarchy-shell", 1)
r = run_cli("onboard")
for _ in range(100):
    if quick_log.exists() and quick_log.read_text().strip():
        break
    time.sleep(0.02)
S.check("when summon fails, onboard starts the standalone window with quickshell --path",
        r.returncode == 0 and r.stdout == "" and quick_log.exists()
        and quick_log.read_text().splitlines() == [f"--path {qml}"],
        (r.returncode, r.stdout, r.stderr, quick_log.read_text() if quick_log.exists() else ""))

# Standalone explicitly skips the summon.
summon_log.unlink(missing_ok=True)
quick_log.unlink(missing_ok=True)
r = run_cli("onboard", "standalone")
for _ in range(100):
    if quick_log.exists() and quick_log.read_text().strip():
        break
    time.sleep(0.02)
S.check("onboard standalone skips the overlay summon and starts the window",
        r.returncode == 0 and not summon_log.exists() and quick_log.exists()
        and quick_log.read_text().splitlines() == [f"--path {qml}"], (r.returncode, r.stderr))

# Neither works: no window file, and summon fails with a message that must not be echoed.
qml.unlink()
fake_tool("omarchy-shell", 1, message="some shell error")
r = run_cli("onboard")
S.check("with no overlay and no standalone window, onboard prints the fixed terminal sentence and exits 1",
        r.returncode == 1 and r.stdout.strip() == "Run setup in a terminal: pocketside setup"
        and "some shell error" not in r.stdout + r.stderr, (r.returncode, r.stdout, r.stderr))
S.check("onboard never starts a terminal, sudo or setup itself", not marker.exists(),
        marker.read_text() if marker.exists() else "")
S.check("onboard command lines carry no pairing URI or token", "pocketside://" not in r.stdout + r.stderr
        and not any("pocketside://" in (p.read_text() if p.exists() else "")
                    for p in (summon_log, quick_log)))
box.cleanup()
S.finish()
