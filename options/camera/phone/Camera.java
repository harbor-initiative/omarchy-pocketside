// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.SystemClock;
import java.io.*;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import javax.net.ssl.SSLSocket;
import org.json.*;

/**
 * The phone's camera for the computer. It is scrcpy's server with the camera
 * as its source, started here and ended here; its picture goes to the computer as it is, and nothing is read from it
 * but its end.
 *   camera-start  a new camera: the one that runs is ended first, without a message. Answered when the server is started.
 *   camera-beat   answered at once, by the link's reader: whether a camera runs.
 *   camera-stop   ends it; answered when no program of ours is left.
 * Threads: the verbs of start and stop run on one worker; the reader only changes state and answers beats. Every end
 * (stop, a new start, the link, silence, the notice, warmth, battery, the server's own end, a fault) goes through end(),
 * which kills the server and the sensor program at once, from whatever thread heard it; the worker then closes what is
 * left and looks for leftovers before anything else is said.
 */
final class Option_camera implements Option {
    // Screen's numbers: the local socket is tried every 50 ms for about 5 s; the computer's end is dialled within 5 s
    static final int CONNECT_TRIES = 100, CONNECT_STEP_MS = 50, DIAL_MS = 5000, SEND_BUFFER = 262_144;
    static final int BUSY_MS = 3000, SETTLE_MS = 500, LOW_PERCENT = 10, LINE_MAX = 4096, THERMAL_WARM = 3;
    static final long SILENT_MS = 6000, NOTICE_MS = 5000, RECHECK_MS = 1000, CARE_MS = 15_000;
    static final long OUTPUT_WAIT_MS = 700;                             // an end the server's own words may explain waits this long for them
    static final String SERVER = "com.genymobile.scrcpy.Server", FILMING = "video_source=camera", TILT = "CameraTilt";
    static final Pattern VERSION = Pattern.compile("[0-9]{1,6}(\\.[0-9]{1,6}){1,3}");
    static final Pattern TICKET = Pattern.compile("[0-9a-f]{32}");

    /** What only the phone can do, behind this: CameraDevice does it, and a test on a computer stands in for it. */
    interface Device {
        boolean noticeStands();                                                 // our notice is in the list
        Integer thermal();                                                      // Android's warmth state, null: unknown
        int[] battery();                                                        // {percent, charging 1 or 0}; -1 unknown
        Process program(String classpath, String... argv) throws IOException;   // argv is one program, output merged
        void kill(int pid);                                                     // SIGKILL
        List<Integer> leftovers();                                              // pids of the camera's programs, now
    }

    /** One camera from its start to its end. `over`, `why`, `server`, `tilt`, `announced` are changed under the lock;
     *  the sensor's fields and `answered` belong to one thread each (noted where they are used). */
    static final class Run {
        final int turn;                                                 // Screen's number: a newer start makes this one old
        final String id, facing, ticket, version;
        final List<Closeable> open = new ArrayList<>();                 // sockets: closed at once when the run ends
        final BlockingQueue<Integer> readings = new LinkedBlockingQueue<>(64);   // the sensor's numbers, read by watch()
        final CountDownLatch output = new CountDownLatch(1);            // the server's output is read to its end (follow())
        volatile boolean over;                                          // an end has been heard
        volatile long beat;                                             // when the computer last spoke of it
        volatile long bytes;                                            // of video, for the log only
        String why;                                                     // the first end heard; "" when nobody is told
        boolean announced, torn;                                        // answered ok; taken down already
        boolean answered;                                               // worker only: the start has been answered
        final CountDownLatch done = new CountDownLatch(1);              // teardown has finished
        Process server, tilt;
        long began;
        int cand = -1, accepted = -2;                                   // watch() only: the sensor's latest number, the one said
        long sinceAt;                                                   // when that number came

        Run(int turn, String id, String facing, String ticket, String version) {
            this.turn = turn; this.id = id; this.facing = facing; this.ticket = ticket; this.version = version;
        }
    }

    private final Device dev;
    private final Object lock = new Object();
    private final ExecutorService worker = idleWorker();
    private int turn;                                                   // the number of the newest start
    private Run current;                                                // the camera the computer asked for, if any

    /** One thread for the verbs and the teardown, and none while the camera is off: it ends a second after its last task. */
    private static ExecutorService idleWorker() {
        ThreadPoolExecutor e = new ThreadPoolExecutor(1, 1, 1, TimeUnit.SECONDS, new LinkedBlockingQueue<Runnable>(),
                r -> new Thread(r, "camera"));
        e.allowCoreThreadTimeOut(true);
        return e;
    }

    Option_camera() { this(new CameraDevice()); }

    Option_camera(Device d) {
        dev = d;
        boolean found = !dev.leftovers().isEmpty();
        if (!sweep()) Bridge.log("camera: an earlier program would not end");
        else if (found) Bridge.log("camera: earlier programs ended");
    }

    @Override public void start(JSONArray can) throws Exception {
        if (new File(Bridge.DIR, "scrcpy-server.jar").exists()) can.put("camera");
    }

    @Override public void greet() { }

    /** True while a camera is on for the computer (not ended). Bridge.watch() must not close the link on a network change
     *  while this is true. */
    @Override public boolean running() {
        synchronized (lock) { return current != null && !current.over; }
    }

    @Override public void lost() {                                      // the link has ended: at once, no message
        Run r;
        synchronized (lock) { r = current; }
        if (r != null) end(r, "");
    }

    @Override public void close() { lost(); }

    @Override public void stop() {
        Run r;
        synchronized (lock) { r = current; current = null; }
        if (r != null) end(r, "");
        if (r != null) {
            try { r.done.await(4, TimeUnit.SECONDS); }
            catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        }
    }

    @Override public boolean take(String id, String verb, JSONObject m) {
        try {
            switch (verb) {
                case "camera-start": start(id, m); return true;
                case "camera-beat": beat(id, m); return true;
                case "camera-stop": stop(id, m); return true;
                default: return false;
            }
        } catch (Throwable e) {                                         // never the message: it may quote what was asked
            Bridge.log("camera: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
            return true;
        }
    }

    // ---------- the verbs

    private void start(String id, JSONObject m) throws IOException {
        String facing = text(m, "facing"), ticket = text(m, "ticket"), version = text(m, "version");
        if (!only(m, "facing", "ticket", "version") || !("back".equals(facing) || "front".equals(facing))
                || ticket == null || !TICKET.matcher(ticket).matches() || version == null || !VERSION.matcher(version).matches()) {
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Run r, old;
        synchronized (lock) {
            old = current;
            r = new Run(++turn, id, facing, ticket, version);
            r.beat = SystemClock.elapsedRealtime();
            current = r;
        }
        if (old != null) end(old, "");                                  // queued before this start: taken down first
        worker.execute(() -> begin(r));
    }

    private void beat(String id, JSONObject m) {
        if (!only(m)) { Bridge.no(id, "bad_argument"); return; }
        Run r;
        synchronized (lock) { r = current; }
        boolean open = r != null && !r.over;
        if (open) r.beat = SystemClock.elapsedRealtime();
        Bridge.ok(id, "open", open);
    }

    private void stop(String id, JSONObject m) {
        if (!only(m)) { Bridge.no(id, "bad_argument"); return; }
        Run r;
        synchronized (lock) { r = current; current = null; }
        if (r != null) end(r, "");
        worker.execute(() -> {
            try {
                if (r != null) teardown(r);
                if (sweep()) Bridge.ok(id); else Bridge.no(id, "failed");
            } catch (Throwable e) {
                Bridge.no(id, "failed");
            }
        });
    }

    // ---------- the start, on the worker

    /** The checks, then the server, the sensor and the two streams. Each step looks whether an end came meanwhile.
     *  Answers the start exactly once, and ends the run when it does not stand. */
    private void begin(Run r) {
        try {
            String refused = r.over ? "failed" : checks();
            if (refused == null && !r.over && !sweep()) refused = "busy";
            if (refused != null) { refuse(r, refused); return; }
            if (r.over) return;
            String scid = String.format(Locale.ROOT, "%08x", new SecureRandom().nextInt() & 0x7fffffff);
            Process p = dev.program(new File(Bridge.DIR, "scrcpy-server.jar").getPath(), "app_process", "/", SERVER,
                    r.version, "scid=" + scid, "log_level=info", "audio=false", "control=false", FILMING,
                    "camera_facing=" + r.facing, "camera_size=1280x720", "camera_fps=30", "video_bit_rate=4000000",
                    "cleanup=false", "tunnel_forward=true", "send_device_meta=false", "send_dummy_byte=false");
            synchronized (lock) { r.server = p; }
            if (r.over) return;                                         // the finally ends it
            r.began = SystemClock.elapsedRealtime();
            Bridge.log("camera on (" + r.facing + ")");
            Bridge.ok(r.id);
            synchronized (lock) { r.announced = true; }
            r.answered = true;
            new Thread(() -> follow(r, p), "camera-output").start();
            new Thread(() -> watch(r), "camera-watch").start();
            sensor(r);
            if (r.over) return;
            // a new socket for each try: after a refused connect a socket may not be connected again
            LocalSocket made = null;
            for (int i = 0; made == null; i++) {
                LocalSocket t = new LocalSocket();
                register(r, t);
                try { t.connect(new LocalSocketAddress("scrcpy_" + scid, LocalSocketAddress.Namespace.ABSTRACT)); made = t; }
                catch (IOException e) {
                    t.close();
                    if (i >= CONNECT_TRIES || r.over) throw e;   // follow() ends the run when the server's output ends
                    SystemClock.sleep(CONNECT_STEP_MS);
                }
            }
            final LocalSocket u = made;
            if (r.over) return;
            SSLSocket d = dial(r, r.ticket);
            Bridge.log("camera live in " + (SystemClock.elapsedRealtime() - r.began) + " ms");
            new Thread(() -> pump(r, u, d), "camera-pump").start();
            new Thread(() -> drain(r, d), "camera-drain").start();
        } catch (Throwable e) {
            Bridge.log("camera: " + e.getClass().getSimpleName());
            if (r.server != null) endWhenSaid(r);                       // the server may have said why it ended
            else end(r, "failed");
        } finally {
            if (!r.answered) refuse(r, "failed");
            if (r.over) teardown(r);
        }
    }

    private void refuse(Run r, String code) {
        r.answered = true;
        Bridge.no(r.id, code);
        end(r, "");
    }

    /** The notice first, missing for a second and still missing; then warmth and battery. Null when all is well. */
    private String checks() {
        if (!dev.noticeStands()) {
            SystemClock.sleep(RECHECK_MS);
            if (!dev.noticeStands()) return "no_notice";
        }
        return care();
    }

    /** Warmth and battery, the same for a start and for the watch: a reason to end, or null. */
    private String care() {
        Integer warm = dev.thermal();
        if (warm != null && warm >= THERMAL_WARM) return "hot";
        int[] b = dev.battery();
        if (b[0] >= 0 && b[0] <= LOW_PERCENT && b[1] == 0) return "low";
        return null;
    }

    /** The sensor program: optional. Without it the camera goes on, unturned. */
    private void sensor(Run r) {
        try {
            Process t = dev.program(new File(Bridge.DIR, "option-camera.dex").getPath(), "app_process", "/", TILT);
            synchronized (lock) { r.tilt = t; }
            new Thread(() -> readings(r, t), "camera-sensor").start();
        } catch (IOException e) {
            Bridge.log("camera: no sensor program");
        }
    }

    /** The local socket and the computer's data stream are closed by an end; a socket made after an end is closed at once. */
    private void register(Run r, Closeable c) throws IOException {
        synchronized (lock) {
            if (!r.over) { r.open.add(c); return; }
        }
        c.close();
        throw new IOException("ended");
    }

    /** The computer's end of the picture stream. Its send buffer is small on purpose: the newest picture counts. */
    private SSLSocket dial(Run r, String ticket) throws IOException {
        if (r.over) throw new IOException("ended");
        SSLSocket s = Bridge.dial(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "ticket", ticket));
        try { register(r, s); }
        catch (IOException e) {
            try { s.close(); } catch (IOException ignored) { }
            throw e;
        }
        return s;
    }

    // ---------- the threads of a run

    /** The picture: local socket to the computer, bytes only that way. Its end ends the run. */
    private void pump(Run r, LocalSocket from, SSLSocket to) {
        byte[] b = new byte[65_536];
        InputStream in;
        OutputStream out;
        try {
            in = from.getInputStream();
            out = to.getOutputStream();
        } catch (IOException | RuntimeException e) { end(r, "failed"); return; }
        for (; ; ) {
            int n;
            try { n = in.read(b); }
            catch (IOException | RuntimeException e) { n = -1; }        // the read failed: the server's side, as its end
            if (n < 0) { endWhenSaid(r); return; }                      // the server's end: its words may still be coming
            try { out.write(b, 0, n); out.flush(); }
            catch (IOException | RuntimeException e) { end(r, "failed"); return; }   // the computer's side: at once
            r.bytes += n;
        }
    }

    /** An end that the server's own words may explain: first their reading to the end (at most OUTPUT_WAIT_MS), then the
     *  end. The first word heard is the one kept, so a word read in time makes this end what the server said. */
    private void endWhenSaid(Run r) {
        try { r.output.await(OUTPUT_WAIT_MS, TimeUnit.MILLISECONDS); }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        end(r, "failed");
    }

    /** The computer's end is read for its end only: what it sends is dropped. */
    private void drain(Run r, SSLSocket from) {
        byte[] b = new byte[512];
        try {
            InputStream in = from.getInputStream();
            while (in.read(b) >= 0) { }
        } catch (IOException | RuntimeException ignored) { }
        end(r, "failed");
    }

    /** The server's output, read to its end. Only fixed words are looked for: nothing of it is kept or logged. */
    private void follow(Run r, Process p) {
        try (Reader in = new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8)) {
            for (String l; (l = line(in)) != null; ) {
                String w = ended(l);
                if (w != null) end(r, w);
            }
        } catch (IOException | RuntimeException ignored) {
        } finally {
            r.output.countDown();                                       // every word the server will say has been read
        }
        end(r, "failed");
        try { p.waitFor(); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
    }

    /** The sensor's numbers, one a line, into the queue that watch() reads. */
    private void readings(Run r, Process t) {
        try (Reader in = new InputStreamReader(t.getInputStream(), StandardCharsets.US_ASCII)) {
            for (String l; (l = line(in)) != null; ) {
                int v = number(l);
                if (v >= -1 && v <= 3) r.readings.offer(v);
            }
        } catch (IOException | RuntimeException ignored) { }
    }

    /** The one thread of a run while it is open: the sensor's settling, the silence, the notice, warmth and battery. */
    private void watch(Run r) {
        long now = SystemClock.elapsedRealtime(), next = now + RECHECK_MS;
        long noticeAt = now + NOTICE_MS, careAt = now + CARE_MS;
        int misses = 0;
        try {
            while (!r.over) {
                now = SystemClock.elapsedRealtime();
                long until = pending(r) ? Math.min(next, r.sinceAt + SETTLE_MS) : next;
                Integer v = r.readings.poll(Math.max(1, until - now), TimeUnit.MILLISECONDS);
                now = SystemClock.elapsedRealtime();
                if (v != null && v != r.cand) { r.cand = v; r.sinceAt = now; }
                if (r.over) break;
                if (pending(r) && now - r.sinceAt >= SETTLE_MS) { r.accepted = r.cand; up(r); }
                if (now < next) continue;
                next = now + RECHECK_MS;
                if (now - r.beat > SILENT_MS) { end(r, "silent"); break; }
                if (now >= noticeAt) {
                    if (dev.noticeStands()) { misses = 0; noticeAt = now + NOTICE_MS; }
                    else if (++misses >= 2) { end(r, "stopped"); break; }      // missing twice in a row
                    else noticeAt = now + RECHECK_MS;                         // a second look soon: a miss is not yet an end
                }
                if (now >= careAt) {
                    careAt = now + CARE_MS;
                    String w = care();
                    if (w != null) { end(r, w); break; }
                }
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            end(r, "failed");
        } catch (RuntimeException e) {
            end(r, "failed");                                           // a fault of ours: the camera does not go on
        }
    }

    /** A settled number that is not flat and not the one said: "camera-up", with the quarter turns. */
    private static boolean pending(Run r) { return r.cand >= 0 && r.cand != r.accepted; }

    private void up(Run r) {
        int t = turn(r.facing, r.accepted);
        if (t >= 0) Bridge.send(Bridge.obj("type", "camera-up", "turn", t));
    }

    /** Quarter turns clockwise that make the picture upright, from the sensor (0 upright, 1 a quarter to the left,
     *  2 on its head, 3 a quarter to the right; -1 flat, or anything else: -1). */
    static int turn(String facing, int sensor) {
        if (sensor < 0 || sensor > 3) return -1;
        int d = (4 - sensor) % 4 * 90;                                  // the phone turned clockwise: 0, 270, 180, 90
        int t = "back".equals(facing) ? (90 + d) / 90 : (270 - d) / 90;
        return t % 4;
    }

    // ---------- ends

    /** Any thread, never waits. The first end heard is the one kept; the server and the sensor program are killed here at
     *  once, and the worker takes the rest down. */
    private void end(Run r, String why) {
        synchronized (lock) {
            if (r.over) return;
            r.over = true;
            r.why = why;
            if (r.server != null) r.server.destroyForcibly();
            if (r.tilt != null) r.tilt.destroyForcibly();
        }
        closeSockets(r);
        worker.execute(() -> teardown(r));
    }

    private void closeSockets(Run r) {
        List<Closeable> all;
        synchronized (lock) { all = new ArrayList<>(r.open); r.open.clear(); }
        for (Closeable c : all) try { c.close(); } catch (IOException ignored) { }
    }

    /** On the worker: the programs are reaped, leftovers are looked for, and the end is told when one is owed. Once. */
    private void teardown(Run r) {
        try {
            String why;
            boolean told;
            synchronized (lock) {
                if (r.torn) return;
                r.torn = true;
                if (current == r) current = null;
                why = r.why == null ? "" : r.why;
                told = r.announced;
            }
            closeSockets(r);
            reap(r.server);
            reap(r.tilt);
            boolean clean = sweep();
            if (r.began > 0) {
                long secs = (SystemClock.elapsedRealtime() - r.began) / 1000;
                Bridge.log("camera off: " + (why.isEmpty() ? "asked" : why) + " after " + secs + " s, " + r.bytes / 1_000_000 + " MB");
            }
            if (!clean) Bridge.log("camera: a program of ours would not end");
            if (told && !why.isEmpty()) Bridge.send(Bridge.obj("type", "camera-ended", "why", why));
        } finally {
            r.done.countDown();
        }
    }

    private static void reap(Process p) {
        if (p == null) return;
        p.destroyForcibly();
        try { p.waitFor(2, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
    }

    /** Kills what of ours still runs, and looks again until nothing does or BUSY_MS have passed. True when nothing does. */
    private boolean sweep() {
        long end = SystemClock.elapsedRealtime() + BUSY_MS;
        for (; ; SystemClock.sleep(50)) {
            List<Integer> left = dev.leftovers();
            if (left.isEmpty()) return true;
            if (SystemClock.elapsedRealtime() > end) return false;
            for (int pid : left) dev.kill(pid);
        }
    }

    /** The server's words that end the camera: a fixed set, matched and never kept. */
    static String ended(String l) {
        if (l.contains("Camera disconnected")) return "taken";
        if (!l.contains("CameraAccessException")) return null;
        if (l.contains("limit for number of open cameras") || l.contains("in use") || l.contains("higher-priority")) return "taken";
        if (l.contains("disabled by policy")) return "off";
        return null;
    }

    // ---------- small things

    /** A line of at most LINE_MAX characters; a longer one is cut, and what is cut is not kept. */
    static String line(Reader in) throws IOException {
        StringBuilder b = new StringBuilder();
        for (int c; (c = in.read()) >= 0; ) {
            if (c == '\n') return b.toString();
            if (b.length() < LINE_MAX) b.append((char) c);
        }
        return b.length() > 0 ? b.toString() : null;
    }

    /** A sensor's number, or MIN_VALUE for anything that is not one. */
    static int number(String line) {
        String s = line.trim();
        if (s.isEmpty() || s.length() > 2) return Integer.MIN_VALUE;
        try { return Integer.parseInt(s); } catch (NumberFormatException e) { return Integer.MIN_VALUE; }
    }

    private static String text(JSONObject m, String key) {
        Object v = m.opt(key);
        return v instanceof String ? (String) v : null;
    }

    /** A verb takes its own fields and no others. */
    private static boolean only(JSONObject m, String... keys) {
        Set<String> own = new HashSet<>(Arrays.asList(keys));
        for (Iterator<String> k = m.keys(); k.hasNext(); ) {
            String key = k.next();
            if (!key.equals("id") && !key.equals("do") && !own.contains(key)) return false;
        }
        return true;
    }
}
