#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera notice in the app: Filming answers camera on with ok only when the notice stands, shows "Your computer
is using the camera" with Stop and a swipe intent on the lock screen, answers no_notice when notifications are off,
sends camera stop true on the Stop button and on a swipe, takes the notice down on listening false, forget, reset and
at the app's start, and has no old Hook.stop."""
import json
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
import app_link as K  # noqa: E402

TIMEOUT = 120
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")

NOTIFICATION = r'''package android.app;
import android.content.Context;
import android.content.Intent;
import android.os.Parcelable;
import java.util.ArrayList;
import java.util.List;
public class Notification {
    public static final int VISIBILITY_PUBLIC = 1;
    public static final int FLAG_ONGOING_EVENT = 2;
    public String title, text, channel;
    public int flags, visibility, icon;
    public long when;
    public boolean showWhen, usesChronometer, ongoing;
    public PendingIntent contentIntent, deleteIntent;
    public final List<Action> actions = new ArrayList<>();
    public static class Action {
        public final int icon;
        public final CharSequence title;
        public final PendingIntent actionIntent;
        Action(int icon, CharSequence title, PendingIntent pi) { this.icon = icon; this.title = title; this.actionIntent = pi; }
        public static class Builder {
            private final int icon; private final CharSequence title; private final PendingIntent pi;
            public Builder(int icon, CharSequence title, PendingIntent pi) { this.icon = icon; this.title = title; this.pi = pi; }
            public Action build() { return new Action(icon, title, pi); }
        }
    }
    public static class Builder {
        private final Notification n = new Notification();
        public Builder(Context c, String channel) { n.channel = channel; }
        public Builder setSmallIcon(int icon) { n.icon = icon; return this; }
        public Builder setContentTitle(CharSequence t) { n.title = t == null ? null : t.toString(); return this; }
        public Builder setOngoing(boolean on) { n.ongoing = on; if (on) n.flags |= FLAG_ONGOING_EVENT; return this; }
        public Builder setVisibility(int v) { n.visibility = v; return this; }
        public Builder setWhen(long w) { n.when = w; return this; }
        public Builder setShowWhen(boolean on) { n.showWhen = on; return this; }
        public Builder setUsesChronometer(boolean on) { n.usesChronometer = on; return this; }
        public Builder setDeleteIntent(PendingIntent pi) { n.deleteIntent = pi; return this; }
        public Builder addAction(Action a) { n.actions.add(a); return this; }
        public Notification build() { return n; }
    }
}
'''

CHANNEL = r'''package android.app;
public class NotificationChannel {
    public static final int IMPORTANCE_DEFAULT = 3;
    private final String id;
    private CharSequence name;
    private int importance;
    public boolean sound, vibration, badge;
    public NotificationChannel(String id, CharSequence name, int importance) {
        this.id = id; this.name = name; this.importance = importance;
    }
    public String getId() { return id; }
    public CharSequence getName() { return name; }
    public int getImportance() { return importance; }
    public void setImportance(int i) { importance = i; }
    public void setSound(android.net.Uri u, android.media.AudioAttributes a) { sound = u != null; }
    public void enableVibration(boolean on) { vibration = on; }
    public void setShowBadge(boolean on) { badge = on; }
}
'''

MANAGER = r'''package android.app;
import android.service.notification.StatusBarNotification;
import java.util.*;
public class NotificationManager {
    public static final int IMPORTANCE_DEFAULT = 3, IMPORTANCE_NONE = 0;
    public static volatile boolean enabled = true;
    public static volatile boolean notified = true;
    public static final Map<String, NotificationChannel> channels = Collections.synchronizedMap(new LinkedHashMap<>());
    public static final Map<String, Notification> active = Collections.synchronizedMap(new LinkedHashMap<>());
    public static void reset() { enabled = true; notified = true; channels.clear(); active.clear(); }
    public boolean areNotificationsEnabled() { return enabled; }
    public void createNotificationChannel(NotificationChannel c) {
        NotificationChannel old = channels.get(c.getId());
        if (old != null && old.getImportance() == IMPORTANCE_NONE) return;
        channels.put(c.getId(), c);
    }
    public NotificationChannel getNotificationChannel(String id) { return channels.get(id); }
    public void notify(String tag, int id, Notification n) { if (notified) active.put(tag + "/" + id, n); }
    public void cancel(String tag, int id) { active.remove(tag + "/" + id); }
    public StatusBarNotification[] getActiveNotifications() {
        List<StatusBarNotification> out = new ArrayList<>();
        synchronized (active) {
            for (Map.Entry<String, Notification> e : active.entrySet()) {
                String[] p = e.getKey().split("/", 2);
                out.add(new StatusBarNotification(p[0], Integer.parseInt(p[1]), e.getValue()));
            }
        }
        return out.toArray(new StatusBarNotification[0]);
    }
    public boolean isNotificationListenerAccessGranted(android.content.ComponentName c) { return true; }
}
'''

STATUS = r'''package android.service.notification;
import android.app.Notification;
public class StatusBarNotification {
    private final String tag; private final int id; private final Notification n;
    public StatusBarNotification(String tag, int id, Notification n) { this.tag = tag; this.id = id; this.n = n; }
    public String getTag() { return tag; }
    public int getId() { return id; }
    public Notification getNotification() { return n; }
}
'''

PENDING = r'''package android.app;
import android.content.Context;
import android.content.Intent;
public final class PendingIntent {
    public static final int FLAG_IMMUTABLE = 1, FLAG_UPDATE_CURRENT = 2;
    public final Intent intent;
    public final int requestCode, flags;
    public PendingIntent(Intent intent, int requestCode, int flags) {
        this.intent = intent; this.requestCode = requestCode; this.flags = flags;
    }
    public static PendingIntent getBroadcast(Context c, int requestCode, Intent intent, int flags) {
        return new PendingIntent(intent, requestCode, flags);
    }
    public Intent getIntent() { return intent; }
}
'''

INTENT = r'''package android.content;
import android.os.Parcelable;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
public class Intent {
    public static final String ACTION_BATTERY_CHANGED = "android.intent.action.BATTERY_CHANGED";
    public static final String ACTION_SEND = "android.intent.action.SEND";
    public static final String ACTION_SEND_MULTIPLE = "android.intent.action.SEND_MULTIPLE";
    public static final String EXTRA_STREAM = "android.intent.extra.STREAM";
    public static final String EXTRA_TEXT = "android.intent.extra.TEXT";
    public static final int FLAG_GRANT_READ_URI_PERMISSION = 1;
    private String action;
    private ComponentName component;
    private final Map<String, Object> extras = new HashMap<>();
    public Intent() { }
    public Intent(String action) { this.action = action; }
    public Intent(Context c, Class<?> cls) { this.component = new ComponentName(c, cls); }
    public Intent setAction(String action) { this.action = action; return this; }
    public String getAction() { return action; }
    public ComponentName getComponent() { return component; }
    public Intent putExtra(String name, int value) { extras.put(name, value); return this; }
    public Intent putExtra(String name, boolean value) { extras.put(name, value); return this; }
    public Intent putExtra(String name, String value) { extras.put(name, value); return this; }
    public int getIntExtra(String name, int fallback) { Object v = extras.get(name); return v instanceof Integer ? (Integer) v : fallback; }
    public boolean getBooleanExtra(String name, boolean fallback) { Object v = extras.get(name); return v instanceof Boolean ? (Boolean) v : fallback; }
    public String getStringExtra(String name) { Object v = extras.get(name); return v instanceof String ? (String) v : null; }
    public Intent addFlags(int f) { return this; }
    public <T extends Parcelable> ArrayList<T> getParcelableArrayListExtra(String name, Class<T> c) { return null; }
    public <T extends Parcelable> T getParcelableExtra(String name, Class<T> c) { return null; }
}
'''

CHECK = r'''package io.github.harbor_initiative.pocketside;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;

public final class FilmingCheck {
    static int passed, failed;
    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }
    static JSONObject readUntil(Computer.Session s, java.util.function.Predicate<JSONObject> ok, List<JSONObject> seen)
            throws Exception {
        long end = System.currentTimeMillis() + 6000;
        try {
            while (System.currentTimeMillis() < end) {
                String l = s.line();
                if (l == null) return null;
                JSONObject m = new JSONObject(l);
                seen.add(m);
                if (ok.test(m)) return m;
            }
        } catch (java.io.IOException e) { return null; }
        return null;
    }
    static Notification notice() {
        for (Notification n : NotificationManager.active.values()) return n;
        return null;
    }
    static JSONObject awaitStop(Computer.Session s) throws Exception {
        List<JSONObject> seen = new ArrayList<>();
        return readUntil(s, m -> "camera".equals(m.optString("type")) && m.optBoolean("stop"), seen);
    }
    public static void main(String[] args) throws Exception {
        try {
            Path dir = Paths.get(args[0]);
            KeyStore phoneStore = KeyStore.getInstance("PKCS12");
            try (InputStream in = Files.newInputStream(dir.resolve("phone.p12"))) {
                phoneStore.load(in, Computer.PASS.toCharArray());
            }
            X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
            KeyStore compStore = KeyStore.getInstance("PKCS12");
            try (InputStream in = Files.newInputStream(dir.resolve("computer.p12"))) {
                compStore.load(in, Computer.PASS.toCharArray());
            }
            X509Certificate compCert = (X509Certificate) compStore.getCertificate("computer");
            Computer comp = new Computer(dir, phone);
            NotificationManager.reset();
            FakeContext ctx = new FakeContext("0.1.0");
            Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", comp.port())
                    .putString("cert", Base64.getEncoder().encodeToString(compCert.getEncoded())).commit();
            Filming hook = new Filming();
            check("Filming offers camera in the greeting", "camera".equals(hook.can()), hook.can());
            Link.hooks.add(hook);
            Link.WAIT = new int[]{0, 1, 2};
            check("Hook has no old stop method", !hasMethod(Filming.class, "stop", Link.class), "stop exists");
            check("Hook takes the options list", hasMethod(Filming.class, "options", java.util.List.class), "no options");
            Link.start(ctx);
            Computer.Session s = comp.next(10000);
            check("the app connects to the made-up computer", s != null, "no connection");
            if (s == null) return;
            s.timeout(6000);
            s.say("{\"v\":1,\"proto\":1,\"who\":\"computer\",\"stream\":\"control\"}");
            List<JSONObject> seen = new ArrayList<>();
            JSONObject appHello = readUntil(s, m -> "hello".equals(m.optString("type")), seen);
            JSONArray can = appHello == null ? null : appHello.optJSONArray("can");
            boolean hasCam = false;
            for (int i = 0; can != null && i < can.length(); i++) hasCam |= "camera".equals(can.optString(i));
            check("the app's hello offers camera", hasCam, appHello);
            s.say("{\"do\":\"hello\",\"id\":\"0000000000000001\",\"options\":[\"camera\"]}");
            JSONObject helloReply = readUntil(s, m -> "0000000000000001".equals(m.optString("re")), seen);
            check("the computer's hello with camera enables camera commands",
                    helloReply != null && helloReply.optBoolean("ok"), helloReply);

            // camera on shows the notice, answers ok, and the notice has the Stop action and swipe intent
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"1111111111111111\",\"on\":true}");
            JSONObject on = readUntil(s, m -> "1111111111111111".equals(m.optString("re")), seen);
            Notification n = notice();
            check("camera on answers ok only with the notice standing", on != null && on.optBoolean("ok") && n != null, seen);
            check("the notice says Your computer is using the camera, ongoing, public and on the lock screen",
                    n != null && "Your computer is using the camera".equals(n.title) && n.ongoing
                    && n.visibility == Notification.VISIBILITY_PUBLIC && n.showWhen && n.usesChronometer, n == null ? null : n.title);
            check("break: notice carries a Stop action and a swipe delete intent to our receiver",
                    n != null && n.actions.size() == 1 && "Stop".equals(n.actions.get(0).title.toString())
                    && n.deleteIntent != null && n.actions.get(0).actionIntent != null
                    && n.actions.get(0).actionIntent.intent.getAction().equals(Filming.STOP)
                    && n.deleteIntent.intent.getAction().equals(Filming.STOP), n == null ? null : n.actions.size());
            check("the notice text is the plain computer sentence", n != null
                    && "Your computer is using the camera".equals(n.title), n == null ? null : n.title);

            // bad_argument
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"2222222222222222\",\"on\":\"yes\"}");
            JSONObject bad = readUntil(s, m -> "2222222222222222".equals(m.optString("re")), seen);
            check("camera on with a non-bool is bad_argument", bad != null && !bad.optBoolean("ok")
                    && "bad_argument".equals(bad.optString("error")), seen);
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"3333333333333333\",\"on\":true,\"extra\":1}");
            JSONObject extra = readUntil(s, m -> "3333333333333333".equals(m.optString("re")), seen);
            check("camera with an extra field is bad_argument", extra != null && "bad_argument".equals(extra.optString("error")), seen);

            // swipe: delete intent is a Stop, notice goes, and camera stop true goes to the computer
            Notification swipe = notice();
            new Filming.Stop().onReceive(ctx, swipe.deleteIntent.intent);
            check("break: swiping the notice away takes it down", notice() == null, notice());
            JSONObject swipeStop = awaitStop(s);
            check("break: Stop not sent on swipe: a swiped notice sends camera stop true",
                    swipeStop != null && swipeStop.optBoolean("stop") == true, swipeStop);

            // notice refused when notifications are off, and when the channel is none
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"4444444444444444\",\"on\":true}");
            JSONObject on2 = readUntil(s, m -> "4444444444444444".equals(m.optString("re")), seen);
            check("camera on again answers ok after the Stop", on2 != null && on2.optBoolean("ok") && notice() != null, seen);
            Notification action = notice();
            new Filming.Stop().onReceive(ctx, action.actions.get(0).actionIntent.intent);
            check("the Stop action also sends camera stop true and takes the notice down",
                    notice() == null && awaitStop(s) != null, notice());

            NotificationManager.enabled = false;
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"5555555555555555\",\"on\":true}");
            JSONObject denied = readUntil(s, m -> "5555555555555555".equals(m.optString("re")), seen);
            check("with notifications off camera on answers no_notice and shows nothing",
                    denied != null && !denied.optBoolean("ok") && "no_notice".equals(denied.optString("error"))
                    && notice() == null, seen);
            NotificationManager.enabled = true;
            NotificationManager.channels.put("camera", new NotificationChannel("camera", "Camera in use", 0));
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"6666666666666666\",\"on\":true}");
            JSONObject offChannel = readUntil(s, m -> "6666666666666666".equals(m.optString("re")), seen);
            check("a channel with importance none answers no_notice", offChannel != null
                    && "no_notice".equals(offChannel.optString("error")) && notice() == null, seen);
            NotificationManager.channels.remove("camera");

            // camera off takes the notice down and answers ok
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"7777777777777777\",\"on\":true}");
            readUntil(s, m -> "7777777777777777".equals(m.optString("re")), seen);
            check("camera is on before off", notice() != null, notice());
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"8888888888888888\",\"on\":false}");
            JSONObject off = readUntil(s, m -> "8888888888888888".equals(m.optString("re")), seen);
            check("camera off answers ok and takes the notice down", off != null && off.optBoolean("ok") && notice() == null, seen);

            // a wrong action on the receiver does nothing
            s.say("{\"do\":\"camera\",\"id\":\"9999999999999999\",\"on\":true}");
            readUntil(s, m -> "9999999999999999".equals(m.optString("re")), new ArrayList<>());
            check("camera is on before the wrong broadcast", notice() != null, notice());
            new Filming.Stop().onReceive(ctx, new Intent("something.else"));
            check("a broadcast with another action is no Stop", notice() != null, notice());

            // options without camera: the notice goes and a later on true is off, while off is still accepted
            seen.clear();
            s.say("{\"do\":\"hello\",\"id\":\"cccccccccccccccc\",\"options\":[]}");
            JSONObject removed = readUntil(s, m -> "cccccccccccccccc".equals(m.optString("re")), seen);
            check("hello without camera takes the camera notice down",
                    removed != null && removed.optBoolean("ok") && notice() == null, notice());
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"dddddddddddddddd\",\"on\":true}");
            JSONObject offNow = readUntil(s, m -> "dddddddddddddddd".equals(m.optString("re")), seen);
            check("break: option off: camera on after removal answers off and shows no notice",
                    offNow != null && !offNow.optBoolean("ok") && "off".equals(offNow.optString("error"))
                    && notice() == null, seen);
            seen.clear();
            s.say("{\"do\":\"camera\",\"id\":\"eeeeeeeeeeeeeeee\",\"on\":false}");
            JSONObject offStill = readUntil(s, m -> "eeeeeeeeeeeeeeee".equals(m.optString("re")), seen);
            check("camera off is still accepted while the option is off",
                    offStill != null && offStill.optBoolean("ok"), seen);
            s.say("{\"do\":\"hello\",\"id\":\"ffffffffffffffff\",\"options\":[\"camera\"]}");
            readUntil(s, m -> "ffffffffffffffff".equals(m.optString("re")), new ArrayList<>());

            // listening false, reset and forget take the notice down
            hook.listening(Link.now(), false);
            check("notification access gone takes the notice down", notice() == null, notice());
            s.say("{\"do\":\"camera\",\"id\":\"aaaaaaaaaaaaaaaa\",\"on\":true}");
            readUntil(s, m -> "aaaaaaaaaaaaaaaa".equals(m.optString("re")), new ArrayList<>());
            hook.reset(ctx);
            check("Hook.reset takes the notice down", notice() == null, notice());
            s.say("{\"do\":\"camera\",\"id\":\"bbbbbbbbbbbbbbbb\",\"on\":true}");
            readUntil(s, m -> "bbbbbbbbbbbbbbbb".equals(m.optString("re")), new ArrayList<>());
            hook.forget(Link.now());
            check("Hook.forget takes the notice down", notice() == null, notice());
            NotificationManager.active.put("camera/7", new Notification());
            Filming.clearLeftover(ctx);
            check("clearLeftover at the app start cancels a notice a killed app left",
                    NotificationManager.active.isEmpty(), NotificationManager.active);
            s.close();
            comp.close();
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
    static boolean hasMethod(Class<?> c, String name, Class<?>... args) {
        try { c.getMethod(name, args); return true; } catch (NoSuchMethodException e) { return false; }
    }
}
'''

def timed(cmd):
    p = subprocess.run(["timeout", str(TIMEOUT), *map(str, cmd)], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    return None if p.returncode == 124 else p


def step(what, cmd):
    p = timed(cmd)
    if p is None:
        L.check(what, False, f"stopped after {TIMEOUT} s")
        L.finish()
    if p.returncode != 0:
        L.check(what, False, (p.stdout + p.stderr)[-1200:].strip())
        L.finish()
    return p


def main():
    scratch = J.scratch() / "option-camera-app"
    shutil.rmtree(scratch, ignore_errors=True)
    keys, gen, out = scratch / "keys", scratch / "gen", scratch / "classes"
    keys.mkdir(parents=True)
    gen.mkdir(parents=True)
    plat = K.platform_jar()
    K.make_keys(keys)
    K.write_r(gen / "R.java")
    K.write_texts(gen / "Texts.java")
    over = gen / "over"
    for rel, text in {
        "android/app/Notification.java": NOTIFICATION,
        "android/app/NotificationChannel.java": CHANNEL,
        "android/app/NotificationManager.java": MANAGER,
        "android/app/PendingIntent.java": PENDING,
        "android/service/notification/StatusBarNotification.java": STATUS,
        "android/content/Intent.java": INTENT,
    }.items():
        p = over / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    check_file = gen / "FilmingCheck.java"
    check_file.write_text(CHECK, encoding="utf-8")
    javac = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-encoding", "UTF-8",
             "-d"]
    step("the made-up library compiles", [*javac, out / "org", *sorted((HERE / "_java/org").rglob("*.java"))])
    needed = ["Filming.java", "Link.java", "Json.java", "Keys.java", "Wire.java", "Outbox.java", "Send.java"]
    step("the app's classes compile", [*javac, out / "main", *[K.SRC / n for n in needed], gen / "R.java",
                                      gen / "Texts.java", "-cp", f"{out / 'org'}:{plat}"])
    shared = sorted((HERE / "_java/app/android").rglob("*.java"))
    step("the stand-ins compile", [*javac, out / "standin", *shared, "-cp", out / "org"])
    step("the notification overrides compile", [*javac, out / "override", *sorted(over.rglob("*.java")),
                                               "-cp", f"{out / 'standin'}:{plat}"])
    step("the context, computer and check compile",
         [*javac, out / "test", HERE / "_java/app/link/FakeContext.java", HERE / "_java/app/link/FakeKeyStore.java",
          HERE / "_java/app/link/Computer.java", check_file,
          "-cp", f"{out / 'override'}:{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"])
    path = f"{out / 'test'}:{out / 'override'}:{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"
    p = timed([J.jdk_bin() / "java", "-Xmx700m", "-cp", path,
               "io.github.harbor_initiative.pocketside.FilmingCheck", keys])
    if p is None:
        L.check("the checks run to their end", False, f"stopped after {TIMEOUT} s")
        L.finish()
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
            and int(counted[1]) >= 12, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-400:]))


if __name__ == "__main__":
    main()
    L.finish()
