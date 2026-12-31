# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The command line (quick): exit 0 done or accepted, 1 failed with one sentence, 2 wrong use, 3 service not
running; the commands that need no service, and the ones that go to it."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

def service_without(box, name):
    """Starts the service from a copy of service/ with this one module taken away: the copy has its own launcher, so
    the module is really missing there and the repository's files stay as they are."""
    root = Path(box.dir) / "copy"
    shutil.copytree(L.SERVICE, root / "service", ignore=shutil.ignore_patterns("__pycache__"))
    (root / "service" / f"{name}.py").unlink(missing_ok=True)
    (root / "tests").mkdir()
    for f in ("_service.py", "_trace.py"):
        shutil.copy(L.HERE / f, root / "tests" / f)
    patch = dict(box.patch, stand_ins=box.stand_ins, broken=box.broken)
    box.proc = subprocess.Popen([sys.executable, "-I", str(root / "tests" / "_service.py"), json.dumps(patch)],
                                env=box.env, stdout=subprocess.DEVNULL, stderr=open(box.dir / "stderr", "a"))
    L.until(10, box.up)
    return box

def cli_without_setup(box, *args):
    """The command line of a copy that has no setup/ folder, as when a file of it is missing."""
    root = Path(box.dir) / "bare"
    if not root.is_dir():
        shutil.copytree(L.SERVICE, root / "service", ignore=shutil.ignore_patterns("__pycache__"))
    return subprocess.run([sys.executable, "-I", str(root / "service" / "pocketside"), *args], env=box.env,
                          input="", capture_output=True, text=True, timeout=20)

ROWS = ["programs", "scrcpy", "tailscale", "keys", "service", "phone seen", "helper", "app", "rights", "screen"]
box = L.Box()
try:
    r = box.cli("status")
    L.check("no service: status exits 3 and says so", r.returncode == 3 and "isn't running" in r.stdout, r.returncode)
    r = box.cli("option", "lock", "on")
    L.check("no service: a command that needs it exits 3", r.returncode == 3, r.returncode)
    r = box.cli("frobnicate")
    L.check("a word that is no command exits 2 and prints the usage", r.returncode == 2 and "Exit 0 done" in r.stderr)
    r = box.cli("option", "bogus", "on")
    L.check("an unknown switch exits 2", r.returncode == 2, r.returncode)
    r = box.cli("set", "size")
    L.check("a set with no value exits 2", r.returncode == 2, r.returncode)
    r = box.cli("option")
    L.check("option alone lists the eight core switches with a sentence each",
            r.returncode == 0 and all(f"{n} " in r.stdout for n in ("clipboard", "codes", "replies", "photos",
                                                                     "save", "links", "keys", "dock")), r.returncode)
    r = box.cli("report")
    L.check("report prints the version and works without a service", r.returncode == 0
            and "pocketside: 0.1.0" in r.stdout and "service: not running" in r.stdout, r.returncode)
    r = box.cli("log")
    L.check("log exits 0", r.returncode == 0)
    r = cli_without_setup(box, "setup")
    L.check("setup with its module missing: one sentence, exit 1", r.returncode == 1
            and "isn't in this copy" in r.stdout and "\n" not in r.stdout.strip(), r.stdout)
    r = cli_without_setup(box, "update")
    L.check("update with its module missing: one sentence, exit 1", r.returncode == 1
            and "isn't in this copy" in r.stdout, r.stdout)
    r = cli_without_setup(box, "uninstall", "--yes")
    L.check("uninstall with its module missing: one sentence, exit 1", r.returncode == 1
            and "isn't in this copy" in r.stdout, r.stdout)
    L.check("the command leaves no compiled files beside the code",
            not list((Path(box.dir) / "bare").rglob("__pycache__")))
    r = box.cli("start")
    L.check("start asks systemd, runs no tailscale up, and says what to run (exit 1)",
            r.returncode == 1
            and ["--user", "start", "--no-block", "pocketside"] in box.calls("systemctl")
            and not any(c[:1] == ["up"] for c in box.calls("tailscale"))
            and "Turn it on with: tailscale up" in r.stdout, (r.returncode, r.stdout))
    service_without(box, "files")         # the files part takes "cancel": it is taken away here
    L.check("the service is up", box.up())

    r = box.cli("status")
    L.check("status with the service exits 0 and says the phone is not connected",
            r.returncode == 0 and "Can't reach your phone" in r.stdout, r.stdout)
    r = box.cli("set", "size", "huge")
    L.check("a value that is not allowed exits 1 with one sentence", r.returncode == 1
            and r.stdout.strip() == "That value isn't allowed here.", r.stdout)
    r = box.cli("set", "size", "large")
    L.check("a value that is allowed exits 0 and is kept", r.returncode == 0
            and json.loads((box.config / "settings.json").read_text())["size"] == "large", r.returncode)
    r = box.cli("option", "clipboard", "on")
    L.check("a core switch takes effect at once: exit 0 and in the settings", r.returncode == 0
            and json.loads((box.config / "settings.json").read_text())["on"]["clipboard"] is True)
    r = box.cli("locked", "yes")
    L.check("locked yes exits 0 and the state says locked", r.returncode == 0
            and bool(box.wait_state(lambda s: s["locked"] is True, 5)))
    box.cli("locked", "no")
    r = box.cli("cancel")
    L.check("a command no part takes exits 1 with one sentence", r.returncode == 1
            and r.stdout.strip() == "That command wasn't understood.", r.stdout)
    r = box.cli("option", "lock", "on")
    L.check("an option that is not in this copy exits 1", r.returncode == 1
            and "isn't in this copy" in r.stdout, r.stdout)
    r = box.cli("reconnect")
    L.check("reconnect exits 0", r.returncode == 0, r.returncode)
    r = box.cli("say", text="Hello from the test")
    L.check("say exits 0 and reaches the pop-up path", r.returncode == 0, r.stdout)
    L.check("say without a bus says so in the log, once", "pop-ups are off" in box.log())
    r = box.cli("say", text="one\ntwo")
    L.check("say refuses two lines with exit 1", r.returncode == 1 and "one line" in r.stdout, r.stdout)
    r = box.cli("check")
    L.check("check: this computer's address is not on the tailnet, and it says what to do", r.returncode == 1
            and "tailscale: wrong" in r.stdout and "tailscale up" in r.stdout, r.stdout)
    box.env["FAKE_TS_IP"] = "100.64.0.9"
    r = box.cli("check")
    lines = r.stdout.splitlines()
    L.check("check: each link that is right says ok, and the first one that is wrong says what to do",
            r.returncode == 1 and lines[:5] == ["programs: ok", "scrcpy: ok", "tailscale: ok", "keys: ok", "service: ok"]
            and lines[5] == "phone seen: wrong", lines[:6])
    rows = [x.split(":")[0] for x in lines if x.endswith(": ok") or x.endswith(": wrong")]
    L.check("check: every link is printed, not only the first wrong one",
            rows == ROWS, rows)
    box.env["FAKE_TS_OFF"] = "1"
    r = box.cli("check")
    lines = r.stdout.splitlines()
    L.check("check with Tailscale off: every link is printed, the wrong one with its sentence, exit 1",
            r.returncode == 1 and "tailscale: wrong" in lines and "tailscale up" in lines[lines.index("tailscale: wrong") + 1]
            and [x.split(":")[0] for x in lines if x.endswith((": ok", ": wrong"))] == ROWS, r.stdout)
finally:
    box.close()
L.finish()
