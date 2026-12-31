# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""tests/phone/bridge_live.py against a stand-in phone. A dry run and every refusal change nothing. A run that is killed
at each change, or stopped by each signal, is put back exactly by --restore, and a run that finds a journal restores
first. A restore step that fails is named, the other steps still run, and the journal is kept until a later restore."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import _stand as S  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()
SCRIPT = HERE / "phone" / "bridge_live.py"
SERIAL = S.SERIAL
POINTS = ["test folder", "device name", "port forward"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def script(box, *args):
    return [sys.executable, "-I", str(SCRIPT), SERIAL, *args]


def run(box, *args, timeout=120):
    return subprocess.run(script(box, *args), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)


def phone_view(box):
    """What a restore must leave exactly as it was: the stand-in's own state, its files and its forwards. The stand-in's
    fake program keeps a record of its pid in the phone's root folder; that record is the stand-in's, not the script's."""
    st = json.loads((box.stand / "phone.json").read_text())
    files = box.stand / "files"
    modes = {k: v for k, v in st.get("appops", {}).items() if v != "default"}      # default is the same as no entry
    return {"device_name": st.get("device_name"), "appops": modes, "reverse": st.get("reverse", {}),
            "temperature": st.get("temperature"), "refuse": st.get("refuse", []), "secure": st.get("secure"),
            "files": sorted(str(p.relative_to(files)) for p in files.rglob("*") if p.name != "pid" or p.parent != files)
            if files.exists() else []}


def journal(box):
    return box.home / ".cache" / "pocketside-live" / "journal.json"


def done_in_journal(box, point):
    p = journal(box)
    try:
        return point in json.loads(p.read_text())["done"]
    except (OSError, ValueError, KeyError):
        return False


def start_go(box, port, *extra):
    return subprocess.Popen(script(box, str(port), "--go", "--dex", str(box.root / "bridge.dex"), *extra),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def wait_done(box, point, limit=30):
    end = time.time() + limit
    while time.time() < end and not done_in_journal(box, point):
        time.sleep(0.05)
    return done_in_journal(box, point)


def stand_adb(box, *args):
    return subprocess.run([str(box.bin / "adb"), "-s", SERIAL, *args], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=30)


def main():
    box = S.Box()
    os.environ["ANDROID_ADB_SERVER_PORT"] = "5041"       # the stand-in answers its own server port only
    os.environ["PK_LIVE_LINK_WAIT"] = "5"               # the stand-in never calls in, so the wait for the first link is cut short
    try:
        # plugged in, cool; its name has a space, a semicolon and a quote: the restore must hand it over quoted
        box.stand_phone(device_name="Example phone; it's the first name", connected=[SERIAL], temperature=300)
        (box.root / "bridge.dex").write_bytes(b"not a real dex: the stand-in pushes it and never runs it")
        cert = box.stand / "bridge-cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-days", "1", "-subj", "/CN=stand", "-keyout", str(box.root / "k.pem"), "-out", str(cert)],
                       check=True, capture_output=True)
        port = free_port()
        dry = run(box, str(port))                                 # makes the stand-in's folders, changes nothing
        base = phone_view(box)
        L.check("a dry run answers ok and says what it would do", dry.returncode == 0 and "Nothing was changed" in dry.stdout,
                dry.returncode)
        L.check("a dry run leaves no journal and the phone as it was", not journal(box).exists() and phone_view(box) == base)

        # refusals: each one stops the start before the first change, and leaves the phone as its setup left it
        def refusal(expect, setup, undo):
            setup()
            before = phone_view(box)
            r = run(box, str(port), "--go", "--dex", str(box.root / "bridge.dex"))
            L.check(f"refused: {expect}", r.returncode == 2 and expect in r.stdout and not journal(box).exists()
                    and phone_view(box) == before, (r.returncode, r.stdout[-120:]))
            undo()

        stand_adb(box, "reverse", f"tcp:{port}", f"tcp:{port}")
        refusal("the port already has an adb reverse rule", lambda: None,
                lambda: stand_adb(box, "reverse", "--remove", f"tcp:{port}"))

        refusal("the phone is 38 degrees or hotter", lambda: box.stand_phone(temperature=390),
                lambda: box.stand_phone(temperature=300))

        blocker = socket.socket()
        refusal("the port is in use on this computer", lambda: blocker.bind(("127.0.0.1", port)), blocker.close)

        refusal("the alert permission of the installed app is not default",
                lambda: box.stand_phone(appops={"SYSTEM_ALERT_WINDOW": "allow"}),
                lambda: box.stand_phone(appops={}))

        other_port = free_port()
        settings = box.home / ".config" / "pocketside" / "settings.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(json.dumps({"port": other_port}))
        r = run(box, str(other_port), "--go", "--dex", str(box.root / "bridge.dex"))
        L.check("refused: the port is the installed Pocketside's port",
                r.returncode == 2 and "the port is the installed Pocketside's port" in r.stdout
                and not journal(box).exists() and phone_view(box) == base, (r.returncode, r.stdout[-160:]))
        settings.unlink()

        installed = subprocess.Popen(["pocketside-bridge", "-I", "-c", "import time; time.sleep(120)"],
                                     executable=sys.executable, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def start_installed():
            (box.stand / "files" / "pid").write_text(str(installed.pid))

        def stop_installed():
            installed.kill()
            installed.wait()
            (box.stand / "files" / "pid").unlink()

        refusal("a program of the installed Pocketside is running on the phone", start_installed, stop_installed)

        sleeper = subprocess.Popen(["sleep", "120"])

        def start_sleeper():
            (box.stand / "files" / "live-test").mkdir(parents=True, exist_ok=True)
            (box.stand / "files" / "live-test" / "pid").write_text(str(sleeper.pid))

        def stop_sleeper():
            sleeper.kill()
            sleeper.wait()
            (box.stand / "files" / "live-test" / "pid").unlink()
            (box.stand / "files" / "live-test").rmdir()

        refusal("a program of this test is running on the phone", start_sleeper, stop_sleeper)
        L.check("the refusals left the phone as it was before them", phone_view(box) == base
                and not journal(box).exists())

        # a run killed at each change: --restore puts the phone back exactly. After a kill at the device name, the
        # first restore is refused by the stand-in: that step is named at the end, the others run, the journal is kept.
        for point in POINTS:
            p = start_go(box, port)
            reached = wait_done(box, point)
            p.kill()
            p.wait()
            L.check(f"killed after '{point}' (SIGKILL), the journal is on the computer", reached and journal(box).exists())
            if point == "device name":
                box.stand_phone(refuse=["device_name"])
                r = run(box, "--restore")
                st = json.loads((box.stand / "phone.json").read_text())
                L.check("a failed device-name step is named at the end, and the journal is kept",
                        r.returncode == 1 and "NOT PUT BACK: the device name" in r.stdout and journal(box).exists(),
                        r.stdout[-200:])
                L.check("the other steps still ran: the folder and the forward are gone",
                        not (box.stand / "files" / "live-test").exists() and not st.get("reverse"))
                box.stand_phone(refuse=[])
            r = run(box, "--restore")
            now = phone_view(box)
            L.check(f"after a kill at '{point}', --restore puts the phone back exactly", r.returncode == 0
                    and now == base and not journal(box).exists(),
                    {k: (base[k], now[k]) for k in base if base[k] != now.get(k)})

        # a start with an empty alert reading is put back without waiting for an alert value that never was
        box.stand_phone(appops_get_blank=True)
        p = start_go(box, port)
        reached = wait_done(box, "device name")
        p.kill()
        p.wait()
        r = run(box, "--restore")
        L.check("a snapshot with no alert reading still restores and removes the journal",
                reached and r.returncode == 0 and not journal(box).exists() and phone_view(box) == base,
                (r.returncode, r.stdout[-160:]))
        box.stand_phone(appops_get_blank=False)

        # restore kills the alert helper shell and waits for the program to end
        p = start_go(box, port)
        reached = wait_done(box, "program")
        pid_file = box.stand / "files" / "live-test" / "pid"
        prog_pid = int(pid_file.read_text()) if pid_file.exists() and pid_file.read_text().strip().isdigit() else None
        p.kill()
        p.wait()
        helper = subprocess.Popen(["sh", "-c", "sleep 5; i=0; while [ $i -lt 60 ]; do true SYSTEM_ALERT_WINDOW default; "
                                            "i=$((i+1)); sleep 2; done"],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  start_new_session=True)
        r = run(box, "--restore")
        for _ in range(30):
            if helper.poll() is not None:
                break
            time.sleep(0.1)
        gone = helper.poll() is not None
        if not gone:
            helper.kill()
            helper.wait()
        prog_gone = True
        if prog_pid is not None:
            try:
                os.kill(prog_pid, 0)
                prog_gone = False
            except OSError:
                pass
        L.check("--restore kills the alert helper shell without killing itself",
                r.returncode == 0 and gone, (r.returncode, r.stdout[-160:]))
        L.check("--restore waits for the program it stopped", reached and prog_gone, prog_pid)
        L.check("a second --restore is safe: it says there is no journal and answers 0",
                run(box, "--restore").returncode == 0 and not journal(box).exists())

        # a run killed at the program: the next run restores first, then runs to its own end (a failed link)
        p = start_go(box, port)
        reached = wait_done(box, "program")
        p.kill()
        p.wait()
        r = run(box, str(port), "--go", "--dex", str(box.root / "bridge.dex"), timeout=150)
        L.check("a run that finds a journal says so and restores first",
                "putting it back first" in r.stdout and "Put back" in r.stdout, r.stdout[-200:])
        L.check("the run after that ends with the phone as it was, and its failure is named",
                reached and r.returncode == 1 and "the program on the phone makes its first link" in r.stdout
                and phone_view(box) == base and not journal(box).exists(), (r.returncode, r.stdout[-200:]))

        # each signal stops the run and puts the phone back; more Ctrl+C during the restore do not stop it
        for name, sig, extra in (("SIGINT", signal.SIGINT, 2), ("SIGTERM", signal.SIGTERM, 0),
                                 ("SIGHUP", signal.SIGHUP, 0)):
            p = start_go(box, port)
            wait_done(box, "program")
            p.send_signal(sig)
            for _ in range(extra):
                time.sleep(0.15)
                p.send_signal(sig)
            p.wait(timeout=60)
            L.check(f"{name} stops the run, and the phone is put back (repeats ignored)",
                    phone_view(box) == base and not journal(box).exists() and p.returncode != 0, p.returncode)
    finally:
        for pid_file in box.stand.rglob("pid"):          # a fake program the test left running: stopped here
            if pid_file.read_text().strip().isdigit():
                try:
                    os.kill(int(pid_file.read_text().strip()), signal.SIGKILL)
                except OSError:
                    pass
        subprocess.run(["rm", "-rf", str(box.root)], check=False)
    L.finish()


main()
