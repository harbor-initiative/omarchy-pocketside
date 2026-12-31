// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Notification;
import android.app.PendingIntent;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import org.json.JSONObject;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Predicate;
import java.io.InputStream;

/** Alerts.door answers the notification's contentIntent and package, or gone/changed/no_open, within 1 s. */
public final class GiveCheck {
    static final String CHAT = "com.example.chat";
    static final String APK = "/example/apps/chat.apk";
    static final long BASE = 1_800_000_000_000L;
    static int passed, failed;
    static Computer comp;
    static FakeContext ctx;
    static Listener listener;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    static final class Note {
        final String pkg, key;
        final Notification n = new Notification();
        final Bundle e = n.extras;
        String tap;
        android.os.UserHandle user = android.os.UserHandle.OWNER;
        Note(String pkg, String key) {
            this.pkg = pkg;
            this.key = key;
            e.put("android.appInfo", new ApplicationInfo(APK, 42));
        }
        Note title(String t) { e.put(Notification.EXTRA_TITLE, t); return this; }
        Note text(String t) { e.put(Notification.EXTRA_TEXT, t); return this; }
        Note tap(String tag) { tap = tag; n.contentIntent = new PendingIntent(tag); return this; }
        Note user(android.os.UserHandle u) { user = u; return this; }
        StatusBarNotification build() {
            return new StatusBarNotification(pkg, key, null, BASE, n, user, true);
        }
    }

    static void post(Note note) {
        StatusBarNotification s = note.build();
        listener.active.removeIf(x -> x.getKey().equals(s.getKey()));
        listener.active.add(s);
        listener.onNotificationPosted(s);
    }

    static void remove(String key) {
        StatusBarNotification[] found = listener.getActiveNotifications(new String[]{key});
        if (found.length == 0) return;
        StatusBarNotification s = found[0];
        listener.active.removeIf(x -> x.getKey().equals(key));
        listener.onNotificationRemoved(s, null, NotificationListenerService.REASON_CLICK);
    }

    static final class Phone {
        private static final JSONObject END = new JSONObject();
        final Computer.Session s;
        final String boot;
        final List<JSONObject> all = Collections.synchronizedList(new ArrayList<>());
        private final BlockingQueue<JSONObject> arrived = new LinkedBlockingQueue<>();
        volatile boolean ended;

        Phone(Computer.Session s) {
            this.s = s;
            this.boot = s.first.optString("boot");
            Thread reader = new Thread(() -> {
                try {
                    for (String line; (line = s.line()) != null; ) {
                        JSONObject m = new JSONObject(line);
                        all.add(m);
                        arrived.add(m);
                        if (m.has("seq")) say(Json.of("do", "ack", "seq", m.getLong("seq")));
                    }
                } catch (Exception ignored) { }
                arrived.add(END);
            }, "computer reader");
            reader.setDaemon(true);
            reader.start();
        }

        synchronized void say(JSONObject m) {
            try { s.say(m.toString()); }
            catch (IOException e) { throw new UncheckedIOException(e); }
        }

        JSONObject await(Predicate<JSONObject> want, long ms) throws InterruptedException {
            long end = System.currentTimeMillis() + ms;
            while (true) {
                synchronized (all) {
                    for (JSONObject m : new ArrayList<>(all)) if (want.test(m)) return m;
                }
                long left = end - System.currentTimeMillis();
                if (left <= 0 || ended) return null;
                if (arrived.poll(left, TimeUnit.MILLISECONDS) == END) ended = true;
            }
        }

        void close() { s.close(); }
    }

    static Alerts.Give doorInThread(final String boot, final int n, final int ver, final String chat,
            final AtomicReference<Thread> ranOn) throws Exception {
        final AtomicReference<Alerts.Give> out = new AtomicReference<>();
        final AtomicReference<Throwable> err = new AtomicReference<>();
        Thread t = new Thread(() -> {
            if (ranOn != null) ranOn.set(Thread.currentThread());
            try { out.set(Alerts.door(boot, n, ver, chat)); }
            catch (Throwable e) { err.set(e); }
        }, "binder");
        t.start();
        t.join(3000);
        if (err.get() != null) throw new RuntimeException(err.get());
        return out.get();
    }

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        KeyStore phoneStore = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(dir.resolve("phone.p12"))) {
            phoneStore.load(in, Computer.PASS.toCharArray());
        }
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        X509Certificate computerCert = load(dir.resolve("computer.p12"));
        try {
            Alerts.Give before = Alerts.door("00000000", 1, 1, "0000000000000000");
            check("with no running alerts, door answers gone", "gone".equals(before.error) && before.link == null, before.error);

            comp = new Computer(dir, phone);
            ctx = new FakeContext("0.1.0");
            Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", comp.port())
                    .putString("cert", java.util.Base64.getEncoder().encodeToString(computerCert.getEncoded())).commit();
            Link.WAIT = new int[]{0, 1, 2};
            Link.hooks.add(new Alerts());
            listener = new Listener();
            listener.onListenerConnected();
            Link.start(ctx);
            Computer.Session s = comp.next(10000);
            if (s == null) throw new IllegalStateException("the phone did not connect");
            Phone p = new Phone(s);
            check("the phone greets with its hello", p.await(m -> "hello".equals(m.optString("type")), 5000) != null, "no hello");

            Note one = new Note(CHAT, "give-1").title("Give One").text("First").tap("tap-give-one");
            post(one);
            JSONObject a = p.await(m -> "alert".equals(m.optString("type")) && "Give One".equals(m.optString("title")), 3000);
            check("the alert reaches the computer", a != null && a.optInt("n") > 0 && a.optString("chat").length() == 16, a);
            int n = a.optInt("n"), ver = a.optInt("ver");
            String chat = a.optString("chat");
            AtomicReference<Thread> ranOn = new AtomicReference<>();
            Alerts.Give ok = doorInThread(p.boot, n, ver, chat, ranOn);
            check("door returns the alert's contentIntent and package from a binder thread",
                    ok.error == null && ok.link == one.n.contentIntent && CHAT.equals(ok.pkg)
                    && ranOn.get() != Thread.currentThread(), ok.error + " " + ok.pkg);

            check("a number from another boot is gone",
                    "gone".equals(Alerts.door("00000000", n, ver, chat).error), "not gone");
            check("an alert number that is not there is gone",
                    "gone".equals(Alerts.door(p.boot, n + 999, ver, chat).error), "not gone");
            check("a version that has changed is changed",
                    "changed".equals(Alerts.door(p.boot, n, ver + 1, chat).error), "not changed");
            check("another chat than the one shown is changed",
                    "changed".equals(Alerts.door(p.boot, n, ver, "0000000000000000").error), "not changed");

            Note other = new Note(CHAT, "give-profile").title("Give Profile").text("Another profile")
                    .tap("tap-give-profile").user(new android.os.UserHandle(10));
            post(other);
            JSONObject pr = p.await(m -> "alert".equals(m.optString("type")) && "Give Profile".equals(m.optString("title")), 3000);
            Alerts.Give profile = Alerts.door(p.boot, pr.optInt("n"), pr.optInt("ver"), pr.optString("chat"));
            check("an alert of another profile is refused as profile",
                    "profile".equals(profile.error) && profile.link == null, profile.error);

            Note two = new Note(CHAT, "give-2").title("Give Two").text("No tap");
            post(two);
            JSONObject b = p.await(m -> "alert".equals(m.optString("type")) && "Give Two".equals(m.optString("title")), 3000);
            Alerts.Give noOpen = Alerts.door(p.boot, b.optInt("n"), b.optInt("ver"), b.optString("chat"));
            check("an alert with no contentIntent is no_open",
                    "no_open".equals(noOpen.error) && noOpen.link == null, noOpen.error);

            Note three = new Note(CHAT, "give-3").title("Give Three").text("One").tap("tap-give-three");
            post(three);
            JSONObject c = p.await(m -> "alert".equals(m.optString("type")) && "Give Three".equals(m.optString("title"))
                    && m.optInt("ver") == 1, 3000);
            post(new Note(CHAT, "give-3").title("Give Three").text("Two").tap("tap-give-three"));
            p.await(m -> "alert".equals(m.optString("type")) && "Give Three".equals(m.optString("title"))
                    && m.optInt("ver") == 2, 3000);
            check("an alert whose notification changed is changed",
                    "changed".equals(Alerts.door(p.boot, c.optInt("n"), c.optInt("ver"), c.optString("chat")).error), "not changed");

            Note four = new Note(CHAT, "give-4").title("Give Four").text("Going").tap("tap-give-four");
            post(four);
            JSONObject d = p.await(m -> "alert".equals(m.optString("type")) && "Give Four".equals(m.optString("title")), 3000);
            remove("give-4");
            p.await(m -> "gone".equals(m.optString("type")) && m.optInt("n") == d.optInt("n"), 3000);
            Thread.sleep(200);
            check("an alert that went away is gone",
                    "gone".equals(Alerts.door(p.boot, d.optInt("n"), d.optInt("ver"), d.optString("chat")).error), "not gone");

            Link live = Link.now();
            CountDownLatch blocked = new CountDownLatch(1), release = new CountDownLatch(1);
            live.run(() -> {
                blocked.countDown();
                try { release.await(5, TimeUnit.SECONDS); }
                catch (InterruptedException ignored) { }
            });
            blocked.await(2, TimeUnit.SECONDS);
            long t0 = System.nanoTime();
            Alerts.Give late = Alerts.door(p.boot, n, ver, chat);
            long ms = (System.nanoTime() - t0) / 1_000_000L;
            release.countDown();
            check("a check that cannot run within a second answers gone, waiting at most 1 s",
                    "gone".equals(late.error) && ms >= 800 && ms < 1800, late.error + " after " + ms + " ms");
            p.close();
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        } finally {
            if (comp != null) try { comp.close(); } catch (IOException ignored) { }
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }

    static X509Certificate load(Path p12) throws Exception {
        KeyStore ks = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(p12)) { ks.load(in, Computer.PASS.toCharArray()); }
        return (X509Certificate) ks.getCertificate("computer");
    }
}
