// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.os.SystemClock;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.time.DateTimeException;
import java.time.LocalDateTime;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import org.json.*;

/**
 * The verbs add and add-undo. The work is done by Adds, a program started for one action and killed after 7 s;
 * here every field is checked first, one action runs at a time, and each answer is kept for a minute, so that a
 * repeated request never makes a second thing.
 *
 * The apps' ids stay here: the computer gets a random handle for the few newest, good for a minute and for
 * this run. A log line says only the kind and the result, never a word of the order.
 *
 * Where nobody knows whether the thing was made (killed, died, no answer from the app), an add is not answered
 * at all: the computer then says "No answer. Look on your phone before you add it again.", which is true,
 * and "Your phone didn't take it." might not be.
 */
final class Adding {
    static List<String> program = Arrays.asList("app_process", "/", "Adds");      // replaced by the tests
    static long limitMs = 7000, keepMs = 60_000;                                  // keepMs: answers and handles
    static final int HELLO_MS = 3500, MOST_HANDLES = 5, MOST_ANSWERS = 100, OUT_MAX = 65536;
    static final int TITLE_MAX = 200, TEXT_MAX = 4000, ID_MAX = 200;
    static final Pattern HANDLE = Pattern.compile("[0-9a-f]{16}");

    static final Map<String, Set<String>> KEYS = new HashMap<>();
    static {
        KEYS.put("timer", names("kind", "title", "seconds"));
        KEYS.put("alarm", names("kind", "title", "start"));
        KEYS.put("reminder", names("kind", "title", "start", "allDay"));
        KEYS.put("event", names("kind", "title", "start", "end", "allDay"));
        KEYS.put("note", names("kind", "title", "text"));
    }
    static final Set<String> WHEN = names("year", "month", "day", "hour", "minute");

    private static Set<String> names(String... n) { return new HashSet<>(Arrays.asList(n)); }

    /** The message's own words only: id, do and the named fields; any other field is refused. */
    static boolean only(JSONObject m, String... fields) {
        Set<String> ok = new HashSet<>(Arrays.asList(fields));
        ok.add("id");
        ok.add("do");
        for (Iterator<String> k = m.keys(); k.hasNext(); ) if (!ok.contains(k.next())) return false;
        return true;
    }

    /** What was, or is still to be, answered to one request. */
    private static final class Answer {
        boolean done, silent;              // silent: the outcome is not known, nothing is said
        String error, handle;              // error null: ok
        long at;
        final boolean handled;             // an "add": its ok carries "handle"
        Answer(boolean handled) { this.handled = handled; }
    }

    private static final class Made {
        final String kind, id;
        final long at = SystemClock.elapsedRealtime();
        Made(String kind, String id) { this.kind = kind; this.id = id; }
    }

    private final ExecutorService one = Executors.newSingleThreadExecutor();       // one program at a time
    private final LinkedHashMap<String, Answer> answers = new LinkedHashMap<>();   // by request id
    private final LinkedHashMap<String, Made> handles = new LinkedHashMap<>();
    private boolean busy;
    /** The phone is kept awake while its program runs: at most limitMs and a second. The tests put one that counts. */
    static java.util.function.Supplier<Awake> awake = Awake.Power::new;
    static final String WAKE_TAG = "pocketside:add";
    private volatile boolean able;
    private Future<?> checking;

    public Adding() { check(); }

    // ---------- can the program be started?

    private synchronized Future<?> check() {
        if (!able && (checking == null || checking.isDone())) checking = one.submit(() -> {
            JSONObject r = run(Bridge.obj("do", "check"));
            able = r != null && r.opt("ok") == Boolean.TRUE;
            if (!able) Bridge.log("add off");
        });
        return checking;
    }

    public boolean ready() { return able; }

    /** A new link: ask once more if it failed, and wait for a check on its way. The computer reads "can" from
     *  this first answer only, and gives it 5 s. */
    public void greet() {
        Future<?> f = check();
        if (able || f == null) return;
        try { f.get(HELLO_MS, TimeUnit.MILLISECONDS); }
        catch (Exception ignored) { }          // slower than that: no "add" until the next link
    }

    /** Ends the helper: no more answers or handles, and its one thread stops. */
    public synchronized void stop() {
        able = false;
        busy = false;
        answers.clear();
        handles.clear();
        if (checking != null) {
            checking.cancel(true);
            checking = null;
        }
        one.shutdownNow();
    }

    // ---------- the requests

    /** Called in turn on the control thread. Checks here; the program is started on our own thread. */
    public synchronized void handle(String verb, String id, JSONObject m) {
        try {
            expire();
            Answer a = answers.get(id);
            if (a != null) { say(id, a); return; }         // still running: it is answered when it ends
            if (verb.equals("add")) add(id, m);
            else undo(id, m);
        } catch (Exception e) {
            Bridge.log("add failed");
            Bridge.no(id, "failed");
        }
    }

    private void add(String id, JSONObject m) throws Exception {
        if (!only(m, "order") || !order(m.opt("order"))) { Bridge.no(id, "bad_argument"); return; }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Answer a = keep(id, new Answer(true));
        if (busy) { end(id, a, "busy"); return; }
        busy = true;
        JSONObject order = m.optJSONObject("order");
        String kind = order.getString("kind");
        JSONObject ask = Bridge.obj("do", "add", "order", order);
        one.execute(() -> {
            String made = null, result = "unsure";
            try {
                JSONObject r = run(ask);
                if (r != null && r.opt("ok") == Boolean.TRUE) {
                    result = "ok";
                    Object i = r.opt("id");
                    if (i instanceof String && printable((String) i)) made = (String) i;
                } else if (r != null) {
                    String e = String.valueOf(r.opt("error"));
                    result = e.equals("exists") || e.equals("missing") || e.equals("locked") ? e
                            : e.equals("unsure") ? "unsure" : "failed";
                }
            } catch (Throwable e) {
                Bridge.log("add failed");
            }
            Bridge.log("add " + kind + " " + (result.equals("unsure") ? "no_answer" : result));
            synchronized (this) {
                busy = false;
                if (made != null && !kind.equals("event") && !kind.equals("note")) a.handle = note(kind, made);
                if (result.equals("unsure")) { a.silent = true; a.done = true; a.at = SystemClock.elapsedRealtime(); }
                else end(id, a, result.equals("ok") ? null : result);
            }
        });
    }

    private void undo(String id, JSONObject m) throws Exception {
        Object h = m.opt("handle");
        if (!only(m, "handle") || !(h instanceof String) || !HANDLE.matcher((String) h).matches()) {
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Answer a = keep(id, new Answer(false));
        Made made = handles.get(h);
        if (made == null) { end(id, a, "gone"); return; }
        if (busy) { end(id, a, "failed"); return; }        // the handle stays: it can be asked again
        busy = true;
        JSONObject ask = Bridge.obj("do", "delete", "kind", made.kind, "id", made.id);
        one.execute(() -> {
            String result = "failed";
            try {
                JSONObject r = run(ask);
                if (r != null && r.opt("ok") == Boolean.TRUE) result = "ok";
                else if (r != null && ("gone".equals(r.opt("error")) || "locked".equals(r.opt("error"))))
                    result = (String) r.opt("error");
            } catch (Throwable e) {
                Bridge.log("add failed");
            }
            Bridge.log("add-undo " + made.kind + " " + result);
            synchronized (this) {
                busy = false;
                if (result.equals("ok") || result.equals("gone")) handles.remove(h);
                end(id, a, result.equals("ok") ? null : result);
            }
        });
    }

    // ---------- answers and handles. Callers hold the lock.

    private Answer keep(String id, Answer a) {
        for (Iterator<Answer> i = answers.values().iterator(); answers.size() >= MOST_ANSWERS && i.hasNext(); )
            if (i.next().done) i.remove();          // the id stays noted by firstTime: it can only get "repeat"
        answers.put(id, a);
        return a;
    }

    private void end(String id, Answer a, String error) {
        a.error = error;
        a.done = true;
        a.at = SystemClock.elapsedRealtime();
        say(id, a);
    }

    private void say(String id, Answer a) {
        if (!a.done || a.silent) return;
        if (a.error != null) Bridge.no(id, a.error);
        else if (a.handled) Bridge.ok(id, "handle", a.handle == null ? JSONObject.NULL : a.handle);
        else Bridge.ok(id);
    }

    private String note(String kind, String appId) {
        String handle = Bridge.hex(8);
        handles.put(handle, new Made(kind, appId));
        for (Iterator<String> i = handles.keySet().iterator(); handles.size() > MOST_HANDLES; ) { i.next(); i.remove(); }
        return handle;
    }

    private void expire() {
        long now = SystemClock.elapsedRealtime();
        answers.values().removeIf(a -> a.done && now - a.at > keepMs);
        handles.values().removeIf(h -> now - h.at > keepMs);
    }

    // ---------- every field again

    static boolean order(Object o) {
        if (!(o instanceof JSONObject)) return false;
        JSONObject x = (JSONObject) o;
        Object k = x.opt("kind");
        if (!(k instanceof String) || !keys(x).equals(KEYS.get(k))) return false;
        String kind = (String) k;
        boolean named = !kind.equals("timer") && !kind.equals("alarm");
        if (!words(x.opt("title"), TITLE_MAX, false) || named && blank((String) x.opt("title"))) return false;
        if (kind.equals("timer")) {
            Long s = whole(x.opt("seconds"));
            return s != null && s >= 1 && s <= 86400;
        }
        if (kind.equals("note")) return words(x.opt("text"), TEXT_MAX, true) && !blank((String) x.opt("text"));
        if (kind.equals("reminder") && x.opt("start") == JSONObject.NULL) return Boolean.FALSE.equals(x.opt("allDay"));
        LocalDateTime start = moment(x.opt("start"));
        if (start == null) return false;
        if (kind.equals("alarm")) return true;
        Object all = x.opt("allDay");
        if (!(all instanceof Boolean)) return false;
        boolean days = (Boolean) all;
        if (days && !midnight(start)) return false;
        if (kind.equals("reminder")) return true;
        LocalDateTime end = moment(x.opt("end"));
        if (end == null || end.isAfter(start.plusDays(366))) return false;
        return days ? !end.isBefore(start) && midnight(end) : end.isAfter(start);
    }

    private static Set<String> keys(JSONObject o) {
        Set<String> out = new HashSet<>();
        for (Iterator<String> i = o.keys(); i.hasNext(); ) out.add(i.next());
        return out;
    }

    /** A whole number as written, not text and not a fraction. */
    private static Long whole(Object o) {
        return o instanceof Integer || o instanceof Long ? ((Number) o).longValue() : null;
    }

    /** {year, month, day, hour, minute} as a real moment, or null. */
    static LocalDateTime moment(Object o) {
        if (!(o instanceof JSONObject) || !keys((JSONObject) o).equals(WHEN)) return null;
        String[] parts = {"year", "month", "day", "hour", "minute"};
        int[] v = new int[5];
        for (int i = 0; i < 5; i++) {
            Long n = whole(((JSONObject) o).opt(parts[i]));
            if (n == null || n < 0 || n > 9999) return null;
            v[i] = n.intValue();
        }
        if (v[0] < 2000 || v[0] > 2099) return null;
        try { return LocalDateTime.of(v[0], v[1], v[2], v[3], v[4]); }
        catch (DateTimeException e) { return null; }
    }

    private static boolean midnight(LocalDateTime t) { return t.getHour() == 0 && t.getMinute() == 0; }

    static boolean blank(String s) {          // a search word that is only spaces is refused too
        return s.codePoints().allMatch(c -> Character.isWhitespace(c) || Character.isSpaceChar(c));
    }

    /** Text as the user may have typed it, counted in UTF-8 bytes: no control characters (a note's text may
     *  have new lines), none that turn the writing direction by force, no half characters. As add.py has it. */
    static boolean words(Object o, int most, boolean lines) {
        if (!(o instanceof String)) return false;
        String s = (String) o;
        return s.getBytes(StandardCharsets.UTF_8).length <= most && s.codePoints().noneMatch(c ->
                c < 32 && !(lines && c == '\n') || c >= 127 && c < 160 || c == 0x2028 || c == 0x2029
                        || c >= 0x202A && c <= 0x202E || c >= 0x2066 && c <= 0x2069 || c >= 0xD800 && c <= 0xDFFF);
    }

    /** An app's id: 1 to 200 characters that can all be seen. */
    static boolean printable(String s) {
        if (s.isEmpty() || s.codePointCount(0, s.length()) > ID_MAX) return false;
        return s.codePoints().allMatch(c -> {
            int t = Character.getType(c);
            return t != Character.CONTROL && t != Character.FORMAT && t != Character.SURROGATE && t != Character.PRIVATE_USE
                    && t != Character.UNASSIGNED && t != Character.LINE_SEPARATOR && t != Character.PARAGRAPH_SEPARATOR;
        });
    }

    // ---------- the program

    /**
     * Starts it, writes the one line to its input, reads its one line, and kills it after the limit. Nothing of
     * the order is in its arguments; what it writes beside its answer goes nowhere. Returns the answer,
     * {"error":"failed"} when it never started, or null when nobody knows what it did.
     */
    static JSONObject run(JSONObject ask) {
        Awake held = awake.get();
        try { if (!held.acquire(WAKE_TAG)) held = null; }
        catch (Throwable e) { held = null; Bridge.log("add no wake lock"); }
        try { return start(ask); }
        finally {
            try { if (held != null) held.release(); }
            catch (Throwable e) { Bridge.log("add wake lock not released"); }
        }
    }

    private static JSONObject start(JSONObject ask) {
        java.lang.Process p;
        try {
            ProcessBuilder b = new ProcessBuilder(program).redirectError(new File("/dev/null"));
            b.environment().put("CLASSPATH", System.getProperty("java.class.path"));       // our own dex
            p = b.start();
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
            try (OutputStream in = p.getOutputStream()) { in.write((ask + "\n").getBytes(StandardCharsets.UTF_8)); }
            catch (IOException ignored) { }              // it has gone: what it said, if anything, is read below
            if (!p.waitFor(limitMs, TimeUnit.MILLISECONDS)) p.destroyForcibly();
            reader.join(1000);
        } catch (InterruptedException e) {
            p.destroyForcibly();
            Thread.currentThread().interrupt();
            return null;
        }
        if (reader.isAlive()) return null;
        if (over[0]) return Bridge.obj("error", "failed");
        try {                                            // the last whole line: a cut one is not an answer
            String all = new String(out.toByteArray(), StandardCharsets.UTF_8);
            if (all.trim().isEmpty()) return null;
            int end = all.lastIndexOf('\n');
            if (end < 1) return Bridge.obj("error", "failed");
            JSONObject r = new JSONObject(all.substring(all.lastIndexOf('\n', end - 1) + 1, end));
            return r.opt("ok") == Boolean.TRUE || r.opt("error") instanceof String ? r : Bridge.obj("error", "failed");
        } catch (JSONException | StackOverflowError e) {
            return Bridge.obj("error", "failed");
        }
    }
}

/** The option the bridge loads: one Adding, its can word, and its two verbs. */
final class Option_add implements Option {
    private Adding add;
    private JSONArray mine;

    @Override
    public synchronized void start(JSONArray can) throws Exception {
        Adding a = new Adding();
        add = a;
        mine = can;
        a.greet();
        syncCan();
    }

    private synchronized void syncCan() {
        if (add == null || mine == null || !add.ready()) return;
        for (int i = 0; i < mine.length(); i++) if ("add".equals(mine.opt(i))) return;
        mine.put("add");
    }

    @Override
    public boolean take(String id, String verb, JSONObject m) {
        Adding a;
        synchronized (this) { a = add; }
        if (a == null || !(verb.equals("add") || verb.equals("add-undo"))) return false;
        a.handle(verb, id, m);
        return true;
    }

    @Override
    public void greet() {
        Adding a;
        synchronized (this) { a = add; }
        if (a == null) return;
        a.greet();
        syncCan();
    }

    @Override
    public synchronized void stop() {
        Adding a = add;
        add = null;
        mine = null;
        if (a != null) a.stop();
        Adding.program = Arrays.asList("app_process", "/", "Adds");
        Adding.limitMs = 7000;
        Adding.keepMs = 60_000;
        Adding.awake = Awake.Power::new;
    }
}
