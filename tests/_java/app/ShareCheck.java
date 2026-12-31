// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PipedInputStream;
import java.io.PipedOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Outbox and Wire against a made-up computer, on a computer without Android. Each check prints one line: "ok" with
 * its name, or "FAIL" with what differed. The last line counts them; the exit status is 1 when one failed.
 */
public final class ShareCheck {
    static int passed, failed;

    static void check(String name, boolean ok, String detail) {
        if (ok) {
            passed++;
            System.out.println("ok " + name);
        } else {
            failed++;
            System.out.println("FAIL " + name + ": " + detail);
        }
    }

    static void check(String name, boolean ok) { check(name, ok, "not as expected"); }

    static void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    static String hex32(long n) { return String.format(Locale.ROOT, "%032x", n); }

    /** One received item, as the made-up computer took it. */
    static final class Got {
        String ticket, name, mime, rawHeader, rawItem;
        Long size;
        byte[] bytes = new byte[0];
        boolean digestOk;
    }

    /** A made-up computer. It asks for items the way the scenario says, and answers each one as told. */
    static final class Fake implements Wire {
        volatile boolean connected = true, connectOnDial, alive = true, dropFirstOffer;
        volatile int dropOffers;                // the offers 1..dropOffers are cut off: each one is a lost link
        volatile String ask = "none";           // "go", "repeat", "command", "reason:<why>" or "none"
        volatile Outbox box;
        final Map<Integer, String> answers = new ConcurrentHashMap<>();     // item number -> "ok", a reason, "silent"
        final Map<String, Integer> ticketItem = new ConcurrentHashMap<>();
        final Map<String, Integer> receipts = new ConcurrentHashMap<>();
        final List<String> lines = Collections.synchronizedList(new ArrayList<>());
        final List<JSONObject> said = Collections.synchronizedList(new ArrayList<>());
        final List<Got> got = Collections.synchronizedList(new ArrayList<>());
        final AtomicInteger dials = new AtomicInteger(), redials = new AtomicInteger(), offers = new AtomicInteger();
        final AtomicLong seq = new AtomicLong();
        volatile long gen;                      // the pairing's number: a test moves it on as a forget does
        volatile boolean chatty;                // the computer talks and never answers an offer
        final AtomicLong heard = new AtomicLong();

        @Override public boolean up() { return connected; }

        @Override public void dial() {
            dials.incrementAndGet();
            if (!connectOnDial) return;
            new Thread(() -> {
                sleep(50);
                connected = true;
                box.up();
            }).start();
        }

        @Override public void redial() { redials.incrementAndGet(); }

        @Override public void say(JSONObject line) {
            lines.add(line.toString());
            said.add(line);
            if (!"share".equals(line.optString("type"))) return;
            int offer = offers.incrementAndGet();
            if (chatty) {                       // the computer talks and does not answer: a line came, and no go
                heard.incrementAndGet();
                return;
            }
            boolean drop = (dropFirstOffer && offer == 1) || offer <= dropOffers;
            String id = line.optString("id"), mode = ask;
            int count = line.optInt("count");
            new Thread(() -> respond(id, count, mode, drop)).start();
        }

        @Override public boolean say(JSONObject line, long under) {
            if (under != gen) return false;
            say(line);
            return true;
        }

        @Override public long keep(JSONObject line, long under) {
            if (under != gen) return -1;
            lines.add(line.toString());
            said.add(line);
            long n = seq.incrementAndGet();
            if (alive) box.acked(n);            // a live computer answers at once, before the number is known here
            return n;
        }

        @Override public long generation() { return gen; }

        @Override public long heardCount() { return heard.get(); }

        @Override public Outbox.Conn open(long under) throws IOException {
            if (under != gen) throw new IOException("the pairing changed");
            PipedInputStream toComputer = new PipedInputStream(1 << 20);
            PipedOutputStream out = new PipedOutputStream(toComputer);
            PipedInputStream fromComputer = new PipedInputStream(1 << 16);
            PipedOutputStream back = new PipedOutputStream(fromComputer);
            CountDownLatch closed = new CountDownLatch(1);
            Thread t = new Thread(() -> computerSide(toComputer, back, closed), "computer side");
            t.setDaemon(true);
            t.start();
            Closeable cut = () -> {
                closed.countDown();
                toComputer.close();
                fromComputer.close();
                out.close();
                back.close();
            };
            return new Outbox.Conn(fromComputer, out, cut);
        }

        private void respond(String id, int count, String mode, boolean drop) {
            sleep(20);
            if (drop) {
                box.lost();
                return;
            }
            if (mode.startsWith("reason:")) {
                box.no(id, mode.substring("reason:".length()));
                return;
            }
            if (mode.equals("command")) {
                String t = hex32(seq.incrementAndGet());
                ticketItem.put(t, 1);
                box.command(this, "share-go", "c1", Json.of("share", id, "n", 1, "ticket", t));
                return;
            }
            if (mode.equals("repeat")) {
                for (int i = 0; i < 6; i++) {
                    ask(id, 1);
                    sleep(5);
                }
                return;
            }
            if (mode.equals("go")) {
                for (int n = 1; n <= count; n++) {
                    ask(id, n);
                    sleep(5);
                }
            }
        }

        private void ask(String id, int n) {
            String t = hex32(seq.incrementAndGet());
            ticketItem.put(t, n);
            box.go(id, n, t);
        }

        private void computerSide(InputStream in, OutputStream back, CountDownLatch closed) {
            Got g = new Got();
            try {
                DataInputStream d = new DataInputStream(in);
                g.rawHeader = readLine(d);
                g.ticket = new JSONObject(g.rawHeader).optString("ticket");
                g.rawItem = readLine(d);
                JSONObject m = new JSONObject(g.rawItem);
                g.name = m.optString("name");
                g.mime = m.optString("mime");
                g.size = m.isNull("size") ? null : m.getLong("size");
                MessageDigest sum = MessageDigest.getInstance("SHA-256");
                ByteArrayOutputStream all = new ByteArrayOutputStream();
                for (int len; (len = d.readInt()) != 0; ) {
                    byte[] piece = new byte[len];
                    d.readFully(piece);
                    all.write(piece);
                    sum.update(piece);
                }
                byte[] digest = new byte[32];
                d.readFully(digest);
                g.bytes = all.toByteArray();
                g.digestOk = Arrays.equals(digest, sum.digest());
                got.add(g);
                int n = ticketItem.getOrDefault(g.ticket, 0);
                String how = answers.getOrDefault(n, "ok");
                if (how.equals("silent")) {
                    closed.await(5, TimeUnit.SECONDS);
                    return;
                }
                String answer = how.equals("ok") ? "{\"ok\":true}" : "{\"ok\":false,\"error\":\"" + how + "\"}";
                back.write((answer + "\n").getBytes(StandardCharsets.UTF_8));
                back.flush();
                receipts.merge(g.ticket, 1, Integer::sum);
                closed.await(5, TimeUnit.SECONDS);
            } catch (Exception e) {
                // the share was cut: nothing more to say
            }
        }

        private static String readLine(DataInputStream d) throws IOException {
            StringBuilder b = new StringBuilder();
            for (int c; (c = d.read()) >= 0 && c != '\n'; ) b.append((char) c);
            return b.toString();
        }
    }

    static Outbox.Item item(String name, String mime, Long size, byte[] bytes) {
        return new Outbox.Item() {
            @Override public String name() { return name; }
            @Override public String mime() { return mime; }
            @Override public Long size() { return size; }
            @Override public InputStream open() { return new ByteArrayInputStream(bytes); }
        };
    }

    static Outbox.Item text(String s) {
        byte[] b = s.getBytes(StandardCharsets.UTF_8);
        return item("", "text/plain", (long) b.length, b);
    }

    static Outbox.Item file(String name, int size) {
        byte[] b = new byte[size];
        Arrays.fill(b, (byte) 'f');
        return item(name, "application/octet-stream", (long) size, b);
    }

    static Outbox.Result send(Outbox box, Fake w, String kind, Outbox.Item... items) throws InterruptedException {
        w.box = box;
        return box.send(w, (i, c, s, z) -> { }, kind, Arrays.asList(items));
    }

    static boolean asciiOnly(String s) {
        for (char c : s.toCharArray()) if (c > 127) return false;
        return true;
    }

    static boolean shareLine(Fake w, int n) {
        int seen = 0;
        for (JSONObject j : w.said) if ("share".equals(j.optString("type"))) seen++;
        return seen == n;
    }

    static void everything() throws Exception {
        // the offer, the items and the receipts
        {
            Fake w = new Fake();
            w.ask = "go";
            w.answers.put(1, "ok");
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("Hallo, Welt"));
            check("text goes once and is said as a text", r == Outbox.Result.SENT, "got " + r);
            check("text arrives whole, as text/plain with no name",
                    w.got.size() == 1 && w.got.get(0).digestOk && w.got.get(0).name.isEmpty()
                            && w.got.get(0).mime.equals("text/plain")
                            && new String(w.got.get(0).bytes, StandardCharsets.UTF_8).equals("Hallo, Welt"),
                    w.got.isEmpty() ? "nothing arrived" : w.got.get(0).rawItem);
            JSONObject offer = w.said.get(0);
            check("the offer has type, id, kind and count",
                    "share".equals(offer.optString("type")) && offer.optString("id").matches("[0-9a-f]{32}")
                            && "text".equals(offer.optString("kind")) && offer.optInt("count") == 1,
                    offer.toString());
            check("a probe follows the offer", w.said.size() > 1 && "probe".equals(w.said.get(1).optString("type")),
                    w.said.size() > 1 ? w.said.get(1).toString() : "no probe");
        }
        {
            Fake w = new Fake();
            w.ask = "go";
            for (int n = 1; n <= 3; n++) w.answers.put(n, "ok");
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files", file("a.txt", 10), file("b.txt", 20), file("c.txt", 30));
            check("files go and are received in the order they are asked", r == Outbox.Result.SENT && w.got.size() == 3
                    && w.got.get(0).name.equals("a.txt") && w.got.get(1).name.equals("b.txt")
                    && w.got.get(2).name.equals("c.txt"), "result " + r + ", " + w.got.size() + " received");
            check("each item gets one receipt", w.receipts.size() == 3
                    && w.receipts.values().stream().allMatch(c -> c == 1), "receipts " + w.receipts);
        }
        {
            Fake w = new Fake();
            w.ask = "go";
            w.answers.put(1, "no_space");
            w.answers.put(2, "ok");
            w.answers.put(3, "ok");
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files", file("a", 5), file("b", 5), file("c", 5));
            check("a refused item does not stop the others", r == Outbox.Result.NO_ROOM && w.got.size() == 3,
                    "result " + r + ", " + w.got.size() + " received");
        }
        // what the computer answers for an item, and what the user is told
        String[][] reasons = {{"too_big", "TOO_BIG"}, {"no_space", "NO_ROOM"}, {"limit", "ENOUGH"},
                {"failed", "REFUSED"}, {"checksum", "NOT_ARRIVED"}, {"silent", "NOT_ARRIVED"}};
        for (String[] pair : reasons) {
            Fake w = new Fake();
            w.ask = "go";
            w.answers.put(1, pair[0]);
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files", file("a", 5));
            check("item answer " + pair[0] + " is said as " + pair[1], r.name().equals(pair[1]), "got " + r);
        }
        // what the computer says instead of asking
        String[][] whys = {{"space", "NO_ROOM"}, {"limit", "ENOUGH"}, {"failed", "REFUSED"}, {"other", "NOT_ARRIVED"}};
        for (String[] pair : whys) {
            Fake w = new Fake();
            w.ask = "reason:" + pair[0];
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files", file("a", 5));
            check("share-no " + pair[0] + " is said as " + pair[1], r.name().equals(pair[1]), "got " + r);
        }
        {
            Fake w = new Fake();
            w.connected = false;
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("x"));
            check("no connection: not connected, and the link is dialled", r == Outbox.Result.NOT_CONNECTED
                    && w.dials.get() >= 1 && w.lines.isEmpty(), "result " + r + ", dials " + w.dials.get());
        }
        {
            Fake w = new Fake();
            w.connected = false;
            w.connectOnDial = true;
            w.ask = "go";
            w.answers.put(1, "ok");
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("x"));
            check("a dial that connects in time goes on", r == Outbox.Result.SENT, "got " + r);
        }
        {
            Fake w = new Fake();
            w.alive = false;
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("x"));
            check("no answer and no probe: no answer, and the link is dialled again",
                    r == Outbox.Result.NO_ANSWER && w.redials.get() == 1, "result " + r + ", redials " + w.redials.get());
        }
        {
            Fake w = new Fake();
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("x"));
            check("a live computer that does not know the share: update", r == Outbox.Result.UPDATE
                    && w.redials.get() == 0, "result " + r + ", redials " + w.redials.get());
        }
        {
            Fake w = new Fake();
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files", file("a", 1), file("b", 1), file("c", 1), file("d", 1),
                    file("e", 1), file("f", 1), file("g", 1), file("h", 1), file("i", 1), file("j", 1), file("k", 1),
                    file("l", 1), file("m", 1), file("n", 1), file("o", 1), file("p", 1), file("q", 1), file("r", 1),
                    file("s", 1), file("t", 1), file("u", 1));
            check("21 items: too many, and nothing is offered", r == Outbox.Result.TOO_MANY && shareLine(w, 0),
                    "result " + r);
        }
        {
            Fake w = new Fake();
            w.ask = "go";
            for (int n = 1; n <= 20; n++) w.answers.put(n, "ok");
            Outbox box = new Outbox();
            Outbox.Item[] twenty = new Outbox.Item[20];
            for (int i = 0; i < 20; i++) twenty[i] = file("f" + i, 1);
            Outbox.Result r = send(box, w, "files", twenty);
            check("20 items go", r == Outbox.Result.SENT && w.got.size() == 20, "result " + r + ", " + w.got.size());
        }
        {
            Fake w = new Fake();
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("a".repeat(Outbox.TEXT_MAX + 1)));
            check("a text one byte over the limit is too long", r == Outbox.Result.TOO_LONG && shareLine(w, 0),
                    "result " + r);
        }
        {
            Fake w = new Fake();
            w.ask = "go";
            w.answers.put(1, "ok");
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("a".repeat(Outbox.TEXT_MAX)));
            check("a text of exactly the limit goes", r == Outbox.Result.SENT, "result " + r);
        }
        {
            Fake w = new Fake();
            Outbox box = new Outbox();
            String euros = "\u20ac".repeat(40_000);            // 40,000 characters, 120,000 bytes
            Outbox.Result r = send(box, w, "text", text(euros));
            check("the limit counts bytes, not characters", r == Outbox.Result.TOO_LONG
                    && !Outbox.fitsText(euros) && Outbox.fitsText("a".repeat(Outbox.TEXT_MAX)), "result " + r);
        }
        long before = Outbox.MAX_BYTES;
        try {
            Outbox.MAX_BYTES = 3000;
            {
                Fake w = new Fake();
                w.ask = "go";
                w.answers.put(1, "ok");
                Outbox box = new Outbox();
                Outbox.Result r = send(box, w, "files", file("big", 3001));
                check("a file over the size limit is refused before its bytes go", r == Outbox.Result.TOO_BIG
                        && w.got.isEmpty(), "result " + r + ", received " + w.got.size());
            }
            {
                Fake w = new Fake();
                w.ask = "go";
                w.answers.put(1, "ok");
                Outbox box = new Outbox();
                Outbox.Result r = send(box, w, "files", item("unknown", "x/y", null, new byte[3001]));
                check("an unknown size is counted while it is read", r == Outbox.Result.TOO_BIG && w.got.isEmpty(),
                        "result " + r + ", received " + w.got.size());
            }
            {
                Fake w = new Fake();
                w.ask = "go";
                w.answers.put(1, "ok");
                Outbox box = new Outbox();
                Outbox.Result r = send(box, w, "files", file("edge", 3000));
                check("a file of exactly the size limit goes", r == Outbox.Result.SENT, "result " + r);
            }
        } finally {
            Outbox.MAX_BYTES = before;
        }
        {
            Fake w = new Fake();
            w.ask = "go";
            w.answers.put(1, "ok");
            Outbox box = new Outbox();
            String name = "x".repeat(199) + "\uD83D\uDE00";     // 201 characters: the pair must not be split
            Outbox.Result r = send(box, w, "files", item(name, "m".repeat(150), 2L, new byte[2]));
            check("a name is cut to 200 and a type to 100, never inside a pair", r == Outbox.Result.SENT
                    && w.got.size() == 1 && w.got.get(0).name.length() == 199
                    && w.got.get(0).mime.length() == 100, "result " + r);
        }
        {
            Fake w = new Fake();
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files");
            check("nothing to share is not arrived", r == Outbox.Result.NOT_ARRIVED && w.lines.isEmpty(), "result " + r);
        }
        {
            Fake w = new Fake();
            w.ask = "go";
            w.answers.put(1, "ok");
            w.dropFirstOffer = true;
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("again"));
            long offers = w.said.stream().filter(j -> "share".equals(j.optString("type"))).count();
            String id = w.said.get(0).optString("id");
            boolean sameId = w.said.stream().filter(j -> "share".equals(j.optString("type")))
                    .allMatch(j -> j.optString("id").equals(id));
            check("a lost link offers the same share again", r == Outbox.Result.SENT && offers == 2 && sameId,
                    "result " + r + ", offers " + offers);
        }
        {
            Fake w = new Fake();
            w.dropOffers = 10;                  // every offer is cut off: the phone offers again four times, then gives up
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("cut off"));
            long offers = w.said.stream().filter(j -> "share".equals(j.optString("type"))).count();
            check("after four lost links the share is not offered a fifth time", offers == 4 && r != Outbox.Result.SENT,
                    "result " + r + ", offers " + offers);
        }
        {
            Fake w = new Fake();
            w.ask = "repeat";
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "files", file("a", 1), file("b", 1));
            check("a computer that asks without end is given up on", r == Outbox.Result.NOT_ARRIVED,
                    "result " + r);
        }
        {
            Fake w = new Fake();
            w.ask = "command";
            w.answers.put(1, "ok");
            Outbox box = new Outbox();
            Outbox.Result r = send(box, w, "text", text("by command"));
            boolean replied = w.lines.stream().anyMatch(s -> s.contains("\"re\":\"c1\"") && s.contains("\"ok\":true"));
            check("a share-go on the line is answered, and goes on", r == Outbox.Result.SENT && replied,
                    "result " + r);
        }
        commands();
        mayReadRules();
    }

    static void commands() throws Exception {
        Outbox box = new Outbox();
        Fake w = new Fake();
        String none = hex32(0);
        check("share-no for a share that is not ours is gone",
                box.command(w, "share-no", "d1", Json.of("share", none, "why", "space"))
                        && replyOf(w, "d1", false, "gone"), "replies " + w.lines);
        check("share-go for a share that is not ours is gone",
                box.command(w, "share-go", "d2", Json.of("share", none, "n", 1, "ticket", none))
                        && replyOf(w, "d2", false, "gone"), "replies " + w.lines);
        check("share-go with a ticket that is not hex is a bad argument",
                box.command(w, "share-go", "d3", Json.of("share", none, "n", 1, "ticket", "zz"))
                        && replyOf(w, "d3", false, "bad_argument"), "replies " + w.lines);
        check("share-go with n as text is a bad argument",
                box.command(w, "share-go", "d4", Json.of("share", none, "n", "1", "ticket", none))
                        && replyOf(w, "d4", false, "bad_argument"), "replies " + w.lines);
        check("share-go with n of 0 or of 21 items is a bad argument",
                box.command(w, "share-go", "d6", Json.of("share", none, "n", 0, "ticket", none))
                        && replyOf(w, "d6", false, "bad_argument")
                        && box.command(w, "share-go", "d7", Json.of("share", none, "n", 21, "ticket", none))
                        && replyOf(w, "d7", false, "bad_argument"), "replies " + w.lines);
        check("share-no with a share that is not text is a bad argument",
                box.command(w, "share-no", "d8", Json.of("share", 5, "why", "space"))
                        && replyOf(w, "d8", false, "bad_argument"), "replies " + w.lines);
        check("another verb is not ours", !box.command(w, "hello", "d5", Json.of())
                && w.lines.stream().noneMatch(s -> s.contains("\"re\":\"d5\"")), "replies " + w.lines);
    }

    static boolean replyOf(Fake w, String id, boolean ok, String error) {
        for (int i = w.lines.size() - 1; i >= 0; i--) {
            JSONObject j = jsonOf(w.lines.get(i));
            if (id.equals(j.optString("re"))) return j.optBoolean("ok") == ok && error.equals(j.optString("error"));
        }
        return false;
    }

    static JSONObject jsonOf(String s) {
        try {
            return new JSONObject(s);
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    static void mayReadRules() {
        String own = "io.github.harbor_initiative.pocketside";
        check("media of the phone may be read", Outbox.mayRead("content", "media", own));
        check("a profile's address may be read", Outbox.mayRead("content", "10@media", own));
        check("a file address is not read", !Outbox.mayRead("file", "x", own));
        check("an address without an authority is not read", !Outbox.mayRead("content", null, own));
        check("an empty host is not read", !Outbox.mayRead("content", "", own));
        check("our own provider is not read", !Outbox.mayRead("content", own, own));
        check("our own provider in capitals is not read", !Outbox.mayRead("content", own.toUpperCase(Locale.ROOT), own));
        check("our own provider's sub-address is not read", !Outbox.mayRead("content", own + ".door", own));
        check("another app that starts with our name is read", Outbox.mayRead("content", own + "x", own));
        check("our own profile is not read", !Outbox.mayRead("content", "10@" + own, own));
    }

    /** The checks that depend on the default locale: the computer must get ASCII digits and lower case. */
    static void locale(String tag) throws Exception {
        String own = "io.github.harbor_initiative.pocketside";
        check("[" + tag + "] own provider in capitals is not read",
                !Outbox.mayRead("content", "IO.GITHUB.HARBOR_INITIATIVE.POCKETSIDE.DOOR", own),
                "the host was read as another app's");
        Fake w = new Fake();
        w.ask = "go";
        for (int n = 1; n <= 3; n++) w.answers.put(n, "ok");
        Outbox box = new Outbox();
        Outbox.Result r = send(box, w, "files", item("n1", "m", 1234L, new byte[1234]),
                item("n2", "m", 1234L, new byte[1234]), item("n3", "m", 1234L, new byte[1234]));
        check("[" + tag + "] the items go with ASCII numbers", r == Outbox.Result.SENT
                && w.got.size() == 3 && w.got.get(0).rawItem.contains("\"size\":1234")
                && w.lines.get(0).contains("\"count\":3"), "result " + r);
        check("[" + tag + "] the lines are ASCII only", w.lines.stream().allMatch(ShareCheck::asciiOnly)
                && w.got.stream().allMatch(g -> asciiOnly(g.rawHeader) && asciiOnly(g.rawItem)), "a line is not ASCII");
        check("[" + tag + "] ids and tickets are lower-case hex", w.said.get(0).optString("id").matches("[0-9a-f]{32}")
                && w.got.stream().allMatch(g -> g.ticket.matches("[0-9a-f]{32}")), "id " + w.said.get(0));
    }

    public static void main(String[] args) throws Exception {
        Outbox.DIAL_MS = 300;
        Outbox.ANSWER_MS = 400;
        Outbox.NEXT_MS = 800;
        Outbox.STALL_MS = 300;
        Outbox.LOOK_MS = 20;
        Locale.setDefault(Locale.US);
        everything();
        for (String tag : new String[]{"tr-TR", "de-DE", "ar-EG"}) {
            Locale.setDefault(Locale.forLanguageTag(tag));
            locale(tag);
        }
        Locale.setDefault(Locale.US);
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
