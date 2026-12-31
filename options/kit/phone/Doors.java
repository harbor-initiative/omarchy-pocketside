// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import java.nio.channels.*;
import java.util.*;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import java.util.function.LongSupplier;
import org.json.*;

/**
 * The verbs door-open and door-close: a page of this computer, at the same address, in the phone's browser. A door
 * is a listener on the phone's own loopback, 127.0.0.1 and [::1] at one
 * port, both or neither. A connection is let through only when the browser that owns it is the standard browser's
 * Chrome: its user number is read from the system and matched with /proc/net/tcp, both ends and all. Every other
 * connection is closed without a byte. A connection that is let through waits for the computer's "+" before any
 * byte goes on, and then bytes go both ways until one side ends.
 */
public final class Doors {
    static final Set<String> VERBS = new HashSet<>(Arrays.asList("door-open", "door-close"));
    /** What only the phone can do. DoorsDevice is the real one; the tests put a stand-in in its place. */
    interface Phone {
        int browser() throws Exception;                                                // Chrome's number, or -1
        int owner(InetSocketAddress peer, InetSocketAddress ours) throws Exception;   // whose connection it is, or -1
    }

    /** The connection to the computer's service: the bridge's TLS dial by default, one line written first. */
    interface Dialer { Socket open(JSONObject first) throws IOException; }

    // Stand-ins for the tests. Left as they are, the phone uses its own.
    static Phone stand;                       // read by the no-argument constructor only
    static Dialer dial = Bridge::dial;

    // The times. The tests shorten some of them, from their own launcher.
    static long IDLE_MS = 10 * 60_000L;       // no byte either way for this long: the connection ends
    static long DIAL_MS = 10_000L;            // for a dial's turn, and for the service's "+"
    static long WAIT_MS = 10_000L;            // for a connection that waits its turn to be served
    static long LINK_MS = 5_000L;             // for a link, when there is none
    static long LOOK_MS = 10_000L;            // how often the silence is looked at while a door is open
    static long SILENT_MS = 75_000L;          // silence from the computer that closes every door
    static long GREET_MS = 60_000L;           // after a new link: the doors not named again are closed
    static long KEEP_MS = 8 * 3600_000L;      // a closed door keeps its two ports this long
    static long BROWSER_MS = 30_000L;         // the standard browser is asked for again at a connection after this long
    static long SURE_MS = 1_000L;             // before a browser that is not Chrome is believed
    // The limits.
    static final int DOORS = 3, ACTIVE = 16, WAITING = 32, KEPT = 8;
    static final int BUF = 32 * 1024, PORT_LOW = 1024, PORT_HIGH = 65535;
    static final long REFUSED_LOG_MS = 60_000L;

    private final Phone phone;
    private final Object lock = new Object();                          // all of the state below, and the waits
    private final Semaphore dials = new Semaphore(2);                  // dials from the first line to the "+"
    private final Map<Integer, Door> doors = new HashMap<>();          // open and closed-but-kept, by port
    private final LinkedHashMap<Integer, Door> kept = new LinkedHashMap<>();   // the closed ones, oldest first
    private final Set<ServerSocketChannel> listeners = new HashSet<>();
    private final ArrayDeque<Conn> waiting = new ArrayDeque<>();       // accepted, not yet served
    private final ArrayDeque<Consumer<Selector>> todo = new ArrayDeque<>();   // registrations, for the selector's thread
    private Selector selector;                                         // while any listener is open
    private int active, refused, serial;
    private boolean refusedOnce;
    private long lastLook, greetAt, greetDue, refusedAt;
    private Socket greetedLink;                                        // the link the computer last said hello on
    private long turns, stoppedAll;                                    // the verbs in the order they came, and the last close
    private final Map<Integer, Long> stopped = new HashMap<>();        // the last close of a port
    private final Object asking = new Object();                        // one at a time asks for the browser
    private long browserAt;                                            // under asking: when it was last asked for

    public Doors() throws Exception { this(stand != null ? stand : new DoorsDevice()); }

    Doors(Phone phone) { this.phone = phone; }

    public boolean ready() { return true; }

    /** Nothing from the computer for 75 s: every open door closes; its port is kept for the next link. */
    void silent() {
        synchronized (lock) {
            for (Door d : new ArrayList<>(doors.values())) if (d.open) closeDoor(d);
            kick();
        }
    }

    /** The option leaves the phone: every listener and connection goes. */
    void stop() {
        Selector sel;
        synchronized (lock) {
            sel = selector;
            for (Door d : new ArrayList<>(doors.values())) { closeConns(d); drop(d); }
            if (selector == null) selector = null;
        }
        if (sel != null) closeQuietly(sel);
    }

    /** A new link, said hello to: the doors the service does not name again within GREET_MS are closed. */
    public void greet() {
        synchronized (lock) {
            greetedLink = Bridge.control;
            greetAt = now();
            greetDue = greetAt + GREET_MS;
            lock.notifyAll();                       // a connection that waits for the link may go on now
            kick();
        }
    }

    public void handle(String verb, String id, JSONObject m) {
        boolean open = verb.equals("door-open");
        Object p = m.opt("port");
        if (!Transfers.only(m, "port") || !(p instanceof Integer)) { Bridge.no(id, "bad_argument"); return; }
        int port = (Integer) p;
        boolean inRange = port >= PORT_LOW && port <= PORT_HIGH;
        if (!(open ? inRange : inRange || port == 0)) { Bridge.no(id, "bad_argument"); return; }
        try {
            if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
            long turn;
            synchronized (lock) { turn = ++turns; }
            if (open) Bridge.work.execute(() -> press(id, port, turn));   // the system is asked: not on the control thread
            else stop(id, port, turn);
        } catch (IOException e) {
            Bridge.no(id, "failed");
        }
    }

    /** door-open, on the worker thread: the browser's number first (the system is asked), then the port. */
    private void press(String id, int port, long turn) {
        try {
            synchronized (lock) {
                if (overtaken(port, turn)) { Bridge.no(id, "failed"); return; }
                if (!isOpen(port) && openCount() >= DOORS) { Bridge.no(id, "many"); return; }
            }
            int uid;                                // outside the lock: this may take a while
            synchronized (asking) { uid = phone.browser(); browserAt = now(); }
            synchronized (lock) {
                if (overtaken(port, turn)) { Bridge.no(id, "failed"); return; }
                Door d = doors.get(port);
                if (uid < 0) {                      // not Chrome: nothing comes in, also not through a door that is open
                    if (d != null && d.open) closeDoor(d);
                    Bridge.no(id, "browser");
                } else if (d != null && d.open) {   // the same port again: the number is read again
                    if (d.uid != uid) { d.uid = uid; closeConns(d); }
                    d.namedAt = now();
                    Bridge.ok(id);
                } else if (openCount() >= DOORS) {
                    Bridge.no(id, "many");
                } else {
                    if (d == null) d = bind(port);  // both loopback addresses, or neither
                    kept.remove(port);              // a closed door that is opened again is taken over, as it is
                    d.open = true;
                    d.uid = uid;
                    d.namedAt = now();
                    if (openCount() == 1) lastLook = now();
                    kick();
                    Bridge.ok(id);
                }
            }
        } catch (BindException e) {
            Bridge.no(id, "taken");
        } catch (Exception e) {
            Bridge.no(id, "failed");
        }
    }

    /** A close came after this press, while it waited its turn or asked for the browser: the close stands. */
    private boolean overtaken(int port, long turn) {
        return Math.max(stoppedAll, stopped.getOrDefault(port, 0L)) > turn;
    }

    /** door-close, on the control thread: nothing slow here. A closed door keeps its ports. */
    private void stop(String id, int port, long turn) {
        synchronized (lock) {
            if (port == 0) { stoppedAll = turn; stopped.clear(); } else stopped.put(port, turn);
            for (Door d : new ArrayList<>(doors.values())) if (d.open && (port == 0 || d.port == port)) closeDoor(d);
        }
        Bridge.ok(id);
    }

    // ---------- the listeners (under lock, unless said)

    /** Both listeners, or neither. SO_REUSEADDR: on Linux a port whose old connections are in TIME_WAIT can be taken
     *  again at once; without it the bind fails for about a minute. */
    private Door bind(int port) throws IOException {
        if (selector == null) startSelector();
        ServerSocketChannel v4 = listen("127.0.0.1", port), v6;
        try {
            v6 = listen("::1", port);
        } catch (IOException e) {
            closeQuietly(v4);
            throw e;
        }
        Door d = new Door(port, new ServerSocketChannel[]{v4, v6});
        doors.put(port, d);
        listeners.add(v4);
        listeners.add(v6);
        todo.add(sel -> register(sel, d));
        kick();
        return d;
    }

    private static ServerSocketChannel listen(String host, int port) throws IOException {
        ServerSocketChannel s = ServerSocketChannel.open();
        try {
            s.setOption(StandardSocketOptions.SO_REUSEADDR, true);
            s.bind(new InetSocketAddress(InetAddress.getByName(host), port), 32);
            s.configureBlocking(false);
            return s;
        } catch (IOException e) {
            closeQuietly(s);
            throw e;
        }
    }

    private void register(Selector sel, Door d) {
        for (ServerSocketChannel s : d.ears) {
            try { s.register(sel, SelectionKey.OP_ACCEPT, d); } catch (ClosedChannelException ignored) { }
        }
    }

    private void startSelector() throws IOException {
        Selector sel = Selector.open();
        selector = sel;
        Thread t = new Thread(() -> loop(sel), "doors-select");
        t.setDaemon(true);
        t.start();
    }

    private void kick() {
        if (selector != null) selector.wakeup();
    }

    /** The one thread for every listener. It ends when no listener is left, and takes its selector with it. */
    private void loop(Selector sel) {
        try {
            for (;;) {
                long next;
                synchronized (lock) {
                    while (!todo.isEmpty()) todo.poll().accept(sel);
                    if (listeners.isEmpty()) {
                        if (selector == sel) selector = null;
                        return;
                    }
                    next = due();
                }
                if (next == Long.MAX_VALUE) sel.select();
                else sel.select(Math.max(1, next - now()));
                synchronized (lock) { look(now()); }
                for (Iterator<SelectionKey> it = sel.selectedKeys().iterator(); it.hasNext(); ) {
                    SelectionKey k = it.next();
                    it.remove();
                    if (k.isValid() && k.isAcceptable()) accept((ServerSocketChannel) k.channel(), (Door) k.attachment());
                }
            }
        } catch (IOException | RuntimeException e) {
            synchronized (lock) {                     // the listening stopped by itself: nothing stays open
                for (Door d : doors.values()) if (d.open) tell(d, "failed");
                stopAll(sel);
            }
        } finally {
            closeQuietly(sel);
        }
    }

    private void stopAll(Selector sel) {
        for (Door d : new ArrayList<>(doors.values())) { closeConns(d); drop(d); }
        if (selector == sel) selector = null;
    }

    /** A connection on a listener. Not one byte is read here. */
    private void accept(ServerSocketChannel ss, Door d) {
        SocketChannel ch = null;
        try {
            ch = ss.accept();
            if (ch == null) return;
            ch.configureBlocking(true);
        } catch (IOException e) {
            if (ch != null) closeQuietly(ch);
            try { Thread.sleep(50); } catch (InterruptedException ignored) { }    // no file left for it: it asks again at once
            return;
        }
        synchronized (lock) {
            if (!d.open) closeQuietly(ch);                        // a closed door closes whoever comes
            else if (active < ACTIVE) serve(new Conn(d, ch));
            else if (waiting.size() < WAITING) {
                Conn c = new Conn(d, ch);
                c.deadline = now() + WAIT_MS;
                waiting.add(c);
            } else closeQuietly(ch);
        }
    }

    /** The next thing due: a waiting connection's time, the silence's look, the link's 60 s, a kept door's end. */
    private long due() {
        long at = Long.MAX_VALUE;
        if (openCount() > 0) at = Math.min(at, lastLook + LOOK_MS);
        if (greetDue != 0) at = Math.min(at, greetDue);
        for (Conn c : waiting) at = Math.min(at, c.deadline);
        for (Door d : kept.values()) at = Math.min(at, d.keptAt + KEEP_MS);
        return at;
    }

    private void look(long t) {
        for (Iterator<Conn> it = waiting.iterator(); it.hasNext(); ) {
            Conn c = it.next();
            if (t >= c.deadline) { it.remove(); closeQuietly(c.client); }
        }
        for (Door d : new ArrayList<>(kept.values())) if (t - d.keptAt >= KEEP_MS) drop(d);
        if (greetDue != 0 && t >= greetDue) {
            greetDue = 0;
            for (Door d : new ArrayList<>(doors.values())) if (d.open && d.namedAt < greetAt) {
                closeDoor(d);
                tell(d, "failed");
            }
        }
        if (openCount() > 0 && t - lastLook >= LOOK_MS) {
            lastLook = t;
            for (Door d : doors.values()) for (Conn c : new ArrayList<>(d.conns))      // also one whose reader has stopped reading
                if (c.touched != 0 && t - c.touched >= IDLE_MS) c.closeBoth();
        }
    }

    /** Closed: its connections end, its ports are kept. The oldest of the kept goes when there are too many. */
    private void closeDoor(Door d) {
        d.open = false;
        d.uid = -1;
        closeConns(d);
        kept.remove(d.port);
        kept.put(d.port, d);
        d.keptAt = now();
        while (kept.size() > KEPT) drop(kept.values().iterator().next());
        kick();
    }

    /** A door closed here by itself: the computer takes it from its list. */
    private static void tell(Door d, String why) {
        Bridge.send(Bridge.obj("type", "door-closed", "port", d.port, "why", why));
    }

    /** Whether Chrome still is the standard browser, asked again at most every BROWSER_MS. Not any more: every door
     *  closes; asked twice, a second apart, for Android may name nobody for a moment (Chrome is being updated).
     *  No answer: what the last press read still holds, until it is asked again after BROWSER_MS. */
    private void lookAtBrowser() {
        synchronized (asking) {
            if (now() - browserAt < BROWSER_MS) return;
            int uid;
            try {
                uid = phone.browser();
                if (uid < 0) { Thread.sleep(SURE_MS); uid = phone.browser(); }
            } catch (Exception e) { return; }
            finally { browserAt = now(); }
            synchronized (lock) {
                for (Door d : new ArrayList<>(doors.values())) {
                    if (!d.open || d.uid == uid) continue;
                    if (uid < 0) { closeDoor(d); tell(d, "browser"); }
                    else { d.uid = uid; closeConns(d); }
                }
            }
        }
    }

    /** Gives the ports up. Only a closed door is dropped. */
    private void drop(Door d) {
        kept.remove(d.port);
        doors.remove(d.port);
        for (ServerSocketChannel s : d.ears) {
            listeners.remove(s);
            closeQuietly(s);
        }
        kick();
    }

    private void closeConns(Door d) {
        for (Conn c : new ArrayList<>(d.conns)) c.closeBoth();
        for (Iterator<Conn> it = waiting.iterator(); it.hasNext(); ) {
            Conn c = it.next();
            if (c.door == d) { it.remove(); closeQuietly(c.client); }
        }
    }

    private boolean isOpen(int port) {
        Door d = doors.get(port);
        return d != null && d.open;
    }

    private int openCount() {
        int n = 0;
        for (Door d : doors.values()) if (d.open) n++;
        return n;
    }

    // ---------- the connections

    /** Under lock: serve this one on its own thread, in one of the ACTIVE turns. */
    private void serve(Conn c) {
        active++;
        c.door.conns.add(c);
        Thread t = new Thread(() -> connection(c), "door-conn " + (++serial));
        t.setDaemon(true);
        t.start();
    }

    /** The thread of one connection: owner, link, dial, "+", then the client's pump here and the other one beside. */
    private void connection(Conn c) {
        try {
            InetSocketAddress peer = (InetSocketAddress) c.client.getRemoteAddress();
            InetSocketAddress ours = (InetSocketAddress) c.client.getLocalAddress();
            int who = phone.owner(peer, ours);
            if (who < 0 || who != uidOf(c)) { refuse(); return; } // not one byte read or written
            lookAtBrowser();                                      // only for Chrome's own: another app costs no look
            if (who != uidOf(c)) { refuse(); return; }
            if (!linked()) return;
            synchronized (lock) { if (c.dead || !c.door.open) return; }
            Socket svc = answered(c);
            if (svc == null) return;
            synchronized (lock) {
                c.svc = svc;
                if (c.dead || !c.door.open) return;               // finish() closes it
            }
            svc.setSoTimeout((int) IDLE_MS);
            c.touched = now();
            InputStream fromClient = reads(c.client), fromSvc = svc.getInputStream();
            OutputStream toClient = writes(c.client), toSvc = svc.getOutputStream();
            Thread back = new Thread(() -> pump(c, fromSvc, toClient, false), "door-pump");
            back.setDaemon(true);
            back.start();
            pump(c, fromClient, toSvc, true);
        } catch (Exception e) {
            // a connection that fails ends the same way as one that ends
        } finally {
            finish(c);
        }
    }

    private int uidOf(Conn c) {
        synchronized (lock) { return c.door.open ? c.door.uid : -1; }
    }

    /** Waits for a greeted link for at most LINK_MS; greet() says when one has come. */
    private boolean linked() throws InterruptedException {
        long until = now() + LINK_MS;
        synchronized (lock) {
            while (Bridge.control == null || Bridge.control != greetedLink) {
                long left = until - now();
                if (left <= 0) return false;
                lock.wait(left);
            }
            return true;
        }
    }

    /** The service's "+", after one line, under one of the two dial turns and within DIAL_MS. Null: not let in. */
    private Socket answered(Conn c) throws Exception {
        if (!dials.tryAcquire(DIAL_MS, TimeUnit.MILLISECONDS)) return null;
        Socket svc = null;
        try {
            svc = dial.open(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "door", c.door.port));
            synchronized (lock) {
                c.svc = svc;                                      // from here on a stop ends the wait too
                if (c.dead || !c.door.open) return null;          // finish() closes it
            }
            svc.setSoTimeout((int) DIAL_MS);
            if (svc.getInputStream().read() == '+') return svc;
        } catch (Exception e) {
            // no answer, a closed line, or a failure after the dial: the connection is closed below, with no byte
        } finally {
            dials.release();
        }
        if (svc != null) closeQuietly(svc);
        return null;
    }

    // The browser's end is read and written on the channel itself. The streams of its socket() share one lock on Android:
    // nothing can be written while a read waits, so a page would lie here until the browser asked for the next one.
    private static InputStream reads(SocketChannel ch) {
        return new InputStream() {
            @Override public int read() throws IOException {
                byte[] one = new byte[1];
                return read(one, 0, 1) < 0 ? -1 : one[0] & 0xFF;
            }
            @Override public int read(byte[] b, int off, int len) throws IOException {
                return ch.read(ByteBuffer.wrap(b, off, len));
            }
        };
    }

    private static OutputStream writes(SocketChannel ch) {
        return new OutputStream() {
            @Override public void write(int x) throws IOException { write(new byte[]{(byte) x}, 0, 1); }
            @Override public void write(byte[] b, int off, int len) throws IOException {
                for (ByteBuffer all = ByteBuffer.wrap(b, off, len); all.hasRemaining(); ) ch.write(all);
            }
        };
    }

    /** One way of a connection. The sequence of its writes is the sequence of its reads: nothing read is lost. */
    private void pump(Conn c, InputStream in, OutputStream out, boolean toService) {
        byte[] b = new byte[BUF];
        try {
            for (;;) {
                int n;
                try {
                    n = in.read(b);
                } catch (SocketTimeoutException quiet) {
                    if (now() - c.touched >= IDLE_MS) break;   // no byte either way for IDLE_MS
                    continue;                                  // the other way was busy: go on
                }
                if (n < 0) break;
                c.touched = now();
                mark(c, toService, true);
                try {
                    out.write(b, 0, n);
                    out.flush();
                } finally {
                    mark(c, toService, false);
                }
                c.touched = now();
            }
        } catch (IOException | RuntimeException e) {
            // the other end is gone: the same as its end
        }
        end(c);
    }

    private void mark(Conn c, boolean toService, boolean on) {
        synchronized (lock) {
            if (toService) c.toService = on; else c.toClient = on;
            if (!on) lock.notifyAll();
        }
    }

    /** One side has ended: a write of what the other side has read is let finish (5 s at most), then both go. */
    private void end(Conn c) {
        synchronized (lock) {
            if (c.ending) return;
            c.ending = true;
            long until = now() + 5_000;
            while ((c.toClient || c.toService) && now() < until) {
                try {
                    lock.wait(Math.max(1, until - now()));
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        }
        c.closeBoth();
    }

    private void finish(Conn c) {
        c.closeBoth();
        synchronized (lock) {
            c.door.conns.remove(c);
            active--;
            while (active < ACTIVE && !waiting.isEmpty()) {       // the next one that waits, if it has not waited too long
                Conn n = waiting.poll();
                if (now() >= n.deadline || !n.door.open) closeQuietly(n.client);
                else serve(n);
            }
        }
    }

    private void refuse() {
        synchronized (lock) {
            refused++;
            long t = now();
            if (!refusedOnce || t - refusedAt >= REFUSED_LOG_MS) {
                refusedOnce = true;
                refusedAt = t;
                Bridge.log("door: refused " + refused);
            }
        }
    }

    // ---------- the user: /proc/net/tcp and tcp6, given as text

    /** The uid of the connection between peer (its local end) and ours, when it is established in the tables and
     *  no other number is: -1 otherwise. Ends are matched by address and port, both: a port alone lets another app's
     *  connection from the other loopback address in. An IPv4 address is the same as its ::ffff: form. */
    static int ownerIn(String tcp, String tcp6, InetSocketAddress peer, InetSocketAddress ours) {
        byte[] pa = mapped(peer.getAddress()), oa = mapped(ours.getAddress());
        int pp = peer.getPort(), op = ours.getPort();
        int found = -1;
        for (String table : new String[]{tcp, tcp6}) {
            for (String line : table.split("\n")) {
                String[] f = line.trim().split("\\s+");
                if (f.length < 8 || !f[3].equals("01")) continue;       // 01: ESTABLISHED
                End l = end(f[1]), r = end(f[2]);
                if (l == null || r == null) continue;
                if (l.port != op || r.port != pp || !Arrays.equals(l.addr, oa) || !Arrays.equals(r.addr, pa)) continue;
                int uid;
                try { uid = Integer.parseInt(f[7]); } catch (NumberFormatException e) { continue; }
                if (found >= 0 && found != uid) return -1;
                found = uid;
            }
        }
        return found;
    }

    private static final class End {
        final byte[] addr;   // 16 bytes; an IPv4 address in its ::ffff: form
        final int port;
        End(byte[] addr, int port) { this.addr = addr; this.port = port; }
    }

    /** "0100007F:0BB8" or "00000000000000000000000001000000:0BB8": an address and a port, as /proc prints them. */
    static End end(String s) {
        int colon = s.lastIndexOf(':');
        if (colon < 0) return null;
        String hex = s.substring(0, colon);
        try {
            int port = Integer.parseInt(s.substring(colon + 1), 16);
            if (hex.length() == 8) return new End(mapped(words(hex)), port);
            if (hex.length() == 32) return new End(words(hex), port);
        } catch (NumberFormatException e) {
            // not a row of the table
        }
        return null;
    }

    /** Each 8 hex digits are one 32-bit word, printed in the machine's byte order: its bytes in network order are
     *  the printed pairs reversed. */
    private static byte[] words(String hex) {
        byte[] out = new byte[hex.length() / 2];
        for (int w = 0; w < hex.length() / 8; w++) {
            for (int i = 0; i < 4; i++) {
                int at = 8 * w + 6 - 2 * i;
                out[4 * w + i] = (byte) Integer.parseInt(hex.substring(at, at + 2), 16);
            }
        }
        return out;
    }

    private static byte[] mapped(InetAddress a) { return mapped(a.getAddress()); }

    private static byte[] mapped(byte[] raw) {
        if (raw.length == 16) return raw;
        byte[] m = new byte[16];
        m[10] = (byte) 0xFF;
        m[11] = (byte) 0xFF;
        System.arraycopy(raw, 0, m, 12, 4);
        return m;
    }

    // ---------- small things

    private static long now() { return SystemClock.elapsedRealtime(); }

    private static void closeQuietly(Closeable c) {
        try { c.close(); } catch (IOException ignored) { }
    }

    private static final class Door {
        final int port;
        final ServerSocketChannel[] ears;           // 127.0.0.1, then [::1]
        final Set<Conn> conns = new HashSet<>();    // served now, under lock
        boolean open;
        int uid = -1;                               // the browser's number, read at the last press
        long namedAt, keptAt;
        Door(int port, ServerSocketChannel[] ears) { this.port = port; this.ears = ears; }
    }

    private static final class Conn {
        final Door door;
        final SocketChannel client;
        volatile Socket svc;                        // the service's end, once it has answered
        volatile boolean dead;                      // closed: whatever comes after closes too
        volatile long touched;                      // the last byte either way
        long deadline;                              // for a waiting one: when it gives up
        boolean ending, toClient, toService;        // under lock: which way is writing, and whether the ends close
        Conn(Door door, SocketChannel client) { this.door = door; this.client = client; }

        void closeBoth() {
            dead = true;
            closeQuietly(client);
            Socket s = svc;
            // a TLS close can take its time: it goes on a thread of its own, not on the one that holds the lock
            if (s != null) new Thread(() -> closeQuietly(s), "door-close").start();
        }
    }
}
