// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.os.SystemClock;
import java.io.*;
import java.math.BigInteger;
import java.net.*;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.security.cert.*;
import java.security.spec.*;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import javax.net.ssl.*;
import org.json.*;

/**
 * The phone's side of Pocketside. Runs as the shell user, dials the computer, opens no port.
 * It does only the verbs in handle(); nothing it receives is ever run as text.
 *   CLASSPATH=<folder>/bridge.dex POCKETSIDE_DIR=<folder> app_process / Bridge keys   make this phone's key once
 *   ... Bridge run                                                                    connect and serve
 * Options are separate dex files that hello names (Options); their verbs are not in this file.
 */
public class Bridge {
    static final int PROTO = 1;
    static final int LINE_MAX = 65536;
    // Seconds before the next try, the last one for as long as it takes. One TCP attempt each. 60 at most.
    static final int[] WAIT = {0, 1, 2, 5, 15, 30, 60};
    // The computer pings at least every 240 s; silence for longer means it has gone.
    static final int SILENT_MS = 270_000;
    static final int SILENCE_MS = 75_000;        // then the options are told
    static final int SOUND_LOST_MS = 10_000;
    static File DIR;                             // the program's folder, from POCKETSIDE_DIR
    static String host, build;
    static int port, lostAfter = 60;
    static final String BOOT = hex(8);
    static final ExecutorService work = Executors.newSingleThreadExecutor();   // keeps slow verbs in order
    static final ExecutorService power = Executors.newSingleThreadExecutor();  // reads the battery, beside them
    static final Object pause = new Object();
    static volatile Socket control;
    static volatile OutputStream controlOut;
    static volatile long lastHeard;
    static volatile boolean retryNow, silenceSent;
    static volatile int wakes;                   // a wake since the screen ended: do not put the phone to sleep
    static SSLSocketFactory tls;
    static Transfers files;
    static Links links;

    static final Set<String> CORE = new HashSet<>(Arrays.asList("hello", "ping", "wake", "sleep", "stop", "forget",
            "screen-start", "screen-stop", "open-window", "close-window", "nudge"));

    public static void main(String[] a) throws Exception {
        String dir = System.getenv("POCKETSIDE_DIR");
        if (dir == null || dir.isEmpty()) System.exit(2);
        DIR = new File(dir).getAbsoluteFile();
        if (a.length > 0 && a[0].equals("keys")) { keys(); System.exit(0); }
        if (a.length > 0 && a[0].equals("run")) run();
        System.exit(2);
    }

    // ---------- files

    static File file(String n) { return new File(DIR, n); }

    static void write(File f, byte[] b) throws IOException {
        File t = new File(f.getPath() + ".new");
        try (FileOutputStream o = new FileOutputStream(t)) {
            t.setReadable(false, false); t.setWritable(false, false);
            t.setReadable(true, true); t.setWritable(true, true);
            o.write(b);
        }
        if (!t.renameTo(f)) throw new IOException("rename " + f.getName());
    }

    static byte[] read(File f) throws IOException { return Files.readAllBytes(f.toPath()); }

    static synchronized void log(String s) {
        try {
            File f = file("bridge.log");
            if (f.length() > 100_000) f.renameTo(file("bridge.log.old"));
            try (FileWriter w = new FileWriter(f, true)) {
                w.write(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.ROOT).format(new Date()) + " " + s + "\n");
            }
        } catch (IOException ignored) { }
    }

    static String hex(int n) {
        byte[] b = new byte[n];
        new SecureRandom().nextBytes(b);
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format("%02x", x & 255));
        return s.toString();
    }

    // ---------- this phone's key. It is made here and never leaves.

    static void keys() throws Exception {
        if (!file("bridge.key").exists() || !file("bridge.crt").exists()) {
            KeyPairGenerator g = KeyPairGenerator.getInstance("EC");
            g.initialize(new ECGenParameterSpec("secp256r1"));
            KeyPair k = g.generateKeyPair();
            byte[] crt = selfSigned(k, "pocketside-bridge");
            write(file("bridge.key"), k.getPrivate().getEncoded());
            write(file("bridge.crt"), ("-----BEGIN CERTIFICATE-----\n"
                    + Base64.getMimeEncoder(64, new byte[]{'\n'}).encodeToString(crt)
                    + "\n-----END CERTIFICATE-----\n").getBytes(StandardCharsets.US_ASCII));
        }
        System.out.print(new String(read(file("bridge.crt")), StandardCharsets.US_ASCII));
        System.out.flush();
    }

    // Android has no public way to make a certificate, so the few DER pieces are written here.
    static byte[] der(int tag, byte[]... parts) throws IOException {
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        for (byte[] p : parts) body.write(p);
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        int n = body.size();
        o.write(tag);
        if (n < 128) o.write(n);
        else if (n < 256) { o.write(0x81); o.write(n); }
        else { o.write(0x82); o.write(n >> 8); o.write(n); }
        body.writeTo(o);
        return o.toByteArray();
    }

    static byte[] selfSigned(KeyPair k, String cn) throws Exception {
        byte[] alg = der(0x30, der(6, new byte[]{42, (byte) 134, 72, (byte) 206, 61, 4, 3, 2}));   // ecdsa-with-SHA256
        byte[] name = der(0x30, der(0x31, der(0x30, der(6, new byte[]{85, 4, 3}), der(12, cn.getBytes()))));
        SimpleDateFormat d = new SimpleDateFormat("yyMMddHHmmss'Z'", Locale.ROOT);
        d.setTimeZone(TimeZone.getTimeZone("UTC"));
        long now = System.currentTimeMillis(), day = 86_400_000L;
        byte[] valid = der(0x30, der(0x17, d.format(new Date(now - day)).getBytes()),
                der(0x17, d.format(new Date(now + 3650 * day)).getBytes()));
        byte[] tbs = der(0x30, der(0xA0, der(2, new byte[]{2})), der(2, new BigInteger(63, new SecureRandom()).toByteArray()),
                alg, name, valid, name, k.getPublic().getEncoded());
        Signature s = Signature.getInstance("SHA256withECDSA");
        s.initSign(k.getPrivate());
        s.update(tbs);
        return der(0x30, tbs, alg, der(3, new byte[]{0}, s.sign()));
    }

    static java.security.cert.Certificate certificate(String n) throws Exception {
        try (InputStream i = new FileInputStream(file(n))) {
            return CertificateFactory.getInstance("X.509").generateCertificate(i);
        }
    }

    /** TLS 1.3 with our key, accepting exactly the computer's certificate and no other. */
    static SSLSocketFactory factory() throws Exception {
        final byte[] pinned = certificate("computer.crt").getEncoded();
        PrivateKey key = KeyFactory.getInstance("EC").generatePrivate(new PKCS8EncodedKeySpec(read(file("bridge.key"))));
        KeyStore ks = KeyStore.getInstance("PKCS12");
        ks.load(null, null);
        ks.setKeyEntry("bridge", key, new char[0], new java.security.cert.Certificate[]{certificate("bridge.crt")});
        KeyManagerFactory km = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        km.init(ks, new char[0]);
        X509TrustManager only = new X509TrustManager() {
            public void checkClientTrusted(X509Certificate[] c, String t) throws CertificateException { throw new CertificateException(); }
            public void checkServerTrusted(X509Certificate[] c, String t) throws CertificateException {
                if (c.length == 0 || !Arrays.equals(c[0].getEncoded(), pinned)) throw new CertificateException("not the computer");
            }
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        };
        SSLContext x = SSLContext.getInstance("TLSv1.3");
        x.init(km.getKeyManagers(), new TrustManager[]{only}, null);
        return x.getSocketFactory();
    }

    /** The socket to the computer, with its first line sent. Any failure closes what was opened, and rethrows. */
    static SSLSocket dial(JSONObject first) throws IOException {
        Socket plain = new Socket();
        SSLSocket s = null;
        boolean done = false;
        try {
            plain.connect(new InetSocketAddress(host, port), 5000);
            plain.setTcpNoDelay(true);
            plain.setSoTimeout(5000);
            s = (SSLSocket) tls.createSocket(plain, host, port, true);
            s.setEnabledProtocols(new String[]{"TLSv1.3"});
            s.startHandshake();
            s.getOutputStream().write((first + "\n").getBytes(StandardCharsets.UTF_8));
            s.getOutputStream().flush();
            s.setSoTimeout(0);
            done = true;
            return s;
        } finally {
            if (!done) {
                if (s != null) try { s.close(); } catch (IOException ignored) { }
                try { plain.close(); } catch (IOException ignored) { }
            }
        }
    }

    static JSONObject obj(Object... kv) { return with(new JSONObject(), kv); }

    /** Adds the key-value pairs to o; a key is always text and a value never NaN, so nothing is thrown. */
    static JSONObject with(JSONObject o, Object... kv) {
        try { for (int i = 0; i + 1 < kv.length; i += 2) o.put((String) kv[i], kv[i + 1]); }
        catch (JSONException e) { throw new IllegalStateException(e); }
        return o;
    }

    // ---------- serving

    static void run() throws Exception {
        Properties c = new Properties();
        try (InputStream i = new FileInputStream(file("config"))) { c.load(i); }
        host = c.getProperty("host");
        port = Integer.parseInt(c.getProperty("port"));
        lostAfter = Math.max(10, Integer.parseInt(c.getProperty("lost", "60")));
        build = c.getProperty("build", "");
        single();
        tls = factory();
        loadSeen();
        log("started, build " + build);
        try {                                      // whatever happens here, the screen must still work
            files = new Transfers(new AndroidDevice(), DIR);
            files.cleanup();                       // what broken transfers left the last time
        } catch (Throwable e) {
            log("files are off: " + e.getClass().getSimpleName());
        }
        links = new Links(new AndroidDevice());
        try { LockState.listen(); }
        catch (Throwable e) { log("lock listener is off: " + e.getClass().getSimpleName()); }
        new Thread(Bridge::watch).start();
        int n = 0;
        while (true) {
            boolean served = false;
            try (SSLSocket s = dial(obj("v", 1, "proto", PROTO, "version", Version.NAME, "who", "bridge",
                    "stream", "control", "boot", BOOT))) {
                control = s;
                controlOut = s.getOutputStream();
                writeFailed = false;
                lastHeard = SystemClock.elapsedRealtime();
                silenceSent = false;
                Options.linked();
                s.setSoTimeout(SILENT_MS);
                InputStream in = new BufferedInputStream(s.getInputStream());
                String line;
                while ((line = line(in)) != null) {
                    lastHeard = SystemClock.elapsedRealtime();
                    served = true;
                    handle(line);
                }
                log("link closed by the computer");
            } catch (Exception e) {
                if (control != null) log("link lost: " + e.getClass().getSimpleName());
            }
            control = null;
            controlOut = null;
            LockState.lost();
            Options.lost();                        // at once: nobody here sees what they show
            Options.close();
            Window.run(Window::close);             // the click that wanted it cannot end it now
            if (served) n = 0;
            synchronized (pause) {
                if (!retryNow) pause.wait(Math.max(200, WAIT[n] * 1000L));
                if (retryNow) n = 0; else n = Math.min(n + 1, WAIT.length - 1);
                retryNow = false;
            }
        }
    }

    /** One instance. The newest one writes its number; an older one sees that and leaves. */
    static FileLock held;
    static void single() throws Exception {
        String me = String.valueOf(android.os.Process.myPid()), old = "";
        try { old = new String(read(file("pid"))).trim(); } catch (IOException ignored) { }
        write(file("pid"), me.getBytes());
        RandomAccessFile f = new RandomAccessFile(file("lock"), "rw");
        for (int i = 0; i < 160 && (held = f.getChannel().tryLock()) == null; i++) {
            if (i == 100 && old.matches("[0-9]+") && cmdline(old).contains("pocketside-bridge"))
                android.os.Process.killProcess(Integer.parseInt(old));      // it did not leave by itself
            Thread.sleep(100);
        }
        if (held == null) System.exit(1);
    }

    static String cmdline(String pid) {
        try { return new String(read(new File("/proc/" + pid + "/cmdline"))).replace('\0', ' '); }
        catch (IOException e) { return ""; }
    }

    static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int x; (x = in.read()) >= 0; ) {
            if (x == '\n') return b.toString("UTF-8");
            if (b.size() >= LINE_MAX) throw new IOException("line too long");
            b.write(x);
        }
        return null;
    }

    /** When the write now standing on the link began, in the clock that sleeps; 0: no write stands. */
    static volatile long writeSince;
    static volatile int writeBytes;                    // the size of the write that stands
    static final long WRITE_STALL_MS = 10_000;

    /** How long a write of this many bytes may stand: 10 s, and 1 s more for each 4 KB of the line. */
    static long stallMs(int bytes) { return WRITE_STALL_MS + bytes / 4096 * 1000L; }
    private static boolean writeFailed;                // logged once for each link

    /** The answers an option's turn gives: held until the turn has ended and its window is known, then sent in order. */
    private static final class Held {
        final String id;
        final List<JSONObject> lines = new ArrayList<>();
        boolean open = true;
        Held(String id) { this.id = id; }
    }
    private static final ThreadLocal<Held> holding = new ThreadLocal<>();     // on the options' thread only
    private static volatile Held turnHeld;                                    // so the answer clock can send it

    /** The start of an option's turn for this id, on the options' thread. */
    static void hold(String id) {
        Held h = new Held(id);
        holding.set(h);
        turnHeld = h;
    }

    /** The end of the turn: what it held goes out now, in order, and later lines of the turn go out at once. */
    static void release(String id) {
        flushHeld(id);
        Held h = holding.get();
        if (h != null && h.id.equals(id)) holding.remove();
        Held t = turnHeld;
        if (t != null && t.id.equals(id)) turnHeld = null;
    }

    /** Sends what the turn for this id holds, from any thread: the answer clock uses it for a take that never ends. */
    static void flushHeld(String id) {
        Held h = turnHeld;
        if (h == null || !h.id.equals(id)) return;
        List<JSONObject> out;
        synchronized (h) {
            h.open = false;
            out = new ArrayList<>(h.lines);
            h.lines.clear();
        }
        for (JSONObject o : out) sendNow(o);
    }

    static void send(JSONObject o) {
        Held h = holding.get();
        if (h != null) {
            synchronized (h) {
                if (h.open) { h.lines.add(o); return; }
            }
        }
        sendNow(o);
    }

    private static void sendNow(JSONObject o) {
        OutputStream out = controlOut;
        if (out == null) return;
        try {
            byte[] line = (o + "\n").getBytes(StandardCharsets.UTF_8);
            synchronized (out) {
                writeBytes = line.length;
                writeSince = SystemClock.elapsedRealtime();
                try { out.write(line); out.flush(); }
                finally { writeSince = 0; }
            }
        } catch (IOException e) {
            if (!writeFailed) { writeFailed = true; log("write failed: " + e.getClass().getSimpleName()); }
        }
    }

    /** The option takes under way, by id: an option answers one request once, whatever its take does. */
    private static final Map<String, Boolean> takeAnswered = new HashMap<>();

    /** An option's take for this id begins: it may answer this id once from now until its end. */
    static synchronized void beginTake(String id) { takeAnswered.put(id, false); }

    /** The end of an option take: a later answer is no longer the take's business. */
    static synchronized void endTake(String id) { takeAnswered.remove(id); }

    /** true when this answer may go out: a core or transfer reply always, an option take's first only. */
    private static synchronized boolean claim(String id) {
        if (!takeAnswered.containsKey(id)) return true;
        if (takeAnswered.get(id)) return false;
        takeAnswered.put(id, true);
        return true;
    }

    /** True when this option take has an answer already out. */
    static synchronized boolean answered(String id) { return Boolean.TRUE.equals(takeAnswered.get(id)); }

    /** Marks an option take that has run past its limit as answered; true when this call did it. */
    static synchronized boolean timeoutTake(String id, Future<?> f) {
        if (f.isDone()) return false;
        if (!takeAnswered.containsKey(id) || takeAnswered.get(id)) return false;
        takeAnswered.put(id, true);
        return true;
    }

    static void ok(String id, Object... kv) { ok(id, obj(kv)); }

    static void ok(String id, JSONObject fields) {
        try { fields.put("re", id).put("ok", true); } catch (JSONException ignored) { }
        if (claim(id)) send(fields);
    }

    static void no(String id, String why) {
        if (claim(id)) send(obj("re", id, "ok", false, "error", why));
    }

    static void reply(String id, boolean done) { if (done) ok(id); else no(id, "failed"); }

    // Ids of commands that change something are noted before acting, for 24 hours.
    static final LinkedHashMap<String, Long> seen = new LinkedHashMap<>();

    private static final Set<String> noticed = new HashSet<>();

    /** A fault the log should name, written once for each key: a fault that repeats each tick is not a flood. */
    static void once(String key, String text) {
        synchronized (noticed) { if (noticed.add(key)) log(text); }
    }
    static void loadSeen() {
        try {
            for (String l : new String(read(file("ids"))).split("\n")) {
                String[] p = l.split(" ");
                if (p.length == 2) seen.put(p[0], Long.parseLong(p[1]));
            }
        } catch (Exception e) {
            if (!(e instanceof java.nio.file.NoSuchFileException))      // a first start has no ids file yet
                once("seen", "answered ids not read: " + e.getClass().getSimpleName());
        }
    }

    static boolean firstTime(String id) throws IOException {
        long now = System.currentTimeMillis();
        seen.values().removeIf(t -> now - t > 86_400_000L);
        if (seen.containsKey(id)) return false;
        seen.put(id, now);
        for (Iterator<String> i = seen.keySet().iterator(); seen.size() > 500; ) { i.next(); i.remove(); }
        StringBuilder s = new StringBuilder();
        for (Map.Entry<String, Long> e : seen.entrySet()) s.append(e.getKey()).append(' ').append(e.getValue()).append('\n');
        write(file("ids"), s.toString().getBytes());
        return true;
    }

    static final Pattern ID = Pattern.compile("[0-9a-f]{8,32}");

    static void handle(String line) {
        final JSONObject m;
        final String id, verb;
        try {
            m = new JSONObject(line);
            if (!(m.opt("id") instanceof String) || !(m.opt("do") instanceof String)) return;
            id = m.getString("id");
            verb = m.getString("do");
        } catch (Exception | StackOverflowError e) { return; }     // deeply nested text overflows the parser
        if (!ID.matcher(id).matches()) return;
        if (Transfers.VERBS.contains(verb)) {                        // they check their own fields
            if (files == null) no(id, "failed"); else files.handle(verb, id, m);
            return;
        }
        if (Links.VERBS.contains(verb)) {                            // they check their own fields
            if (links == null) no(id, "failed"); else links.handle(verb, id, m);
            return;
        }
        if (!CORE.contains(verb)) {                                  // an option's verb, or none
            Options.take(id, verb, m);                               // on the options' thread: the link goes on meanwhile
            return;
        }
        for (Iterator<String> k = m.keys(); k.hasNext(); ) {       // a verb takes its own fields and no others
            String key = k.next();
            if (!key.equals("id") && !key.equals("do") && !allowed(verb, key)) { no(id, "bad_argument"); return; }
        }
        try {
            switch (verb) {
                case "ping":                  // answered at once, with the battery as last read
                    ok(id, Status.status());
                    Status.refresh();
                    break;
                case "hello": {               // the first answer carries a fresh reading and the options' answers
                    JSONArray wanted = m.has("options") ? m.optJSONArray("options") : new JSONArray();
                    if (wanted == null || wanted.length() > Options.MAX) { no(id, "bad_argument"); break; }
                    power.execute(() -> {
                        boolean sent = false;
                        try {
                            Status.battery();
                            JSONArray failed = Options.hello(wanted);
                            Options.greet();
                            ok(id, Status.hello(failed));
                            sent = true;
                            LockState.greet();
                        } catch (Throwable e) {        // the computer waits for this answer: it is never silence
                            log("hello failed: " + e.getClass().getSimpleName());
                            if (!sent) no(id, "failed");
                        }
                    });
                    break;
                }
                case "screen-start": {
                    List<String> args = Screen.checked(m.optJSONArray("args"));
                    List<String> tickets = tickets(m.optJSONArray("tickets"));
                    // two streams without sound, three with it: the sound is the third, and only then
                    if (args == null || tickets == null || tickets.size() != (args.contains("audio=false") ? 2 : 3)) {
                        no(id, "bad_argument"); break;
                    }
                    if (!firstTime(id)) { no(id, "repeat"); break; }
                    wakes++;
                    work.execute(() -> {                 // one server at a time
                        Options.settle();                // the phone's window comes after that ending
                        if (Options.up()) no(id, "failed"); else Screen.start(id, args, tickets);
                    });
                    break;
                }
                case "open-window": case "close-window": {
                    if (!firstTime(id)) { no(id, "repeat"); break; }
                    Window.run(() -> {
                        if (verb.equals("open-window")) reply(id, Window.open());
                        else { Window.close(); reply(id, !Window.drawing); }
                    });
                    break;
                }
                case "nudge":                 // the alerts app is missing: it dials now, not at the end of its wait
                    power.execute(() -> reply(id, call(NUDGE)));
                    break;
                case "screen-stop": case "wake": case "sleep": case "stop": case "forget": {
                    if (!firstTime(id)) { no(id, "repeat"); break; }
                    if (verb.equals("wake")) wakes++;
                    work.execute(() -> act(id, verb));
                    break;
                }
                default: no(id, "unknown_verb");
            }
        } catch (Exception e) {
            no(id, "failed");
        }
    }

    /** The one field a core verb takes beyond id and do. */
    private static boolean allowed(String verb, String key) {
        if (verb.equals("screen-start")) return key.equals("args") || key.equals("tickets");
        return verb.equals("hello") && key.equals("options");
    }

    // To our own alerts app and no other, at a receiver only the shell and the system may send to.
    static final String[] NUDGE =
            {"cmd", "activity", "broadcast", "-f", "0x10000000", "-n", "io.github.harbor_initiative.pocketside/.Setup", "-a", "io.github.harbor_initiative.pocketside.NUDGE"};

    static void act(String id, String verb) {
        switch (verb) {
            case "screen-stop":
                Options.close();
                Screen.stop(true, "asked");
                ok(id);
                break;
            case "wake":
                if (call("cmd", "input", "keyevent", "224")) { Options.woke(); ok(id); }
                else no(id, "failed");
                break;
            case "sleep":
                Options.slept();
                reply(id, call("cmd", "input", "keyevent", "223"));
                break;
            case "stop":
                Options.close();
                Screen.stopAndDarken("stop"); ok(id); log("stopped on request"); leave(); break;
            case "forget":
                Options.close();
                Screen.stopAndDarken("forget");
                if (files != null) files.cleanup();
                for (String n : new String[]{"bridge.key", "bridge.crt", "computer.crt", "config", "ids"}) file(n).delete();
                ok(id);
                log("keys erased");
                leave();
                break;
        }
    }

    /** Run a fixed program. The arguments are constants in this file. */
    static boolean call(String... c) {
        try {
            java.lang.Process p = new ProcessBuilder(c).redirectErrorStream(true)
                    .redirectOutput(new File("/dev/null")).start();
            if (p.waitFor(4, TimeUnit.SECONDS)) return p.exitValue() == 0;
            p.destroy();
        } catch (Exception ignored) { }
        return false;
    }

    /** The only way out. The alert permission goes back first; the options end on a thread of their own, for at most
        3 s, because one may be stuck; then the program ends in any case. */
    static void leave() {
        Window.leave();
        Thread ends = new Thread(Options::stopAll, "options-end");
        ends.setDaemon(true);
        ends.start();
        try { ends.join(3000); } catch (InterruptedException ignored) { }
        System.exit(0);
    }

    static List<String> tickets(JSONArray a) {
        if (a == null || a.length() < 1 || a.length() > 3) return null;
        List<String> out = new ArrayList<>();
        for (int i = 0; i < a.length(); i++) {
            Object t = a.opt(i);
            if (!(t instanceof String) || !((String) t).matches("[0-9a-f]{32}")) return null;
            out.add((String) t);
        }
        return out;
    }

    // ---------- watchdog

    static void watch() {
        String net = Status.addresses();
        for (int tick = 0; ; tick++) {
            SystemClock.sleep(Screen.running() || Options.up() || writeSince != 0 ? 2000 : 5000);   // seldom at rest, to leave the battery alone
            Options.poll();                    // asks each option's window on its own thread: this never waits for one
            try {
                if (!new String(read(file("pid"))).trim().equals(String.valueOf(android.os.Process.myPid()))) {
                    Options.close();
                    Screen.stopAndDarken("newer instance");
                    log("leaving for a newer instance");
                    leave();
                }
            } catch (IOException e) {          // the folder is gone: removed
                Options.close();
                Screen.stopAndDarken("removed");
                leave();
            }
            LockState.post();                  // a change that the listener did not bring
            // the computer pings every 2 s while the window is up: without it, nobody hears what is captured
            if (Screen.sound != null && SystemClock.elapsedRealtime() - lastHeard > SOUND_LOST_MS)
                Screen.hush("nothing from the computer");
            if (control != null && !silenceSent && silent() > SILENCE_MS) {
                silenceSent = true;
                Options.silent();
            }
            if (Screen.running() && SystemClock.elapsedRealtime() - lastHeard > lostAfter * 1000L) {
                log("watchdog: nothing from the computer for " + lostAfter + " s");
                Screen.stopAndDarken("watchdog");
                close();
            }
            if (Options.up() && SystemClock.elapsedRealtime() - lastHeard > lostAfter * 1000L) {
                log("watchdog: nothing from the computer for " + lostAfter + " s");
                Options.close();
                close();
            }
            long since = writeSince;
            if (since != 0 && SystemClock.elapsedRealtime() - since > stallMs(writeBytes)) {
                writeSince = 0;                // logged once: the closed link makes the blocked write throw
                log("write stalled for more than 10 s: the link is closed");
                close();
            }
            if (control == null || tick % 3 == 2) {   // without a link, look every time: a new network may be it
                String now = Status.addresses();
                if (!now.equals(net)) {        // network change: dial again at once
                    net = now;
                    log("network changed");
                    boolean shown = Screen.running() || Options.up() || Options.running();
                    synchronized (pause) { retryNow = control == null || !shown; pause.notifyAll(); }
                    if (!shown) close();
                }
            }
        }
    }

    /** Since when nothing was heard of the computer, in milliseconds of the clock that goes on asleep; before the
        first link: since this program started. A dead link counts at once, not only when it is found out. */
    private static final long BEGAN = SystemClock.elapsedRealtime();
    static long silent() { return SystemClock.elapsedRealtime() - Math.max(BEGAN, lastHeard); }

    static void close() {
        Socket s = control;
        if (s != null) new Thread(() -> { try { s.close(); } catch (IOException ignored) { } }).start();
    }
}
