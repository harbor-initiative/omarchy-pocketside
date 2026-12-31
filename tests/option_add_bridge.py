#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The add option's phone part on a computer: hello loads Option_add and offers add; every field is checked again
before the program starts; one program at a time and busy; request ids answered once and kept; 5 handles and their
expiry; the program killed after its limit; no word of the order in an argument, log or file; the wake lock held
only around a run and let go on every path; rubbish and overflow are failed, unsure is never answered; no event or
note delete; no app-function service means no add."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
SRC = HERE.parent / "options" / "add" / "phone"
ADDING = (SRC / "Adding.java").read_text()
L.check("the product defaults are as documented: app_process / Adds, 7000 ms, 60 s, no test env or file path",
        'static List<String> program = Arrays.asList("app_process", "/", "Adds");' in ADDING
        and 'static long limitMs = 7000, keepMs = 60_000;' in ADDING
        and "POCKETSIDE_ADD" not in ADDING and "getenv(" not in ADDING, "")
L.check("Adds keeps only the fixed create and delete functions, never deleteEvents or deleteNotes",
        all(s in (SRC / "Adds.java").read_text() for s in ("createTimer", "deleteTimers", "createAlarm",
                                                           "deleteAlarms", "createTask", "deleteTasks",
                                                           "createEvent", "createNote"))
        and "deleteEvents" not in (SRC / "Adds.java").read_text()
        and "deleteNotes" not in (SRC / "Adds.java").read_text()
        and "deleteEvent" not in (SRC / "Adds.java").read_text()
        and "deleteNote" not in (SRC / "Adds.java").read_text()
        and "findPhotos" not in (SRC / "Adds.java").read_text(), "")

WORK = Path(J.scratch() / "option-add-bridge")
shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True)

# The tests replace the times and the wake lock by the defaults in their own copy; the product copy above is kept.
TEST_AWAKE = r'''import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;

final class TestAwake implements Awake {
    static synchronized void log(String s) {
        try {
            File f = new File(System.getenv("PK_CALLS"), "awake.log");
            f.getParentFile().mkdirs();
            Files.write(f.toPath(), (s + "\n").getBytes(StandardCharsets.UTF_8),
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException ignored) { }
    }
    public boolean acquire(String tag) throws Exception {
        if (new File(System.getenv("PK_PHONE"), "awake-refuse").exists()) return false;
        log("acquire " + tag);
        return true;
    }
    public void release() throws Exception { log("release"); }
}
'''
patched = ADDING.replace("static long limitMs = 7000, keepMs = 60_000;",
                         "static long limitMs = 600, keepMs = 2000;")
patched = patched.replace("static java.util.function.Supplier<Awake> awake = Awake.Power::new;",
                          "static java.util.function.Supplier<Awake> awake = TestAwake::new;")
assert patched != ADDING and "TestAwake::new" in patched and "limitMs = 600" in patched
(WORK / "Adding.java").write_text(patched)
(WORK / "TestAwake.java").write_text(TEST_AWAKE)

PROGRAM = r'''#!%(py)s
import json, os, sys, time
from pathlib import Path

phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
calls.mkdir(parents=True, exist_ok=True)

def log(name, obj):
    with open(calls / name, "a") as f:
        f.write(json.dumps(obj) + "\n")

log("prog.log", {"args": sys.argv[1:], "classpath": os.environ.get("CLASSPATH", "")})
line = sys.stdin.readline()
try:
    req = json.loads(line)
except Exception:
    req = {}
log("stdin.log", req)
do = req.get("do")
if do == "check":
    if (phone / "fail-check").exists():
        print(json.dumps({"ok": False, "error": "missing"}))
    else:
        print(json.dumps({"ok": True}))
    sys.exit(0)
if do == "add":
    if (phone / "add-rubbish").exists():
        print("this is not json")
        sys.exit(0)
    if (phone / "add-overflow").exists():
        sys.stdout.write("x" * 70000 + "\n")
        sys.exit(0)
    if (phone / "add-no-output").exists():
        sys.exit(0)
    sleep = phone / "sleep.txt"
    if sleep.exists():
        (calls / "prog.pid").write_text(str(os.getpid()))
        time.sleep(float(sleep.read_text()))
    ans = phone / "add-answer.json"
    print(json.dumps(json.loads(ans.read_text()) if ans.exists() else {"ok": True, "id": "app-id-example"}))
    sys.exit(0)
if do == "delete":
    ans = phone / "undo-answer.json"
    print(json.dumps(json.loads(ans.read_text()) if ans.exists() else {"ok": True}))
    sys.exit(0)
print(json.dumps({"ok": False, "error": "failed"}))
'''

h = hub.Hub().start(options=[])
try:
    h.install("add", [WORK / "Adding.java", WORK / "TestAwake.java"])
    prog = h.root / "bin" / "app_process"
    prog.write_text(PROGRAM % {"py": sys.executable})
    prog.chmod(0o755)

    def prog_log():
        p = h.calls / "prog.log"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def stdin_log():
        p = h.calls / "stdin.log"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def awake_log():
        p = h.calls / "awake.log"
        return p.read_text().splitlines() if p.exists() else []

    def calls():
        return len(prog_log())

    r = h.ask("hello", options=["add"], limit=10)
    L.check("hello loads Option_add from its own dex and offers add",
            r and r.get("ok") is True and r.get("failed") == [] and "add" in r.get("can", []), r)
    r = h.ask("ping")
    L.check("ping lists add in can", r and "add" in r.get("can", []), r and r.get("can"))
    L.check("the check was asked with the one program, its arguments fixed",
            len(prog_log()) >= 1 and prog_log()[0]["args"] == ["/", "Adds"]
            and "--" not in " ".join(prog_log()[0]["args"]), prog_log()[:1])
    L.check("the program gets a classpath in its environment",
            bool(prog_log()[0]["classpath"]) and ".jar" in prog_log()[0]["classpath"], prog_log()[0]["classpath"])

    TIMER = {"kind": "timer", "title": "SecretTitle Tea", "seconds": 600}
    ALARM = {"kind": "alarm", "title": "", "start": {"year": 2026, "month": 12, "day": 31, "hour": 7, "minute": 0}}
    REMINDER = {"kind": "reminder", "title": "Call", "start": None, "allDay": False}
    EVENT = {"kind": "event", "title": "Example event", "allDay": True,
             "start": {"year": 2026, "month": 12, "day": 31, "hour": 0, "minute": 0},
             "end": {"year": 2026, "month": 12, "day": 31, "hour": 0, "minute": 0}}
    NOTE = {"kind": "note", "title": "Note", "text": "SecretText"}

    # every field again, before the program starts
    before = calls()
    BAD = [
        ("no order", {}),
        ("extra top field", {"order": TIMER, "extra": 1}),
        ("unknown kind", {"order": {"kind": "shopping", "title": "x"}}),
        ("wrong keys", {"order": {"kind": "timer", "title": "x", "seconds": 10, "extra": 1}}),
        ("timer 0", {"order": {"kind": "timer", "title": "x", "seconds": 0}}),
        ("timer 86401", {"order": {"kind": "timer", "title": "x", "seconds": 86401}}),
        ("timer seconds not whole", {"order": {"kind": "timer", "title": "x", "seconds": 1.5}}),
        ("timer title over 200 bytes", {"order": {"kind": "timer", "title": "é" * 101, "seconds": 10}}),
        ("note empty", {"order": {"kind": "note", "title": "x", "text": "  "}}),
        ("note over 4000 bytes", {"order": {"kind": "note", "title": "x", "text": "é" * 2001}}),
        ("note control", {"order": {"kind": "note", "title": "x", "text": "a\u202eb"}}),
        ("reminder empty title", {"order": {"kind": "reminder", "title": "", "start": None, "allDay": False}}),
        ("reminder start null allDay true", {"order": {"kind": "reminder", "title": "x", "start": None, "allDay": True}}),
        ("reminder start without time", {"order": {"kind": "reminder", "title": "x", "start": {
            "year": 2026, "month": 12, "day": 31, "hour": 9}, "allDay": False}}),
        ("bad date", {"order": {"kind": "alarm", "title": "x", "start": {
            "year": 2026, "month": 2, "day": 30, "hour": 7, "minute": 0}}}),
        ("year 1999", {"order": {"kind": "alarm", "title": "x", "start": {
            "year": 1999, "month": 12, "day": 31, "hour": 7, "minute": 0}}}),
        ("allDay start not midnight", {"order": {"kind": "event", "title": "x", "allDay": True,
            "start": {"year": 2026, "month": 12, "day": 31, "hour": 1, "minute": 0},
            "end": {"year": 2026, "month": 12, "day": 31, "hour": 0, "minute": 0}}}),
        ("event end before start", {"order": {"kind": "event", "title": "x", "allDay": False,
            "start": {"year": 2026, "month": 12, "day": 31, "hour": 10, "minute": 0},
            "end": {"year": 2026, "month": 12, "day": 31, "hour": 9, "minute": 0}}}),
        ("event over 366 days", {"order": {"kind": "event", "title": "x", "allDay": True,
            "start": {"year": 2026, "month": 1, "day": 1, "hour": 0, "minute": 0},
            "end": {"year": 2027, "month": 1, "day": 3, "hour": 0, "minute": 0}}}),
    ]
    for label, kw in BAD:
        r = h.ask("add", **kw)
        L.check(f"break: {label} is refused before the program starts: bad_argument",
                r and r.get("error") == "bad_argument" and calls() == before, (label, r))
    L.check("break: a bad date accepted would start the program", calls() == before, calls() - before)

    # a valid add: the order goes only in the program's standard input; its answer has a 16 hex handle
    h.phone_file("add-answer.json", {"ok": True, "id": "app-id-example"})
    before = calls()
    r = h.ask("add", order=dict(TIMER, title="SecretTitle Tea"))
    L.check("a valid timer add answers ok with a 16 lowercase hex handle",
            r and r.get("ok") is True and r.get("handle") and
            len(r["handle"]) == 16 and all(c in "0123456789abcdef" for c in r["handle"]), r)
    L.check("the program ran once and got the order only on standard input",
            calls() == before + 1 and stdin_log()[-1].get("do") == "add"
            and stdin_log()[-1].get("order") == TIMER, stdin_log()[-1])
    L.check("the order itself is in no argument of the program",
            all("SecretTitle" not in " ".join(x["args"]) for x in prog_log())
            and all("SecretTitle" not in x["classpath"] for x in prog_log()), prog_log()[-1])
    L.check("the bridge log says only add timer ok, with no word of the order",
            "add timer ok" in h.log() and "SecretTitle" not in h.log()
            and "SecretText" not in h.log(), h.log()[-300:])
    L.check("no word of the order is in a file of the phone's program folder",
            all("SecretTitle" not in p.read_text(errors="ignore") and "SecretText" not in p.read_text(errors="ignore")
                for p in h.bridge.rglob("*") if p.is_file()), [p.name for p in h.bridge.rglob("*") if p.is_file()])

    # a repeated request id: same answer, no second item; after the keep time it is repeat
    rid = "a" * 16
    before = calls()
    h.send({"id": rid, "do": "add", "order": TIMER})
    first = h.wait(lambda: h.replies.get(rid), 5)
    h.messages.clear()
    h.send({"id": rid, "do": "add", "order": TIMER})
    again = h.wait(lambda: next((m for m in h.messages if m.get("re") == rid), None), 5)
    L.check("break: a repeated id gets the same answer and never makes a second item",
            first and again and first.get("ok") is True and again.get("ok") is True
            and first.get("handle") == again.get("handle") and calls() == before + 1,
            (first, again, calls() - before))
    time.sleep(2.2)
    before = calls()
    h.replies.pop(rid, None)
    h.messages.clear()
    r = h.ask("add", rid=rid, order=TIMER)
    L.check("a repeated id after the keep time is answered repeat and starts nothing",
            r and r.get("error") == "repeat" and calls() == before, (r, calls() - before))

    # events and notes get no handle, so no undo can delete them
    h.phone_file("add-answer.json", {"ok": True, "id": "app-id-example"})
    for order in (EVENT, NOTE):
        r = h.ask("add", order=order)
        L.check(f"break: a {order['kind']} gets handle null and no delete handle",
                r and r.get("ok") is True and r.get("handle") is None
                and "handle" in r, r)

    # exists, locked, missing and any other error map as documented
    for error, want in (("exists", "exists"), ("locked", "locked"), ("missing", "missing"),
                        ("failed", "failed"), ("odd", "failed")):
        h.phone_file("add-answer.json", {"ok": False, "error": error})
        r = h.ask("add", order=TIMER)
        L.check(f"break: the program's {error} is answered {want}",
                r and r.get("ok") is False and r.get("error") == want, r)

    # unsure is never answered: the computer says no answer
    h.phone_file("add-answer.json", {"ok": False, "error": "unsure"})
    rid = "b" * 16
    h.messages.clear()
    h.send({"id": rid, "do": "add", "order": TIMER})
    got = h.wait(lambda: next((m for m in h.messages if m.get("re") == rid), None), 0.8)
    L.check("break: unsure is not answered as a failure", got is None, got)

    # rubbish and overflow are failed
    h.phone_file("add-answer.json", {"ok": True})
    for marker in ("add-rubbish", "add-overflow"):
        h.phone_file(marker, "")
        r = h.ask("add", order=TIMER)
        L.check(f"break: a program that produces {marker[4:]} is answered failed",
                r and r.get("error") == "failed", (marker, r))
        (h.phone / marker).unlink()

    # one action at a time: a second while one runs is busy; the first finishes
    h.phone_file("add-answer.json", {"ok": True, "id": "app-id-example"})
    before = calls()
    (h.calls / "prog.pid").unlink(missing_ok=True)
    h.phone_file("sleep.txt", "0.4")
    rid1, rid2 = "c" * 16, "d" * 16
    h.send({"id": rid1, "do": "add", "order": TIMER})
    L.until(5, lambda: (h.calls / "prog.pid").exists() and calls() == before + 1, 0.02)
    r2 = h.ask("add", rid=rid2, order=TIMER)
    L.check("a second action while one runs is answered busy and starts nothing",
            r2 and r2.get("error") == "busy" and calls() == before + 1, (r2, calls() - before))
    r1 = h.answer(rid1, 5)
    L.check("the first action finishes after its sleep", r1 and r1.get("ok") is True, r1)
    (h.phone / "sleep.txt").unlink()

    # the program is killed after its time limit; the wake lock is let go
    before = calls()
    (h.calls / "prog.pid").unlink(missing_ok=True)
    h.phone_file("sleep.txt", "10")
    rid = "e" * 16
    h.messages.clear()
    h.send({"id": rid, "do": "add", "order": TIMER})
    L.until(5, lambda: (h.calls / "prog.pid").exists(), 0.02)
    pid = int((h.calls / "prog.pid").read_text())
    time.sleep(1.2)
    got = next((m for m in h.messages if m.get("re") == rid), None)
    L.check("break: a program over its limit is killed and the add gets no answer",
            got is None and not Path(f"/proc/{pid}").exists(), (got, pid))
    L.check("break: a wake lock left after the killed run",
            awake_log() and awake_log()[-1] == "release" and awake_log().count("acquire pocketside:add")
            == awake_log().count("release"), awake_log()[-4:])
    (h.phone / "sleep.txt").unlink()

    # 5 handles kept, the oldest is let go by the sixth; an undo of a kept handle deletes it
    h.phone_file("add-answer.json", {"ok": True, "id": "app-id-example"})
    handles = []
    for _ in range(6):
        r = h.ask("add", order=TIMER)
        handles.append(r["handle"])
    h.phone_file("undo-answer.json", {"ok": True})
    before = calls()
    r = h.ask("add-undo", handle=handles[0])
    L.check("break: a fifth handle kept would not be replaced; the oldest of six is gone",
            r and r.get("error") == "gone" and calls() == before, (r, calls() - before))
    r = h.ask("add-undo", handle=handles[5])
    L.check("the newest handle undoes and the program deletes only that app id",
            r and r.get("ok") is True and calls() == before + 1
            and stdin_log()[-1] == {"do": "delete", "kind": "timer", "id": "app-id-example"},
            (r, stdin_log()[-1]))
    r = h.ask("add-undo")
    L.check("add-undo refuses a missing or wrong handle: bad_argument",
            r and r.get("error") == "bad_argument", r)
    for bad in ({"handle": "ABCDEF0123456789"}, {"handle": "0123456789abcde"}, {"handle": "short"},
                {"handle": "0123456789abcdef", "extra": 1}):
        r = h.ask("add-undo", **bad)
        L.check(f"add-undo refuses {bad}: bad_argument", r and r.get("error") == "bad_argument", r)

    # a locked delete answers locked and keeps the handle; after a lock it can be asked again
    r = h.ask("add", order=TIMER)
    hdl = r["handle"]
    h.phone_file("undo-answer.json", {"ok": False, "error": "locked"})
    r = h.ask("add-undo", handle=hdl)
    L.check("an undo while the phone is locked answers locked",
            r and r.get("ok") is False and r.get("error") == "locked", r)
    h.phone_file("undo-answer.json", {"ok": True})
    r = h.ask("add-undo", handle=hdl)
    L.check("the handle is kept after a locked undo and can be asked again",
            r and r.get("ok") is True, r)

    # handles expire after the keep time
    r = h.ask("add", order=TIMER)
    hdl = r["handle"]
    time.sleep(2.2)
    before = calls()
    r = h.ask("add-undo", handle=hdl)
    L.check("break: a handle kept past 60 s: after the keep time it is gone and starts nothing",
            r and r.get("error") == "gone" and calls() == before, (r, calls() - before))

    # wake lock refuse: the run still goes on and no release is logged for it
    n_rel = awake_log().count("release")
    h.phone_file("awake-refuse", "")
    r = h.ask("add", order=TIMER)
    L.check("without a wake lock the action still runs; nothing is released",
            r and r.get("ok") is True and awake_log().count("release") == n_rel, (r, awake_log()[-3:]))
    (h.phone / "awake-refuse").unlink()
    L.check("every wake lock taken was let go",
            awake_log().count("acquire pocketside:add") == awake_log().count("release"), awake_log()[-4:])

    # an older / absent app-function service: the check fails, so can has no add
    r = h.ask("hello", options=[])
    p = h.ask("ping")
    L.check("taking add away removes add from can",
            r and r.get("ok") is True and p and "add" not in p.get("can", []), (r, p))
    h.phone_file("fail-check", "")
    r = h.ask("hello", options=["add"], limit=10)
    p = h.ask("ping")
    L.check("break: with no app-function service the option loads but can has no add",
            r and r.get("ok") is True and r.get("failed") == [] and "add" not in p.get("can", []), (r, p))
    (h.phone / "fail-check").unlink()
    r = h.ask("hello", options=["add"], limit=10)
    p = h.ask("ping")
    L.check("with the program answering its check again, add returns to can",
            r and r.get("ok") is True and "add" in p.get("can", []), (r, p))
finally:
    h.close()
    shutil.rmtree(WORK, ignore_errors=True)
L.finish()
