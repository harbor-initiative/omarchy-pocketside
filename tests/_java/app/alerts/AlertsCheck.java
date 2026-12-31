// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.AppOpsManager;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Person;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import android.os.Parcelable;
import android.os.StrictMode;
import android.os.UserHandle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import org.json.JSONArray;
import org.json.JSONObject;

import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Paths;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.function.Predicate;

import javax.imageio.ImageIO;

import java.io.InputStream;
import java.nio.file.Files;

/**
 * The phone's alerts, run against the made-up computer of the link's test (Computer.java): the notifications go in
 * through the listener's own calls, and what the computer gets is read as lines. Prints "ok <check>" or
 * "FAIL <check>: <note>" for each check, and the count at the end. Arguments: the folder with phone.p12, computer.p12
 * and other.p12, made by keytool.
 */
public final class AlertsCheck {
    static final String VERSION = "0.1.0";
    static final long BASE = 1_800_000_000_000L;          // the time of the test's notifications, in ms
    static final String CHAT = "com.example.chat", MAIL = "com.example.mail";
    static final Map<String, String> APK = Map.of(CHAT, "/example/apps/chat.apk", MAIL, "/example/apps/mail.apk");
    static final Random RANDOM = new Random(7);
    /** Every word the test puts in a notification: none may be in the log. */
    static final List<String> WORDS = Collections.synchronizedList(new ArrayList<>());
    /** The notifications the test has posted and not yet removed, by key. */
    static final Map<String, StatusBarNotification> known = new HashMap<>();
    static int passed, failed;
    static Computer comp;
    static Listener listener;
    static AlertsContext ctx;

    static void check(String what, boolean ok, String note) {
        if (ok) {
            passed++;
            System.out.println("ok " + what);
        } else {
            failed++;
            System.out.println("FAIL " + what + ": " + note);
        }
    }

    /** The phone's key store and the paired computer's certificate, for the checks that pair again. */
    static KeyStore phoneKeys;
    static X509Certificate computerCert;

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        KeyStore phoneStore = load(dir.resolve("phone.p12"));
        phoneKeys = phoneStore;
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        computerCert = (X509Certificate) load(dir.resolve("computer.p12")).getCertificate("computer");
        comp = new Computer(dir, phone);
        ctx = new AlertsContext();
        Locale original = Locale.getDefault();
        try {
            pair(ctx, comp.port(), computerCert);
            Link.WAIT = new int[]{0, 1, 2};         // seconds: the real ones are 0, 1, 2, 5, 15, 30, 60
            labels();
            Link.hooks.add(new Alerts());           // as the application adds its parts, before the link starts
            listener = new Listener();
            listener.onListenerConnected();         // bound before the link greets, as Android binds it
            Link.start(ctx);
            run();
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        } finally {
            Locale.setDefault(original);
            comp.close();
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);       // the link's threads are not daemons: end the JVM here
    }

    private static KeyStore load(Path p12) throws Exception {
        KeyStore ks = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(p12)) { ks.load(in, Computer.PASS.toCharArray()); }
        return ks;
    }

    /** The pairing as setup leaves it: the computer's address, its port and its certificate. */
    private static void pair(FakeContext c, int port, X509Certificate computer) throws Exception {
        Keys.prefs(c).edit().putString("host", "127.0.0.1").putInt("port", port)
                .putString("cert", Base64.getEncoder().encodeToString(computer.getEncoded())).commit();
    }

    /** The labels of the test's apps, as the system gives them. */
    private static void labels() {
        android.content.pm.PackageManager.labels.put(APK.get(CHAT), "Example Chat");
        android.content.pm.PackageManager.labels.put(APK.get(MAIL), "Example Mail");
    }

    // ---------- the notifications the listener is given

    /** One notification, built the way the system gives it to the listener. */
    static final class Note {
        final String pkg, key;
        final Notification n = new Notification();
        final Bundle e = n.extras;
        String group;
        long post = BASE;
        boolean clearable = true;
        UserHandle user = UserHandle.OWNER;

        Note(String pkg, String key) {
            this.pkg = pkg;
            this.key = key;
            e.put("android.appInfo", new ApplicationInfo(APK.get(pkg), 42));
        }

        Note title(String t) { words(t); e.put(Notification.EXTRA_TITLE, t); return this; }

        Note text(String t) { words(t); e.put(Notification.EXTRA_TEXT, t); return this; }

        Note lines(String... l) {
            CharSequence[] out = new CharSequence[l.length];
            for (int i = 0; i < l.length; i++) { words(l[i]); out[i] = l[i]; }
            e.put(Notification.EXTRA_TEXT_LINES, out);
            return this;
        }

        Note summary() { n.flags |= Notification.FLAG_GROUP_SUMMARY; return this; }

        Note silent() { n.flags |= Notification.FLAG_ONLY_ALERT_ONCE; return this; }

        Note ongoing() { n.flags |= Notification.FLAG_ONGOING_EVENT; clearable = false; return this; }   // as Android: it cannot be swiped

        Note notClearable() { clearable = false; return this; }

        Note group(String g) { group = g; return this; }

        Note tap(String tag) { n.contentIntent = new PendingIntent(tag); return this; }

        Note category(String c) { n.category = c; return this; }

        Note user(UserHandle u) { user = u; return this; }

        Note messages(String room, Person self, Notification.MessagingStyle.Message... msgs) {
            e.put(Notification.EXTRA_MESSAGES, Arrays.copyOf(msgs, msgs.length, Parcelable[].class));
            e.put(Notification.EXTRA_MESSAGING_PERSON, self);
            if (room != null) {
                words(room);
                e.put(Notification.EXTRA_CONVERSATION_TITLE, room);
            }
            e.put(Notification.EXTRA_IS_GROUP_CONVERSATION, room != null);
            return this;
        }

        StatusBarNotification build() {
            return new StatusBarNotification(pkg, key, group, post, n, user, clearable);
        }

        private static void words(String t) {
            WORDS.add(t.length() > 40 ? t.substring(0, 40) : t);
        }
    }

    /** Puts a notification up (or updates it) and tells the listener, as Android does. */
    static void post(Note note) {
        StatusBarNotification s = note.build();
        listener.active.removeIf(x -> x.getKey().equals(s.getKey()));
        listener.active.add(s);
        known.put(s.getKey(), s);
        listener.onNotificationPosted(s);
    }

    /** Android takes a notification away, for the given reason. */
    static void remove(String key, int reason) {
        StatusBarNotification s = known.remove(key);
        if (s == null) return;
        listener.active.removeIf(x -> x.getKey().equals(key));
        listener.onNotificationRemoved(s, null, reason);
    }

    // ---------- the computer's end of one connection

    /** Every line the phone sends on one connection, in order, and what the test sends back. */
    static final class Phone {
        private static final JSONObject END = new JSONObject();
        final Computer.Session s;
        final String boot;
        final List<JSONObject> all = Collections.synchronizedList(new ArrayList<>());
        private final BlockingQueue<JSONObject> arrived = new LinkedBlockingQueue<>();
        volatile boolean acking = true;               // whether a line with a number is acknowledged at once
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
                        if (acking && m.has("seq")) say(Json.of("do", "ack", "seq", m.getLong("seq")));
                    }
                } catch (Exception ignored) {
                    // the connection ended
                }
                arrived.add(END);
            }, "computer reader");
            reader.setDaemon(true);
            reader.start();
        }

        synchronized void say(JSONObject m) {
            try { s.say(m.toString()); }
            catch (IOException e) { throw new UncheckedIOException(e); }
        }

        /** Sends a command with a new id, and returns the id. */
        String ask(String verb, Object... kv) {
            return send(id(), verb, kv);
        }

        /** Sends a command with the given id, and returns the id. */
        String send(String id, String verb, Object... kv) {
            Object[] fields = new Object[kv.length + 4];
            fields[0] = "do";
            fields[1] = verb;
            fields[2] = "id";
            fields[3] = id;
            System.arraycopy(kv, 0, fields, 4, kv.length);
            say(Json.of(fields));
            return id;
        }

        /** The first line that matches, from the start of the connection; waits up to ms for one more. */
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

        int count(Predicate<JSONObject> want) {
            int n = 0;
            synchronized (all) {
                for (JSONObject m : all) if (want.test(m)) n++;
            }
            return n;
        }

        void close() { s.close(); }
    }

    static Phone connect() throws InterruptedException {
        Computer.Session s = comp.next(10_000);
        if (s == null) throw new IllegalStateException("the phone did not connect");
        return new Phone(s);
    }

    static String id() { return Long.toHexString(RANDOM.nextLong() & Long.MAX_VALUE); }

    static Predicate<JSONObject> type(String t) { return m -> t.equals(m.optString("type")); }

    static Predicate<JSONObject> alert(String title) {
        return m -> "alert".equals(m.optString("type")) && title.equals(m.optString("title"));
    }

    static Predicate<JSONObject> alertV(String title, int ver) {
        return m -> "alert".equals(m.optString("type")) && title.equals(m.optString("title")) && m.optInt("ver") == ver;
    }

    static Predicate<JSONObject> alertN(int n, int ver) {
        return m -> "alert".equals(m.optString("type")) && m.optInt("n") == n && m.optInt("ver") == ver;
    }

    static Predicate<JSONObject> goneN(int n) { return m -> "gone".equals(m.optString("type")) && m.optInt("n") == n; }

    static Predicate<JSONObject> answer(String id) { return m -> id.equals(m.optString("re")); }

    static Predicate<JSONObject> trouble(String code) {
        return m -> "trouble".equals(m.optString("type")) && code.equals(m.optString("code"));
    }

    static JSONArray pairs(int n, int ver) {
        return new JSONArray().put(new JSONArray().put(n).put(ver));
    }

    /** The active alerts a greeting carries: their numbers, from its snapshot. */
    static Set<Integer> synced(Phone p) throws InterruptedException {
        JSONObject m = p.await(type("synced"), 5000);
        Set<Integer> out = new HashSet<>();
        if (m == null || m.optJSONArray("ids") == null) return out;
        JSONArray ids = m.optJSONArray("ids");
        for (int i = 0; i < ids.length(); i++) out.add(ids.optInt(i));
        return out;
    }

    static boolean sent(String tag, long ms) throws InterruptedException {
        for (long end = System.currentTimeMillis() + ms; System.currentTimeMillis() < end; ) {
            if (PendingIntent.sent.contains(tag)) return true;
            Thread.sleep(10);
        }
        return false;
    }

    /** A line the checks read from. When it did not arrive that is a FAIL line, and the checks go on with an empty one. */
    static JSONObject got(JSONObject m, String what) {
        if (m != null) return m;
        check(what + " arrives", false, "no line within the wait");
        return new JSONObject();
    }

    // ---------- the checks

    /** The phone without a computer reads, keeps and sends nothing about notifications; forget empties what is held.
     *  Checked on the pairing the run ends with: a notice posted without one, one posted during a forget and one after
     *  it must not reach the next computer; a clear or an open with words of the wrong kind is refused; a new alert
     *  starts its number again after a forget; and an acknowledged alert is not sent again. */
    static Link liveLink() throws Exception {
        java.lang.reflect.Field f = Link.class.getDeclaredField("live");
        f.setAccessible(true);
        return (Link) f.get(null);
    }

    static void sleepQuietly(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { }
    }

    /** A notice posted under a pairing that a forget ends before the notice is taken is not passed to the computer paired
     *  after it: the pairing's number is compared when the notice is taken. The keys: a forget leaves no key of the old
     *  pairing, so an alert's k after it is another, and no secret or k is in the log. */
    static void race() throws Exception {
        Link link = liveLink();
        link.run(() -> sleepQuietly(1200));                      // busy: the forget and then the notice queue behind this
        boolean[] forgot = new boolean[1];
        Thread forgetting = new Thread(() -> forgot[0] = Link.forgetNow(ctx), "race forget");
        forgetting.start();
        Thread.sleep(200);                                        // the forget is queued now
        link.run(() -> sleepQuietly(1500));                       // busy again: the notice is taken after the forget
        Note raced = new Note(MAIL, "race-1").title("Race One").text("posted before the forget");
        String kBefore = Alerts.kOf(ctx, raced.build(), "Race One");     // makes the secret if the pairing has none
        String secretBefore = Keys.prefs(ctx).getString("secret", null);
        check("the secret is kept with the pairing, and an alert has a 16-digit k",
                secretBefore != null && secretBefore.length() == 32 && kBefore.matches("[0-9a-f]{16}"),
                "secret " + (secretBefore == null ? "none" : "kept") + ", k " + kBefore);
        check("the same alert, the same secret: the same k",
                kBefore.equals(Alerts.kOf(ctx, raced.build(), "Race One")), "k differs");
        check("the same alert that says something else has another k",
                !kBefore.equals(Alerts.kOf(ctx, raced.build(), "Race Two")), "k is the same");
        post(raced);
        forgetting.join(8000);
        // gone from the phone without a removal event: the greeting's snapshot must not carry it to the new computer
        String raceKey = raced.build().getKey();
        listener.active.removeIf(x -> x.getKey().equals(raceKey));
        known.remove(raceKey);
        FakeKeyStore.install(phoneKeys, Computer.PASS.toCharArray());
        pair(ctx, comp.port(), computerCert);                    // a new pairing with this computer, its key included
        Link.poke();
        Thread.sleep(1700);                                       // the forget is done, and the notice has been taken
        Phone q = connect();
        check("a notice taken after a forget ended its pairing is not passed to the computer paired after it",
                forgot[0] && q.await(alert("Race One"), 1500) == null && q.count(alert("Race One")) == 0,
                "forgot " + forgot[0] + ", lines " + q.count(alert("Race One")));
        post(new Note(MAIL, "race-2").title("Race Two").text("posted after the new pairing"));
        check("a notice posted after the new pairing reaches it", q.await(alert("Race Two"), 8000) != null,
                "no line");
        // an app start counts the versions from 1 again: k must not depend on how often the alert was updated before
        for (String word : new String[]{"first", "second", "first"}) {
            post(new Note(MAIL, "race-3").title("Race Three " + word).text("an alert that is updated"));
            Thread.sleep(300);
        }
        JSONObject v1 = q.await(alertV("Race Three first", 1), 8000), v2 = q.await(alertV("Race Three second", 2), 8000),
                v3 = q.await(alertV("Race Three first", 3), 8000);
        check("an updated alert that says what it said before has the k it had, whatever its version",
                v1 != null && v2 != null && v3 != null && v1.optString("k").equals(v3.optString("k"))
                        && !v1.optString("k").equals(v2.optString("k")), v1 + " " + v2 + " " + v3);
        String kAfter = Alerts.kOf(ctx, new Note(MAIL, "race-1").title("Race One").text("posted before the forget").build(), "Race One");
        check("after a forget and a new pairing, the same alert has another k", !kBefore.equals(kAfter), "the k is the same");
        List<String> log = new ArrayList<>(android.util.Log.kept);
        check("the secret and the k are not in the log",
                log.stream().noneMatch(l -> l.contains(secretBefore) || l.contains(kBefore) || l.contains(kAfter)),
                "found in the log");
        q.close();
    }

    static void unpaired(Phone last) throws Exception {
        last.close();
        Keys.erase();
        Keys.prefs(ctx).edit().clear().commit();
        post(new Note(CHAT, "unpaired-1").title("Unpaired One").text("no computer yet").tap("tap-unpaired"));
        Thread.sleep(300);
        FakeKeyStore.install(phoneKeys, Computer.PASS.toCharArray());
        pair(ctx, comp.port(), computerCert);
        Link.poke();
        Phone q = connect();
        check("a notice posted before the phone has a computer is not read or sent",
                q.count(alert("Unpaired One")) == 0, q.count(alert("Unpaired One")) + " lines");

        Thread during = new Thread(() -> post(new Note(CHAT, "during-1").title("During One").text("while forgetting")
                .tap("tap-during")), "during forget");
        during.start();
        String f = q.ask("forget");
        JSONObject fa = got(q.await(answer(f), 3000), "the forget answer");
        during.join();
        post(new Note(CHAT, "after-1").title("After One").text("after the forget").tap("tap-after"));
        Thread.sleep(300);
        check("a forget is answered ok", fa.optBoolean("ok"), String.valueOf(fa));
        FakeKeyStore.install(phoneKeys, Computer.PASS.toCharArray());
        pair(ctx, comp.port(), computerCert);
        Link.poke();
        Phone r = connect();
        Thread.sleep(300);
        // a notice still on the phone is in the list of what is there at a pairing (active); it is never sent as a new
        // alert of the old computer's queue
        check("a notice posted during a forget, or after it, is not sent to the next computer except in the list",
                r.count(m -> alert("During One").test(m) && !m.optBoolean("active")) == 0
                        && r.count(m -> alert("After One").test(m) && !m.optBoolean("active")) == 0,
                r.count(alert("During One")) + " and " + r.count(alert("After One")) + " lines");

        String bad = r.ask("clear", "alerts", "not-a-list");
        JSONObject ba = got(r.await(answer(bad), 3000), "the clear with words");
        String badOpen = r.ask("open", "alert", 0);
        JSONObject bo = got(r.await(answer(badOpen), 3000), "the open of alert 0");
        check("a clear with alerts that are not a list, and an open of alert 0, are bad arguments",
                "bad_argument".equals(ba.optString("error")) && "bad_argument".equals(bo.optString("error")),
                ba + " " + bo);

        post(new Note(CHAT, "ongoing-1").title("Ongoing One").text("still going").tap("tap-ongoing").ongoing());
        JSONObject og = got(r.await(alert("Ongoing One"), 3000), "the ongoing alert");
        String cl = r.ask("clear", "boot", r.boot, "alerts", new org.json.JSONArray().put(new org.json.JSONArray()
                .put(og.optLong("n")).put(og.optLong("ver"))));
        JSONObject cr = got(r.await(answer(cl), 3000), "the clear of an ongoing alert");
        check("a clear of an alert that cannot be cleared is refused with nothing cleared, and nothing is cancelled",
                !og.optBoolean("clear") && !cr.optBoolean("ok") && cr.optInt("cleared", -1) == 0
                        && !listener.cancelled.contains("ongoing-1"), cr + " " + listener.cancelled);

        post(new Note(CHAT, "fresh-1").title("Fresh One").text("the first after a forget").tap("tap-fresh"));
        JSONObject fresh = got(r.await(alert("Fresh One"), 3000), "the fresh alert");
        check("a new alert after a forget comes, and the list after the pairing starts its numbers again at 1",
                fresh.has("n") && r.count(m -> "alert".equals(m.optString("type")) && m.optBoolean("active")
                        && m.optLong("n") == 1) == 1, String.valueOf(fresh));

        post(new Note(CHAT, "ack-1").title("Acked One").text("to be acknowledged").tap("tap-acked"));
        JSONObject acked = got(r.await(alert("Acked One"), 3000), "the acked alert");
        r.say(Json.of("do", "ack", "seq", acked.optLong("seq")));
        Thread.sleep(300);
        java.lang.reflect.Field pf = Alerts.class.getDeclaredField("pending");
        pf.setAccessible(true);
        Alerts live = (Alerts) Link.hooks.stream().filter(h -> h instanceof Alerts).findFirst().get();
        check("an acknowledged alert leaves the set of alerts the computer must still get",
                !((java.util.Set<?>) pf.get(live)).contains(acked.optLong("seq")), "pending " + pf.get(live));
        r.close();
        Phone again = connect();
        Thread.sleep(300);
        check("an acknowledged alert is not sent again as a queued alert (the list of what is there is not that)",
                again.count(m -> alert("Acked One").test(m) && !m.optBoolean("active")) == 0,
                again.count(alert("Acked One")) + " lines");
    }

    /** The caps: 201 lines waiting for an acknowledgement (the oldest is not sent again), a conversation of 51 messages
     *  (50 are kept), and 501 alerts (the oldest leaves, with its "gone" line). Each part removes what it posted. Returns
     *  the phone that is connected at the end. */
    static Phone caps() throws Exception {
        Alerts live = (Alerts) Link.hooks.stream().filter(h -> h instanceof Alerts).findFirst().get();
        java.lang.reflect.Field af = Alerts.class.getDeclaredField("alerts");
        af.setAccessible(true);
        java.util.Map<?, ?> held = (java.util.Map<?, ?>) af.get(live);

        Phone p = connect();
        int room = held.size();
        p.acking = false;                                                // these lines stay unacknowledged
        for (int i = 0; i < 201; i++) post(new Note(CHAT, "lots-" + i).title("Lots " + i).text("waiting " + i));
        JSONObject lots = got(p.await(alert("Lots 200"), 5000), "the 201st alert");
        Thread.sleep(300);
        p.close();
        Phone q = connect();
        Thread.sleep(800);
        int replayed = q.count(m -> m.has("seq") && m.optString("title").startsWith("Lots "));
        check("201 lines waiting: the oldest is not sent again, and the other 200 are, on the next connection",
                lots != null && room + 201 <= Alerts.MAX_ALERTS && replayed == Link.QUEUE_MAX
                        && q.count(m -> m.has("seq") && "Lots 0".equals(m.optString("title"))) == 0,
                "replayed " + replayed + ", room " + room);

        Person self = new Person("Example Owner", "self-key", null);
        Person friend = new Person("Example Friend", "friend-key", null);
        Notification.MessagingStyle.Message[] msgs = new Notification.MessagingStyle.Message[51];
        for (int i = 0; i < msgs.length; i++) msgs[i] = new Notification.MessagingStyle.Message("Message " + i, BASE + i, friend);
        post(new Note(CHAT, "many-room").messages("Example Room", self, msgs));
        JSONObject many = got(q.await(alert("Example Room"), 3000), "the conversation");
        Thread.sleep(300);
        Object roomAlert = held.get("many-room");
        java.lang.reflect.Field inf = roomAlert == null ? null : roomAlert.getClass().getDeclaredField("incoming");
        int kept = -1;
        if (inf != null) { inf.setAccessible(true); kept = ((java.util.Set<?>) inf.get(roomAlert)).size(); }
        check("a conversation of 51 messages is one alert, and 50 of its messages are kept",
                many != null && q.count(alert("Example Room")) == 1 && kept == Alerts.MAX_INCOMING, many + " kept " + kept);

        for (int i = 0; i <= 500; i++) post(new Note(CHAT, "cap-" + i).title("Cap " + i).text("alert " + i));
        JSONObject c0 = got(q.await(alert("Cap 0"), 5000), "the first of the 501");
        JSONObject c500 = got(q.await(alert("Cap 500"), 5000), "the last of the 501");
        int n0 = c0.optInt("n");
        JSONObject goneLine = q.await(m -> "gone".equals(m.optString("type")) && m.optInt("n") == n0, 5000);
        check("501 alerts: the oldest leaves with its gone line, and 500 are held",
                goneLine != null && c500 != null && held.size() == Alerts.MAX_ALERTS && !held.containsKey("cap-0")
                        && held.containsKey("cap-500"), "held " + held.size() + " gone " + goneLine);

        for (int i = 0; i < 201; i++) remove("lots-" + i, NotificationListenerService.REASON_APP_CANCEL);
        remove("many-room", NotificationListenerService.REASON_APP_CANCEL);
        for (int i = 0; i <= 500; i++) remove("cap-" + i, NotificationListenerService.REASON_APP_CANCEL);
        Thread.sleep(300);
        return q;
    }

    static void run() throws Exception {
        Phone p = connect();
        check("the phone greets with its hello", p.await(type("hello"), 5000) != null, "no hello");
        JSONObject synced = got(p.await(type("synced"), 5000), "synced");
        check("the greeting of a phone with nothing up says synced with no numbers",
                synced != null && synced.optJSONArray("ids") != null && synced.optJSONArray("ids").length() == 0,
                String.valueOf(synced));
        Thread.sleep(200);
        check("with the right given and login codes readable, the greeting has no trouble",
                p.count(type("trouble")) == 0, p.count(type("trouble")) + " trouble lines");

        // a new notification, a changed one, the same words again, and a removed one
        post(new Note(CHAT, "chat-1").title("Ann One").text("Hello one").tap("tap-ann-one"));
        JSONObject a1 = got(p.await(alert("Ann One"), 3000), "a1");
        check("a new notification goes to the computer as an alert with its number, version 1 and its fields",
                a1 != null && a1.optInt("n") > 0 && a1.optInt("ver") == 1 && CHAT.equals(a1.optString("pkg"))
                        && "Example Chat".equals(a1.optString("app")) && "Hello one".equals(a1.optString("text"))
                        && a1.optLong("when") == BASE / 1000 && a1.optBoolean("clear") && a1.optBoolean("open")
                        && !a1.optBoolean("ongoing") && JSONObject.NULL.equals(a1.opt("category"))
                        && a1.optString("chat").matches("[0-9a-f]{16}") && a1.has("seq") && !a1.optBoolean("own")
                        && a1.optString("icon").matches("[0-9a-f]{16}") && a1.has("title"),
                String.valueOf(a1));
        check("the alert holds nothing that stays on the phone, and reply is always false",
                a1 != null && !a1.has("_mine") && !a1.has("_incoming") && !a1.has("_stamp") && a1.has("reply")
                        && !a1.optBoolean("reply"), String.valueOf(a1));
        final int n1 = a1.optInt("n");
        post(new Note(CHAT, "chat-1").title("Ann One").text("Hello two").tap("tap-ann-one"));
        check("a changed notification goes as the next version of the same alert",
                p.await(alertN(n1, 2), 3000) != null, "no version 2");
        post(new Note(CHAT, "chat-1").title("Ann One").text("Hello two").tap("tap-ann-one"));
        Thread.sleep(300);
        check("the same words again are no news, and no third version",
                p.count(alertN(n1, 2)) == 1 && p.count(alertN(n1, 3)) == 0,
                p.count(alertN(n1, 2)) + " lines of version 2, " + p.count(alertN(n1, 3)) + " of version 3");
        remove("chat-1", NotificationListenerService.REASON_CLICK);
        check("a notification that Android takes away is gone on the computer, by its number",
                p.await(goneN(n1), 3000) != null, "no gone line");

        // two notifications of one app
        post(new Note(CHAT, "chat-2").title("Ann Two").text("Two one"));
        post(new Note(CHAT, "chat-3").title("Ben Three").text("Three one"));
        JSONObject b2 = got(p.await(alert("Ann Two"), 3000), "b2");
        JSONObject b3 = got(p.await(alert("Ben Three"), 3000), "b3");
        check("two notifications of one app are two alerts with two numbers",
                b2 != null && b3 != null && b2.optInt("n") != b3.optInt("n") && CHAT.equals(b2.optString("pkg"))
                        && CHAT.equals(b3.optString("pkg")), b2 + " " + b3);

        // groups: a summary waits for its children; with children it is not sent; a child takes its summary's place
        post(new Note(MAIL, "sum-a").summary().group("grp-a").title("Summary A").text("Summary words"));
        JSONObject sa = got(p.await(alert("Summary A"), 3000), "sa");
        check("a group summary with no children is sent once it has waited", sa != null, "no summary alert");
        post(new Note(MAIL, "child-a1").group("grp-a").title("Child A1").text("Child words"));
        check("a child that comes later takes its summary's place, and the summary is gone",
                p.await(alert("Child A1"), 3000) != null && sa != null && p.await(goneN(sa.optInt("n")), 3000) != null,
                "no child alert or no summary gone");
        post(new Note(MAIL, "sum-b").summary().group("grp-b").title("Summary B").text("B words"));
        post(new Note(MAIL, "child-b1").group("grp-b").title("Child B1").text("B one"));
        post(new Note(MAIL, "child-b2").group("grp-b").title("Child B2").text("B two"));
        check("two children of one summary are two alerts",
                p.await(alert("Child B1"), 3000) != null && p.await(alert("Child B2"), 3000) != null, "missing");
        Thread.sleep(1000);
        check("a summary that has children is not sent at all", p.count(alert("Summary B")) == 0,
                p.count(alert("Summary B")) + " summary alerts");

        // media controls are not sent
        post(new Note(CHAT, "track-1").category(Notification.CATEGORY_TRANSPORT).title("Track One").text("Playing"));
        Thread.sleep(300);
        check("a media control is not sent", p.count(alert("Track One")) == 0, "a media control was sent");

        // silent updates: the same words are no news, new words are a version
        post(new Note(CHAT, "quiet-1").silent().title("Quiet One").text("Same words"));
        p.await(alert("Quiet One"), 3000);
        post(new Note(CHAT, "quiet-1").silent().title("Quiet One").text("Same words"));
        Thread.sleep(300);
        check("a silent update with the same words is no news", p.count(alert("Quiet One")) == 1,
                p.count(alert("Quiet One")) + " alerts");
        post(new Note(CHAT, "quiet-1").silent().title("Quiet One").text("New words"));
        check("a silent update with new words goes as the next version",
                p.await(alertV("Quiet One", 2), 3000) != null, "no version 2");

        // long text, line breaks, emoji and Arabic
        post(new Note(CHAT, "long-1").title("Long One").text("x".repeat(2500)));
        JSONObject lo = p.await(alert("Long One"), 3000);
        check("a very long text is cut to 2000 characters, from its start",
                lo != null && lo.optString("text").length() == 2000 && lo.optString("text").startsWith("xxxx"),
                lo == null ? "no alert" : lo.optString("text").length() + " characters");
        post(new Note(CHAT, "lines-1").title("Lines One").lines("first line", "second line"));
        JSONObject li = got(p.await(alert("Lines One"), 3000), "li");
        check("line breaks in a text are kept", li != null && "first line\nsecond line".equals(li.optString("text")),
                String.valueOf(li));
        post(new Note(CHAT, "cut-1").title("Cut One").text("a".repeat(1999) + "\uD83C\uDF89"));
        JSONObject cu = got(p.await(alert("Cut One"), 3000), "cu");
        check("a cut never splits an emoji, and keeps the 1999 letters whole",
                cu != null && cu.optString("text").equals("a".repeat(1999)), String.valueOf(cu));
        post(new Note(CHAT, "emoji-1").title("Emoji One").text("Party \uD83C\uDF89\uD83C\uDF88 done"));
        JSONObject em = got(p.await(alert("Emoji One"), 3000), "em");
        check("emoji come through whole", em != null && "Party \uD83C\uDF89\uD83C\uDF88 done".equals(em.optString("text")),
                String.valueOf(em));
        post(new Note(CHAT, "arabic-1").title("Arabic One").text("مرحبا بكم في القناة"));
        JSONObject ar = got(p.await(alert("Arabic One"), 3000), "ar");
        check("Arabic comes through as it was written",
                ar != null && "مرحبا بكم في القناة".equals(ar.optString("text")), String.valueOf(ar));

        // messages: the conversation's name, who wrote, and the user's own words
        Person self = new Person("Example Owner", "self-key", null);
        Person friend = new Person("Example Friend", "friend-key", null);
        post(new Note(CHAT, "room-1").messages("Example Group", self,
                new Notification.MessagingStyle.Message("Hello there", BASE, friend)));
        JSONObject ro = got(p.await(alert("Example Group"), 3000), "ro");
        check("a group message is titled with the group and names who wrote, and is not the user's own",
                ro != null && "Example Friend: Hello there".equals(ro.optString("text")) && !ro.optBoolean("own")
                        && !ro.optBoolean("reply") && ro.optString("chat").matches("[0-9a-f]{16}"), String.valueOf(ro));
        post(new Note(CHAT, "own-1").title("Own One").messages(null, self,
                new Notification.MessagingStyle.Message("Sure", BASE + 1000, self)));
        JSONObject ow = got(p.await(alert("Own One"), 3000), "ow");
        check("the user's own last message is marked as the user's, with You in front",
                ow != null && ow.optBoolean("own") && "You: Sure".equals(ow.optString("text")), String.valueOf(ow));
        post(new Note(CHAT, "other-1").user(new UserHandle(10)).title("Profile One").text("Other words"));
        JSONObject op = got(p.await(alert("Profile One"), 3000), "op");
        check("an app of another profile is named as the other profile's",
                op != null && "Example Chat (other profile)".equals(op.optString("app")), String.valueOf(op));
        post(new Note(CHAT, "category-1").category("call").title("Call One").text("Ringing"));
        JSONObject ca = got(p.await(alert("Call One"), 3000), "ca");
        check("a call that is not in call style is not passed on as a call",
                ca != null && JSONObject.NULL.equals(ca.opt("category")), String.valueOf(ca));

        // clear: a version that has changed is refused; the shown one is cancelled, once
        post(new Note(CHAT, "clear-1").title("Changed One").text("Version one"));
        JSONObject c1 = p.await(alert("Changed One"), 3000);
        post(new Note(CHAT, "clear-1").title("Changed One").text("Version two"));
        JSONObject c2 = p.await(alertV("Changed One", 2), 3000);
        int cn = c1 == null ? 0 : c1.optInt("n");
        String refused = p.ask("clear", "boot", p.boot, "alerts", pairs(cn, 1));
        JSONObject r1 = got(p.await(answer(refused), 3000), "r1");
        check("a clear of a version that has changed is refused as changed, and nothing is cancelled",
                r1 != null && !r1.optBoolean("ok") && "changed".equals(r1.optString("error"))
                        && !listener.cancelled.contains("clear-1"), String.valueOf(r1));
        String cleared = p.ask("clear", "boot", p.boot, "alerts", pairs(cn, 2));
        JSONObject r2 = got(p.await(answer(cleared), 3000), "r2");
        check("a clear of the shown version is answered ok with one cleared, and the notification is cancelled",
                r2 != null && r2.optBoolean("ok") && r2.optInt("cleared") == 1 && listener.cancelled.contains("clear-1"),
                String.valueOf(r2));
        remove("clear-1", NotificationListenerService.REASON_LISTENER_CANCEL);
        check("the cleared notification is gone on the computer", p.await(goneN(cn), 3000) != null, "no gone line");
        p.send(cleared, "clear", "boot", p.boot, "alerts", pairs(cn, 2));
        check("the same id again is refused as a repeat",
                p.await(m -> answer(cleared).test(m) && "repeat".equals(m.optString("error")), 3000) != null,
                "no repeat answer");
        String gone = p.ask("clear", "boot", p.boot, "alerts", pairs(cn, 2));
        JSONObject r4 = got(p.await(answer(gone), 3000), "r4");
        check("a clear of an alert that is gone changes nothing and is not an error",
                r4 != null && !r4.optBoolean("ok") && r4.optInt("cleared") == 0, String.valueOf(r4));
        String wrongBoot = p.ask("clear", "boot", "00000000", "alerts", pairs(cn, 2));
        JSONObject r5 = got(p.await(answer(wrongBoot), 3000), "r5");
        check("a clear with numbers from another start is refused as gone",
                r5 != null && "gone".equals(r5.optString("error")), String.valueOf(r5));

        // open: the tap is sent; the answer says whether the phone was locked and whether the app took it away
        post(new Note(CHAT, "open-1").title("Open One").text("Open this").tap("tap-open-1"));
        JSONObject o1 = got(p.await(alert("Open One"), 3000), "o1");
        String opened = p.ask("open", "boot", p.boot, "alert", o1.optInt("n"), "ver", o1.optInt("ver"),
                "chat", o1.optString("chat"));
        JSONObject ro1 = got(p.await(answer(opened), 4000), "ro1");
        check("an open answers after its wait with locked and seen both false, when nothing took the alert away",
                ro1 != null && ro1.optBoolean("ok") && !ro1.optBoolean("locked") && !ro1.optBoolean("seen"),
                String.valueOf(ro1));
        check("the open sent the chat's own tap", PendingIntent.sent.contains("tap-open-1"), PendingIntent.sent.toString());

        post(new Note(CHAT, "open-2").title("Open Two").text("No tap"));
        JSONObject o2 = got(p.await(alert("Open Two"), 3000), "o2");
        String noTap = p.ask("open", "boot", p.boot, "alert", o2.optInt("n"), "ver", 1, "chat", o2.optString("chat"));
        JSONObject ro2 = got(p.await(answer(noTap), 3000), "ro2");
        check("an open of an alert with no tap is refused as no_open",
                ro2 != null && "no_open".equals(ro2.optString("error")), String.valueOf(ro2));

        post(new Note(CHAT, "open-3").title("Open Three").text("Wrong chat").tap("tap-open-3"));
        JSONObject o3 = got(p.await(alert("Open Three"), 3000), "o3");
        String wrongChat = p.ask("open", "boot", p.boot, "alert", o3.optInt("n"), "ver", 1, "chat", "0000000000000000");
        JSONObject ro3 = got(p.await(answer(wrongChat), 3000), "ro3");
        check("an open for another chat than the one shown is refused as changed",
                ro3 != null && "changed".equals(ro3.optString("error")), String.valueOf(ro3));
        check("the refused open sent no tap", !PendingIntent.sent.contains("tap-open-3"), PendingIntent.sent.toString());

        post(new Note(CHAT, "open-4").title("Open Four").text("Going").tap("tap-open-4"));
        JSONObject o4 = got(p.await(alert("Open Four"), 3000), "o4");
        remove("open-4", NotificationListenerService.REASON_CLICK);
        p.await(goneN(o4.optInt("n")), 3000);
        String goneOpen = p.ask("open", "boot", p.boot, "alert", o4.optInt("n"), "ver", 1, "chat", o4.optString("chat"));
        JSONObject ro4 = got(p.await(answer(goneOpen), 3000), "ro4");
        check("an open of an alert that is gone is refused as gone", ro4 != null && "gone".equals(ro4.optString("error")),
                String.valueOf(ro4));

        post(new Note(CHAT, "open-5").title("Open Five").text("Seen").tap("tap-open-5"));
        JSONObject o5 = got(p.await(alert("Open Five"), 3000), "o5");
        String seenOpen = p.ask("open", "boot", p.boot, "alert", o5.optInt("n"), "ver", 1, "chat", o5.optString("chat"));
        boolean seenSent = sent("tap-open-5", 2000);
        remove("open-5", NotificationListenerService.REASON_APP_CANCEL);
        JSONObject ro5 = got(p.await(answer(seenOpen), 3000), "ro5");
        check("when the chat's own app takes the alert away after the tap, the answer says seen on an unlocked phone",
                seenSent && ro5 != null && ro5.optBoolean("ok") && ro5.optBoolean("seen") && !ro5.optBoolean("locked"),
                seenSent + " " + ro5);

        KeyguardManager.locked = true;
        post(new Note(CHAT, "open-6").title("Open Six").text("Locked").tap("tap-open-6"));
        JSONObject o6 = got(p.await(alert("Open Six"), 3000), "o6");
        String lockedOpen = p.ask("open", "boot", p.boot, "alert", o6.optInt("n"), "ver", 1, "chat", o6.optString("chat"));
        boolean lockedSent = sent("tap-open-6", 2000);
        remove("open-6", NotificationListenerService.REASON_APP_CANCEL);
        JSONObject ro6 = got(p.await(answer(lockedOpen), 3000), "ro6");
        KeyguardManager.locked = false;
        check("behind a locked screen the answer says locked, and seen is false",
                lockedSent && ro6 != null && ro6.optBoolean("locked") && !ro6.optBoolean("seen"), String.valueOf(ro6));

        post(new Note(CHAT, "open-7").title("Open Seven").text("Blocked").tap("tap-open-7"));
        JSONObject o7 = got(p.await(alert("Open Seven"), 3000), "o7");
        String blockedOpen = p.ask("open", "boot", p.boot, "alert", o7.optInt("n"), "ver", 1, "chat", o7.optString("chat"));
        boolean blockedSent = sent("tap-open-7", 2000);
        StrictMode.current.fire();
        JSONObject ro7 = p.await(m -> answer(blockedOpen).test(m) && "blocked".equals(m.optString("error")), 3000);
        Thread.sleep(1600);
        check("a start that Android blocks is answered as blocked, once",
                blockedSent && ro7 != null && p.count(answer(blockedOpen)) == 1, String.valueOf(ro7));

        // a listener taken away while an open waits: the open is answered as gone, and the link stays up to dial again
        post(new Note(CHAT, "open-8").title("Open Eight").text("Mid").tap("tap-open-8"));
        JSONObject o8 = got(p.await(alert("Open Eight"), 3000), "o8");
        String midOpen = p.ask("open", "boot", p.boot, "alert", o8.optInt("n"), "ver", 1, "chat", o8.optString("chat"));
        boolean midSent = sent("tap-open-8", 2000);
        listener.onListenerDisconnected();
        JSONObject ro8 = got(p.await(answer(midOpen), 3000), "ro8");
        check("a listener taken away while an open waits answers the open as gone",
                midSent && ro8 != null && "gone".equals(ro8.optString("error")), String.valueOf(ro8));
        listener.onListenerConnected();
        p = connect();

        // the right: taken away, the computer is told once and the link goes on; given again, the alerts come again
        post(new Note(CHAT, "right-1").title("Right One").text("Kept").tap("tap-right-1"));
        p.await(alert("Right One"), 3000);
        p.acking = false;                          // this one stays unacknowledged when the right goes away
        post(new Note(CHAT, "gone-1").title("Gone Right").text("Unacked"));
        p.await(alert("Gone Right"), 3000);
        NotificationManager.granted = false;
        listener.onListenerDisconnected();
        check("when the right is taken away the computer is told right_missing once",
                p.await(trouble("right_missing"), 3000) != null && p.count(trouble("right_missing")) == 1,
                p.count(trouble("right_missing")) + " lines");
        String pinged = p.ask("ping");
        check("with the right missing the link still answers a ping", p.await(answer(pinged), 3000) != null,
                "no answer to ping");
        p.close();
        p = connect();
        check("a greeting without the right says right_missing once, and nothing is listed",
                p.await(trouble("right_missing"), 5000) != null && p.count(trouble("right_missing")) == 1
                        && synced(p).isEmpty(), p.count(trouble("right_missing")) + " lines");
        NotificationManager.granted = true;
        listener.onListenerConnected();
        p = connect();
        Set<Integer> ids = synced(p);
        JSONObject right = p.await(m -> "alert".equals(m.optString("type")) && "Right One".equals(m.optString("title"))
                && m.optBoolean("active"), 3000);
        check("given again, the right brings the phone's notifications back once, and no right_missing",
                right != null && ids.contains(right.optInt("n")) && p.count(trouble("right_missing")) == 0
                        && p.count(alert("Right One")) == 1, ids + " " + right);
        check("an alert that was queued and not acknowledged when the right went away comes once, not twice",
                p.count(alert("Gone Right")) == 1 && p.count(m -> "alert".equals(m.optString("type"))
                        && "Gone Right".equals(m.optString("title")) && m.has("seq")) == 0,
                p.count(alert("Gone Right")) + " lines");

        // a lost connection: the unacknowledged alert comes again, and the snapshot lists each once
        p.acking = false;
        post(new Note(CHAT, "snap-1").title("Snap One").text("Snap words one"));
        post(new Note(MAIL, "snap-2").title("Snap Two").text("Snap words two"));
        JSONObject s1 = got(p.await(alert("Snap One"), 3000), "s1");
        JSONObject s2 = got(p.await(alert("Snap Two"), 3000), "s2");
        p.close();
        p = connect();
        Set<Integer> after = synced(p);
        check("after a lost connection the snapshot lists each alert once, and the numbers it gives are not doubled",
                s1 != null && s2 != null && after.contains(s1.optInt("n")) && after.contains(s2.optInt("n"))
                        && p.count(m -> "alert".equals(m.optString("type")) && m.optBoolean("active")
                        && "Snap One".equals(m.optString("title"))) == 1
                        && p.count(m -> "alert".equals(m.optString("type")) && m.optBoolean("active")) == after.size(),
                after + " " + p.count(m -> "alert".equals(m.optString("type")) && m.optBoolean("active")));
        check("the unacknowledged alert comes again once, with its number, before the snapshot",
                p.count(m -> "alert".equals(m.optString("type")) && "Snap One".equals(m.optString("title"))
                        && m.has("seq")) == 1, "resends: " + p.count(alert("Snap One")));

        // login codes: the computer's hello says whether it keeps them. Hidden on Android 15 and later, that is one
        // trouble; without codes in the hello, or on an Android that cannot tell, nothing is said
        AppOpsManager.mode = AppOpsManager.MODE_IGNORED;
        p.close();
        p = connect();
        p.say(Json.of("do", "hello", "id", "0000000000000c01", "proto", 1, "codes", true));
        check("with login codes hidden and the computer keeping them, codes_off is said once",
                p.await(trouble("codes_off"), 5000) != null && p.count(trouble("codes_off")) == 1,
                p.count(trouble("codes_off")) + " lines");
        p.close();
        p = connect();
        p.say(Json.of("do", "hello", "id", "0000000000000c02", "proto", 1, "codes", false));
        Thread.sleep(300);
        check("with login codes hidden and the computer not keeping them, nothing is said",
                p.count(trouble("codes_off")) == 0, p.count(trouble("codes_off")) + " lines");
        p.close();
        android.os.Build.VERSION.SDK_INT = 34;     // Android 14: the right does not exist, so the phone cannot tell
        p = connect();
        p.say(Json.of("do", "hello", "id", "0000000000000c03", "proto", 1, "codes", true));
        Thread.sleep(300);
        check("on Android 14 a hidden code is not said, since the phone cannot tell", p.count(trouble("codes_off")) == 0,
                p.count(trouble("codes_off")) + " lines");
        p.close();
        android.os.Build.VERSION.SDK_INT = 37;
        AppOpsManager.mode = AppOpsManager.MODE_ALLOWED;
        p = connect();
        p.say(Json.of("do", "hello", "id", "0000000000000c04", "proto", 1, "codes", true));
        Thread.sleep(300);
        check("with login codes readable, nothing is said", p.count(trouble("codes_off")) == 0,
                p.count(trouble("codes_off")) + " lines");

        // the icon: the app's picture as a PNG, only for an app whose alerts went
        String icon = p.ask("icon", "pkg", CHAT);
        JSONObject ri = got(p.await(answer(icon), 3000), "ri");
        boolean picture = false;
        if (ri != null && ri.optBoolean("ok")) {
            BufferedImage img = ImageIO.read(new ByteArrayInputStream(Base64.getDecoder().decode(ri.optString("png"))));
            picture = img != null && img.getWidth() == 96 && img.getHeight() == 96;
        }
        check("the icon of an app whose alerts went is a 96 x 96 PNG", picture, String.valueOf(ri));
        String noIcon = p.ask("icon", "pkg", "com.example.none");
        JSONObject rn = got(p.await(answer(noIcon), 3000), "rn");
        check("the icon of an app with no alert is refused as no_icon",
                rn != null && "no_icon".equals(rn.optString("error")), String.valueOf(rn));

        // numbers and times on the wire do not follow the phone's language
        Locale.setDefault(new Locale("ar", "EG"));
        post(new Note(CHAT, "locale-1").title("Locale One").text("Digits"));
        JSONObject lc = got(p.await(alert("Locale One"), 3000), "lc");
        Locale.setDefault(Locale.ROOT);
        check("numbers and times on the wire are plain digits, and the icon mark is hex",
                lc != null && lc.optLong("when") == BASE / 1000 && lc.optString("icon").matches("[0-9a-f]{16}"),
                String.valueOf(lc));

        // the app's own notifications, an ongoing one, the clear and open flags on the wire, a summary taken away while
        // it waits, and a notification posted again after it was taken away
        int goneBefore = p.count(type("gone"));
        post(new Note(ctx.getPackageName(), "own-app-1").title("Own App One").text("Own text"));
        Thread.sleep(300);
        remove("own-app-1", NotificationListenerService.REASON_APP_CANCEL);
        Thread.sleep(1000);
        check("the app's own notifications are not sent, and taking one away sends nothing",
                p.count(alert("Own App One")) == 0 && p.count(type("gone")) == goneBefore,
                p.count(alert("Own App One")) + " alerts, " + (p.count(type("gone")) - goneBefore) + " gone lines");

        post(new Note(CHAT, "ongoing-1").title("Ongoing One").text("Playing").ongoing());
        JSONObject og = got(p.await(alert("Ongoing One"), 3000), "og");
        post(new Note(CHAT, "ongoing-1").title("Ongoing One").text("Playing on").ongoing());
        Thread.sleep(1000);
        check("an ongoing notification goes once, marked ongoing, and its later updates are not sent",
                og != null && og.optBoolean("ongoing") && p.count(alert("Ongoing One")) == 1,
                og + ", " + p.count(alert("Ongoing One")) + " alerts");
        remove("ongoing-1", NotificationListenerService.REASON_APP_CANCEL);
        check("an ongoing notification taken away is gone on the computer once",
                og != null && p.await(goneN(og.optInt("n")), 3000) != null && p.count(goneN(og.optInt("n"))) == 1,
                String.valueOf(og));

        post(new Note(CHAT, "stuck-1").title("Stuck One").text("Cannot clear").notClearable());
        JSONObject st = got(p.await(alert("Stuck One"), 3000), "st");
        post(new Note(CHAT, "notap-1").title("No Tap One").text("No tap to open"));
        JSONObject nt = got(p.await(alert("No Tap One"), 3000), "nt");
        check("a notification the user cannot clear says clear false on the wire",
                st != null && !st.optBoolean("clear"), String.valueOf(st));
        check("a notification with no tap says open false on the wire, and can be cleared",
                nt != null && !nt.optBoolean("open") && nt.optBoolean("clear"), String.valueOf(nt));

        int goneHeld = p.count(type("gone"));
        post(new Note(CHAT, "held-1").title("Held One").text("Held").summary().group("held-group"));
        Thread.sleep(200);
        remove("held-1", NotificationListenerService.REASON_APP_CANCEL);
        Thread.sleep(1200);
        check("a summary taken away while it waits is not sent, and nothing is said of it",
                p.count(alert("Held One")) == 0 && p.count(type("gone")) == goneHeld,
                p.count(alert("Held One")) + " alerts, " + (p.count(type("gone")) - goneHeld) + " gone lines");

        post(new Note(CHAT, "again-1").title("Again One").text("First"));
        JSONObject ag1 = got(p.await(alert("Again One"), 3000), "ag1");
        remove("again-1", NotificationListenerService.REASON_APP_CANCEL);
        Thread.sleep(300);
        post(new Note(CHAT, "again-1").title("Again One").text("First"));
        JSONObject ag2 = got(p.await(m -> alert("Again One").test(m) && ag1 != null && m.optInt("n") != ag1.optInt("n"), 3000), "ag2");
        check("a notification posted again after it was taken away is a new alert with a new number",
                ag1 != null && ag2 != null && ag2.optInt("n") > ag1.optInt("n") && ag2.optInt("ver") == 1,
                ag1 + " then " + ag2);

        // nothing of a notification's words is in the log; the log is collected, so the check means something
        List<String> log;
        synchronized (android.util.Log.kept) { log = new ArrayList<>(android.util.Log.kept); }
        String hit = null;
        synchronized (WORDS) {
            for (String line : log) for (String w : WORDS) if (w.length() >= 4 && line.contains(w)) hit = line;
        }
        check("no word of a notification is in the log", hit == null, String.valueOf(hit));
        check("the log is collected, and an open's word is in it",
                log.stream().anyMatch(l -> l.contains("open: seen")), log.size() + " lines");
        p.close();
        race();
        unpaired(caps());
    }
}
