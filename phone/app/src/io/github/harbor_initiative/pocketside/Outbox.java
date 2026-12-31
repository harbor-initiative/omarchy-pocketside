// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;

/**
 * One share on its way to the computer: the offer on the link, then each item on a stream of its own, as the
 * computer asks for it. Nothing of Android is in here (Send.java brings that), and nothing is stored: what is
 * read from the other app goes straight into the socket.
 */
final class Outbox {
    /** What became of a share. Send says each one in the user's words. */
    enum Result { SENT, NOT_CONNECTED, NOT_ARRIVED, REFUSED, TOO_BIG, TOO_MANY, TOO_LONG, NO_ANSWER, UPDATE, NO_ROOM, ENOUGH }
    static final int ITEMS = 20, TEXT_MAX = 102_400, PIECE = 65_536, NAME_MAX = 200;
    private static final Pattern TICKET = Pattern.compile("[0-9a-f]{32}");
    // not final: the tests shorten the waits and lower the limit
    static long MAX_BYTES = 2L << 30;
    static int DIAL_MS = 8000, ANSWER_MS = 15_000, NEXT_MS = 15_000, STALL_MS = 40_000, LOOK_MS = 500;
    // for the answer to an item: the last megabytes may still be on their way from the socket's buffer
    static final int DRAIN = 3;
    private long under;                 // the pairing the share was read under: nothing of it goes to another computer
    private long heardAtOffer;          // the lines heard from the computer when the offer was made

    interface Item {
        String name() throws Exception;
        String mime() throws Exception;
        Long size() throws Exception;               // null: the other app gives none; never trusted
        InputStream open() throws Exception;
    }

    /** A stream to the computer. Closing `cut` must free a thread that is stuck writing or reading. */
    static final class Conn {
        final InputStream in;
        final OutputStream out;
        final Closeable cut;
        Conn(InputStream in, OutputStream out, Closeable cut) {
            this.in = in;
            this.out = out;
            this.cut = cut;
        }
    }

    /** What the user sees of the progress. Called on the sending thread, now and then. */
    interface Progress {
        /** Called while something is being done, so that the phone stays awake and the progress is seen. */
        void shown(int item, int count, long sent, Long size);
    }

    private static final class Event {
        final String type, ticket;
        final int n;
        Event(String type, int n, String ticket) {
            this.type = type;
            this.n = n;
            this.ticket = ticket;
        }
    }

    private final LinkedBlockingQueue<Event> events = new LinkedBlockingQueue<>();
    private volatile String share;                  // the one that is offered now
    private volatile int count;
    private volatile long probe = Long.MAX_VALUE, ackedTo = -1;

    /** Only content: addresses, and never one of our own app's. */
    static boolean mayRead(String scheme, String authority, String own) {
        if (!"content".equals(scheme) || authority == null) return false;
        String host = authority.substring(authority.lastIndexOf('@') + 1);       // "10@media": another profile's
        return !host.isEmpty() && !host.equalsIgnoreCase(own) && !host.toLowerCase(Locale.ROOT).startsWith(own + ".");
    }

    /** Whether a text may be sent: at most TEXT_MAX bytes in UTF-8. */
    static boolean fitsText(CharSequence text) {
        return text.length() <= TEXT_MAX && text.toString().getBytes(StandardCharsets.UTF_8).length <= TEXT_MAX;
    }

    // ---------- from the link's thread

    /** share-go: false when it is not about what we are sending. */
    boolean go(String id, int n, String ticket) {
        if (id == null || !id.equals(share) || n < 1 || n > count) return false;
        events.add(new Event("go", n, ticket));
        return true;
    }

    /** `why`: "space", "limit", or anything else. */
    boolean no(String id, String why) {
        if (id == null || !id.equals(share)) return false;
        events.add(new Event("no", 0, why));
        return true;
    }

    void up() { events.add(new Event("up", 0, null)); }

    void lost() { events.add(new Event("lost", 0, null)); }

    /** The computer acknowledged every line up to this number. Kept as a maximum: it may come before offer() has its number. */
    void acked(long upto) { if (upto > ackedTo) ackedTo = upto; }

    /** share-go and share-no from the computer, answered on the line. False for another verb. Wrong types, and a
     *  number of items out of the range, are refused as bad_argument; an offer that is over is "gone". */
    boolean command(Wire l, String verb, String id, JSONObject m) {
        if (verb.equals("share-no")) {
            if (!(m.opt("share") instanceof String) || !(m.opt("why") instanceof String))
                l.say(Json.of("re", id, "ok", false, "error", "bad_argument"));
            else l.say(no(m.optString("share"), m.optString("why")) ? Json.of("re", id, "ok", true)
                    : Json.of("re", id, "ok", false, "error", "gone"));
        } else if (verb.equals("share-go")) {
            Object n = m.opt("n"), ticket = m.opt("ticket");
            if (!(n instanceof Integer) || !(ticket instanceof String) || !TICKET.matcher((String) ticket).matches()
                    || !(m.opt("share") instanceof String) || (Integer) n < 1 || (Integer) n > ITEMS)
                l.say(Json.of("re", id, "ok", false, "error", "bad_argument"));
            else l.say(go(m.optString("share"), (Integer) n, (String) ticket) ? Json.of("re", id, "ok", true)
                    : Json.of("re", id, "ok", false, "error", "gone"));
        } else return false;
        return true;
    }

    // ---------- from the sending thread

    /** Result.SENT when the computer has confirmed every item, else what to tell the user. The share is read under the
     *  pairing that is now. */
    Result send(Wire l, Progress p, String kind, List<? extends Item> items) throws InterruptedException {
        return send(l, p, kind, items, l.generation());
    }

    /** As send, for a share read under the pairing `under`: once that pairing has changed, nothing more of it goes. */
    Result send(Wire l, Progress p, String kind, List<? extends Item> items, long under) throws InterruptedException {
        this.under = under;
        if (items.isEmpty()) return Result.NOT_ARRIVED;
        if (items.size() > ITEMS) return Result.TOO_MANY;
        if ("text".equals(kind)) {
            try {
                Long bytes = items.get(0).size();
                if (bytes != null && bytes > TEXT_MAX) return Result.TOO_LONG;
            } catch (Exception e) {
                return Result.NOT_ARRIVED;
            }
        }
        byte[] random = new byte[16];
        new SecureRandom().nextBytes(random);
        count = items.size();
        share = Json.hex(random);
        try {
            events.clear();
            if (!linked(l)) return Result.NOT_CONNECTED;
            if (!offer(l, kind)) return Result.NOT_CONNECTED;
            boolean answered = false, waiting = true;      // waiting: for the answer to an offer
            Set<Integer> tried = new HashSet<>(), bad = new HashSet<>();
            Result failure = null;
            int offers = 1, asked = 0;
            while (true) {
                if (l.generation() != this.under) return Result.NOT_CONNECTED;   // the pairing changed: not for the new computer
                p.shown(tried.size(), count, 0, null);
                Event e = events.poll(waiting ? ANSWER_MS : NEXT_MS, TimeUnit.MILLISECONDS);
                if (e == null) {
                    if (!answered) {
                        if (ackedTo >= probe) return Result.UPDATE;          // only a live computer answers the probe
                        // a slow answer is waited for; the link is dropped only when nothing at all came since the offer
                        if (l.heardCount() == heardAtOffer) l.redial();
                        return Result.NO_ANSWER;
                    }
                    return failure != null ? failure : Result.NOT_ARRIVED;
                }
                switch (e.type) {
                    case "no":
                        return "space".equals(e.ticket) ? Result.NO_ROOM : "limit".equals(e.ticket) ? Result.ENOUGH
                                : "failed".equals(e.ticket) ? Result.REFUSED : Result.NOT_ARRIVED;
                    case "lost":                        // the same share again, over the next connection
                        if (++offers > 4 || !linked(l)) return answered ? Result.NOT_ARRIVED : Result.NOT_CONNECTED;
                        if (!offer(l, kind)) return Result.NOT_CONNECTED;
                        waiting = true;
                        break;
                    case "go":
                        answered = true;
                        waiting = false;
                        if (++asked > count * 2) return Result.NOT_ARRIVED;        // it asks for the same without end
                        Result why = item(l, p, items.get(e.n - 1), e.ticket, e.n);
                        tried.add(e.n);
                        if (why == Result.SENT) bad.remove(e.n);
                        else {                          // the others still go
                            bad.add(e.n);
                            failure = why;
                        }
                        if (tried.size() == count) return bad.isEmpty() ? Result.SENT : failure;
                        break;
                    default:
                }
            }
        } finally {
            share = null;
        }
    }

    /** The offer and the probe that follows it, both for the pairing the share was read under. False when that pairing
     *  has changed: then neither is written or queued. */
    private boolean offer(Wire l, String kind) {
        probe = Long.MAX_VALUE;
        heardAtOffer = l.heardCount();
        if (!l.say(Json.of("type", "share", "id", share, "kind", kind, "count", count), under)) return false;
        probe = l.keep(Json.of("type", "probe"), under);
        return probe >= 0;
    }

    /** Connected, or connected after a dial within DIAL_MS. */
    private boolean linked(Wire l) throws InterruptedException {
        if (l.up()) return true;
        l.dial();
        long end = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(DIAL_MS);
        for (long left; !l.up() && (left = end - System.nanoTime()) > 0; ) events.poll(left, TimeUnit.NANOSECONDS);
        return l.up();
    }

    /** What the item's own thread and the one that watches it share. */
    private static final class Work {
        volatile Conn conn;
        volatile InputStream from;
        volatile long sent, moved = System.nanoTime();
        volatile int patience = 1;              // times STALL_MS
        volatile Long size;
        volatile Result why = Result.NOT_ARRIVED;
        volatile boolean dead;

        void cut() {
            dead = true;
            close(conn == null ? null : conn.cut);
            close(from);
        }
    }

    private static void close(Closeable c) {
        if (c != null) try { c.close(); } catch (IOException | RuntimeException ignored) { }
    }

    /**
     * One item, on a thread of its own: another app's provider or a dead socket can hang for good, and then this
     * one gives up after STALL_MS without a byte and leaves that thread behind.
     */
    private Result item(Wire l, Progress p, Item item, String ticket, int n) throws InterruptedException {
        Work w = new Work();
        final long u = under;
        Thread t = new Thread(() -> {
            try {
                w.why = stream(l, u, item, ticket, w);
            } catch (Throwable e) {                 // whatever the other app's provider does
                w.why = Result.NOT_ARRIVED;
            } finally {
                w.cut();
            }
        }, "share item");
        t.setDaemon(true);
        t.start();
        try {
            while (true) {
                t.join(LOOK_MS);
                if (!t.isAlive()) return w.why;
                p.shown(n, count, w.sent, w.size);
                if (System.nanoTime() - w.moved > TimeUnit.MILLISECONDS.toNanos((long) STALL_MS * w.patience))
                    return Result.NOT_ARRIVED;
            }
        } finally {
            if (t.isAlive()) w.cut();
        }
    }

    /** The item as documented. Null: the computer has it. */
    private static Result stream(Wire l, long under, Item item, String ticket, Work w) throws Exception {
        Conn c = w.conn = l.open(under);
        if (w.dead) {                           // given up while connecting
            close(c.cut);
            return Result.NOT_ARRIVED;
        }
        OutputStream o = c.out;
        line(o, new JSONObject().put("v", 1).put("who", "app").put("stream", "data").put("ticket", ticket));
        o.flush();
        Long size = w.size = item.size();
        if (size != null && size > MAX_BYTES) return Result.TOO_BIG;
        String name = item.name(), mime = item.mime();
        line(o, new JSONObject().put("name", name == null ? "" : Json.cut(name, NAME_MAX))
                .put("mime", mime == null ? "application/octet-stream" : Json.cut(mime, 100))
                .put("size", size == null || size < 0 ? JSONObject.NULL : size));
        o.flush();
        MessageDigest sum = MessageDigest.getInstance("SHA-256");
        byte[] piece = new byte[4 + PIECE];             // its length and its bytes in one write
        InputStream in = w.from = item.open();
        for (int k; (k = in.read(piece, 4, PIECE)) >= 0; ) {
            if (k == 0) continue;
            if (w.sent + k > MAX_BYTES) return Result.TOO_BIG;
            length(piece, k);
            try { o.write(piece, 0, 4 + k); }
            catch (IOException e) { return refused(c); }        // the computer closed: it may have said why
            sum.update(piece, 4, k);
            w.sent += k;
            w.moved = System.nanoTime();
        }
        length(piece, 0);
        try {
            o.write(piece, 0, 4);
            o.write(sum.digest());
            o.flush();
        } catch (IOException e) {
            return refused(c);
        }
        w.moved = System.nanoTime();
        w.patience = DRAIN;
        return answer(c);
    }

    private static Result refused(Conn c) {
        Result why = answer(c);
        return why == Result.SENT ? Result.NOT_ARRIVED : why;
    }

    private static void length(byte[] to, int k) {
        to[0] = (byte) (k >>> 24);
        to[1] = (byte) (k >>> 16);
        to[2] = (byte) (k >>> 8);
        to[3] = (byte) k;
    }

    private static void line(OutputStream o, JSONObject m) throws IOException {
        o.write((m + "\n").getBytes(StandardCharsets.UTF_8));
    }

    /** The computer's one line: null for ok, else what to say: its refusal, or nothing understood. */
    private static Result answer(Conn c) {
        try {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            for (int x; (x = c.in.read()) >= 0 && x != '\n'; ) {
                if (b.size() >= 4096) return Result.NOT_ARRIVED;
                b.write(x);
            }
            JSONObject m = new JSONObject(b.toString("UTF-8"));
            if (Boolean.TRUE.equals(m.opt("ok"))) return Result.SENT;
            Object why = m.opt("error");
            return "too_big".equals(why) ? Result.TOO_BIG : "no_space".equals(why) ? Result.NO_ROOM : "limit".equals(why) ? Result.ENOUGH
                    : "failed".equals(why) ? Result.REFUSED : Result.NOT_ARRIVED;
        } catch (Exception | StackOverflowError e) {
            return Result.NOT_ARRIVED;
        }
    }

}
