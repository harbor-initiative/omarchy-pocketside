# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The real wl-copy and wl-paste, on a hidden Hyprland inside the box (tests/_session.py), against the calls the service
makes: the clipboard copy and the watch of service/files.py (the same argv and the same HOOK text), and the selection
calls of service/page.py. Run as: box.sh FOLDER python3 -I tests/session_clipboard.py (box.sh of the tools folder). Not run outside the box: it stops
first, and the person's own clipboard is never reached."""
import asyncio
import base64
import contextlib
import json
import os
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import _session as S  # noqa: E402
sys.path.insert(0, str(HERE.parent / "service"))
import files  # noqa: E402
import page  # noqa: E402


def run(*args, stdin=None):
    """A real program on the hidden desktop: (return code, stdout bytes, stderr text). wl-copy forks a child that keeps
    serving the copy, so its output is not a pipe here (the service's copy does the same): nothing to wait for."""
    if args[0] == "wl-copy":
        p = subprocess.run(args, input=stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                           env=os.environ)
        return p.returncode, b"", ""
    p = subprocess.run(args, input=stdin, capture_output=True, timeout=20, env=os.environ)
    return p.returncode, p.stdout, p.stderr.decode(errors="replace").strip()


def read_line(proc, limit=10):
    """The next line the watch printed, or None when none came in `limit` s."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        ready, _, _ = select.select([proc.stdout], [], [], 0.1)
        if ready:
            line = proc.stdout.readline()
            return line.decode(errors="replace").rstrip("\n") if line else None
    return None


def watch(argv):
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=os.environ, start_new_session=True)


def wl_copy_processes():
    """Processes whose program is wl-copy: a copy that stays to serve a selection is one of them."""
    count = 0
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    args = f.read().split(b"\0")
            except OSError:                      # the process ended while it was looked at
                continue
            if args and args[0].endswith(b"wl-copy"):
                count += 1
    return count


async def main():
    results = {}
    env = S.start_desktop()
    os.environ.update(env)
    where = S.guard_running(env)           # stops the test if the display or the instance is not the hidden one
    L.check("the test runs on the hidden desktop only: its display and instance are in the box's folder", bool(where),
            {k: where[k] for k in ("WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")})
    L.check("the real wl-copy and wl-paste are the programs the service finds",
            files.WL_COPY == shutil.which("wl-copy") and files.WL_PASTE == shutil.which("wl-paste")
            and files.WL_COPY is not None, (files.WL_COPY, files.WL_PASTE))
    # a focused client, so that a copy is not refused for want of focus
    S.start_proc(["foot", "--app-id", "pk-clip", "sh", "-c", "sleep 120"], env, "foot.log")
    L.until(20, lambda: any(c.get("class") == "pk-clip" for c in json.loads(S.hypr(env, "clients", "-j")[1] or "[]")))

    # 1. the service's own copy: text on standard input, never an argument
    c = files.Clipboard(None)
    ok = await c.copy(b"made-up text one", "text/plain;charset=utf-8")
    rc, out, err = run("wl-paste", "--no-newline", "--type", "text")
    L.check("the service's copy puts the text on the clipboard; the real wl-paste reads it back",
            ok and rc == 0 and out == b"made-up text one", (ok, rc, out[:40], err[:60]))

    # 2. the watch exactly as files.py starts it, with its HOOK text
    w = watch([files.WL_PASTE, "--type", "text/plain", "--watch", "sh", "-c", files.HOOK, files.WL_PASTE])
    first = read_line(w)
    L.check("the watch runs the hook once for what is there now: the text comes as a data line",
            first is not None and first.startswith("data ")
            and base64.b64decode(first[5:]) == b"made-up text one", first)
    rec = watch(["wl-paste", "--watch", "sh", "-c", 'echo "state=$CLIPBOARD_STATE"'])
    rec_first = read_line(rec)
    await c.copy(b"made-up text two", "text/plain;charset=utf-8")
    second = read_line(w)
    L.check("a copy made afterwards reaches the hook as its own data line, decoded the same",
            second is not None and second.startswith("data ")
            and base64.b64decode(second[5:]) == b"made-up text two", second)
    results["CLIPBOARD_STATE for an ordinary copy (real wl-paste)"] = read_line(rec)    # one line per change

    # 3. a sensitive copy (a password manager's mark): the hook must not get its text
    rc, _, err = run("wl-copy", "--sensitive", "--type", "text/plain;charset=utf-8", stdin=b"made-up secret text")
    secret = read_line(w)
    hint_rc, hint_out, _ = run("wl-paste", "--list-types")
    leaked = bool(secret and secret.startswith("data ") and b"made-up secret" in base64.b64decode(secret[5:]))
    L.check("a sensitive copy reaches the hook without its text (no data line carries it)",
            rc == 0 and secret is not None and not leaked,
            {"hook line": (secret or "")[:20], "types": hint_out.decode(errors="replace").split()})
    results["CLIPBOARD_STATE for a sensitive copy (real wl-paste)"] = read_line(rec)
    L.check("the real wl-paste marks the sensitive copy in its list of types (the password manager's hint)",
            b"x-kde-passwordManagerHint" in hint_out, hint_out.decode(errors="replace").split())

    # 4. after that, an ordinary copy still goes through the hook: no stuck state
    await c.copy(b"made-up text three", "text/plain;charset=utf-8")
    third = read_line(w)
    L.check("after a sensitive copy, the next ordinary copy reaches the hook",
            third is not None and third.startswith("data ")
            and base64.b64decode(third[5:]) == b"made-up text three", third)

    # 5. the selection, through page.py's own calls (page.Part needs no service for these)
    part = page.Part(None)
    before_procs = wl_copy_processes()
    emptied = await part.empty_primary()
    rc_empty, out_empty, err_empty = run("wl-paste", "--primary", "--no-newline", "--type", "text")
    L.check("emptying the selection: empty_primary() says so, and the real wl-paste finds no selection",
            emptied and await part.primary() is None and rc_empty != 0 and out_empty == b"",
            {"exit of wl-paste": rc_empty, "stderr": err_empty[:60]})
    results["exit of real wl-paste --primary with nothing selected"] = rc_empty
    await part.put_back("made-up selection")
    got = await part.primary()
    L.check("the selection is put back as text: page.py's read sees the same words",
            got == "made-up selection", got)
    procs_after_put = wl_copy_processes()
    results["wl-copy processes after put_back(text), before/after"] = (before_procs, procs_after_put)
    await part.put_back(None)
    L.check("nothing was selected before: put_back(None) empties the selection again",
            await part.primary() is None, await part.primary())
    L.check("the clipboard is untouched by the selection calls: the last ordinary copy is still there",
            run("wl-paste", "--no-newline", "--type", "text")[1] == b"made-up text three")
    results["wl-copy processes after emptying, after the restore"] = wl_copy_processes()

    # 6. the selection's own copy with --primary: the same argv as page.py's restore
    rc, _, err = run("wl-copy", "--primary", "--type", "text/plain;charset=utf-8", stdin=b"made-up selection two")
    L.check("the real wl-copy --primary takes text on standard input, and the primary read sees it",
            rc == 0 and run("wl-paste", "--primary", "--no-newline", "--type", "text")[1] == b"made-up selection two",
            (rc, err[:60]))

    for proc in (w, rec):
        with contextlib.suppress(Exception):
            proc.kill()
    print("observed:", results)


try:
    asyncio.run(main())
except S.Stop as e:
    print(f"STOP: {e}")
    sys.exit(1)
finally:
    S.close_all()
L.finish()
