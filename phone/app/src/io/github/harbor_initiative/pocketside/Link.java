// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.regex.Pattern;

import javax.net.ssl.SSLSocket;

/**
 * The connection to the computer, as Wire needs it: the app dials and opens no port. A line the computer must get is
 * kept until it is acknowledged. All state is touched on one thread ("pipe"); a second thread connects and reads. The
 * calls of a share come from the share's own threads: they write and keep lines under one lock, and dial via the pipe.
 */
final class Link implements Wire {
    static final String TAG = "Pocketside";
    static final int PROTO = 1, LINE_MAX = 65536, QUEUE_MAX = 200;
    static int[] WAIT = {0, 1, 2, 5, 15, 30, 60};       // seconds between tries, the bridge's; the tests shorten them
    static long RESET_MS = 30_000;                      // a connection that lived this long starts the waits again
    static long DIAL_SOON_MS = 30_000;                  // a notice dials at most this often
    static long SETTLE_MS = 3_000;                      // changes of the network's addresses are gathered this long
    static final int SILENT_MS = 270_000;               // the computer pings at least every 240 s
    static long WRITE_MAX_MS = 10_000;                  // a write that stands longer closes the link: the computer is not reading
    static final String LOCAL_NETWORK = "android.permission.ACCESS_LOCAL_NETWORK";
    // forced awake for one try at most: this long to be answered, then this long to greet
    static final int DIAL_AWAKE_MS = 1500, TALK_AWAKE_MS = 3000;
    static final Pattern ID = Pattern.compile("[0-9a-f]{8,32}");
    static final Pattern OPTION = Pattern.compile("[a-z]{2,12}");
    private static volatile Link live;

    /**
     * What else rides on the link: the parts of the app that are on, and sharing. Each is added when the process
     * starts; the link calls them on its own thread.
     */
    interface Hook {
        default String can() { return null; }                   // its name in the greeting
        default void start(Link l) { }                          // the link is made
        default void greeted(Link l) { }
        default void lost(Link l) { }                           // a connection we had greeted on is gone
        default boolean command(Link l, String verb, String id, JSONObject m) throws Exception { return false; }
        default void acked(long upto) { }
        default void options(List<String> names) { }            // the options the computer says may load
        default void heard(Link l, JSONObject hello) { }        // the computer's hello, whole: its fields
        default void filtered(Link l, int filter) { }            // Do Not Disturb changed, on the link's thread
        default void listening(Link l, boolean on) { }           // the notification access came or went
        default void forget(Link l) { }
        default void localNetwork(Link l, boolean allowed) { }  // Android's local-network permission allows a LAN dial, or not
        default void reset(Context c) { }                       // the app's data or the app is about to go
    }

    static final List<Hook> hooks = new CopyOnWriteArrayList<>();

    /** The running link, or null before it starts. */
    static Link now() { return live; }

    final Context ctx;
    private final ScheduledExecutorService pipe = Executors.newSingleThreadScheduledExecutor();
    final String boot = bootId();
    private final LinkedHashMap<Long, String> unacked = new LinkedHashMap<>();
    private final Object lines = new Object();      // guards seq, unacked, and what is written to out
    private long seq;
    private int battery = -1;
    private boolean charging;
    private volatile OutputStream out;              // null while not connected
    private boolean greeted;
    private boolean speaks = false;                 // true once the computer's first line says this protocol; until then only ping is answered
    private long nudged;
    private final PowerManager.WakeLock awake, dialing;
    private final Object pause = new Object();
    private volatile Socket socket;
    private volatile Socket transport;             // the TCP socket under the TLS one: the watch closes it when a write stands
    private volatile long lastTry;                  // when the last try to dial began
    private final Object watch = new Object();      // the write watch waits on this: at rest, without a time limit
    private volatile long writingSince;             // when the write now under way began, 0 when none is
    private volatile long generation;               // the pairing's number: up with each forget; a line read under an older one is dropped
    private volatile long heardCount;               // lines heard from the computer since the phone started
    private boolean asked;                          // a try is asked for now (under pause): the waits stay as they are
    private boolean fresh;                          // a new pairing (under pause): the waits start again
    private ScheduledFuture<?> settling;            // the address change being gathered (on the pipe)
    private boolean firstLineHeard;                 // the computer's first line of this connection is the one that counts
    private final AtomicInteger local = new AtomicInteger(-1);   // Android's local-network permission: -1 unknown, 0 no, 1 yes
    private final ConnectivityManager.NetworkCallback network;
    private final BroadcastReceiver power;

    Link(Context c) {
        ctx = c.getApplicationContext();
        awake = ctx.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Pocketside:send");
        awake.setReferenceCounted(false);
        dialing = ctx.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Pocketside:dial");
        dialing.setReferenceCounted(false);
        live = this;
        Send.wire = this;

        power = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) {
                final int pc = percent(i);
                final boolean on = plugged(i);
                run(() -> {
                    if (pc == battery && on == charging) return;
                    battery = pc;
                    charging = on;
                    write(Json.of("type", "power", "battery", pc < 0 ? JSONObject.NULL : pc, "charging", on));
                });
            }
        };
        // the sticky battery intent is what Android has now: the first greeting already has the level
        Intent sticky = ctx.registerReceiver(power, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (sticky != null) {
            battery = percent(sticky);
            charging = plugged(sticky);
        }

        network = new ConnectivityManager.NetworkCallback() {
            private Network net;           // the default network now, null when there is none
            private String addresses;      // its addresses, once Android has said them
            private boolean seen;          // a default network has been there before
            @Override public void onAvailable(Network n) {
                if (net == null ? seen : !net.equals(n)) moved();   // a new default network is one dial, not one per callback
                net = n;
                addresses = null;
                seen = true;
            }
            @Override public void onLinkPropertiesChanged(Network n, LinkProperties p) {
                if (!n.equals(net)) onAvailable(n);
                String now = p.getLinkAddresses().toString();
                if (addresses == null) {               // the first report of this network: no dial for it
                    addresses = now;
                    return;
                }
                if (now.equals(addresses)) return;
                addresses = now;
                settle();
            }
            @Override public void onLost(Network n) {
                if (!n.equals(net)) return;            // another network going is none of ours
                net = null;
                addresses = null;
                close();                               // the old connection cannot be trusted
            }
        };
        ctx.getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(network);
        for (Hook h : hooks) safely(() -> h.start(this));
        new Thread(this::connect, "link").start();
        Thread watch = new Thread(this::watchWrites, "link watch");
        watch.setDaemon(true);
        watch.start();
    }

    private static int percent(Intent i) {
        int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100), level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        return level < 0 || scale <= 0 ? -1 : level * 100 / scale;
    }

    private static boolean plugged(Intent i) { return i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0; }

    private static String bootId() {
        byte[] b = new byte[4];
        new SecureRandom().nextBytes(b);
        return Json.hex(b);
    }

    /** Whether this phone has a computer: its address, its certificate and its key. Without them nothing is read or sent. */
    static boolean paired(Context c) {
        SharedPreferences p = Keys.prefs(c);
        return p.getString("host", null) != null && p.getString("cert", null) != null && Keys.has();
    }

    /** The default network changed, or its addresses: the connection is dropped, and the next try is now. */
    private void moved() {
        Log.i(TAG, "network changed");
        close();
        retry();
    }

    /** Closes the TCP socket under the TLS one. A TLS close waits for the write that stands, so it is not used here. */
    private void closeTransport() {
        Socket t = transport;
        if (t != null) try { t.close(); } catch (IOException ignored) { }
    }

    /** Address changes are gathered: the try comes once they have stopped for SETTLE_MS. */
    private void settle() {
        run(() -> {
            if (settling != null) settling.cancel(false);
            settling = pipe.schedule(() -> safely(() -> {
                settling = null;
                moved();
            }), SETTLE_MS, TimeUnit.MILLISECONDS);
        });
    }

    /** A write that stands for longer than WRITE_MAX_MS: the computer is not reading, so the link is closed. Nothing
     *  wakes this thread at rest: it waits without a time limit until a write begins, then only for that write's limit
     *  or its end. */
    private void watchWrites() {
        synchronized (watch) {
            while (true) {
                try {
                    while (writingSince == 0) watch.wait();
                    long since = writingSince;
                    long left = WRITE_MAX_MS - (System.nanoTime() - since) / 1_000_000L;
                    if (left > 0) {
                        watch.wait(left);                    // ends early when this write ends
                        continue;
                    }
                    Log.w(TAG, "a write stood too long");
                    closeTransport();
                    while (writingSince == since) watch.wait();     // the write ends when its socket is closed
                } catch (InterruptedException e) {
                    return;
                }
            }
        }
    }

    private void begin() {
        synchronized (watch) {
            writingSince = System.nanoTime();
            watch.notifyAll();
        }
    }

    private void end() {
        synchronized (watch) {
            writingSince = 0;
            watch.notifyAll();
        }
    }

    // ---------- from other threads

    /** Makes the connection. The process calls it once, when it starts, whatever started the process. */
    static void start(Context c) { new Link(c); }

    /** Setup changed the settings: connect with them now. */
    static void poke() {
        Link l = live;
        if (l != null) l.redial();
    }

    /** The computer has the bridge but not us: dial now, not at the end of the wait. A link that is up is left
     *  alone, and more than one of these in five seconds counts once. */
    static void nudge() {
        Link l = live;
        if (l == null) return;
        l.run(() -> {
            long now = System.currentTimeMillis();
            if (l.out != null || Math.abs(now - l.nudged) < 5000) return;
            l.nudged = now;
            l.retry();
        });
    }

    // ---------- what Wire needs, from the share's threads

    @Override public boolean up() { return out != null; }

    /** Tries now if the link is down, however lately the last nudge was. */
    @Override public void dial() { run(() -> { if (out == null) retry(); }); }

    @Override public void redial() {
        close();
        retry();
    }

    @Override public void say(JSONObject line) { write(line); }

    /** One line to the computer, unless the pairing has changed since `under` was read: then nothing is written. */
    @Override public boolean say(JSONObject line, long under) {
        synchronized (lines) {
            if (under != generation) return false;
            send(line.toString());
            return true;
        }
    }

    @Override public long keep(JSONObject line, long under) { return queue(line, under); }

    @Override public long generation() { return generation; }

    @Override public long heardCount() { return heardCount; }

    /** A second connection with the same pinned certificates, for the bytes of one item. Not for a pairing that has
     *  changed since `under` was read: that connection is never made. */
    @Override public Outbox.Conn open(long under) throws Exception {
        if (under != generation) throw new IOException("the pairing changed");
        SharedPreferences p = Keys.prefs(ctx);
        String host = p.getString("host", null), cert = p.getString("cert", null);
        if (host == null || cert == null) throw new IOException("not set up");
        if (!localNetworkAllowed(ctx, host)) {
            local(false);
            throw new IOException("no local network permission");
        }
        int port = p.getInt("port", 47561);
        Socket plain = new Socket();
        try {
            plain.connect(new InetSocketAddress(host, port), 5000);
            SSLSocket s = secure(plain, cert, host, port);
            if (under != generation) throw new IOException("the pairing changed");
            s.setSoTimeout(Outbox.STALL_MS * Outbox.DRAIN);
            return new Outbox.Conn(s.getInputStream(), s.getOutputStream(), plain);   // closing TCP frees a stuck write
        } catch (Exception e) {
            plain.close();
            throw e;
        }
    }

    /** For the hooks: on the link's thread, now or in a while. */
    void run(Runnable r) {
        try {
            pipe.execute(() -> safely(r));
        } catch (Exception ignored) { }                  // stopped
    }

    void later(Runnable r, long ms) {
        try {
            pipe.schedule(() -> safely(r), ms, TimeUnit.MILLISECONDS);
        } catch (Exception ignored) { }
    }

    /** A notification came for the computer: keeps the phone awake for it. */
    void wake() { awake.acquire(3000); }

    /** A notification came: one try now if the link is down and the last try began more than DIAL_SOON_MS ago. The waits
     *  stay as they are. */
    void dialSoon() {
        run(() -> { if (socket == null && System.currentTimeMillis() - lastTry > DIAL_SOON_MS) retry(); });
    }

    /** Android's Do Not Disturb changed, whoever did it: the hooks hear it on the link's thread. */
    void filtered(int filter) {
        run(() -> { for (Hook h : hooks) safely(() -> h.filtered(this, filter)); });
    }

    private void dropped() {
        if (!greeted) return;
        greeted = false;
        Send.outbox.lost();
        for (Hook h : hooks) safely(() -> h.lost(this));
    }

    /** An error says only what kind it was: its message could hold what the computer sent. */
    private static void safely(Runnable r) {
        try { r.run(); }
        catch (Throwable t) { Log.w(TAG, "error " + t.getClass().getSimpleName()); }
    }

    /** A try now. The waits stay as they are: only a connection that lived RESET_MS, or a new pairing, starts them again. */
    private void retry() {
        synchronized (pause) {
            asked = true;
            pause.notifyAll();
        }
    }

    private void close() {
        Socket s = socket;
        if (s != null) try { s.close(); } catch (IOException ignored) { }
    }

    // ---------- the connection

    /** Whether a dial to this address may open a socket: local LAN addresses (RFC1918 and link-local 169.254/16) need
     *  Android 17's local-network permission, while Tailscale addresses, loopback (tests) and older Android versions do
     *  not. */
    static boolean localNetworkAllowed(Context c, String host) {
        if (!lanHost(host)) return true;
        if (Build.VERSION.SDK_INT < 37) return true;
        return c.checkSelfPermission(LOCAL_NETWORK) == 0;      // PackageManager.PERMISSION_GRANTED
    }

    private static boolean lanHost(String host) {
        if (host == null) return false;
        String[] p = host.split("\\.", -1);
        if (p.length != 4) return false;
        int[] o = new int[4];
        for (int i = 0; i < 4; i++) {
            if (p[i].isEmpty() || p[i].length() > 3 || (p[i].length() > 1 && p[i].charAt(0) == '0')) return false;
            try { o[i] = Integer.parseInt(p[i]); } catch (NumberFormatException e) { return false; }
            if (o[i] < 0 || o[i] > 255) return false;
        }
        return o[0] == 10 || (o[0] == 172 && o[1] >= 16 && o[1] <= 31) || (o[0] == 192 && o[1] == 168)
                || (o[0] == 169 && o[1] == 254);
    }

    /** Tells the hooks once when the local-network permission allows LAN dials, or stops allowing them. */
    private void local(boolean allowed) {
        int now = allowed ? 1 : 0;
        if (local.getAndSet(now) == now) return;
        Log.i(TAG, allowed ? "local network allowed" : "no local network permission");
        run(() -> { for (Hook h : hooks) safely(() -> h.localNetwork(this, allowed)); });
    }

    private void connect() {
        int n = 0;
        while (true) {
            SharedPreferences p = Keys.prefs(ctx);
            String host = p.getString("host", null), cert = p.getString("cert", null);
            boolean ready = host != null && cert != null && Keys.has();
            boolean allowed = !ready || localNetworkAllowed(ctx, host);
            if (ready) local(allowed);
            long upAt = 0;                                  // when this try's connection was made; 0 when none was
            if (ready) lastTry = System.currentTimeMillis();
            if (ready && allowed) {
                dialing.acquire(DIAL_AWAKE_MS);        // let go of as soon as the try has failed
                Socket plain = new Socket();
                socket = plain;
                transport = plain;
                try {
                    int port = p.getInt("port", 47561);
                    plain.connect(new InetSocketAddress(host, port), 5000);
                    dialing.acquire(TALK_AWAKE_MS);      // somebody answered
                    plain.setTcpNoDelay(true);
                    SSLSocket s = secure(plain, cert, host, port);
                    socket = s;
                    upAt = System.currentTimeMillis();
                    s.setSoTimeout(SILENT_MS);
                    final OutputStream o = s.getOutputStream();
                    run(() -> { greet(o); letGo(); });
                    InputStream in = new BufferedInputStream(s.getInputStream());
                    String line;
                    while ((line = line(in)) != null) {
                        heardCount++;
                        final String l = line;
                        run(() -> handle(l));
                    }
                    Log.i(TAG, "closed by the computer");
                } catch (Exception e) {
                    Log.i(TAG, "no link: " + e.getClass().getSimpleName());
                }
                letGo();
                run(() -> { out = null; dropped(); });
                try { socket.close(); } catch (IOException ignored) { }
                socket = null;
                transport = null;
            }
            synchronized (pause) {
                if (fresh) {                                             // a new pairing: the waits start again
                    fresh = false;
                    n = 0;
                }
                if (upAt != 0 && System.currentTimeMillis() - upAt >= RESET_MS) n = 0;   // it lived long enough
                try {
                    if (!ready) {
                        while (!asked) pause.wait();                     // nothing to dial until setup or a nudge says so
                    } else if (!asked) {
                        long until = System.currentTimeMillis() + Math.max(200, WAIT[n] * 1000L), left;
                        while (!asked && (left = until - System.currentTimeMillis()) > 0) pause.wait(left);
                        if (!asked) n = Math.min(n + 1, WAIT.length - 1);   // the wait ran out: the next one is longer
                    }
                } catch (InterruptedException e) {
                    return;
                }
                asked = false;
            }
        }
    }

    /** TLS over a connected socket, to the one computer we know; the handshake has 5 s. */
    static SSLSocket secure(Socket plain, String cert, String host, int port) throws Exception {
        plain.setSoTimeout(5000);
        SSLSocket s = (SSLSocket) Keys.factory(cert).createSocket(plain, host, port, true);
        s.setEnabledProtocols(new String[]{"TLSv1.3"});
        s.startHandshake();
        return s;
    }

    private void letGo() {
        try { if (dialing.isHeld()) dialing.release(); }
        catch (RuntimeException ignored) { }             // it ran out by itself just now
    }

    private static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int x; (x = in.read()) >= 0; ) {
            if (x == '\n') return b.toString("UTF-8");
            if (b.size() >= LINE_MAX) throw new IOException("line too long");
            b.write(x);
        }
        return null;
    }

    /** First lines of a connection: who we are and our protocol, what we can do and the battery, then what was not
     *  acknowledged. */
    private void greet(OutputStream o) {
        synchronized (lines) {
            out = o;
            speaks = false;                 // the computer's first line decides, once per connection
            firstLineHeard = false;
            write(Json.of("v", 1, "proto", PROTO, "version", version(), "who", "app", "stream", "control", "boot", boot));
            JSONArray can = new JSONArray().put("share");
            for (Hook h : hooks) if (h.can() != null) can.put(h.can());
            write(Json.of("type", "hello", "can", can, "battery", battery < 0 ? JSONObject.NULL : battery, "charging", charging));
            for (String l : new ArrayList<>(unacked.values())) send(l);
        }
        greeted = true;
        Send.outbox.up();
        for (Hook h : hooks) safely(() -> h.greeted(this));
    }

    /** The app's version as the build wrote it into the manifest: the one place it is kept. */
    private String version() {
        try { return ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).versionName; }
        catch (PackageManager.NameNotFoundException e) { return ""; }
    }

    private void send(String line) {
        synchronized (lines) {
            OutputStream o = out;
            if (o == null) return;
            begin();
            try {
                o.write((line + "\n").getBytes(StandardCharsets.UTF_8));
                o.flush();
            } catch (IOException e) {
                out = null;
                close();
            } finally {
                end();
            }
        }
    }

    void write(JSONObject o) { send(o.toString()); }

    /** Takes back a queued line that is not acknowledged yet, so that it is not sent again. */
    void unqueue(long seq) {
        synchronized (lines) { unacked.remove(seq); }
    }

    /** A message the computer must get: kept until acknowledged, the latest 200 at most. Not when the pairing has changed
     *  since `under` was read: the line is then never queued, and -1 comes back. */
    long queue(JSONObject o, long under) {
        synchronized (lines) {
            if (under != generation) return -1;
            try { o.put("seq", ++seq); } catch (Exception ignored) { }
            String line = o.toString();
            unacked.put(seq, line);
            for (Iterator<Long> i = unacked.keySet().iterator(); unacked.size() > QUEUE_MAX; ) { i.next(); i.remove(); }
            send(line);
            return seq;
        }
    }

    /** The options the computer says may load: the names that are words, handed to the hooks. */
    private void options(JSONArray a) {
        List<String> names = new ArrayList<>();
        for (int i = 0; a != null && i < a.length(); i++)
            if (OPTION.matcher(a.optString(i)).matches()) names.add(a.optString(i));
        for (Hook h : hooks) safely(() -> h.options(names));
    }

    // ---------- commands from the computer

    private void handle(String line) {
        final JSONObject m;
        final String id, verb;
        try {
            m = new JSONObject(line);
            if (m.opt("do") == null && m.has("proto") && !firstLineHeard) {   // the computer's first line: its protocol
                firstLineHeard = true;
                speaks = m.optInt("proto", 0) == PROTO;
                return;
            }
            if (!(m.opt("do") instanceof String)) return;                // unknown types are ignored
            verb = m.getString("do");
            if (!verb.equals("ping") && !verb.equals("ack")) awake.acquire(3000);     // a command with work to do keeps the phone awake
            if (verb.equals("ack")) {
                long upto = m.optLong("seq", 0);
                synchronized (lines) { unacked.keySet().removeIf(k -> k <= upto); }
                Send.outbox.acked(upto);
                for (Hook h : hooks) safely(() -> h.acked(upto));
                return;
            }
            if (!(m.opt("id") instanceof String)) return;
            id = m.getString("id");
        } catch (Exception | StackOverflowError e) {                    // deeply nested text overflows the parser
            return;
        }
        if (!ID.matcher(id).matches()) return;
        if (!speaks && !verb.equals("ping")) return;            // another protocol than the computer's first line: only ping
        try {
            switch (verb) {
                case "ping":
                    write(Json.of("re", id, "ok", true, "battery", battery < 0 ? JSONObject.NULL : battery,
                            "charging", charging, "t", System.currentTimeMillis()));
                    break;
                case "hello":
                    options(m.optJSONArray("options"));
                    for (Hook h : hooks) safely(() -> h.heard(this, m));
                    write(Json.of("re", id, "ok", true, "battery", battery < 0 ? JSONObject.NULL : battery,
                            "charging", charging, "t", System.currentTimeMillis()));
                    break;
                case "forget":
                    if (!firstTime(id)) no(id, "repeat");
                    else forget(id);
                    break;
                default:
                    if (Send.outbox.command(this, verb, id, m)) return;
                    for (Hook h : hooks) if (h.command(this, verb, id, m)) return;
                    no(id, "unknown_verb");
            }
        } catch (Exception e) {
            Log.w(TAG, verb.length() < 12 ? verb + " failed " + e.getClass().getSimpleName() : "command failed");
            no(id, "failed");
        }
    }

    /** The computer forgets this phone: everything goes first, then the computer is answered, so the answer means it is
     *  done. */
    private void forget(String id) {
        wipeAll();
        ok(id);
        close();
        retry();
    }

    /** On the link's thread, from setup's replace: everything goes, and nothing is dialled until setup again. */
    private void forgetLocal() {
        wipeAll();
        close();
        retry();
    }

    /** The hooks drop what they hold, the queue is emptied (no line of the old computer goes to a new one), and the key
     *  and the address go. */
    private void wipeAll() {
        for (Hook h : hooks) safely(() -> h.forget(this));
        synchronized (lines) {
            unacked.clear();
            generation++;                                           // what was read under the old pairing is dropped from now on
        }
        synchronized (pause) { fresh = true; }
        local.set(-1);
        wipe(ctx);
    }

    /** The address goes first, then the key: a key with no address is unused, while an address with no key would be a
     *  pairing that cannot prove itself. A key that cannot be erased is logged. */
    private static void wipe(Context c) {
        if (!Keys.prefs(c).edit().clear().commit()) Log.w(TAG, "the address was not cleared");
        try { Keys.erase(); }
        catch (Exception e) { Log.w(TAG, "the key was not erased"); }
    }

    /** Setup replaces the computer. The forgetting of forgetLocal runs on the link's thread before the new pairing is
     *  written. It is either done (true), or it is given up before it begins (false) and then it never runs. Once it has
     *  begun, its wipe is waited for, so the answer is what happened. With no link running, only the key and the address
     *  go. */
    static boolean forgetNow(Context c) {
        Link l = live;
        if (l == null) {
            wipe(c);
            return true;
        }
        Forget f = new Forget();
        try { l.pipe.execute(() -> l.forgetAsked(f)); }
        catch (RejectedExecutionException e) { return false; }       // the link is stopped
        try {
            if (f.done.await(5, TimeUnit.SECONDS)) return f.ok;
            if (f.state.compareAndSet(Forget.WAITING, Forget.GIVEN_UP)) {
                Log.w(TAG, "forget did not begin");
                return false;
            }
            f.done.await();                                          // it has begun: its wipe is quick
            return f.ok;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    /** The state of one forget from setup: waiting, begun on the link's thread, or given up by setup before it began. */
    private static final class Forget {
        static final int WAITING = 0, BEGUN = 1, GIVEN_UP = 2;
        final AtomicInteger state = new AtomicInteger(WAITING);
        final CountDownLatch done = new CountDownLatch(1);
        volatile boolean ok;
    }

    /** On the link's thread: the forgetting of forgetLocal, unless setup gave it up before it began. */
    private void forgetAsked(Forget f) {
        if (!f.state.compareAndSet(Forget.WAITING, Forget.BEGUN)) return;
        try {
            forgetLocal();
            f.ok = true;
        } finally {
            f.done.countDown();
        }
    }

    /** Ids of commands that change something are noted before acting, for 24 hours. */
    boolean firstTime(String id) {
        SharedPreferences s = ctx.getSharedPreferences("seen", Context.MODE_PRIVATE);
        long now = System.currentTimeMillis();
        if (now - s.getLong(id, 0) < 86_400_000L) return false;
        SharedPreferences.Editor e = s.edit();
        List<Map.Entry<String, ?>> old = new ArrayList<>(s.getAll().entrySet());
        old.sort((x, y) -> Long.compare((Long) x.getValue(), (Long) y.getValue()));
        for (int i = 0; i < old.size(); i++)
            if (i < old.size() - 999 || now - (Long) old.get(i).getValue() > 86_400_000L) e.remove(old.get(i).getKey());
        return e.putLong(id, now).commit();
    }

    // ---------- small things

    void ok(String id) { write(Json.of("re", id, "ok", true)); }

    void no(String id, String why) { write(Json.of("re", id, "ok", false, "error", why)); }

}
