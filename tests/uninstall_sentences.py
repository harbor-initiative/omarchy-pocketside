#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The sentences and the second run of uninstall. With no answer nothing goes. With the phone out of reach, what a
second run needs stays and the person is told how to finish, by hand as well; a second run, once the phone is in reach,
finishes. Run twice, and a never-set-up home, each get a true sentence. A plugin folder already deleted gets the
sentence that says so, and the command that removes the plugin's entry is the last line in every case."""
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _w8 as W  # noqa: E402
import _stand as S  # noqa: E402

# The stand-in service writes no bytecode into the copy's folders. A service that does (as the unit runs it) leaves a
# folder holding that bytecode, which the uninstall keeps; uninstall_person.py runs the service as the unit does and
# checks that case. The checks here are about sentences and the second run.
box = W.world()
W.heavy()
home = Path(os.environ["HOME"])
FAILED = []
COMMAND_LAST = "To remove the plugin itself, run: omarchy plugin remove harbor-initiative.pocketside"
NOTHING = "Pocketside is not set up on this computer or on your phone, so there was nothing to remove."
PLUGIN_GONE_LINE = ("The plugin's folder is already gone, but Omarchy's list still has the plugin. To remove that entry, "
                    "run: omarchy plugin remove harbor-initiative.pocketside")


def check(what, ok, note=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{'  (' + str(note) + ')' if note != '' else ''}", flush=True)
    if not ok:
        FAILED.append(what)


def run_front_end(*args):
    return subprocess.run([sys.executable, "-I", str(W.REPO / "service" / "pocketside"), *args],
                          capture_output=True, text=True, env=os.environ.copy(), stdin=subprocess.DEVNULL, timeout=300)


def lines_of(result):
    return [x for x in (result.stdout + result.stderr).splitlines() if x.strip()]


def install(copy):
    """A fresh home with Pocketside installed, its service running and the phone paired and in reach."""
    W.systemctl(box, "stop", W.UNIT)
    box.reset()
    W.install_copy(copy, "0.1.0")
    (W.config() / "adb/.android").mkdir(parents=True, exist_ok=True)
    (W.config() / "adb/.android/adbkey.pub").write_text(W.TEST_PUB + "\n")
    W.systemctl(box, "start", W.UNIT)
    W.fake_phone(box, pub_line=W.TEST_PUB)
    end = time.monotonic() + 20
    while W.service_state().get("version") != "0.1.0" and time.monotonic() < end:
        time.sleep(0.2)


copy = W.make_copy(box.root / "copy")
W.heavy()

# 1. no answer: nothing goes
install(copy)
before = sorted(os.path.relpath(os.path.join(d, n), home) for d, dn, fn in os.walk(home) for n in dn + fn)
r = run_front_end("uninstall")
after = sorted(os.path.relpath(os.path.join(d, n), home) for d, dn, fn in os.walk(home) for n in dn + fn)
out = lines_of(r)
check("without --yes and without an answer, nothing is removed", before == after and r.returncode == 1,
      (r.returncode, len(before), len(after)))
# the same in-process: the default is not "yes", and with no one to answer nothing goes
import io  # noqa: E402
sys.path.insert(0, str(W.REPO / "setup"))
sys.path.insert(0, str(W.REPO / "service"))
import uninstall as U  # noqa: E402
said = []
real_stdin = sys.stdin
sys.stdin = io.StringIO("")                     # not a terminal: no answer can come
try:
    rc = U.run(say=said.append)
finally:
    sys.stdin = real_stdin
check("in-process, without an answer, the run removes nothing and says so",
      rc == 1 and said[-1:] == ["Nothing was removed."] and
      before == sorted(os.path.relpath(os.path.join(d, n), home) for d, dn, fn in os.walk(home) for n in dn + fn),
      (rc, said[-1:]))
check("the cancelled run says so in plain words", out[-1:] == ["Nothing was removed."], out[-1:])
W.systemctl(box, "stop", W.UNIT)

# 2. the phone out of reach: the second run needs what stays; the person is told how to finish
install(copy)
W.fake_phone(box, pub_line=W.TEST_PUB, reachable=[], announced=[])
r = run_front_end("uninstall", "--yes")
out = lines_of(r)
check("with the phone out of reach the run ends with 1", r.returncode == 1, r.returncode)
check("the sentence says the phone is not in reach, and what to do",
      any("not announcing itself here" in x and "Wireless debugging" in x for x in out), [x for x in out if "reach" in x][:1])
check("the phone's sentence is said once, not once per item",
      sum(1 for x in out if "not announcing itself here" in x) == 1, sum(1 for x in out if "not announcing itself here" in x))
check("the sentence for doing it by hand is there", any(x.startswith("On your phone, by hand:") for x in out))
keep = {"command": W.command_path(), "current": W.data() / "current", "versions": W.data() / "versions",
        "phone.json": W.config() / "phone.json", "adb key": W.config() / "adb/.android/adbkey.pub",
        "sign key": W.config() / "sign/key.pem", "placed.json": W.state() / "placed.json"}
missing = [k for k, p in keep.items() if not os.path.lexists(p)]
check("what a second run needs stays: the command, its code, the phone record, the adb and sign keys, the list",
      not missing, missing)
check("the phone's app is still there, untouched", box.phone_state().get("installed") == W.PKG)
check("the last line is the command that removes the plugin", out[-1:] == [COMMAND_LAST], out[-1:])
W.fake_phone(box, pub_line=W.TEST_PUB, reachable=[S.ADDRESS], announced=[{"address": S.ADDRESS, "serial": S.SERIAL}])
r = run_front_end("uninstall", "--yes")
out = lines_of(r)
check("a second run, with the phone in reach, finishes and ends with 0", r.returncode == 0, r.returncode)
check("it says the phone is removed too", any(x == "Pocketside is removed from this computer and from your phone."
                                              for x in out), out[:2])
check("the app is gone from the phone after the second run", box.phone_state().get("installed") in (None, ""))
check("the command link and the code it runs are gone", not os.path.lexists(W.command_path()) and
      not os.path.lexists(W.data() / "current"))

# 3. run twice: the second run has nothing to do and says so
r = run_front_end("uninstall", "--yes")
out = lines_of(r)
check("run twice: the second run says there was nothing to remove, and ends with 0",
      out[:1] == [NOTHING] and r.returncode == 0, (out[:1], r.returncode))
check("run twice: the last line is the command that removes the plugin", out[-1:] == [COMMAND_LAST], out[-1:])

# 4. never set up: the same true sentence, from an empty home
box.reset()
r = run_front_end("uninstall", "--yes")
out = lines_of(r)
check("never set up: the sentence says there was nothing, and ends with 0", out[:1] == [NOTHING] and r.returncode == 0,
      (out[:1], r.returncode))

# 5. the plugin folder deleted by hand, before uninstall: the sentence says so, and the entry is still named
install(copy)
W.plugin_dir().rmdir()
r = run_front_end("uninstall", "--yes")
out = lines_of(r)
check("plugin folder already gone: the last line says so, and gives the command",
      out[-1:] == [PLUGIN_GONE_LINE], out[-1:])

print(f"{len(FAILED)} FAILED" if FAILED else "all passed", flush=True)
sys.exit(1 if FAILED else 0)
