#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The apps option's phone part, on a computer with a stand-in AppsDevice: hello loads Option_apps and apps is in
can; app-start takes only the published argument list, one server at a time, darkens the panel and leaves a
dead-man behind; app-open refuses a locked phone itself and reports locked/profile/ok; screen-stop restores the
panel, puts the phone to sleep and removes the copied server jar; no dismiss-keyguard call is in the dex."""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

ARGS = ["5.0.1", "scid=1a2b3c4d", "log_level=info", "video_bit_rate=8000000", "audio=false", "max_fps=60",
        "tunnel_forward=true", "clipboard_autosync=false", "cleanup=false", "new_display=621x1344/270",
        "display_ime_policy=local", "vd_system_decorations=false", "keep_active=true"]
OPEN = {"alert": "abcd1234:4", "seen": "2.made-up-chat", "package": "com.example.chat"}
SERVER = r'''#!/bin/sh
mkdir -p "$PK_CALLS"
{ printf "app_process"; for a in "$@"; do printf "\037%s" "$a"; done; printf "\n"; } >> "$PK_CALLS/calls.log"
{ printf "app_process-env\037CLASSPATH=%s\n" "$CLASSPATH"; } >> "$PK_CALLS/calls.log"
printf '[server] INFO: New display: 620x1344/270 (id=42)\n'
exec sleep 60
'''
INPUT = r'''#!/bin/sh
mkdir -p "$PK_CALLS"
{ printf "input"; for a in "$@"; do printf "\037%s" "$a"; done; printf "\n"; } >> "$PK_CALLS/calls.log"
exit 0
'''
STAND_IN = r'''import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import org.json.*;

final class AppsDevice implements Apps.Phone {
    private static final File DIR = new File(System.getenv("PK_PHONE"));
    private static final File LOG = new File(System.getenv("PK_CALLS"), "java.log");

    static synchronized JSONObject state() throws Exception {
        File f = new File(DIR, "phone.json");
        if (!f.exists()) return new JSONObject();
        return new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
    }

    static synchronized void save(JSONObject o) throws Exception {
        File t = new File(DIR, "phone.java");
        Files.write(t.toPath(), o.toString().getBytes(StandardCharsets.UTF_8));
        if (!t.renameTo(new File(DIR, "phone.json"))) throw new IOException("rename");
    }

    static synchronized void note(String s) {
        try {
            LOG.getParentFile().mkdirs();
            Files.write(LOG.toPath(), (s + "\n").getBytes(StandardCharsets.UTF_8),
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException ignored) { }
    }

    static JSONObject look(String method) throws Exception {
        JSONObject s = state();
        if (method.equals(s.optString("fail"))) throw new RuntimeException("made-up failure");
        return s;
    }

    public boolean awake() throws Exception { return look("awake").optBoolean("awake", true); }
    public boolean locked() throws Exception { return look("locked").optBoolean("locked", false); }
    public boolean ringing() throws Exception { return look("ringing").optBoolean("ringing", false); }
    public boolean buttonSlept() throws Exception { return look("button").optBoolean("button", false); }

    public void wake() throws Exception {
        synchronized (AppsDevice.class) { save(look("wake").put("awake", true)); }
        note("wake");
    }

    public List<Apps.Task> tasks() throws Exception {
        JSONObject s = look("tasks");
        List<Apps.Task> out = new ArrayList<>();
        JSONArray a = s.optJSONArray("tasks");
        if (a != null) for (int i = 0; i < a.length(); i++) {
            JSONArray t = a.optJSONArray(i);
            out.add(new Apps.Task(t.optInt(0), t.optInt(1), t.optString(2)));
        }
        return out;
    }

    public Apps.Door door(String alert, String seen, String request) throws Exception {
        note("door " + alert + " " + seen);
        JSONObject s = look("door");
        JSONObject d = s.optJSONObject("door");
        if (d == null) return new Apps.Door(null, "L1");
        return new Apps.Door(d.has("error") ? d.getString("error") : null, d.has("link") ? d.getString("link") : null);
    }

    public void send(Object link, int display) throws Exception {
        note("send " + link + " " + display);
        synchronized (AppsDevice.class) {
            JSONObject s = look("send");
            JSONArray all = new JSONArray(), had = s.optJSONArray("tasks");
            if (had != null) for (int i = 0; i < had.length(); i++) all.put(had.opt(i));
            all.put(new JSONArray().put(11).put(display).put("com.example.chat"));
            save(s.put("tasks", all));
        }
    }
}
'''
work = Path(tempfile.mkdtemp(prefix="option-apps-bridge-", dir=str(J.scratch())))
(work / "AppsDevice.java").write_text(STAND_IN)
h = hub.Hub().start(options=[])
try:
    src = sorted((L.SRC / "options" / "apps" / "phone").glob("*.java"))
    h.install("apps", [p for p in src if p.name != "AppsDevice.java"] + [work / "AppsDevice.java"])
    (h.bridge / "scrcpy-server.jar").write_bytes(b"made-up jar")
    (h.root / "bin" / "app_process").write_text(SERVER)
    (h.root / "bin" / "app_process").chmod(0o755)
    (h.root / "bin" / "input").write_text(INPUT)
    (h.root / "bin" / "input").chmod(0o755)
    h.phone_file("phone.json", {"awake": False, "locked": False, "ringing": False, "button": False,
                                "tasks": [[1, 0, "com.example.home"]]})
    r = h.ask("hello", options=["apps"])
    L.check("hello loads the apps option from its own dex", r and r.get("ok") is True and r.get("failed") == [], r)
    p = h.ask("ping")
    L.check("ping lists apps in can", p and "apps" in p.get("can", []), p and p.get("can"))

    # bad app-start fields: nothing starts
    def tickets(n=2):
        return [f"{i + 1:032x}" for i in range(n)]

    bad_args = [
        ("no version", ARGS[1:]),
        ("empty", []),
        ("too few", ARGS[:5]),
        ("unknown key", ARGS + ["stay_awake=true"]),
        ("cleanup true", [a if not a.startswith("cleanup=") else "cleanup=true" for a in ARGS]),
        ("audio true", [a if not a.startswith("audio=") else "audio=true" for a in ARGS]),
        ("missing scid", [a for a in ARGS if not a.startswith("scid=")]),
        ("duplicate max_fps", ARGS + ["max_fps=30"]),
        ("not a string", ARGS + [5]),
        ("too long", ARGS + ["video_codec=" + "h264" * 20]),
    ]
    for what, args in bad_args:
        rr = h.ask("app-start", args=args, tickets=tickets())
        L.check(f"app-start refuses {what}", rr and rr.get("ok") is False and rr.get("error") == "bad_argument", rr)
    rr = h.ask("app-start", args=ARGS, tickets=["1" * 32])
    L.check("app-start refuses one ticket", rr and rr.get("ok") is False and rr.get("error") == "bad_argument", rr)
    rr = h.ask("app-start", args=ARGS, tickets=tickets(), extra=1)
    L.check("app-start refuses another field", rr and rr.get("ok") is False and rr.get("error") == "bad_argument", rr)
    for bad in (None, {}, {**OPEN, "extra": 1}, {**OPEN, "package": "nodot"}, {**OPEN, "alert": ""},
                {**OPEN, "seen": "a\nb"}):
        rr = h.ask("app-open", open=bad)
        L.check(f"app-open refuses {json.dumps(bad)[:50]}", rr and rr.get("ok") is False
                and rr.get("error") == "bad_argument", rr)
    rr = h.ask("app-open", open=OPEN, locked=False)
    L.check("app-open refuses a locked field", rr and rr.get("ok") is False and rr.get("error") == "bad_argument", rr)
    rr = h.ask("app-open", open=OPEN)
    L.check("app-open with no window is no_window",
            rr and rr.get("ok") is False and rr.get("error") == "no_window", rr)
    time.sleep(0.3)
    L.check("none of the refused requests touched the phone",
            not h.calls_of("app_process") and not (h.calls / "java.log").exists())
    L.check("the phone's own calls log is still empty",
            not (h.calls / "java.log").exists() or (h.calls / "java.log").read_text() == "",
            (h.calls / "java.log").read_text() if (h.calls / "java.log").exists() else "")

    # a real start: args list, panel dark, dead-man, app-ready
    sid = "1111111111111111"
    m = h.ask("app-start", rid=sid, args=ARGS, tickets=tickets())
    L.check("app-start is taken", m and m.get("ok") is True, m)
    L.check("app-ready comes after the server names its display",
            h.wait(lambda: next((x for x in h.signals if x.get("type") == "app-ready" and x.get("of") == sid), None), 8))
    rows = h.calls_of("app_process")
    L.check("the server is given exactly the published arguments",
            len(rows) == 1 and rows[0][1:] == ["/", "com.genymobile.scrcpy.Server", *ARGS], rows)
    L.check("the server copy is the core name server-run.jar, with the server's bytes",
            (h.bridge / "server-run.jar").exists() and (h.bridge / "server-run.jar").read_bytes() == b"made-up jar")
    L.check("the phone is woken and its panel darkened",
            "wake" in (h.calls / "java.log").read_text() and ["cmd", "display", "power-off", "0"] in h.calls_of("cmd"),
            ((h.calls / "java.log").read_text(), h.calls_of("cmd")))
    dead = []
    for pth in Path("/proc").iterdir():
        if pth.name.isdigit():
            try:
                if b"last=light" in (pth / "cmdline").read_bytes():
                    dead.append(pth.name)
            except OSError:
                pass
    L.check("a dead-man shell outlives the bridge while the window is up", bool(dead), dead)
    with h.cond:
        h.replies.pop(sid, None)
    rr = h.ask("app-start", rid=sid, args=ARGS, tickets=tickets())
    L.check("the same app-start id again is repeat", rr and rr.get("ok") is False and rr.get("error") == "repeat", rr)

    # app-open: ok; the door is asked for the alert's link and it is sent to our display
    oid = "2222222222222222"
    rr = h.ask("app-open", rid=oid, open=OPEN)
    L.check("app-open with a known id is taken", rr and rr.get("ok") is True, rr)
    op = h.signal(lambda m: m.get("type") == "opened" and m.get("of") == oid, 8)
    L.check("opened reports ok for the alert's link",
            op is not None and op.get("result") == "ok" and op.get("moved") is False, op)
    jl = (h.calls / "java.log").read_text()
    L.check("the door was asked and the link sent to display 42",
            "door abcd1234:4 2.made-up-chat" in jl and "send L1 42" in jl, jl)

    # a phone that locks: the bridge refuses the open itself
    h.phone_file("phone.json", {"awake": True, "locked": True, "ringing": False, "button": False,
                                "tasks": [[1, 0, "com.example.home"]]})
    before = len([x for x in jl.splitlines() if x.startswith("send ")])
    oid = "3333333333333333"
    rr = h.ask("app-open", rid=oid, open=OPEN)
    op = h.signal(lambda m: m.get("type") == "opened" and m.get("of") == oid, 8)
    L.check("a locked phone gives opened locked and no link is sent",
            rr and rr.get("ok") is True and op is not None and op.get("result") == "locked"
            and len([x for x in (h.calls / "java.log").read_text().splitlines() if x.startswith("send ")]) == before,
            (rr, op, (h.calls / "java.log").read_text()))

    # profile: nothing started
    h.phone_file("phone.json", {"awake": True, "locked": False, "door": {"error": "profile"},
                                "tasks": [[1, 0, "com.example.home"]]})
    oid = "4444444444444444"
    h.ask("app-open", rid=oid, open=OPEN)
    op = h.signal(lambda m: m.get("type") == "opened" and m.get("of") == oid, 8)
    L.check("a profile alert reports profile", op is not None and op.get("result") == "profile", op)

    # screen-stop: panel restored, phone slept, jar gone, dead-man gone, server ended once
    rr = h.ask("screen-stop")
    L.check("screen-stop is answered ok", rr and rr.get("ok") is True, rr)
    ended = h.wait(lambda: (h.replies.get(sid) or {}).get("ended") is True, 8)
    L.check("the app server's window ends once with ended true", bool(ended), h.replies.get(sid))
    time.sleep(0.5)
    L.check("the panel is restored and the phone put to sleep",
            ["cmd", "display", "power-reset", "0"] in h.calls_of("cmd")
            and ["input", "keyevent", "223"] in h.calls_of("input"),
            (h.calls_of("cmd"), h.calls_of("input")))
    L.check("the copied server jar is removed", not (h.bridge / "server-run.jar").exists())
    left = []
    for pth in Path("/proc").iterdir():
        if pth.name.isdigit():
            try:
                if b"last=light" in (pth / "cmdline").read_bytes():
                    left.append(pth.name)
            except OSError:
                pass
    L.check("the dead-man is gone with the window", not left, left)
    dex = h.bridge / "option-apps.dex"
    L.check("break: no dismiss-keyguard call is in option-apps.dex",
            dex.exists() and b"dismiss" not in dex.read_bytes(), dex)
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
