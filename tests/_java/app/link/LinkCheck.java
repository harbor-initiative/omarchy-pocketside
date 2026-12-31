// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Intent;
import android.net.LinkProperties;
import android.net.Network;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * The phone's link, run against a made-up computer on this machine (Computer.java), with the app's Android classes
 * stood in (android/). Prints "ok <check>" or "FAIL <check>: <note>" for each check, and the count at the end.
 * Arguments: the folder with phone.p12 (alias link), computer.p12 (computer) and other.p12 (other), made by keytool.
 */
public final class LinkCheck {
    static final String VERSION = "0.1.1";
    static int passed, failed;
    /** The phone's key store as setup left it: put back for the tests that pair again. */
    static KeyStore phoneKeys;

    static void check(String what, boolean ok, String note) {
        if (ok) {
            passed++;
            System.out.println("ok " + what);
        } else {
            failed++;
            System.out.println("FAIL " + what + ": " + note);
        }
    }

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        KeyStore phoneStore = load(dir.resolve("phone.p12"));
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        X509Certificate computerCert = (X509Certificate) load(dir.resolve("computer.p12")).getCertificate("computer");
        Computer comp = new Computer(dir, phone);
        FakeContext ctx = new FakeContext(VERSION);
        try {
            pair(ctx, comp.port(), computerCert);
            Link.WAIT = new int[]{0, 1, 2};         // seconds: the real ones are 0, 1, 2, 5, 15, 30, 60
            Link.WRITE_MAX_MS = 5_000;              // the real one is 10 s; the write test shortens it for a moment
            Link.SETTLE_MS = 300;                   // the real one is 3 s: address changes are gathered that long
            Link.DIAL_SOON_MS = 500;                // the real one is 30 s
            Link.RESET_MS = 1_000;                  // the real one is 30 s: a connection this long starts the waits again
            ctx.sticky = new Intent(Intent.ACTION_BATTERY_CHANGED).putExtra("level", 80).putExtra("scale", 100)
                    .putExtra("plugged", 1);        // the battery as Android has it before the first change
            phoneKeys = phoneStore;
            Link.start(ctx);
            run(comp, ctx, computerCert);
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        } finally {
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
    private static void pair(FakeContext ctx, int port, X509Certificate computer) throws Exception {
        Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", port)
                .putString("cert", java.util.Base64.getEncoder().encodeToString(computer.getEncoded())).commit();
    }

    private static void run(Computer comp, FakeContext ctx, X509Certificate computerCert) throws Exception {
        // the tries: the computer closes each one at once; the waits are 0.2 s, then 1 s, then 2 s
        long[] at = new long[4];
        for (int i = 0; i < at.length; i++) {
            Computer.Session t = comp.next(10_000);
            if (t == null) break;
            at[i] = System.nanoTime();
            t.close();
        }
        check("the phone tries again after each drop: four tries in all", at[3] != 0, "tries seen: " + count(at));
        if (at[3] != 0) {
            double g1 = secs(at[0], at[1]), g2 = secs(at[1], at[2]), g3 = secs(at[2], at[3]);
            // lower bounds only: the list's waits are at least these; a slow machine may take longer, so no upper bound
            check("the waits between tries are at least the list's: 0.2 s, then 1 s, then 2 s", g1 >= 0.15 && g2 >= 0.9
                            && g3 >= 1.9, String.format(Locale.ROOT, "%.2f, %.2f, %.2f s", g1, g2, g3));
        }

        // the greeting
        Computer.Session s = comp.next(10_000);
        if (s == null) {
            check("the phone greets once it is set up", false, "no connection");
            return;
        }
        JSONObject first = s.first;
        check("the first line says v 1, proto 1, the app's version, who app, the control stream and a boot id",
                first.optInt("v") == 1 && first.optInt("proto") == 1 && VERSION.equals(first.optString("version"))
                        && "app".equals(first.optString("who")) && "control".equals(first.optString("stream"))
                        && first.optString("boot").matches("[0-9a-f]{8}"), first.toString());
        JSONObject hello = new JSONObject(s.line());
        JSONArray can = hello.optJSONArray("can");
        check("the greeting says the app can share and gives the battery; it sends no build number",
                "hello".equals(hello.optString("type")) && can != null && "share".equals(can.optString(0))
                        && hello.optInt("battery") == 80 && hello.optBoolean("charging") && !hello.has("build")
                        && !hello.has("codes"), hello.toString());
        check("the phone is quiet after its greeting: nothing comes for a while, and the link stays up",
                "".equals(next(s, 800)), "a line came, or the link ended");

        // ping, and a change of the battery at once
        String p = id();
        s.say("{\"do\":\"ping\",\"id\":\"" + p + "\"}");
        JSONObject re = new JSONObject(s.line());
        check("ping is answered with its id, ok, the battery and the time",
                p.equals(re.optString("re")) && re.optBoolean("ok") && re.has("battery") && re.has("t"), re.toString());
        ctx.receivers.get(0).onReceive(ctx, new Intent(Intent.ACTION_BATTERY_CHANGED)
                .putExtra("level", 42).putExtra("scale", 100).putExtra("plugged", 1));
        JSONObject power = new JSONObject(s.line());
        check("a change of the battery goes to the computer at once",
                "power".equals(power.optString("type")) && power.optInt("battery") == 42 && power.optBoolean("charging"),
                power.toString());

        // the computer's hello carries the options: the words reach the hooks, the rest does not
        AtomicReference<List<String>> names = new AtomicReference<>();
        Link.hooks.add(new Link.Hook() {
            @Override public void options(List<String> seen) { names.set(seen); }
        });
        String h = id();
        s.say("{\"do\":\"hello\",\"id\":\"" + h + "\",\"proto\":1,\"options\":[\"lock\",\"apps\",\"Bad Name\",\"x\"]}");
        JSONObject hr = new JSONObject(s.line());
        check("hello is answered, and the options that are words reach the hooks",
                h.equals(hr.optString("re")) && hr.optBoolean("ok") && List.of("lock", "apps").equals(names.get()),
                hr + " " + names.get());

        // lines kept until acknowledged: both go out, both come again after a drop, one is acknowledged, then only the other
        Wire w = Send.wire;
        long na = w.keep(Json.of("type", "note", "text", "first"), w.generation());
        long nb = w.keep(Json.of("type", "note", "text", "second"), w.generation());
        JSONObject ka = new JSONObject(s.line()), kb = new JSONObject(s.line());
        check("a kept line goes out with its number", ka.optLong("seq") == na && kb.optLong("seq") == nb
                && "first".equals(ka.optString("text")), ka + " " + kb);
        s.close();

        Computer.Session s2 = comp.next(10_000);
        JSONObject hello2 = new JSONObject(s2.line());
        JSONObject r1 = new JSONObject(s2.line()), r2 = new JSONObject(s2.line());
        check("after a drop both kept lines come again, with the same numbers",
                "hello".equals(hello2.optString("type")) && r1.optLong("seq") == na && r2.optLong("seq") == nb,
                r1 + " " + r2);
        s2.say("{\"do\":\"ack\",\"seq\":" + na + "}");
        s2.close();

        Computer.Session s3 = comp.next(10_000);
        new JSONObject(s3.line());
        JSONObject r3 = new JSONObject(s3.line());
        check("an acknowledged line is not sent again; the other one is", r3.optLong("seq") == nb, r3.toString());
        s3.say("{\"do\":\"ack\",\"seq\":" + nb + "}");
        s3.close();

        Computer.Session s4 = comp.next(10_000);
        JSONObject hello4 = new JSONObject(s4.line());
        String after = next(s4, 800);
        check("once both are acknowledged nothing more is sent again",
                "hello".equals(hello4.optString("type")) && "".equals(after), String.valueOf(after));

        // a line of more than 64 KB: the phone ends the link and dials again
        String p4 = id();
        s4.say("{\"do\":\"ping\",\"id\":\"" + p4 + "\"}");
        JSONObject pr4 = new JSONObject(next(s4, 5000));
        check("ping is answered before the long line", p4.equals(pr4.optString("re")), pr4.toString());
        byte[] big = new byte[70_000];
        Arrays.fill(big, (byte) 'a');
        try {
            s4.out.write(big);
            s4.out.write('\n');
            s4.out.flush();
        } catch (IOException ignored) { }                       // the phone may already have closed
        check("a line longer than 64 KB ends the link", next(s4, 5000) == null, "the link stayed up");
        Computer.Session s5 = comp.next(10_000);
        new JSONObject(s5.line());
        String p5 = id();
        s5.say("{\"do\":\"ping\",\"id\":\"" + p5 + "\"}");
        check("after the long line the link is back and answers", p5.equals(new JSONObject(s5.line()).optString("re")),
                "no answer");

        // the network changes, as Android reports them: a new default network dials once; the same addresses said again
        // dial nothing; new addresses dial once more, to a computer whose first line says another protocol number
        ctx.connectivity.available(new Network(2), "100.64.0.1");
        Computer.Session s5b = comp.next(2000);
        check("a new default network dials again within two seconds", s5b != null, "no new connection");
        if (s5b == null) return;
        new JSONObject(s5b.line());
        for (int i = 0; i < 5; i++) ctx.connectivity.properties(new Network(2), "100.64.0.1");
        check("the same network with the same addresses, said again, dials nothing", comp.next(1500) == null, "dialled again");
        comp.firstProto = 2;
        ctx.connectivity.properties(new Network(2), "100.64.0.9");
        Computer.Session s6 = comp.next(2000);
        comp.firstProto = 1;
        check("new addresses dial once more, and the computer's first line is read", s6 != null, "no new connection");
        if (s6 == null) return;
        new JSONObject(s6.line());

        // the computer's first line says another protocol number: only ping is answered
        String h2 = id(), x = id(), p6 = id();
        s6.say("{\"do\":\"hello\",\"id\":\"" + h2 + "\",\"proto\":2}");
        s6.say("{\"do\":\"share-no\",\"id\":\"" + x + "\",\"share\":\"none\",\"why\":\"space\"}");
        s6.say("{\"do\":\"ping\",\"id\":\"" + p6 + "\"}");
        JSONObject r6 = new JSONObject(next(s6, 5000));
        check("with another protocol number in the first line only ping is answered", p6.equals(r6.optString("re")),
                r6.toString());

        // a computer with another certificate is refused: no greeting, and the phone tries again later
        comp.useOther = true;
        s6.close();
        Computer.Session none = comp.next(2500);
        check("a computer with another certificate is refused and gets no greeting",
                none == null && comp.refused.get() > 0, "greeted; refusals " + comp.refused.get());
        comp.useOther = false;
        Computer.Session s7 = comp.next(6000);
        check("the paired computer is taken again once it shows its own certificate", s7 != null, "no connection");
        if (s7 == null) return;
        new JSONObject(s7.line());
        s7.timeout(0);

        // a text and two files, through Send's Outbox, to the made-up computer that confirms each one
        Map<String, Integer> tickets = new ConcurrentHashMap<>();
        BlockingQueue<JSONObject> replies = new LinkedBlockingQueue<>();
        List<Got> got = Collections.synchronizedList(new ArrayList<>());
        comp.data = sess -> receive(sess, tickets, got);
        responder(s7, tickets, replies);
        byte[] text = "hello from the share".getBytes(StandardCharsets.UTF_8);
        Outbox.Result sentText = Send.outbox.send(Send.wire, (i, c, sent, size) -> { }, "text",
                List.of(item("", "text/plain", text)));
        check("a text is sent through Send's Outbox and the computer confirms it",
                sentText == Outbox.Result.SENT && got.size() == 1 && Arrays.equals(got.get(0).body, text),
                sentText + " " + got.size());
        byte[] a = "a first file\n".repeat(40).getBytes(StandardCharsets.UTF_8);
        byte[] b = new byte[150_000];
        new java.util.Random(7).nextBytes(b);
        Outbox.Result sentFiles = Send.outbox.send(Send.wire, (i, c, sent, size) -> { }, "files",
                List.of(item("a.txt", "text/plain", a), item("b.bin", "application/octet-stream", b)));
        boolean files = got.size() == 3 && got.get(1).name.equals("a.txt") && Arrays.equals(got.get(1).body, a)
                && got.get(2).name.equals("b.bin") && Arrays.equals(got.get(2).body, b);
        check("two files are sent through Send's Outbox, with their names, and the computer confirms both",
                sentFiles == Outbox.Result.SENT && files, sentFiles + " " + got.size());

        // a line kept and not yet acknowledged when the computer is forgotten: it is not sent to the next computer
        w.keep(Json.of("type", "note", "text", "left-behind"), w.generation());

        // forget: the address and the key go, and nothing is dialled after it
        String f = id();
        s7.say("{\"do\":\"forget\",\"id\":\"" + f + "\"}");
        JSONObject fr = null;
        for (JSONObject r; fr == null && (r = replies.poll(3, TimeUnit.SECONDS)) != null; )
            if (f.equals(r.optString("re"))) fr = r;
        check("forget is answered ok", fr != null && fr.optBoolean("ok"), String.valueOf(fr));
        check("forget takes the address and the key away",
                Keys.prefs(ctx).getString("host", null) == null && !Keys.has(), "still set up");
        check("after forget nothing is dialled", comp.next(2000) == null, "dialled");

        // the same computer paired again, with its key put back: the line left behind is not sent; the greeting is
        FakeKeyStore.install(phoneKeys, Computer.PASS.toCharArray());
        pair(ctx, comp.port(), computerCert);
        Link.poke();
        Computer.Session s8 = comp.next(5000);
        if (s8 == null) {
            check("paired again after forget, the phone greets", false, "no connection");
            return;
        }
        new JSONObject(s8.line());
        String left = next(s8, 800);
        check("a line kept when the computer was forgotten is not sent after a new pairing", "".equals(left),
                String.valueOf(left));
        s8.say("{\"do\":\"forget\",\"id\":\"" + f + "\"}");
        JSONObject again = new JSONObject(next(s8, 5000));
        check("a forget with an id already used is refused as a repeat, and the pairing stays",
                "repeat".equals(again.optString("error")) && !again.optBoolean("ok")
                        && Keys.prefs(ctx).getString("host", null) != null && Keys.has(), again.toString());

        // the key gone: a computer that is set up again is not dialled, and no try loops
        Keys.erase();
        pair(ctx, comp.port(), computerCert);
        Link.poke();
        check("with the key gone, a set-up computer is not dialled", comp.next(2000) == null, "dialled");

        // a write that stands longer than the limit closes the link: the computer here does not read, so the phone's
        // writes fill the way, the link is closed, and the phone dials again
        FakeKeyStore.install(phoneKeys, Computer.PASS.toCharArray());
        pair(ctx, comp.port(), computerCert);
        Link.WRITE_MAX_MS = 500;
        Link.poke();
        Computer.Session s9 = comp.next(5000);
        if (s9 == null) {
            check("a write that stands too long closes the link", false, "no connection to stall");
            return;
        }
        new JSONObject(s9.line());
        String bulk = "x".repeat(200_000);
        Thread burst = new Thread(() -> {
            for (int i = 0; i < 200; i++) w.keep(Json.of("type", "note", "text", bulk), w.generation());
        }, "burst");
        burst.setDaemon(true);
        burst.start();
        Computer.Session s10 = comp.next(6000);
        Link.WRITE_MAX_MS = 5_000;
        check("a write that stands longer than the limit closes the link, and the phone dials again", s10 != null,
                "no new connection");

        // Android 17 local-network permission: an RFC1918 address is not dialled without it, and the hooks hear it once
        ctx.localNetwork = false;
        java.util.concurrent.atomic.AtomicReference<Boolean> localState = new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicInteger localCalls = new java.util.concurrent.atomic.AtomicInteger();
        java.util.concurrent.CountDownLatch firstLocal = new java.util.concurrent.CountDownLatch(1);
        Link.Hook local = new Link.Hook() {
            @Override public void localNetwork(Link l, boolean allowed) {
                localState.set(allowed);
                localCalls.incrementAndGet();
                firstLocal.countDown();
            }
        };
        Link.hooks.add(local);
        Keys.prefs(ctx).edit().putString("host", "192.168.20.20").putInt("port", comp.port()).commit();
        Link.poke();
        boolean heardDenied = firstLocal.await(3, TimeUnit.SECONDS);
        int callsBefore = localCalls.get();
        check("on Android 17 a LAN address is not dialled without the local-network permission",
                heardDenied && Boolean.FALSE.equals(localState.get()) && comp.next(1500) == null,
                localState.get() + " calls " + callsBefore);
        Thread.sleep(1500);
        check("the missing permission brings no tight retry and no stream of state hooks",
                localCalls.get() == callsBefore, "calls " + localCalls.get());
        long gen = Send.wire.generation();
        boolean secondRefused = false;
        try { Send.wire.open(gen).cut.close(); }
        catch (IOException e) { secondRefused = true; }
        check("a second connection to a LAN address is refused without the permission, and the pairing is unchanged",
                secondRefused && Send.wire.generation() == gen
                        && "192.168.20.20".equals(Keys.prefs(ctx).getString("host", null)),
                "refused " + secondRefused);
        check("the local-network permission is asked for only for RFC1918 and link-local LAN addresses",
                !Link.localNetworkAllowed(ctx, "10.0.0.5") && !Link.localNetworkAllowed(ctx, "172.16.0.5")
                        && !Link.localNetworkAllowed(ctx, "192.168.20.5")
                        && !Link.localNetworkAllowed(ctx, "169.254.20.5")
                        && Link.localNetworkAllowed(ctx, "100.64.0.5")
                        && Link.localNetworkAllowed(ctx, "127.0.0.1"), "wrong address classification");
        ctx.localNetwork = true;
        check("the same LAN address is allowed once the permission is granted",
                Link.localNetworkAllowed(ctx, "192.168.20.5"), "still blocked");
        Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", comp.port()).commit();
        Link.poke();
        Computer.Session s11 = comp.next(5000);
        for (int i = 0; i < 50 && !Boolean.TRUE.equals(localState.get()); i++) Thread.sleep(50);
        check("with the permission granted, the link dials again and the state hooks say allowed",
                s11 != null && Boolean.TRUE.equals(localState.get()),
                localState.get() + " / " + (s11 != null));
        Link.hooks.remove(local);
    }

    /** A random lowercase hex string of the given number of bytes. */
    static String random(int bytes) {
        byte[] b = new byte[bytes];
        new SecureRandom().nextBytes(b);
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format(Locale.ROOT, "%02x", x & 255));
        return s.toString();
    }

    /** An id for a command: eight bytes of hex. */
    static String id() { return random(8); }

    /** One line from the phone: the line, "" when none came in time, or null at the end of the connection. */
    static String next(Computer.Session s, int ms) throws IOException {
        s.timeout(ms);
        try {
            return s.line();
        } catch (SocketTimeoutException e) {
            return "";
        } catch (IOException e) {
            return null;
        } finally {
            s.timeout(10_000);
        }
    }

    static double secs(long from, long to) { return (to - from) / 1e9; }

    static String count(long[] at) {
        int n = 0;
        for (long t : at) if (t != 0) n++;
        return n + " of " + at.length;
    }

    /** A check of one piece of a share: the phone's data stream, read to its end and confirmed with its SHA-256. */
    static final class Got {
        final String name, mime;
        final byte[] body;

        Got(String name, String mime, byte[] body) {
            this.name = name;
            this.mime = mime;
            this.body = body;
        }
    }

    /** The data stream of one item: its meta line, its pieces with their lengths, and the SHA-256 that ends it. */
    static void receive(Computer.Session sess, Map<String, Integer> tickets, List<Got> got) {
        try {
            if (tickets.remove(sess.first.optString("ticket")) == null) {
                sess.say("{\"ok\":false,\"error\":\"gone\"}");
                return;
            }
            JSONObject meta = new JSONObject(sess.line());
            DataInputStream din = new DataInputStream(sess.in);
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            for (int len; (len = din.readInt()) != 0; ) {
                byte[] piece = new byte[len];
                din.readFully(piece);
                body.write(piece);
                md.update(piece);
            }
            byte[] sum = new byte[32];
            din.readFully(sum);
            boolean same = Arrays.equals(sum, md.digest());
            got.add(new Got(meta.optString("name"), meta.optString("mime"), body.toByteArray()));
            sess.say(same ? "{\"ok\":true}" : "{\"ok\":false,\"error\":\"failed\"}");
        } catch (Exception e) {
            try { sess.say("{\"ok\":false,\"error\":\"failed\"}"); }
            catch (IOException ignored) { }                     // the phone is gone: nothing more to say
        } finally {
            sess.close();
        }
    }

    /**
     * The computer's side of the control stream for a share: each offer gets one share-go per item, each probe is
     * acknowledged, and the phone's own answers are passed on to the test.
     */
    static void responder(Computer.Session s, Map<String, Integer> tickets, BlockingQueue<JSONObject> replies) {
        Thread t = new Thread(() -> {
            try {
                for (String line; (line = s.line()) != null; ) {
                    JSONObject m = new JSONObject(line);
                    if (m.has("re")) replies.add(m);
                    else if ("probe".equals(m.optString("type"))) s.say("{\"do\":\"ack\",\"seq\":" + m.optLong("seq") + "}");
                    else if ("share".equals(m.optString("type"))) {
                        for (int n = 1; n <= m.optInt("count"); n++) {
                            String ticket = random(16);
                            tickets.put(ticket, n);
                            s.say("{\"do\":\"share-go\",\"id\":\"" + id() + "\",\"share\":\"" + m.optString("id")
                                    + "\",\"n\":" + n + ",\"ticket\":\"" + ticket + "\"}");
                        }
                    }
                }
            } catch (Exception e) {
                // the link ended
            }
        }, "computer control");
        t.setDaemon(true);
        t.start();
    }

    /** An item of a share, from bytes in memory. */
    static Outbox.Item item(String name, String mime, byte[] bytes) {
        return new Outbox.Item() {
            @Override public String name() { return name; }
            @Override public String mime() { return mime; }
            @Override public Long size() { return (long) bytes.length; }
            @Override public InputStream open() { return new ByteArrayInputStream(bytes); }
        };
    }
}
