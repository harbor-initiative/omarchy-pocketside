// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.media.IAudioService;
import android.os.ServiceManager;
import com.android.internal.telecom.ITelecomService;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.*;

/**
 * The verbs judge and judge-stop. One press starts the model's server for itself, asks it one question and kills it.
 * Nothing of the question or the answer goes to a log, a file or an argument. The key is in a file only until the
 * server has read it, and the question is sent only after the phone has checked that the process listening on the
 * port is the one just started, that it runs as this program's uid, and that the phone's cores and memory are fit.
 */
final class Option_judge implements Option {
    static String MODEL = "/data/local/tmp/pocketside/model";   // the model's files, the server, model.sums
    static String SH = "/system/bin/sh";                         // starts the server and the watcher, and kills
    static String BIN = "/system/bin/";                          // dumpsys and settings
    static String TCP = "/proc/net/tcp";                         // who listens on which port, and as which uid
    static String MEMINFO = "/proc/meminfo";                     // the phone's memory
    static String SYS_CPU = "/sys/devices/system/cpu";           // online cores and their highest speeds
    static long LOAD_MS = 40_000;         // for the server to say it is ready
    static long RUN_MS = 105_000;         // for the whole press
    static long HEAT_MS = 10_000;         // between two looks at the battery's temperature during a press
    static long POLL_MS = 300;            // between two looks at the server while it loads
    static long WATCH_S = 115;            // the watcher ends the server after this, even if this program cannot
    static long WAKE_MS = 120_000;        // the wake lock's own limit: let go by then, whatever happens
    static int OWN_UID = 2000;            // the shell's uid: the only one that may listen on the port
    // The limits.
    static final int BODY_MAX = 48_000;   // characters of the request
    static final int ANSWER_MAX = 60_000; // bytes of the answer: the most a line may hold
    static final int READ_MAX = 1 << 20;  // bytes of the server's answer that are read at most
    static final int TOP = 8;             // alternatives kept for each piece
    static final int TENTHS_WARM = 390, TENTHS_HOT = 430;   // battery temperature in tenths: 39.0 C refuses, 43.0 C ends
    static final int THERMAL_WARM = 3, LOW_PERCENT = 20;
    static final int PORT_FROM = 20000, PORT_COUNT = 20000;
    static final int BATTERY_CHARGING = 2, BATTERY_FULL = 5;     // "status:" values of a battery that is plugged in
    static final long MEM_SPARE = 512L << 20;                    // kept free on the phone beyond the model
    static final File DEV_NULL = new File("/dev/null");
    static final String WAKE_TAG = "pocketside:judge";
    private static final String PKG = "com.android.shell";

    /** What only Android can answer: whether a call is ringing or up. */
    interface Calls {
        boolean inCall() throws Exception;
    }

    static Calls calls = Option_judge::hiddenCall;
    static Awake awake = new Awake.Power();

    private static boolean hiddenCall() throws Exception {
        ITelecomService telecom = ITelecomService.Stub.asInterface(ServiceManager.getService("telecom"));
        IAudioService audio = IAudioService.Stub.asInterface(ServiceManager.getService("audio"));
        return audio.getMode() != 0 || telecom.isInCall(PKG, null) || telecom.isRinging(PKG);
    }

    // The server's start, in sh: its pid goes to run/pid first, then it lowers its own priority against memory and
    // becomes the server (exec keeps the pid). The arguments after the program are fixed in acquire order below.
    static final String START = "umask 077; echo $$ >run/pid && { echo 1000 >/proc/self/oom_score_adj 2>/dev/null; exec \"$0\" \"$@\"; }";
    // The watcher: while the bridge is the bridge, the server is ours and the time is not up, look every 2 s. Then
    // kill the server if it is still ours, and take the key and the pid away. Both pids are checked against their
    // command lines in /proc, so a pid that belongs to somebody else by now is left alone.
    static final String WATCH =
            "PATH=/system/bin:/bin:/usr/bin; export PATH\n"
            + "b=$1 s=$2 left=$3 prog=$4 run=$5\n"
            + "while sleep 2; do\n"
            + "  left=$((left - 2))\n"
            + "  case $(tr '\\000' ' ' </proc/$b/cmdline 2>/dev/null) in *pocketside-bridge*) ;; *) break ;; esac\n"
            + "  case $(tr '\\000' ' ' </proc/$s/cmdline 2>/dev/null) in \"$prog \"*) ;; *) break ;; esac\n"
            + "  [ \"$left\" -gt 0 ] || break\n"
            + "done\n"
            + "case $(tr '\\000' ' ' </proc/$s/cmdline 2>/dev/null) in \"$prog \"*) kill -9 \"$s\" ;; esac\n"
            + "rm -f \"$run/key\" \"$run/pid\"\n";
    static final String KILL = "kill -9 \"$0\"";

    private final ExecutorService one = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "judge");
        t.setDaemon(true);
        return t;
    });
    private final ScheduledExecutorService limits = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r);
        t.setDaemon(true);
        return t;
    });
    private final AtomicBoolean busy = new AtomicBoolean();
    private volatile String current;          // the id of the press that runs
    private volatile Run now;                 // and what it has started
    private volatile boolean able;            // "can" has judge
    private volatile JSONArray canRef;
    private volatile boolean stopped;
    private boolean hooked;

    /** What one press has to end: its request, the link that asked, when it is over, and what it has started. */
    private static final class Run {
        final String id, body;
        final Object link;
        final long deadline;                  // System.nanoTime() by which the whole press is over
        long nextHeat;                        // when the battery's temperature is looked at next
        String ended;                         // null while it runs; else its error: stopped, warm or failed
        Process server, watcher;              // what must be gone at every way out
        boolean woke;                         // the wake lock is held
        ScheduledFuture<?> limit;             // its own time limit
        Run(String id, String body, Object link) {
            this.id = id;
            this.body = body;
            this.link = link;
            long t = System.nanoTime();
            deadline = t + RUN_MS * 1_000_000L;
            nextHeat = t + HEAT_MS * 1_000_000L;
        }
    }

    Option_judge() {
        leftover();
        if (!hooked) {
            hooked = true;
            Runtime.getRuntime().addShutdownHook(new Thread(this::atExit));    // the bridge leaves: nothing stays
        }
    }

    @Override
    public void start(JSONArray can) {
        stopped = false;
        canRef = can;
        able = modelHere();
        syncCan();
    }

    @Override
    public void greet() {
        able = modelHere();
        syncCan();
    }

    @Override
    public void stop() {
        stopped = true;
        Run r = now;
        if (r != null) stop(r, "stopped");
        letGo(r);
        now = null;
        current = null;
        busy.set(false);
        emptyRun();
        able = false;
        syncCan();
        one.shutdownNow();
        limits.shutdownNow();
    }

    private void syncCan() {
        JSONArray can = canRef;
        if (can == null) return;
        boolean there = false;
        for (int i = 0; i < can.length(); i++) if ("judge".equals(can.opt(i))) there = true;
        if (able && !there) can.put("judge");
        if (!able && there) {
            for (int i = can.length() - 1; i >= 0; i--) if ("judge".equals(can.opt(i))) removeAt(can, i);
        }
    }

    /** Removes one entry: the phone's JSONArray has remove(int); the test stand-in is changed through its list. */
    private static void removeAt(JSONArray can, int index) {
        try {
            JSONArray.class.getMethod("remove", int.class).invoke(can, index);
            return;
        } catch (ReflectiveOperationException ignored) { }
        try {
            for (java.lang.reflect.Field f : JSONArray.class.getDeclaredFields()) {
                if (java.util.List.class.isAssignableFrom(f.getType())) {
                    f.setAccessible(true);
                    ((java.util.List<?>) f.get(can)).remove(index);
                    return;
                }
            }
        } catch (ReflectiveOperationException | RuntimeException ignored) { }
    }

    // ---------- requests

    private static boolean only(JSONObject m, String... fields) {
        Set<String> ok = new HashSet<>(Arrays.asList(fields));
        ok.add("id");
        ok.add("do");
        for (Iterator<String> k = m.keys(); k.hasNext(); ) if (!ok.contains(k.next())) return false;
        return true;
    }

    /** Called in turn on the options' thread: it checks here, and the press runs on its own thread. */
    @Override
    public boolean take(String id, String verb, JSONObject m) {
        if (stopped) return false;
        if (verb.equals("judge-stop")) {
            if (!only(m)) { Bridge.no(id, "bad_argument"); return true; }
            Run r = now;
            if (r != null) stop(r, "stopped");
            Bridge.ok(id);                                                 // at once, whether or not a press runs
            return true;
        }
        if (!verb.equals("judge")) return false;
        Object body = m.opt("body");
        if (!only(m, "body") || !(body instanceof String)
                || ((String) body).codePointCount(0, ((String) body).length()) > BODY_MAX) {
            Bridge.no(id, "bad_argument");
            return true;
        }
        try {
            if (id.equals(current)) return true;                           // the same request while it runs: its answer comes when it ends
            if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return true; }
            if (!busy.compareAndSet(false, true)) { Bridge.no(id, "busy"); return true; }
            Run r = new Run(id, (String) body, Bridge.controlOut);
            current = id;
            now = r;
            one.execute(() -> look(r));
        } catch (IOException e) {
            Bridge.log("judge: request not noted: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
        return true;
    }

    /** The press on its own thread. It ends with one answer, or with none when the link that asked is gone. */
    private void look(Run r) {
        long began = System.nanoTime();
        try {
            JSONObject answer = null;
            try { answer = press(r); }
            catch (Throwable e) {                                          // the class only: a message could quote the question
                Bridge.log("judge: " + e.getClass().getSimpleName());
                answer = fail(r.id, "failed");
            }
            finally { killRun(r); emptyRun(); }                            // the server and the watcher are gone before the answer
            String why;
            synchronized (r) { why = r.ended; }
            if (why != null) answer = fail(r.id, why);
            boolean there = there(r.link);
            String said = !there ? "link gone" : why != null ? why : answer.optBoolean("ok") ? "ok" : answer.optString("error");
            Bridge.log(String.format(Locale.ROOT, "judge: %s in %.1f s", said, (System.nanoTime() - began) / 1e9));
            current = null;
            now = null;
            busy.set(false);
            if (there) Bridge.send(answer);
        } finally {
            letGo(r);                                                      // the phone may sleep again once the answer is out
        }
    }

    // ---------- the press

    private JSONObject press(Run r) throws Exception {
        able = modelHere();
        syncCan();
        if (!able) return fail(r.id, "missing");
        try {
            if (calls.inCall()) return fail(r.id, "call");
        } catch (Throwable e) {
            return fail(r.id, "failed");
        }
        String battery = dump("dumpsys", "battery");
        Integer temp = batteryField(battery, "temperature:");
        if (temp != null && temp >= TENTHS_WARM) return fail(r.id, "warm");
        Integer thermal = thermalField(dump("dumpsys", "thermalservice"));
        if (thermal != null && thermal >= THERMAL_WARM) return fail(r.id, "warm");
        Integer level = batteryField(battery, "level:");
        if (level != null && level < LOW_PERCENT && !plugged(battery)) return fail(r.id, "low");
        if ("1".equals(firstLine(dump("settings", "get", "global", "low_power")))) return fail(r.id, "saver");
        boolean memoryUnknown = false;
        Long available = memAvailable();
        if (available == null) {
            memoryUnknown = true;
            Bridge.log("memory unknown");
        } else if (available < modelSize() + MEM_SPARE) {
            return fail(r.id, "memory");
        }
        int threads = threads();
        String cores = cores(threads);
        keepAwake(r);                                                      // from here until the answer is sent
        for (int attempt = 1; attempt <= 2; attempt++) {                   // a second try, on another port, when it is not ours or has ended
            if (!tick(r)) return fail(r.id, "failed");
            int port = PORT_FROM + ThreadLocalRandom.current().nextInt(PORT_COUNT);
            if (attempt > 1) while (port == lastPort) port = PORT_FROM + ThreadLocalRandom.current().nextInt(PORT_COUNT);
            lastPort = port;
            String key = Bridge.hex(24);
            File run = new File(runDir());
            run.mkdirs();
            privateDir(run);
            Files.deleteIfExists(new File(runDir(), "pid").toPath());
            Bridge.write(new File(runDir(), "key"), key.getBytes(StandardCharsets.US_ASCII));
            Process server = startServer(port, threads, cores);
            synchronized (r) { r.server = server; }
            String pid = pidOf();
            if (pid == null) return fail(r.id, "failed");
            Process watcher = startWatcher(pid);
            synchronized (r) { r.watcher = watcher; }
            if (!healthy(r, server, port)) {
                if (attempt > 1 || server.isAlive() || !tick(r)) return fail(r.id, "failed");
                killRun(r);                                                // it ended by itself, as when the port is taken
                continue;
            }
            Files.deleteIfExists(new File(runDir(), "key").toPath());     // the server has read it: no copy stays
            if (!ours(server, port)) {                                     // not ours: nothing of it is asked
                killRun(r);
                continue;
            }
            JSONObject answer = ask(r, port, key);
            if (answer == null) return fail(r.id, "failed");
            if (memoryUnknown) answer.put("memory", "unknown");
            return answer;
        }
        return fail(r.id, "failed");
    }

    private static void privateDir(File dir) {
        dir.setReadable(false, false);
        dir.setWritable(false, false);
        dir.setExecutable(false, false);
        dir.setReadable(true, true);
        dir.setWritable(true, true);
        dir.setExecutable(true, true);
    }

    private int lastPort;

    /** Looked at between steps and while waiting: a stop, the link gone, the time over, or the battery too hot. */
    private boolean tick(Run r) {
        synchronized (r) { if (r.ended != null) return false; }
        if (!there(r.link)) return false;
        long t = System.nanoTime();
        if (t - r.deadline > 0) { stop(r, "failed"); return false; }
        if (t - r.nextHeat >= 0) {
            r.nextHeat = t + HEAT_MS * 1_000_000L;
            Integer temp = batteryField(dump("dumpsys", "battery"), "temperature:");
            if (temp != null && temp >= TENTHS_HOT) { stop(r, "warm"); return false; }
        }
        return true;
    }

    /** Ends the press with this error. The processes are killed at once; the press's thread waits for them. */
    private static void stop(Run r, String why) {
        synchronized (r) {
            if (r.ended == null) r.ended = why;
            if (r.server != null) r.server.destroyForcibly();
        }
    }

    private static boolean there(Object link) { return link != null && Bridge.controlOut == link; }

    private static JSONObject fail(String id, String why) { return Bridge.obj("re", id, "ok", false, "error", why); }

    /** Starts the server with the sh line above. Its environment is these three only; its output goes nowhere. */
    private static Process startServer(int port, int threads, String cores) throws IOException {
        List<String> c = new ArrayList<>(Arrays.asList(SH, "-c", START, prog()));
        c.addAll(Arrays.asList("-m", "e2b.gguf", "--host", "127.0.0.1", "--port", String.valueOf(port),
                "--api-key-file", "run/key", "-c", "4096", "-t", String.valueOf(threads),
                "-tb", String.valueOf(threads), "-np", "1", "--cache-ram", "0", "--no-webui", "--no-repack"));
        if (cores != null) {
            c.addAll(Arrays.asList("-C", cores, "-Cb", cores, "--cpu-strict", "1", "--cpu-strict-batch", "1"));
        }
        ProcessBuilder b = new ProcessBuilder(c).directory(new File(MODEL));
        b.environment().clear();
        b.environment().put("LD_LIBRARY_PATH", MODEL);
        b.environment().put("HOME", runDir());
        b.environment().put("TMPDIR", runDir());
        b.redirectOutput(DEV_NULL).redirectError(DEV_NULL);
        Process p = b.start();
        p.getOutputStream().close();                                        // it reads nothing from us
        return p;
    }

    /** The server's pid, as the start line wrote it: within 2 s, or none. */
    private static String pidOf() throws InterruptedException {
        for (long end = System.nanoTime() + 2_000_000_000L; System.nanoTime() - end < 0; Thread.sleep(20)) {
            try {
                String p = new String(Files.readAllBytes(new File(runDir(), "pid").toPath()), StandardCharsets.US_ASCII).trim();
                if (p.matches("[0-9]{1,7}")) return p;
            } catch (IOException ignored) { }
        }
        return null;
    }

    /** The watcher: one sh, not in the server's process group, with nothing of the question in its arguments. */
    private static Process startWatcher(String serverPid) throws IOException {
        ProcessBuilder b = new ProcessBuilder(SH, "-c", WATCH, "watch", String.valueOf(android.os.Process.myPid()),
                serverPid, String.valueOf(WATCH_S), prog(), runDir());
        b.environment().clear();
        b.directory(new File(MODEL));
        b.redirectOutput(DEV_NULL).redirectError(DEV_NULL);
        Process p = b.start();
        p.getOutputStream().close();
        return p;
    }

    /** Waits for the server to say it is ready, at most LOAD_MS. Stops at once when it has gone or the press is ended. */
    private boolean healthy(Run r, Process server, int port) throws InterruptedException {
        long until = System.nanoTime() + LOAD_MS * 1_000_000L;
        while (tick(r) && server.isAlive()) {
            if (health(r, port)) return true;
            if (System.nanoTime() - until > 0) return false;
            Thread.sleep(POLL_MS);
        }
        return false;
    }

    private boolean health(Run r, int port) {
        try (Socket s = connect(port)) {
            s.getOutputStream().write("GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".getBytes(StandardCharsets.US_ASCII));
            Http h = http(s, r);
            return h.status == 200 && "ok".equals(new JSONObject(new String(h.body, StandardCharsets.UTF_8)).optString("status"));
        } catch (IOException | JSONException | RuntimeException e) {
            return false;
        }
    }

    /** Is the process that started on this port ours? The kernel's table must show it listening on 127.0.0.1 as this
     *  program's uid, and no other uid may listen there. Read before the question is sent. */
    private boolean ours(Process server, int port) {
        if (!server.isAlive()) return false;
        String want = String.format(Locale.ROOT, "0100007F:%04X", port);
        boolean mine = false;
        try (BufferedReader in = new BufferedReader(new InputStreamReader(new FileInputStream(TCP), StandardCharsets.US_ASCII))) {
            for (String l; (l = in.readLine()) != null; ) {
                String[] f = l.trim().split("\\s+");
                if (f.length < 8 || !f[1].equals(want) || !f[3].equals("0A")) continue;
                if (!f[7].equals(String.valueOf(OWN_UID))) return false;
                mine = true;
            }
        } catch (IOException e) {
            return false;
        }
        return mine;
    }

    /** The question, as one POST with Content-Length, and the answer read to its end. */
    private JSONObject ask(Run r, int port, String key) throws IOException, JSONException {
        byte[] body = r.body.getBytes(StandardCharsets.UTF_8);
        try (Socket s = connect(port)) {
            OutputStream out = s.getOutputStream();
            out.write(("POST /completion HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer " + key
                    + "\r\nContent-Type: application/json\r\nContent-Length: " + body.length
                    + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            out.write(body);
            out.flush();
            Http h = http(s, r);
            return h.status == 200 ? reply(r.id, new String(h.body, StandardCharsets.UTF_8)) : null;
        }
    }

    private static Socket connect(int port) throws IOException {
        Socket s = new Socket();
        s.connect(new InetSocketAddress("127.0.0.1", port), 2000);
        s.setSoTimeout(1000);                                              // each wait is looked at in turn
        return s;
    }

    private static final class Http {
        final int status;
        final byte[] body;
        Http(int status, byte[] body) { this.status = status; this.body = body; }
    }

    /** One answer that has a Content-Length, read to its end; at most READ_MAX. Each wait is looked at with tick(). */
    private Http http(Socket s, Run r) throws IOException {
        InputStream in = s.getInputStream();
        ByteArrayOutputStream got = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int head = -1, status = 0;
        long length = -1;
        while (head < 0 || got.size() < head + 4 + length) {
            int n;
            try { n = in.read(buf); }
            catch (SocketTimeoutException waiting) {
                if (!tick(r)) throw new IOException("stopped");
                continue;
            }
            if (n < 0) throw new IOException("ended early");
            got.write(buf, 0, n);
            if (head < 0) {
                byte[] all = got.toByteArray();
                head = endOfHead(all);
                if (head < 0 && all.length > 16_384) throw new IOException("head too big");
                if (head >= 0) {
                    String[] lines = new String(all, 0, head, StandardCharsets.US_ASCII).split("\r\n");
                    status = Integer.parseInt(lines[0].split(" ")[1]);
                    for (String l : lines) {
                        String k = l.toLowerCase(Locale.ROOT);
                        if (k.startsWith("transfer-encoding:")) throw new IOException("chunked: no length");
                        if (k.startsWith("content-length:")) length = Long.parseLong(k.substring(15).trim());
                    }
                    if (length < 0 || length > READ_MAX) throw new IOException("length");
                }
            }
            if (got.size() > READ_MAX + 16_384) throw new IOException("too big");
        }
        byte[] all = got.toByteArray();
        return new Http(status, Arrays.copyOfRange(all, head + 4, head + 4 + (int) length));
    }

    private static int endOfHead(byte[] a) {
        for (int i = 0; i + 3 < a.length; i++)
            if (a[i] == '\r' && a[i + 1] == '\n' && a[i + 2] == '\r' && a[i + 3] == '\n') return i;
        return -1;
    }

    /** The answer the computer reads, or null when the server's answer is not one it can give (no top list, a
     *  missing piece, a number that is not a number, or a line of the size of the limit or more). */
    static JSONObject reply(String id, String text) throws JSONException {
        JSONObject r = new JSONObject(text);
        Object content = r.opt("content"), steps = r.opt("completion_probabilities");
        if (!(content instanceof String) || !(steps instanceof JSONArray)) return null;
        JSONArray probs = new JSONArray();
        for (int i = 0; i < ((JSONArray) steps).length(); i++) {
            JSONObject step = ((JSONArray) steps).optJSONObject(i);
            if (step == null || !(step.opt("token") instanceof String) || !(step.opt("top_logprobs") instanceof JSONArray)) return null;
            JSONArray alts = (JSONArray) step.opt("top_logprobs"), top = new JSONArray();
            for (int j = 0; j < Math.min(alts.length(), TOP); j++) {
                JSONObject t = alts.optJSONObject(j);
                Double lp = t == null ? null : logprob(t.opt("logprob"));
                if (t == null || !(t.opt("token") instanceof String) || lp == null) return null;
                top.put(new JSONArray().put(t.getString("token")).put(lp));
            }
            probs.put(new JSONArray().put(step.getString("token")).put(top));
        }
        JSONObject o = Bridge.obj("re", id, "ok", true, "content", content, "probs", probs);
        return o.toString().getBytes(StandardCharsets.UTF_8).length < ANSWER_MAX ? o : null;
    }

    /** A log probability in 4 places, or null when it is not a finite number. */
    static Double logprob(Object o) {
        if (!(o instanceof Number)) return null;
        double v = ((Number) o).doubleValue();
        if (Double.isNaN(v) || Double.isInfinite(v)) return null;
        return Math.round(v * 10000.0) / 10000.0;
    }

    // ---------- the wake lock. Held from before the server starts until the answer is sent.

    /** Before the server starts: the phone is kept awake, with its own limit. Without the lock, go on and say so once. */
    private void keepAwake(Run r) {
        boolean held;
        try { held = awake.acquire(WAKE_TAG); }
        catch (Throwable e) { Bridge.log("judge: no wake lock: " + e.getClass().getSimpleName()); return; }
        if (!held) { Bridge.log("judge: no wake lock, going on without"); return; }
        synchronized (r) {
            r.woke = true;
            try { r.limit = limits.schedule(() -> letGo(r), WAKE_MS, TimeUnit.MILLISECONDS); }
            catch (RejectedExecutionException ignored) { }
        }
    }

    /** Released on every way out. Asked again, it does nothing: one release for each acquire. */
    private void letGo(Run r) {
        if (r == null) return;
        ScheduledFuture<?> f;
        synchronized (r) {
            if (!r.woke) return;
            r.woke = false;
            f = r.limit;
            r.limit = null;
        }
        if (f != null) f.cancel(false);
        try { awake.release(); }
        catch (Throwable e) { Bridge.log("judge: wake lock not let go: " + e.getClass().getSimpleName()); }
    }

    // ---------- the processes of a press

    /** Kills the server and the watcher, and waits until each is gone. Their pids are forgotten. */
    private static void killRun(Run r) {
        Process s, w;
        synchronized (r) { s = r.server; w = r.watcher; r.server = null; r.watcher = null; }
        gone(s);
        gone(w);
    }

    private static void gone(Process p) {
        if (p == null) return;
        p.destroyForcibly();
        try { p.waitFor(10, TimeUnit.SECONDS); }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); }
    }

    /** At the bridge's start: a server of an earlier press is killed when its pid is still a server of ours. */
    private static void leftover() {
        try {
            String p = new String(Files.readAllBytes(new File(runDir(), "pid").toPath()), StandardCharsets.US_ASCII).trim();
            if (p.matches("[0-9]{1,7}") && Bridge.cmdline(p).startsWith(prog() + " ")) {
                Process k = new ProcessBuilder(SH, "-c", KILL, p).redirectOutput(DEV_NULL).redirectError(DEV_NULL).start();
                k.getOutputStream().close();
                k.waitFor(3, TimeUnit.SECONDS);
                Bridge.log("judge: an earlier server was ended");
            }
        } catch (IOException | InterruptedException ignored) { }
        emptyRun();
    }

    private void atExit() {
        Run r = now;
        if (r != null) { killRun(r); letGo(r); }
        emptyRun();
    }

    private static void emptyRun() {
        File[] fs = new File(runDir()).listFiles();
        if (fs != null) for (File f : fs) f.delete();
    }

    // ---------- the phone's state, read fresh

    /** Every file of model.sums is there at its size. A line is: name, size, sha256; only the first two are read. */
    static boolean modelHere() {
        try {
            int n = 0;
            for (String l : new String(Files.readAllBytes(new File(MODEL, "model.sums").toPath()), StandardCharsets.UTF_8).split("\n")) {
                if (l.trim().isEmpty()) continue;
                String[] f = l.trim().split(" +");
                if (f.length < 2 || !f[0].matches("[A-Za-z0-9._-]+") || !f[1].matches("[0-9]{1,12}")) return false;
                File x = new File(MODEL, f[0]);
                if (!x.isFile() || x.length() != Long.parseLong(f[1])) return false;
                n++;
            }
            return n > 0;
        } catch (IOException | RuntimeException e) {
            return false;
        }
    }

    /** Bytes of the model file the memory check keeps free room for. */
    static long modelSize() {
        long best = 0, named = -1;
        try {
            for (String l : new String(Files.readAllBytes(new File(MODEL, "model.sums").toPath()), StandardCharsets.UTF_8).split("\n")) {
                if (l.trim().isEmpty()) continue;
                String[] f = l.trim().split(" +");
                if (f.length < 2 || !f[1].matches("[0-9]{1,12}")) continue;
                long n = Long.parseLong(f[1]);
                if ("e2b.gguf".equals(f[0])) named = n;
                best = Math.max(best, n);
            }
        } catch (IOException | RuntimeException ignored) { }
        return named >= 0 ? named : best;
    }

    /** MemAvailable in bytes, or null when it cannot be read. */
    static Long memAvailable() {
        try {
            String text = new String(Files.readAllBytes(new File(MEMINFO).toPath()), StandardCharsets.US_ASCII);
            Long total = memField(text, "MemTotal:");
            if (total == null) return null;             // the file is not as a phone prints it
            return memField(text, "MemAvailable:");
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    private static Long memField(String text, String key) {
        for (String l : text.split("\n")) {
            String t = l.trim();
            if (!t.startsWith(key)) continue;
            String[] f = t.substring(key.length()).trim().split(" +");
            if (f.length < 1 || !f[0].matches("[0-9]{1,15}")) return null;
            try { return Long.parseLong(f[0]) * 1024L; }
            catch (NumberFormatException e) { return null; }
        }
        return null;
    }

    /** The online CPUs, or null when their list cannot be read. */
    static List<Integer> onlineCpus() {
        try {
            String text = new String(Files.readAllBytes(new File(SYS_CPU, "online").toPath()), StandardCharsets.US_ASCII).trim();
            if (text.isEmpty()) return null;
            List<Integer> out = new ArrayList<>();
            for (String part : text.split(",")) {
                String p = part.trim();
                if (p.isEmpty()) continue;
                int dash = p.indexOf('-');
                int from, to;
                if (dash < 0) { from = to = Integer.parseInt(p); }
                else { from = Integer.parseInt(p.substring(0, dash)); to = Integer.parseInt(p.substring(dash + 1)); }
                if (from < 0 || to < from || to > 1023) return null;
                for (int i = from; i <= to; i++) if (!out.contains(i)) out.add(i);
            }
            return out.isEmpty() ? null : out;
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    /** Threads for the server: the smaller of four and the phone's online cores. */
    static int threads() {
        List<Integer> online = onlineCpus();
        return online == null ? 4 : Math.min(4, online.size());
    }

    /** Bitmask of the fastest cores found, up to `threads`, or null when no speed can be read. */
    static String cores(int threads) {
        List<Integer> online = onlineCpus();
        if (online == null) return null;
        List<long[]> speeds = new ArrayList<>();
        for (Integer cpu : online) {
            try {
                File f = new File(SYS_CPU, "cpu" + cpu + "/cpufreq/cpuinfo_max_freq");
                String text = new String(Files.readAllBytes(f.toPath()), StandardCharsets.US_ASCII).trim();
                if (!text.matches("[0-9]{1,15}")) continue;
                speeds.add(new long[]{Long.parseLong(text), cpu});
            } catch (IOException | RuntimeException ignored) { }
        }
        if (speeds.isEmpty()) return null;
        Collections.sort(speeds, (a, b) -> a[0] != b[0] ? Long.compare(b[0], a[0]) : Long.compare(a[1], b[1]));
        long mask = 0;
        for (int i = 0; i < Math.min(threads, speeds.size()); i++) {
            int cpu = (int) speeds.get(i)[1];
            if (cpu < 63) mask |= 1L << cpu;
        }
        return mask == 0 ? null : String.format(Locale.ROOT, "0x%X", mask);
    }

    /** A program of the system, within 3 s: its text, or null when it cannot be had in time. Only its name is logged. */
    static String dump(String... cmd) {
        try {
            List<String> c = new ArrayList<>(Arrays.asList(cmd));
            c.set(0, BIN + cmd[0]);
            ProcessBuilder b = new ProcessBuilder(c).redirectErrorStream(true);
            b.environment().clear();
            Process p = b.start();
            StringBuffer text = new StringBuffer();
            Thread reader = new Thread(() -> text.append(slurp(p.getInputStream())));
            reader.setDaemon(true);
            reader.start();
            if (!p.waitFor(3, TimeUnit.SECONDS)) {
                p.destroyForcibly();
                Bridge.log("judge: " + cmd[0] + " not read in time");
                return null;
            }
            reader.join(500);
            if (reader.isAlive()) { Bridge.log("judge: " + cmd[0] + " not read"); return null; }
            return text.toString();
        } catch (IOException | InterruptedException e) {
            Bridge.log("judge: " + cmd[0] + " not run");
            return null;
        }
    }

    private static String slurp(InputStream in) {
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            for (int n; (n = in.read(buf)) >= 0 && out.size() < 262_144; ) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } catch (IOException e) {
            return "";
        }
    }

    /** "temperature:", "level:" and "status:" count only on a line that starts with exactly two spaces. The long
     *  history lines of dumpsys have these words inside, and a line with more indent is one of those. */
    static Integer batteryField(String text, String key) {
        if (text == null) return null;
        for (String l : text.split("\n")) {
            if (!l.startsWith("  " + key)) continue;
            try { return Integer.parseInt(l.substring(2 + key.length()).trim()); }
            catch (NumberFormatException e) { return null; }
        }
        return null;
    }

    /** Plugged in: the battery's status is charging or full. */
    static boolean plugged(String battery) {
        Integer s = batteryField(battery, "status:");
        return s != null && (s == BATTERY_CHARGING || s == BATTERY_FULL);
    }

    static Integer thermalField(String text) {
        if (text == null) return null;
        for (String l : text.split("\n")) {
            String t = l.trim();
            if (!t.startsWith("Thermal Status:")) continue;
            try { return Integer.parseInt(t.substring("Thermal Status:".length()).trim()); }
            catch (NumberFormatException e) { return null; }
        }
        return null;
    }

    static String firstLine(String text) {
        return text == null ? null : text.trim();
    }

    // ---------- the paths

    static String runDir() { return MODEL + "/run"; }
    static String prog() { return MODEL + "/llama-server"; }
}
