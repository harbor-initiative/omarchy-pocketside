#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The ring app part with stand-ins for AudioManager, MediaPlayer and Handler: ring saves the alarm volume, sets it
to full, plays the alarm looping for 30 s, stops by itself and puts the volume back; a person's change meanwhile is
kept; a killed app has its volume put back at the next start; the hook answers ring, bad_argument and off, starts
and stops the service, sends ringing, and stops when the option is gone, forgotten or reset. Breaks checked: volume
left high, ring without end."""
import hashlib
import json
import os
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

CONTEXT = """package android.content;

import android.content.pm.PackageManager;

public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public abstract Context getApplicationContext();
    public abstract String getPackageName();
    public abstract PackageManager getPackageManager();
    public abstract SharedPreferences getSharedPreferences(String name, int mode);
    public abstract <T> T getSystemService(Class<T> serviceClass);
    public abstract Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter);
    public abstract void unregisterReceiver(BroadcastReceiver receiver);
    public int checkSelfPermission(String permission) { return -1; }
    public ContentResolver getContentResolver() { throw new UnsupportedOperationException("getContentResolver"); }
    public ComponentName startForegroundService(Intent service) { throw new UnsupportedOperationException("startForegroundService"); }
    public boolean stopService(Intent service) { return false; }
    public String getString(int resId, Object... formatArgs) { throw new UnsupportedOperationException("getString"); }
    public String getString(int resId) { return getString(resId, new Object[0]); }
}
"""

HANDLER = """package android.os;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class Handler {
    public static final class Task {
        public final long delay;
        public final Runnable run;
        public boolean cancelled;
        Task(long delay, Runnable run) { this.delay = delay; this.run = run; }
        public void fire() { if (!cancelled) run.run(); }
    }
    public static final List<Handler> all = Collections.synchronizedList(new ArrayList<>());
    public final List<Task> tasks = Collections.synchronizedList(new ArrayList<>());
    public Handler(Looper looper) { all.add(this); }
    public boolean post(Runnable r) { tasks.add(new Task(0, r)); return true; }
    public boolean postDelayed(Runnable r, long delay) { tasks.add(new Task(delay, r)); return true; }
    public void removeCallbacksAndMessages(Object token) { tasks.clear(); }
    public Task last() { synchronized (tasks) { return tasks.isEmpty() ? null : tasks.get(tasks.size() - 1); } }
}
"""

AUDIO_MANAGER = """package android.media;

import java.util.ArrayList;
import java.util.List;

public class AudioManager {
    public static final int STREAM_ALARM = 4;
    public int min = 0, max = 7, volume = 3;
    public final List<String> calls = new ArrayList<>();
    public int getStreamMinVolume(int stream) { return min; }
    public int getStreamMaxVolume(int stream) { return max; }
    public int getStreamVolume(int stream) { return volume; }
    public void setStreamVolume(int stream, int value, int flags) {
        calls.add("set " + stream + " " + value);
        volume = Math.max(min, Math.min(max, value));
    }
}
"""

AUDIO_ATTRIBUTES = """package android.media;

public class AudioAttributes {
    public static final int USAGE_ALARM = 4;
    public static final int CONTENT_TYPE_SONIFICATION = 4;
    public int usage, contentType;
    public static class Builder {
        private final AudioAttributes a = new AudioAttributes();
        public Builder setUsage(int u) { a.usage = u; return this; }
        public Builder setContentType(int c) { a.contentType = c; return this; }
        public AudioAttributes build() { return a; }
    }
}
"""

MEDIA_PLAYER = """package android.media;

import android.content.Context;
import android.net.Uri;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class MediaPlayer {
    public static final List<MediaPlayer> all = Collections.synchronizedList(new ArrayList<>());
    public boolean playing, looping, prepared, released, wake;
    public int usage, contentType;
    public Uri source;
    public MediaPlayer() { all.add(this); }
    public void setAudioAttributes(AudioAttributes a) { usage = a.usage; contentType = a.contentType; }
    public void setVolume(float l, float r) { }
    public void setWakeMode(Context c, int mode) { wake = true; }
    public void setDataSource(Context c, Uri uri) { source = uri; }
    public void setLooping(boolean on) { looping = on; }
    public void prepare() { prepared = true; }
    public void start() { playing = true; }
    public void release() { released = true; playing = false; }
}
"""

RINGTONE_MANAGER = """package android.media;

import android.net.Uri;

public class RingtoneManager {
    public static final int TYPE_ALARM = 4;
    public static Uri getDefaultUri(int type) { return Uri.parse("content://settings/system/alarm_alert"); }
}
"""

RING_CHECK = r"""package io.github.harbor_initiative.pocketside;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.os.Handler;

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

public final class RingCheck {
    static int passed, failed;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    static final class RingContext extends FakeContext {
        final AudioManager audio = new AudioManager();
        Ring running;
        int starts;

        RingContext() { super("0.1.0"); }

        @Override public <T> T getSystemService(Class<T> serviceClass) {
            if (serviceClass == AudioManager.class) return serviceClass.cast(audio);
            return super.getSystemService(serviceClass);
        }

        @Override public ComponentName startForegroundService(Intent service) {
            if (service.getComponent() != null && Ring.class.getName().equals(service.getComponent().getClassName())) {
                Ring r = new Ring();
                r.attachBaseContext(this);
                running = r;
                starts++;
                r.onStartCommand(service, 0, starts);
            }
            return service.getComponent();
        }

        @Override public boolean stopService(Intent service) {
            if (service.getComponent() != null && Ring.class.getName().equals(service.getComponent().getClassName())) {
                boolean had = running != null;
                stopRing();
                return had;
            }
            return false;
        }

        void stopRing() {
            Ring r = running;
            running = null;
            if (r != null) r.onDestroy();
        }
    }

    static int prefs(RingContext ctx, String key) {
        return ctx.getSharedPreferences("settings", Context.MODE_PRIVATE).getInt(key, -1);
    }

    static void fresh() {
        Handler.all.clear();
        MediaPlayer.all.clear();
    }

    static Handler.Task pending() {
        synchronized (Handler.all) {
            if (Handler.all.isEmpty()) return null;
            return Handler.all.get(Handler.all.size() - 1).last();
        }
    }

    static String line(Computer.Session s) throws Exception { return s.line(); }

    static JSONObject readUntil(Computer.Session s, java.util.function.Predicate<JSONObject> ok, List<JSONObject> seen)
            throws Exception {
        long end = System.currentTimeMillis() + 6000;
        try {
            while (System.currentTimeMillis() < end) {
                String l = line(s);
                if (l == null) return null;
                JSONObject m = new JSONObject(l);
                seen.add(m);
                if (ok.test(m)) return m;
            }
        } catch (java.io.IOException e) {
            return null;
        }
        return null;
    }

    static boolean has(List<JSONObject> seen, String type, boolean on) {
        for (JSONObject m : seen)
            if (type.equals(m.optString("type")) && m.optBoolean("on") == on) return true;
        return false;
    }

    public static void main(String[] args) throws Exception {
        try {
            // ---------- the service: volume, 30 s, restore, kill, person's change
            fresh();
            RingContext ctx = new RingContext();
            ctx.audio.volume = 3;
            ctx.startForegroundService(new Intent(ctx, Ring.class));
            Ring r = ctx.running;
            check("ring starts a player on the alarm stream, looping and prepared",
                    r != null && MediaPlayer.all.size() == 1 && MediaPlayer.all.get(0).playing
                    && MediaPlayer.all.get(0).looping && MediaPlayer.all.get(0).prepared
                    && MediaPlayer.all.get(0).usage == 4 && MediaPlayer.all.get(0).contentType == 4,
                    MediaPlayer.all);
            check("ring saves the alarm volume and sets it to full",
                    ctx.audio.volume == ctx.audio.max && prefs(ctx, "vol_old") == 3 && prefs(ctx, "vol_set") == 7,
                    "volume " + ctx.audio.volume + " old " + prefs(ctx, "vol_old") + " set " + prefs(ctx, "vol_set"));
            Handler.Task end = pending();
            check("ring ends itself after 30 s (a delayed stopSelf is posted for 30000 ms)",
                    end != null && end.delay == 30000 && r != null && r.stopped.isEmpty(),
                    end == null ? "no task" : end.delay);
            if (end != null) end.fire();
            check("the 30 s timer stops the service",
                    r != null && !r.stopped.isEmpty(), r == null ? "no service" : r.stopped);
            ctx.stopRing();
            check("break: volume left high: on destroy the alarm volume is back and the saved pair is gone",
                    ctx.audio.volume == 3 && prefs(ctx, "vol_old") == -1 && prefs(ctx, "vol_set") == -1,
                    "volume " + ctx.audio.volume + " old " + prefs(ctx, "vol_old"));
            check("the player is released on destroy",
                    MediaPlayer.all.get(0).released && !MediaPlayer.all.get(0).playing, MediaPlayer.all);

            // app killed while ringing: restore at next start puts the volume back
            fresh();
            ctx = new RingContext();
            ctx.audio.volume = 2;
            ctx.startForegroundService(new Intent(ctx, Ring.class));
            Ring lost = ctx.running;
            ctx.running = null;                        // killed: no onDestroy
            Ring.restore(ctx);
            check("break: volume left high: a killed app has the volume put back at the next start",
                    ctx.audio.volume == 2 && prefs(ctx, "vol_old") == -1 && prefs(ctx, "vol_set") == -1,
                    "volume " + ctx.audio.volume + " old " + prefs(ctx, "vol_old"));
            check("the killed instance had set the alarm to full before the restore",
                    lost != null && lost.stopped.isEmpty(), lost == null ? "none" : lost.stopped);

            // person changed the volume meanwhile: restore leaves it alone
            fresh();
            ctx = new RingContext();
            ctx.audio.volume = 4;
            ctx.startForegroundService(new Intent(ctx, Ring.class));
            ctx.audio.setStreamVolume(AudioManager.STREAM_ALARM, 5, 0);
            ctx.stopRing();
            check("a volume changed by the person meanwhile is not overwritten",
                    ctx.audio.volume == 5 && prefs(ctx, "vol_old") == -1 && prefs(ctx, "vol_set") == -1,
                    "volume " + ctx.audio.volume + " old " + prefs(ctx, "vol_old"));

            // ---------- the hook over the real link, against the made-up computer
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
            fresh();
            RingContext linkCtx = new RingContext();
            linkCtx.audio.volume = 3;
            Keys.prefs(linkCtx).edit().putString("host", "127.0.0.1").putInt("port", comp.port())
                    .putString("cert", Base64.getEncoder().encodeToString(compCert.getEncoded())).commit();
            Ring.Ringing hook = new Ring.Ringing();
            Link.hooks.add(hook);
            Link.WAIT = new int[]{0, 1, 2};
            check("the hook offers ring in the greeting", "ring".equals(hook.can()), hook.can());
            Link.start(linkCtx);
            Computer.Session s = comp.next(10000);
            check("the app connects to the made-up computer", s != null, "no connection");
            if (s != null) {
                s.timeout(6000);
                List<JSONObject> seen = new ArrayList<>();
                check("the app says its first line", s.first != null && "app".equals(s.first.optString("who")),
                        s.first);
                s.say("{\"v\":1,\"proto\":1,\"who\":\"computer\",\"stream\":\"control\"}");
                readUntil(s, m -> "hello".equals(m.optString("type")), seen);
                s.say("{\"do\":\"hello\",\"id\":\"aaaaaaaaaaaaaaaa\",\"options\":[\"ring\"]}");
                JSONObject hello = readUntil(s, m -> "aaaaaaaaaaaaaaaa".equals(m.optString("re")), seen);
                check("the computer's hello with ring enables the component",
                        hello != null && hello.optBoolean("ok"), seen);

                seen.clear();
                s.say("{\"do\":\"ring\",\"id\":\"bbbbbbbbbbbbbbbb\",\"on\":\"yes\"}");
                JSONObject bad = readUntil(s, m -> "bbbbbbbbbbbbbbbb".equals(m.optString("re")), seen);
                check("ring with a non-bool on answers bad_argument and starts nothing",
                        bad != null && !bad.optBoolean("ok") && "bad_argument".equals(bad.optString("error"))
                        && linkCtx.running == null, seen);

                seen.clear();
                s.say("{\"do\":\"hello\",\"id\":\"cccccccccccccccc\",\"options\":[]}");
                readUntil(s, m -> "cccccccccccccccc".equals(m.optString("re")), seen);
                seen.clear();
                s.say("{\"do\":\"ring\",\"id\":\"dddddddddddddddd\",\"on\":true}");
                JSONObject off = readUntil(s, m -> "dddddddddddddddd".equals(m.optString("re")), seen);
                check("ring while the app's ring option is off answers off and starts nothing",
                        off != null && !off.optBoolean("ok") && "off".equals(off.optString("error"))
                        && linkCtx.running == null, seen);

                seen.clear();
                s.say("{\"do\":\"hello\",\"id\":\"eeeeeeeeeeeeeeee\",\"options\":[\"ring\"]}");
                readUntil(s, m -> "eeeeeeeeeeeeeeee".equals(m.optString("re")), seen);
                seen.clear();
                s.say("{\"do\":\"ring\",\"id\":\"1111111111111111\",\"on\":true}");
                JSONObject on = readUntil(s, m -> "1111111111111111".equals(m.optString("re")), seen);
                readUntil(s, m -> "ringing".equals(m.optString("type")), seen);
                check("ring on starts the service, answers ok and sends ringing true",
                        on != null && on.optBoolean("ok") && linkCtx.running != null
                        && has(seen, "ringing", true), seen);
                check("the service has the alarm volume at full while ringing",
                        linkCtx.audio.volume == linkCtx.audio.max && prefs(linkCtx, "vol_old") == 3,
                        "volume " + linkCtx.audio.volume + " old " + prefs(linkCtx, "vol_old"));

                seen.clear();
                s.say("{\"do\":\"ring\",\"id\":\"2222222222222222\",\"on\":false}");
                JSONObject stop = readUntil(s, m -> "2222222222222222".equals(m.optString("re")), seen);
                readUntil(s, m -> "ringing".equals(m.optString("type")) && !m.optBoolean("on"), seen);
                check("ring off stops the service, answers ok and sends ringing false",
                        stop != null && stop.optBoolean("ok") && linkCtx.running == null
                        && has(seen, "ringing", false), seen);
                check("ring off puts the alarm volume back",
                        linkCtx.audio.volume == 3 && prefs(linkCtx, "vol_old") == -1,
                        "volume " + linkCtx.audio.volume + " old " + prefs(linkCtx, "vol_old"));

                seen.clear();
                s.say("{\"do\":\"ring\",\"id\":\"3333333333333333\",\"on\":true}");
                readUntil(s, m -> "3333333333333333".equals(m.optString("re")), seen);
                readUntil(s, m -> "ringing".equals(m.optString("type")) && m.optBoolean("on"), seen);
                seen.clear();
                s.say("{\"do\":\"hello\",\"id\":\"4444444444444444\",\"options\":[]}");
                readUntil(s, m -> "4444444444444444".equals(m.optString("re")), seen);
                JSONObject ended = has(seen, "ringing", false) ? new JSONObject()
                        : readUntil(s, m -> "ringing".equals(m.optString("type")) && !m.optBoolean("on"), seen);
                check("the option removed from hello stops the ringing",
                        ended != null && linkCtx.running == null && linkCtx.audio.volume == 3,
                        "seen " + seen + " volume " + linkCtx.audio.volume);

                seen.clear();
                s.say("{\"do\":\"hello\",\"id\":\"5555555555555555\",\"options\":[\"ring\"]}");
                readUntil(s, m -> "5555555555555555".equals(m.optString("re")), seen);
                s.say("{\"do\":\"ring\",\"id\":\"6666666666666666\",\"on\":true}");
                readUntil(s, m -> "6666666666666666".equals(m.optString("re")), seen);
                readUntil(s, m -> "ringing".equals(m.optString("type")) && m.optBoolean("on"), seen);
                hook.forget(Link.now());
                check("Hook.forget stops the ringing and puts the alarm volume back",
                        linkCtx.running == null && linkCtx.audio.volume == 3, "volume " + linkCtx.audio.volume);

                seen.clear();
                s.say("{\"do\":\"ring\",\"id\":\"7777777777777777\",\"on\":true}");
                readUntil(s, m -> "7777777777777777".equals(m.optString("re")), seen);
                readUntil(s, m -> "ringing".equals(m.optString("type")) && m.optBoolean("on"), seen);
                hook.reset(linkCtx);
                check("Hook.reset stops the ringing and puts the alarm volume back",
                        linkCtx.running == null && linkCtx.audio.volume == 3, "volume " + linkCtx.audio.volume);
                s.close();
            }
            comp.close();
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }

}
"""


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
        L.check(what, False, (p.stdout + p.stderr)[-800:].strip())
        L.finish()
    return p


def main():
    scratch = J.scratch() / "option-ring-app"
    shutil.rmtree(scratch, ignore_errors=True)
    keys, gen, out = scratch / "keys", scratch / "gen", scratch / "classes"
    keys.mkdir(parents=True)
    gen.mkdir(parents=True)
    plat = K.platform_jar()
    K.make_keys(keys)
    K.write_r(gen / "R.java")
    K.write_texts(gen / "Texts.java")
    stand = gen / "standins"
    for rel, text in {
        "android/content/Context.java": CONTEXT,
        "android/os/Handler.java": HANDLER,
        "android/media/AudioManager.java": AUDIO_MANAGER,
        "android/media/AudioAttributes.java": AUDIO_ATTRIBUTES,
        "android/media/MediaPlayer.java": MEDIA_PLAYER,
        "android/media/RingtoneManager.java": RINGTONE_MANAGER,
    }.items():
        p = stand / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    check_file = gen / "RingCheck.java"
    check_file.write_text(RING_CHECK, encoding="utf-8")
    javac = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none", "-encoding", "UTF-8",
             "-d"]
    step("the made-up library compiles", [*javac, out / "org", *sorted((HERE / "_java/org").rglob("*.java"))])
    needed = ["Ring.java", "Link.java", "Json.java", "Keys.java", "Wire.java", "Outbox.java", "Send.java"]
    step("the app's classes compile", [*javac, out / "main", *[K.SRC / n for n in needed], gen / "R.java",
                                      gen / "Texts.java", "-cp", f"{out / 'org'}:{plat}"])
    shared = [p for p in sorted((HERE / "_java/app/android").rglob("*.java"))
              if p.name not in ("Context.java", "Handler.java")]
    step("the stand-ins compile", [*javac, out / "standin", *shared, *sorted(stand.rglob("*.java")),
                                  "-cp", out / "org"])
    step("the context, computer and check compile",
         [*javac, out / "test", HERE / "_java/app/link/FakeContext.java", HERE / "_java/app/link/FakeKeyStore.java",
          HERE / "_java/app/link/Computer.java", check_file,
          "-cp", f"{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"])
    path = f"{out / 'test'}:{out / 'standin'}:{out / 'main'}:{out / 'org'}:{plat}"
    p = timed([J.jdk_bin() / "java", "-Xmx700m", "-cp", path,
               "io.github.harbor_initiative.pocketside.RingCheck", keys])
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
            and int(counted[1]) >= 8, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-400:]))


if __name__ == "__main__":
    main()
    L.finish()
