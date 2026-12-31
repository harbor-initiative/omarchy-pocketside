// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Intent;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.net.ServerSocket;
import java.net.SocketTimeoutException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/** The phone's connection in time, against the made-up computer: nothing wakes at rest, the waits between tries grow
 *  when a computer answers and drops, a notice does not restart them, many network changes make one try, the same
 *  addresses dial nothing, a lost network ends the link, an offer is given its answer time, and the chat mark's key is
 *  made fresh. The link's constants are shortened where the scale needs it; the waits are the real list's in seconds
 *  except where it says so. Prints "ok" and "FAIL" lines and a final count. */
public final class RestCheck {
    static int passed, failed;

    static void check(String what, boolean ok, String note) {
        if (ok) {
            passed++;
            System.out.println("ok " + what);
        } else {
            failed++;
            System.out.println("FAIL " + what + ": " + note);
        }
    }

    /** When each try ended, as the phone logged it: a "no link" or a drop by the computer. */
    static final List<Long> tries = Collections.synchronizedList(new ArrayList<>());

    static void recordTries() {
        Thread t = new Thread(() -> {
            int seen = 0;
            while (true) {
                long now = System.nanoTime();
                synchronized (Log.kept) {
                    for (int i = seen; i < Log.kept.size(); i++) {
                        String line = Log.kept.get(i);
                        if (line.contains("no link:") || line.contains("closed by the computer")) tries.add(now);
                    }
                    seen = Log.kept.size();
                }
                try { Thread.sleep(2); } catch (InterruptedException e) { return; }
            }
        }, "recorder");
        t.setDaemon(true);
        t.start();
    }

    static double secs(long from, long to) { return (to - from) / 1e9; }

    static void sleep(long ms) throws InterruptedException { Thread.sleep(ms); }

    /** The state of the first live thread of this name: a timed wait is TIMED_WAITING, an untimed one WAITING. */
    static String stateOf(String name) {
        for (Map.Entry<Thread, StackTraceElement[]> e : Thread.getAllStackTraces().entrySet())
            if (e.getKey().getName().equals(name)) return e.getKey().getState().name();
        return "none";
    }

    static void setPort(FakeContext ctx, int port) {
        Keys.prefs(ctx).edit().putInt("port", port).commit();
    }

    static int freePort() throws IOException {
        try (ServerSocket s = new ServerSocket(0)) { return s.getLocalPort(); }
    }

    static final String talkFirst = "{\"v\":1,\"proto\":1,\"version\":\"0.1.0\",\"who\":\"computer\",\"stream\":\"control\"}";
    static final String talkPing = "{\"do\":\"ping\",\"id\":\"0123456789abcdef\"}";

    /** A wire for the outbox's answer: nothing acknowledges; a redial is counted; a line heard is counted. */
    static final class Quiet implements Wire {
        final AtomicInteger redials = new AtomicInteger();
        final AtomicLong heard = new AtomicLong();

        @Override public boolean up() { return true; }
        @Override public void dial() { }
        @Override public void redial() { redials.incrementAndGet(); }
        @Override public void say(JSONObject line) { }
        @Override public boolean say(JSONObject line, long under) { return true; }
        @Override public long keep(JSONObject line, long under) { return 1; }
        @Override public long generation() { return 0; }
        @Override public long heardCount() { return heard.get(); }
        @Override public Outbox.Conn open(long under) throws Exception { throw new Exception("no second connection here"); }
    }

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        KeyStore phoneStore = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(dir.resolve("phone.p12"))) { phoneStore.load(in, Computer.PASS.toCharArray()); }
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        KeyStore computerStore = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(dir.resolve("computer.p12"))) { computerStore.load(in, Computer.PASS.toCharArray()); }
        X509Certificate computerCert = (X509Certificate) computerStore.getCertificate("computer");
        Computer comp = new Computer(dir, phone);
        FakeContext ctx = new FakeContext(LinkCheck.VERSION);
        ctx.sticky = new Intent(Intent.ACTION_BATTERY_CHANGED).putExtra("level", 80).putExtra("scale", 100)
                .putExtra("plugged", 1);
        try {
            // the scale: the list's waits in seconds are kept (0, 1, 2, then 4 s for the ones this check reaches)
            Link.WAIT = new int[]{0, 1, 2, 4};
            Link.WRITE_MAX_MS = 5_000;
            Link.SETTLE_MS = 300;
            Link.DIAL_SOON_MS = 1_000;
            Link.RESET_MS = 1_500;
            check("an offer is given 15 s for its answer", Outbox.ANSWER_MS == 15_000, "" + Outbox.ANSWER_MS);
            recordTries();
            Field liveField = Link.class.getDeclaredField("live");
            liveField.setAccessible(true);
            Method dialSoon = Link.class.getDeclaredMethod("dialSoon");
            dialSoon.setAccessible(true);

            // unpaired and idle: both of the link's threads wait without a time
            Link.start(ctx);
            sleep(300);
            check("at rest, unpaired: the connection and the write watch both wait without a time",
                    "WAITING".equals(stateOf("link")) && "WAITING".equals(stateOf("link watch")),
                    "link " + stateOf("link") + ", link watch " + stateOf("link watch"));

            // paired and connected, nothing sent: the write watch still waits without a time
            pair(ctx, comp.port(), computerCert);
            Link.poke();
            Computer.Session s = comp.next(10_000);
            sleep(500);
            check("at rest, connected: the write watch waits without a time",
                    s != null && "WAITING".equals(stateOf("link watch")), "link watch " + stateOf("link watch"));

            // a computer that answers and drops at once: the waits between tries grow, they do not start again
            if (s != null) s.close();
            int base = tries.size();
            for (int i = 0; i < 3; i++) {
                Computer.Session t = comp.next(10_000);
                if (t == null) break;
                t.say(talkFirst);
                t.say(talkPing);
                t.close();
            }
            waitFor(() -> tries.size() >= base + 4, 10_000);
            if (tries.size() >= base + 4) {
                long t1 = tries.get(base + 1), t2 = tries.get(base + 2), t3 = tries.get(base + 3);
                check("a computer that answers and drops at once: the waits grow (1 s, then 2 s), they do not start again",
                        secs(t1, t2) >= 0.9 && secs(t2, t3) >= 1.9,
                        String.format("%.2f s, %.2f s", secs(t1, t2), secs(t2, t3)));
            } else {
                check("a computer that answers and drops at once: the waits grow (1 s, then 2 s), they do not start again",
                        false, "tries seen after the drops: " + (tries.size() - base));
            }

            // the computer is off: notices every 100 ms for 3.5 s make at most one try a second
            setPort(ctx, freePort());
            Link.poke();
            int beforeOff = tries.size();
            long from = System.nanoTime();
            Link link = (Link) liveField.get(null);
            for (int i = 0; i < 35; i++) { dialSoon.invoke(link); sleep(100); }
            long offEnd = System.nanoTime();
            long offTries = tries.stream().filter(x -> x >= from && x <= offEnd).count();
            check("the computer off, notices every 100 ms: at most one try a second, not one per notice",
                    offTries >= 2 && offTries <= 5, "tries in 3.5 s: " + offTries + " (since " + beforeOff + ")");

            // a notice that comes while the waits run: its try comes, and the waits go on as they were
            long lastTry = tries.get(tries.size() - 1);
            long wait = lastTry + 2_000_000_000L - System.nanoTime();
            if (wait > 0) sleep(wait / 1_000_000L);
            int mark = tries.size();
            dialSoon.invoke(link);
            sleep(4_500);
            if (tries.size() >= mark + 2) {
                long ask = tries.get(mark), next = tries.get(mark + 1);
                check("a notice's try does not start the waits again: the next try is at least 3 s later",
                        secs(ask, next) >= 3.0, String.format("%.2f s", secs(ask, next)));
            } else {
                check("a notice's try does not start the waits again: the next try is at least 3 s later",
                        false, "tries after the notice: " + (tries.size() - mark));
            }

            // a storm of network changes while the computer is off: one try after they stop
            waitFor(() -> tries.size() > 0, 1_000);
            long storm = System.nanoTime();
            int beforeStorm = tries.size();
            for (int i = 0; i < 100; i++) {
                ctx.connectivity.properties(ctx.connectivity.current, "192.0.2." + (i + 10) + "/24");
                sleep(5);
            }
            sleep(3_000);
            long stormTries = tries.stream().filter(x -> x >= storm && x <= storm + 3_000_000_000L).count();
            check("a hundred network changes in half a second make one try, after they stop",
                    stormTries >= 1 && stormTries <= 2, "tries after the changes: " + stormTries + " (before " + beforeStorm + ")");

            // the computer back on: a connection, then the same addresses said again dial nothing
            setPort(ctx, comp.port());
            Link.poke();
            Computer.Session s1 = comp.next(10_000);
            check("the computer back on: the phone connects", s1 != null, "no connection");
            ctx.connectivity.properties(ctx.connectivity.current, ctx.connectivity.addresses);
            sleep(300);
            Computer.Session again = comp.next(1_500);
            check("the same network with the same addresses, said again, dials nothing",
                    again == null && s1 != null, "a new connection came");

            // a lost default network ends the link at once
            if (s1 != null) {
                ctx.connectivity.lost(ctx.connectivity.current);
                boolean ended = false;
                s1.timeout(500);
                long deadline = System.nanoTime() + 3_000_000_000L;
                while (System.nanoTime() < deadline && !ended) {
                    try {
                        ended = s1.line() == null;
                    } catch (SocketTimeoutException e) {
                        // still open: keep waiting
                    } catch (IOException e) {
                        ended = true;
                    }
                }
                check("a lost default network ends the link within 3 s", ended, "the connection stayed open");
            }

            // the chat mark's key is made fresh, not a constant: a second copy of the class has another key
            byte[] mine = secretOf(Rules.class);
            byte[] other = secretOf(freshRules());
            check("the chat mark's key is not all zeros, and another load of the class has another key",
                    !allZero(mine) && !Arrays.equals(mine, other), "same key or all zeros");

            // an offer's answer: a computer that talks but gives no answer is not dropped; one heard from nothing is
            Outbox box = new Outbox();
            Outbox.Item item = new Outbox.Item() {
                @Override public String name() { return "a.txt"; }
                @Override public String mime() { return "text/plain"; }
                @Override public Long size() { return 5L; }
                @Override public InputStream open() { return new ByteArrayInputStream(new byte[]{1, 2, 3, 4, 5}); }
            };
            int answerDefault = Outbox.ANSWER_MS;
            Outbox.ANSWER_MS = 500;
            try {
                Quiet talking = new Quiet();
                new Thread(() -> { try { sleep(150); } catch (InterruptedException ignored) { } talking.heard.incrementAndGet(); }).start();
                Outbox.Result talked = box.send(talking, (i, n, sent, size) -> { }, "text", List.of(item));
                check("an offer the computer talks about but does not answer is not redialled",
                        talked == Outbox.Result.NO_ANSWER && talking.redials.get() == 0,
                        talked + ", redials " + talking.redials.get());
                Quiet silent = new Quiet();
                Outbox.Result none = box.send(silent, (i, n, sent, size) -> { }, "text", List.of(item));
                check("an offer nothing at all came after is redialled once",
                        none == Outbox.Result.NO_ANSWER && silent.redials.get() == 1,
                        none + ", redials " + silent.redials.get());
            } finally {
                Outbox.ANSWER_MS = answerDefault;
            }
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        } finally {
            comp.close();
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);       // the link's threads are not daemons: end the JVM here
    }

    static void pair(FakeContext ctx, int port, X509Certificate computer) throws Exception {
        Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", port)
                .putString("cert", Base64.getEncoder().encodeToString(computer.getEncoded())).commit();
    }

    static void waitFor(java.util.function.BooleanSupplier ok, long ms) throws InterruptedException {
        long end = System.nanoTime() + ms * 1_000_000L;
        while (!ok.getAsBoolean() && System.nanoTime() < end) Thread.sleep(5);
    }

    static boolean allZero(byte[] b) {
        for (byte x : b) if (x != 0) return false;
        return true;
    }

    static byte[] secretOf(Class<?> c) throws Exception {
        Field f = c.getDeclaredField("SECRET");
        f.setAccessible(true);
        return (byte[]) f.get(null);
    }

    /** A loader that defines one class from its bytes: the class is made again, with its static key made anew. */
    static final class Loader extends ClassLoader {
        Loader(ClassLoader parent) { super(parent); }
        Class<?> define(String name, byte[] bytes) { return defineClass(name, bytes, 0, bytes.length); }
    }

    static Class<?> freshRules() throws Exception {
        byte[] bytes;
        try (InputStream in = Rules.class.getResourceAsStream("Rules.class")) {
            bytes = in.readAllBytes();
        }
        return new Loader(RestCheck.class.getClassLoader()).define(Rules.class.getName(), bytes);
    }
}
