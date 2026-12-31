// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.io.*;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Pattern;
import org.json.*;

/**
 * The find verb: the Gallery searches its pictures for one word and the pictures' numbers are looked up in the
 * picture list. The word goes only on the program's standard input, never in an argument, log, file or error.
 * One search runs at a time; a program is killed after 7 s and its output is capped; the last whole JSON line is
 * the answer. Before the program, after it and before the first preview line the phone's lock is asked; while it
 * is locked the answer is `locked` and no picture goes out.
 */
final class Search {
    static List<String> program = Arrays.asList("app_process", "/", "SearchApp");
    static long limitMs = 7000, checkWaitMs = 3500;
    static java.util.function.Supplier<Awake> awake = Awake.Power::new;
    static final String WAKE_TAG = "pocketside:search";
    static final int HELLO_MS = 3500, OUT_MAX = 65536, WORD_MAX = 60, MAX_ITEMS = 24, MAX_PICTURES = 60;
    static final Pattern TICKET = Pattern.compile("[0-9a-f]{32}");
    static final long MAX_ID = 999_999_999_999_999_999L;

    /** A picture the phone found: its item id ("img:N"), name and date added. */
    static final class Item {
        String id, name;
        long when;
        Item(String id, String name, long when) { this.id = id; this.name = name; this.when = when; }
    }

    /** What only the phone can do; the tests put their own in its place. */
    interface Device {
        boolean locked();                        // unknown counts as locked
        List<Item> found(List<Long> ids) throws Exception;   // the pictures among ids that the rules let through
        byte[] preview(Item it);                 // small JPEG, or null
    }

    private final Device dev = new SearchDevice();
    private final ExecutorService one = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "search");
        t.setDaemon(true);
        return t;
    });
    private final AtomicBoolean busy = new AtomicBoolean();
    private final Map<String, Boolean> seen = Collections.synchronizedMap(new LinkedHashMap<String, Boolean>() {
        protected boolean removeEldestEntry(Map.Entry<String, Boolean> e) { return size() > 200; }
    });
    private JSONArray mine;                      // the can array of this loaded option
    private volatile boolean able;
    private volatile boolean stopped;
    static volatile Process active;
    private Future<?> checking;

    Search() { check(); }

    // ---------- can it search?

    private synchronized Future<?> check() {
        if (!able && (checking == null || checking.isDone()) && !stopped) checking = one.submit(() -> {
            JSONObject r = run(Bridge.obj("do", "check"));
            able = r != null && r.opt("ok") == Boolean.TRUE;
            if (!able) Bridge.log("search is off: its program did not answer");
        });
        return checking;
    }

    private synchronized void addCan() {
        JSONArray can = mine;
        if (can == null || !able) return;
        for (int i = 0; i < can.length(); i++) if ("search".equals(can.opt(i))) return;
        can.put("search");
    }

    void start(JSONArray can) throws Exception {
        mine = can;
        Future<?> f = check();
        if (!able && f != null) {
            try { f.get(checkWaitMs, TimeUnit.MILLISECONDS); }
            catch (Exception ignored) { }
        }
        addCan();
    }

    void greet() {
        Future<?> f = check();
        if (!able && f != null) {
            try { f.get(HELLO_MS, TimeUnit.MILLISECONDS); }
            catch (Exception ignored) { }
        }
        addCan();
    }

    // ---------- requests

    boolean take(String id, String verb, JSONObject m) throws Exception {
        if (!"find".equals(verb)) return false;
        if (!only(m, "word", "max", "ticket")) { Bridge.no(id, "bad_argument"); return true; }
        String word = word(m.opt("word"));
        long max = whole(m.opt("max"));
        String ticket = ticket(m.opt("ticket"));
        if (word == null || max < 1 || max > MAX_ITEMS || ticket == null) {
            Bridge.no(id, "bad_argument");
            return true;
        }
        synchronized (seen) {
            if (seen.containsKey(id)) { Bridge.no(id, "repeat"); return true; }
            seen.put(id, Boolean.TRUE);
        }
        if (!busy.compareAndSet(false, true)) { Bridge.no(id, "busy"); return true; }
        try {
            one.execute(() -> find(id, word, (int) max, ticket));
        } catch (RejectedExecutionException e) {
            busy.set(false);
            Bridge.no(id, "busy");
        }
        return true;
    }

    private static boolean only(JSONObject m, String... fields) {
        Set<String> ok = new HashSet<>(Arrays.asList(fields));
        ok.add("id");
        ok.add("do");
        for (Iterator<String> k = m.keys(); k.hasNext(); ) if (!ok.contains(k.next())) return false;
        return true;
    }

    /** One line of 1 to 60 code points, trimmed, no control, direction or half character, not only spaces. */
    static String word(Object o) {
        if (!(o instanceof String)) return null;
        String s = (String) o;
        if (s.isEmpty() || !s.equals(s.trim()) || s.codePointCount(0, s.length()) > WORD_MAX) return null;
        if (s.codePoints().anyMatch(c -> c < 32 || c >= 127 && c < 160 || c == 0x2028 || c == 0x2029
                || c >= 0x202A && c <= 0x202E || c >= 0x2066 && c <= 0x2069 || c >= 0xD800 && c <= 0xDFFF))
            return null;
        return s.codePoints().allMatch(c -> Character.isWhitespace(c) || Character.isSpaceChar(c)) ? null : s;
    }

    private static long whole(Object o) {
        return o instanceof Integer || o instanceof Long ? ((Number) o).longValue() : -1;
    }

    private static String ticket(Object o) {
        return o instanceof String && TICKET.matcher((String) o).matches() ? (String) o : null;
    }

    /** The search's numbers: whole, 1 to 18 digits, each once, 60 at most. Anything else is no answer. */
    static List<Long> numbers(Object o) {
        if (!(o instanceof JSONArray)) return null;
        JSONArray a = (JSONArray) o;
        if (a.length() > MAX_PICTURES) return null;
        List<Long> out = new ArrayList<>();
        for (int i = 0; i < a.length(); i++) {
            Object v = a.opt(i);
            if (!(v instanceof Integer || v instanceof Long)) return null;
            long n = ((Number) v).longValue();
            if (n < 1 || n > MAX_ID || out.contains(n)) return null;
            out.add(n);
        }
        return out;
    }

    // ---------- the one search

    private void find(String id, String word, int max, String ticket) {
        long began = System.nanoTime();
        boolean answered = false;
        try {
            if (dev.locked()) { logLocked(); Bridge.no(id, "locked"); answered = true; return; }
            JSONObject r = run(Bridge.obj("do", "find", "word", word));
            String error = r == null ? "failed" : r.opt("ok") == Boolean.TRUE ? null : String.valueOf(r.opt("error"));
            List<Long> ids = error == null ? numbers(r.opt("ids")) : null;
            if (error == null && ids == null) error = "failed";
            if (dev.locked() || "locked".equals(error)) { logLocked(); Bridge.no(id, "locked"); answered = true; return; }
            if ("missing".equals(error)) { Bridge.log("find: missing"); Bridge.no(id, "missing"); answered = true; return; }
            if (error != null) { Bridge.log("find: failed"); Bridge.no(id, "failed"); answered = true; return; }
            List<Item> items = dev.found(ids);
            if (dev.locked()) { logLocked(); Bridge.no(id, "locked"); answered = true; return; }
            try (Stream s = new Stream(ticket)) {
                int n = 0;
                for (Item it : items) {
                    if (n >= max) break;
                    byte[] small = null;
                    try { small = dev.preview(it); } catch (Exception | OutOfMemoryError ignored) { }
                    if (small == null || small.length > Transfers.MAX_PREVIEW) small = new byte[0];
                    String name = it.name == null ? "" : it.name;
                    if (name.length() > 200) name = name.substring(0, 200);
                    s.line(Bridge.obj("id", it.id, "kind", "image", "name", name, "when", it.when, "thumb", small.length));
                    s.out.write(small);
                    s.out.flush();
                    s.moved();
                    n++;
                }
                JSONObject end = Bridge.obj("end", true, "total", items.size(), "more", r.opt("most") == Boolean.TRUE);
                s.line(end);
                s.finish();
                Bridge.log(String.format(Locale.ROOT, "find: %d of %d in %.1f s", n, items.size(),
                        (System.nanoTime() - began) / 1e9));
                Bridge.ok(id, "count", n, "total", items.size());
                answered = true;
            }
        } catch (IOException e) {
            Bridge.log("find: failed");
            if (!answered) Bridge.no(id, "failed");
            answered = true;
        } catch (Throwable e) {
            if (!answered) {
                Bridge.log("find: failed");
                Bridge.no(id, "failed");
            }
            answered = true;
        } finally {
            busy.set(false);
        }
    }

    private static void logLocked() { Bridge.log("find: locked"); }

    /** The answer line, and the data stream it arrives on. */
    private static final class Stream implements Closeable {
        final Socket s;
        final InputStream in;
        final OutputStream out;
        private final Timer timer = new Timer(true);
        private volatile long moved = System.nanoTime();

        Stream(String ticket) throws IOException {
            s = Bridge.dial(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "ticket", ticket));
            s.setSoTimeout(60_000);
            in = s.getInputStream();
            out = s.getOutputStream();
            timer.schedule(new TimerTask() {
                @Override public void run() {
                    if (System.nanoTime() - moved > 60_000L * 1_000_000L) try { close(); } catch (Exception ignored) { }
                }
            }, 5000, 5000);
        }

        void moved() { moved = System.nanoTime(); }

        void line(JSONObject o) throws IOException {
            out.write((o + "\n").getBytes(StandardCharsets.UTF_8));
        }

        void finish() throws IOException {
            out.flush();
            try {
                byte[] rest = new byte[64];
                while (in.read(rest) >= 0) moved();
            } catch (IOException ignored) { }
        }

        @Override public void close() {
            timer.cancel();
            try { s.close(); } catch (IOException ignored) { }
        }
    }

    // ---------- the program

    /**
     * Starts the program, writes one JSON line to its input, reads its last whole output line, and kills it after
     * the limit. Nothing of the word is in its arguments; its error stream goes nowhere.
     */
    static JSONObject run(JSONObject ask) {
        Awake held = awake.get();
        try { if (!held.acquire(WAKE_TAG)) held = null; }
        catch (Throwable e) { held = null; Bridge.log("search: no wake lock: " + e.getClass().getSimpleName()); }
        try { return start(ask); }
        finally {
            try { if (held != null) held.release(); }
            catch (Throwable e) { Bridge.log("search: wake lock not let go: " + e.getClass().getSimpleName()); }
        }
    }

    private static JSONObject start(JSONObject ask) {
        java.lang.Process p;
        try {
            ProcessBuilder b = new ProcessBuilder(program).redirectError(new File("/dev/null"));
            File dir = Bridge.DIR;
            String cp = new File(dir, "bridge.dex").getPath() + File.pathSeparator
                    + new File(dir, "option-search.dex").getPath();
            b.environment().put("CLASSPATH", cp);
            p = b.start();
            active = p;
        } catch (IOException e) {
            return Bridge.obj("error", "failed");
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        boolean[] over = {false};
        Thread reader = new Thread(() -> {
            byte[] buf = new byte[4096];
            try (InputStream in = p.getInputStream()) {
                for (int n; (n = in.read(buf)) >= 0; ) {
                    if (out.size() + n <= OUT_MAX) out.write(buf, 0, n);
                    else over[0] = true;
                }
            } catch (IOException ignored) { }
        });
        reader.setDaemon(true);
        reader.start();
        try {
            try (OutputStream in = p.getOutputStream()) {
                in.write((ask + "\n").getBytes(StandardCharsets.UTF_8));
            } catch (IOException ignored) { }
            if (!p.waitFor(limitMs, TimeUnit.MILLISECONDS)) p.destroyForcibly();
            reader.join(1000);
        } catch (InterruptedException e) {
            p.destroyForcibly();
            Thread.currentThread().interrupt();
            return null;
        } finally {
            if (active == p) active = null;
        }
        if (reader.isAlive() || over[0]) return null;
        try {
            String all = new String(out.toByteArray(), StandardCharsets.UTF_8);
            int end = all.lastIndexOf('\n');
            if (end < 1) return null;
            JSONObject r = new JSONObject(all.substring(all.lastIndexOf('\n', end - 1) + 1, end));
            return r.opt("ok") == Boolean.TRUE || r.opt("error") instanceof String ? r : null;
        } catch (JSONException | StackOverflowError e) {
            return null;
        }
    }

    void stop() {
        stopped = true;
        able = false;
        busy.set(false);
        Future<?> c = checking;
        if (c != null) c.cancel(true);
        Process p = active;
        if (p != null) p.destroyForcibly();
        one.shutdownNow();
    }
}

/** The option the bridge loads: the find verb, answered by Search; nothing of a search is kept by the bridge. */
final class Option_search implements Option {
    private Search search;

    @Override
    public synchronized void start(JSONArray can) throws Exception {
        Search s = new Search();
        search = s;
        s.start(can);
    }

    @Override
    public boolean take(String id, String verb, JSONObject m) throws Exception {
        Search s;
        synchronized (this) { s = search; }
        return s != null && s.take(id, verb, m);
    }

    @Override
    public void greet() {
        Search s;
        synchronized (this) { s = search; }
        if (s != null) s.greet();
    }

    @Override
    public synchronized void stop() {
        Search s = search;
        search = null;
        if (s != null) s.stop();
    }
}
