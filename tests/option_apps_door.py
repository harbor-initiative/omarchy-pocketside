#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The app's door: only uid 2000, only well-formed fields, each request once; Alerts.door's answer is checked, only
an activity whose creator is the alert's app or android is handed out; a broadcast, a missing link or another app's
link is gone; its Offer hook offers apps."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()
TIMEOUT = 120
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")

STUBS = {
    "android/content/ContentProvider.java": r'''package android.content;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
public abstract class ContentProvider {
    public boolean onCreate() { return true; }
    public Bundle call(String method, String arg, Bundle extras) { return null; }
    public abstract Cursor query(Uri uri, String[] projection, String selection, String[] args, String order);
    public abstract Uri insert(Uri uri, ContentValues values);
    public abstract int delete(Uri uri, String selection, String[] args);
    public abstract int update(Uri uri, ContentValues values, String selection, String[] args);
    public abstract String getType(Uri uri);
}
''',
    "android/content/ContentValues.java": "package android.content; public class ContentValues { }\n",
    "android/net/Uri.java": "package android.net; public class Uri { }\n",
    "android/database/Cursor.java": "package android.database; public interface Cursor { }\n",
    "android/os/Binder.java": r'''package android.os;
public class Binder {
    public static int uid = 2000;
    public static int getCallingUid() { return uid; }
}
''',
    "android/os/Bundle.java": r'''package android.os;
import java.util.HashMap;
import java.util.Map;
public class Bundle {
    private final Map<String, Object> map = new HashMap<>();
    public int size() { return map.size(); }
    public Object get(String key) { return map.get(key); }
    public Bundle putString(String key, String value) { map.put(key, value); return this; }
    public void putParcelable(String key, Object value) { map.put(key, value); }
    public Object getParcelable(String key) { return map.get(key); }
    public String getString(String key) { Object v = map.get(key); return v instanceof String ? (String) v : null; }
}
''',
    "android/app/PendingIntent.java": r'''package android.app;
public final class PendingIntent {
    public final String tag, creator;
    public final boolean activity;
    public PendingIntent(String tag, String creator, boolean activity) {
        this.tag = tag; this.creator = creator; this.activity = activity;
    }
    public boolean isActivity() { return activity; }
    public String getCreatorPackage() { return creator; }
}
''',
    "io/github/harbor_initiative/pocketside/Alerts.java": r'''package io.github.harbor_initiative.pocketside;
import android.app.PendingIntent;
public final class Alerts {
    public static final class Give {
        public String error;
        public PendingIntent link;
        public String pkg;
    }
    static Give next = new Give();
    static int calls;
    public static Give door(String boot, int number, int ver, String chat) { calls++; return next; }
}
''',
    "io/github/harbor_initiative/pocketside/Link.java": r'''package io.github.harbor_initiative.pocketside;
interface Link {
    interface Hook { default String can() { return null; } }
}
''',
    "io/github/harbor_initiative/pocketside/DoorCheck.java": r'''package io.github.harbor_initiative.pocketside;

import android.app.PendingIntent;
import android.os.Binder;
import android.os.Bundle;

public final class DoorCheck {
    static int passed, failed;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    static Bundle ask(String alert, String seen, String request) {
        Bundle b = new Bundle();
        if (alert != null) b.putString("alert", alert);
        if (seen != null) b.putString("seen", seen);
        if (request != null) b.putString("request", request);
        return b;
    }

    static int n;
    static String req() { return String.format("%032x", ++n); }
    static final String ALERT = "abcd1234:7", SEEN = "2.0123456789abcdef";

    static String door(int uid, String method, Bundle b) {
        Binder.uid = uid;
        try {
            Bundle r = new Door().call(method, null, b);
            if (r == null) return "null";
            if (r.get("link") != null) return "link";
            return String.valueOf(r.getString("error"));
        } catch (SecurityException e) {
            return "threw";
        }
    }

    static void give(String error, PendingIntent link, String pkg) {
        Alerts.Give g = new Alerts.Give();
        g.error = error; g.link = link; g.pkg = pkg;
        Alerts.next = g;
    }

    public static void main(String[] args) {
        PendingIntent good = new PendingIntent("open", "com.example.chat", true);
        give(null, good, "com.example.chat");
        check("uid 2000 with good fields gets the alert's link",
                door(2000, "link", ask(ALERT, SEEN, req())).equals("link"), "no link");

        for (int uid : new int[]{0, 1000, 10123}) {
            check("uid " + uid + " is refused before fields are read",
                    door(uid, "link", ask("junk", null, "x")).equals("threw"), "not refused");
            check("uid " + uid + " is refused with good fields too",
                    door(uid, "link", ask(ALERT, SEEN, req())).equals("threw"), "not refused");
        }

        String keep = req();
        String[][] bads = {
            {"00000000", SEEN}, {"nothing", SEEN}, {ALERT.replace(":", ""), SEEN},
            {ALERT.substring(0, 8) + ":0", SEEN}, {ALERT.substring(0, 8) + ":" + "9".repeat(10), SEEN},
            {"ABCDEF01" + ALERT.substring(8), SEEN}, {ALERT, "1"}, {ALERT, SEEN.replace(".", "")},
            {ALERT, "x.0123456789abcdef"}, {ALERT, SEEN + "0"}, {null, SEEN}, {ALERT, null},
        };
        for (String[] b : bads)
            check("bad fields: " + b[0] + " " + b[1], door(2000, "link", ask(b[0], b[1], keep)).equals("bad"), "not bad");
        Bundle extra = ask(ALERT, SEEN, req());
        extra.putString("again", "x");
        check("a fourth field is bad", door(2000, "link", extra).equals("bad"), "not bad");
        check("request in capitals is bad",
                door(2000, "link", ask(ALERT, SEEN, "ABCDEF".repeat(5) + "AB")).equals("bad"), "not bad");
        check("a 31-digit request is bad",
                door(2000, "link", ask(ALERT, SEEN, "0123456789abcdef0123456789abcde")).equals("bad"), "not bad");
        check("another method is bad", door(2000, "unlink", ask(ALERT, SEEN, req())).equals("bad"), "not bad");
        check("missing extras is bad", door(2000, "link", null).equals("bad"), "not bad");
        check("a refused shape did not use up its request", door(2000, "link", ask(ALERT, SEEN, keep)).equals("link"),
                "used up");
        check("the same request twice is repeat", door(2000, "link", ask(ALERT, SEEN, keep)).equals("repeat"),
                "not repeat");
        check("a second request for the same alert works", door(2000, "link", ask(ALERT, SEEN, req())).equals("link"),
                "refused");

        for (String error : new String[]{"gone", "changed", "no_open"}) {
            give(error, null, null);
            check("Alerts.door's error " + error + " is passed on",
                    door(2000, "link", ask(ALERT, SEEN, req())).equals(error), "not " + error);
        }
        give(null, null, "com.example.chat");
        check("no link is gone", door(2000, "link", ask(ALERT, SEEN, req())).equals("gone"), "not gone");
        give(null, new PendingIntent("broadcast", "com.example.chat", false), "com.example.chat");
        check("a broadcast is not given out", door(2000, "link", ask(ALERT, SEEN, req())).equals("gone"), "given out");
        give(null, new PendingIntent("other", "com.other", true), "com.example.chat");
        check("a link made by another app is gone",
                door(2000, "link", ask(ALERT, SEEN, req())).equals("gone"), "not gone");
        give(null, new PendingIntent("unknown", null, true), "com.example.chat");
        check("a link with no known maker is gone",
                door(2000, "link", ask(ALERT, SEEN, req())).equals("gone"), "not gone");
        PendingIntent system = new PendingIntent("system", "android", true);
        give(null, system, "com.example.chat");
        check("a link made by android passes", door(2000, "link", ask(ALERT, SEEN, req())).equals("link"), "refused");
        check("Offer.can() is apps", "apps".equals(new Door.Offer().can()), new Door.Offer().can());
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
''',
}

scratch = J.scratch() / "option-apps-door"
shutil.rmtree(scratch, ignore_errors=True)
src, out = scratch / "src", scratch / "classes"
src.mkdir(parents=True)
for name, text in STUBS.items():
    p = src / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
real_door = L.SRC / "phone" / "app" / "src" / "io" / "github" / "harbor_initiative" / "pocketside" / "Door.java"
shutil.copy(real_door, src / "io/github/harbor_initiative/pocketside/Door.java")
out.mkdir(parents=True)
sources = sorted(str(p) for p in src.rglob("*.java"))
javac = subprocess.run(["timeout", str(TIMEOUT), str(J.jdk_bin() / "javac"), "--release", "17", "-nowarn",
                        "-Xlint:-options", "-proc:none", "-encoding", "UTF-8", "-d", str(out), *sources],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
L.check("the door and its stand-ins compile", javac.returncode == 0, (javac.stdout + javac.stderr)[-800:].strip())
if javac.returncode == 0:
    p = subprocess.run(["timeout", str(TIMEOUT), str(J.jdk_bin() / "java"), "-Xmx700m", "-cp", str(out),
                        "io.github.harbor_initiative.pocketside.DoorCheck"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    lines = p.stdout.splitlines()
    summary = [x for x in lines if x.startswith("checks ")]
    for x in lines:
        if x.startswith("ok "):
            L.check(x[3:], True)
        elif x.startswith("FAIL "):
            name, _, note = x[5:].partition(": ")
            L.check(name, False, note)
    counted = CHECK_LINE.fullmatch(summary[-1]) if summary else None
    L.check("the checks run to their end", counted is not None and p.returncode == 0 and int(counted[2]) == 0
            and int(counted[1]) >= 25, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-300:]))
L.finish()
