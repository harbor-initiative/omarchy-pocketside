// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.io.*;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import javax.net.ssl.SSLSocket;
import org.json.*;

/**
 * The testing kit on the phone. Bridge loads this by name. Three things: an app dropped on the phone's window is
 * installed from our own folder; the phone's look
 * (dark mode, big text) is changed and put back; the log of an app is read.
 *
 * What only the phone can do (an app's name, signer, the present user, the app in front, its launcher) is asked of
 * KitTool, a program of its own. Every other program started here is pm, cmd, settings, am or logcat, with a fixed list
 * of arguments and never a shell. Nothing slow runs on the control thread: each kind of work has its own single thread,
 * so an install never holds up a look, and a look never holds up a log.
 */
public final class Kit {
    static final String KIT_FOLDER = "kit";
    static final Set<String> VERBS = new HashSet<>(Arrays.asList("apk-info", "apk-install", "apk-keep", "apk-drop",
            "kit-open", "look", "look-set", "look-back", "applog-start", "applog-stop"));
    // Programs and times. The tests put stand-ins in their place.
    static List<String> TOOL = Arrays.asList("app_process", "/", "KitTool");
    static String BIN = "";                                      // pm, cmd, settings, am, logcat: through PATH
    static java.util.function.Supplier<Awake> awake = Awake.Power::new;
    static final String WAKE_TAG = "pocketside:kit";
    static long TOOL_MS = 10_000, PROG_MS = 4_000, INSTALL_MS = 180_000, KEEP_MS = 600_000;
    static long LOG_BURST_MS = 300, LOG_FIRST_MS = 3_000;
    static long CHECK_WAIT_MS = 3_500;
    static final int LOG_LINES = 200, LOG_QUEUE = 1 << 20, LINE_MAX = 8_192, ANSWERS_MAX = 100, OUT_MAX = 4_096;
    static final int LABEL_MAX = 200, VERSION_MAX = 60, TOOL_OUT_MAX = 65_536;
    static final Pattern FILE = Pattern.compile("[0-9a-f]{16}"), SHA = Pattern.compile("[0-9a-f]{64}"),
            PACKAGE = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+"), TICKET = Pattern.compile("[0-9a-f]{32}"),
            CODE = Pattern.compile("[A-Z][A-Z_]{0,59}"), COMPONENT = Pattern.compile("[A-Za-z][A-Za-z0-9_.]*/[A-Za-z0-9_.$]+");
    static final File DEV_NULL = new File("/dev/null");
    static final Pattern FONT = Pattern.compile("[0-9]{1,3}(\\.[0-9]{1,3})?"), TIME = Pattern.compile("[0-9]{1,15}");

    private final ExecutorService reads = lane("kit-reads"), installs = lane("kit-installs"),
            copies = lane("kit-copies"), looks = lane("kit-look"), opens = lane("kit-open");
    private final Object logLock = new Object();
    private final LinkedHashMap<String, Answer> answers = new LinkedHashMap<>();   // by request id, for a new link
    private final AtomicBooleanBox installing = new AtomicBooleanBox();
    private volatile String installingFile;           // the file the install that runs has
    private volatile boolean able;                    // "can" has kit
    private Future<?> checking;                       // under this
    private Run log;                                  // under logLock: the log that runs
    private int stops;                                // under logLock: applog-stop calls, so that a start that is still on its way is ended

    /** One answer kept for its id: msg is null while it is being made. */
    private static final class Answer {
        JSONObject msg;
        long at;
    }

    /** A flag that one thread takes and gives back. */
    private static final class AtomicBooleanBox {
        private boolean on;
        synchronized boolean take() { if (on) return false; on = true; return true; }
        synchronized void give() { on = false; }
    }

    public Kit() {
        File d = kitDir();
        if (!d.isDirectory() && !d.mkdirs()) throw new IllegalStateException("the kit's folder");
        try { Transfers.privately(d); } catch (IOException e) { throw new IllegalStateException("the kit's folder"); }
        String[] all = d.list();
        if (all != null) for (String n : all) {          // what broke off last time; the look is kept (it puts itself back)
            if (n.startsWith("logcat.")) stopOrphan(new File(d, n));
            if (!n.equals("look.json")) new File(d, n).delete();
        }
        Runtime.getRuntime().addShutdownHook(new Thread(this::atExit));   // the bridge leaves: no log program stays
        check();
        if (lookFile().exists()) looks.execute(Kit::restoreLook);   // at the start, before any look asked for
    }

    private static ExecutorService lane(String name) {
        ThreadPoolExecutor p = new ThreadPoolExecutor(1, 1, 30, TimeUnit.SECONDS, new LinkedBlockingQueue<>(), r -> {
            Thread t = new Thread(r, name);
            t.setDaemon(true);
            return t;
        });
        p.allowCoreThreadTimeOut(true);                  // no idle thread stays
        return p;
    }

    // ---------- "can" and a new link

    public boolean ready() { return able; }

    /** A new link: the program is asked again if it failed, and its answer waited for, at most 3.5 s, for "can". */
    public void greet() {
        Future<?> f = check();
        if (able || f == null) return;
        try { f.get(CHECK_WAIT_MS, TimeUnit.MILLISECONDS); }
        catch (Exception ignored) { }                    // slower than that: no "kit" until the next link
    }

    private synchronized Future<?> check() {
        if (!able && (checking == null || checking.isDone())) checking = reads.submit(() -> {
            JSONObject r = ask(Bridge.obj("do", "check"));
            able = r != null && r.optBoolean("ok");
            if (!able) Bridge.log("the kit is off: its program did not answer");
        });
        return checking;
    }

    // ---------- the requests

    /** Called in turn on the control thread: it checks here, and the slow part runs on a lane of its own. */
    public void handle(String verb, String id, JSONObject m) {
        try {
            switch (verb) {
                case "apk-info": info(id, m); break;
                case "apk-install": install(id, m); break;
                case "apk-keep": keep(id, m); break;
                case "apk-drop": drop(id, m); break;
                case "kit-open": open(id, m); break;
                case "look": look(id, m); break;
                case "look-set": lookSet(id, m); break;
                case "look-back": lookBack(id, m); break;
                case "applog-start": logStart(id, m); break;
                case "applog-stop": logStop(id, m); break;
                default: Bridge.no(id, "bad_argument");
            }
        } catch (Exception e) {                          // the class only: a message could quote a name
            Bridge.log("kit request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    /** The answer kept for an id: sent again when a new link asks with it. True when the id was answered or is being. */
    private synchronized boolean again(String id) {
        long now = System.currentTimeMillis();
        answers.values().removeIf(a -> a.msg != null && now - a.at > KEEP_MS);
        Answer a = answers.get(id);
        if (a == null) return false;
        if (a.msg != null) Bridge.send(a.msg);           // no link: dropped, and asked again later with the same id
        return true;
    }

    /** Starts an answer for an id that was checked as new. Its answer comes with finish, wherever it is. */
    private synchronized Answer begin(String id) {
        Answer a = new Answer();
        answers.put(id, a);
        for (Iterator<Answer> i = answers.values().iterator(); answers.size() > ANSWERS_MAX && i.hasNext(); )
            if (i.next().msg != null) i.remove();
        return a;
    }

    private void finish(Answer a, JSONObject msg) {
        synchronized (this) { a.msg = msg; a.at = System.currentTimeMillis(); }
        Bridge.send(msg);
    }

    /** {"re","ok"} with the error code when there is one, and the fields given after it. */
    private static JSONObject said(String id, String error, Object... kv) {
        JSONObject o = Bridge.obj(kv);
        try { o.put("re", id).put("ok", error == null); if (error != null) o.put("error", error); }
        catch (JSONException ignored) { }
        return o;
    }

    /** The same, with the fields of another message (null: none). */
    private static JSONObject said(String id, String error, JSONObject fields) {
        JSONObject o = said(id, error);
        if (fields != null) for (Iterator<String> i = fields.keys(); i.hasNext(); ) {
            String k = i.next();
            try { o.put(k, fields.opt(k)); } catch (JSONException ignored) { }
        }
        return o;
    }

    // ---------- apk-info

    private void info(String id, JSONObject m) {
        if (!Transfers.only(m, "file")) { Bridge.no(id, "bad_argument"); return; }
        String file = text(m.opt("file"));
        if (file == null || !FILE.matcher(file).matches()) { Bridge.no(id, "bad_argument"); return; }
        reads.execute(() -> {
            try {
                File f = kitFile(file);
                if (!f.isFile()) { Bridge.send(said(id, "gone")); return; }
                String sha;
                try (RandomAccessFile raf = new RandomAccessFile(f, "r")) { sha = digest(raf); }
                if (sha == null) { Bridge.send(said(id, "failed")); return; }
                JSONObject q = ask(Bridge.obj("do", "file", "path", f.getPath()));
                if (q == null) { Bridge.send(said(id, "failed")); return; }
                if (!q.optBoolean("ok")) { Bridge.send(said(id, "broken".equals(q.optString("error")) ? "broken" : "failed")); return; }
                JSONObject have = null;
                if (q.opt("have") instanceof JSONObject) have = (JSONObject) q.opt("have");
                Object pkg = q.opt("package"), signer = q.opt("signer"), code = q.opt("code");
                if (!(pkg instanceof String) || !((String) pkg).matches(PACKAGE.pattern()) || !(signer instanceof String)
                        || !((String) signer).matches("[0-9a-f]{64}") || !(code instanceof Number)
                        || !(q.opt("test") instanceof Boolean) || !(q.opt("debug") instanceof Boolean)) {
                    Bridge.send(said(id, "failed"));
                    return;
                }
                Bridge.send(said(id, null, "package", pkg, "label", clean(q.optString("label"), LABEL_MAX),
                        "version", clean(q.optString("version"), VERSION_MAX), "code", ((Number) code).longValue(),
                        "signer", signer, "test", q.opt("test"), "debug", q.opt("debug"), "sha", sha,
                        "have", have == null ? JSONObject.NULL : Bridge.obj("code", have.opt("code"), "signer", have.opt("signer"))));
            } catch (Exception e) {
                Bridge.log("apk info failed: " + e.getClass().getSimpleName());
                Bridge.send(said(id, "failed"));
            }
        });
    }

    // ---------- apk-install, apk-keep, apk-drop

    private void install(String id, JSONObject m) throws IOException {
        if (again(id)) return;
        String file = text(m.opt("file")), sha = text(m.opt("sha"));
        if (!Transfers.only(m, "file", "sha", "test") || file == null || !FILE.matcher(file).matches()
                || sha == null || !SHA.matcher(sha).matches() || !(m.opt("test") instanceof Boolean)) {
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        boolean test = m.optBoolean("test");
        Answer a = begin(id);
        if (!installing.take()) { finish(a, said(id, "busy")); return; }     // one install at a time
        installingFile = file;
        installs.execute(() -> {
            String error = "failed";
            try {
                error = doInstall(file, sha, test);
                if (error == null) kitFile(file).delete();   // installed: the file is ours no longer
            } catch (Throwable e) {                          // any failure still gets its answer
                Bridge.log("apk install failed: " + e.getClass().getSimpleName());
            } finally {
                installingFile = null;
                installing.give();                           // let go before the answer: a next install may ask at once
            }
            finish(a, said(id, error));
        });
    }

    /** The install itself: null when it went in, else the error code. Wake lock from the first step to the last. */
    private String doInstall(String file, String sha, boolean test) {
        File f = kitFile(file);
        if (!f.isFile()) return "gone";
        Awake held = wake();
        try {
            JSONObject st = ask(Bridge.obj("do", "state"));
            if (st == null || !st.optBoolean("ok")) return "failed";
            if (st.optBoolean("locked")) return "locked";             // a locked phone installs nothing
            long user = st.optLong("user", -1);
            if (user < 0 || user > 10_000) return "failed";
            return installFile(f, sha, test, user);
        } finally {
            unwake(held);
        }
    }

    /** One open file: the checksum of all of it, then the same file, from its start, to the installer's input. */
    private static String installFile(File f, String sha, boolean test, long user) {
        try (RandomAccessFile raf = new RandomAccessFile(f, "r")) {
            long size = raf.length();
            if (!sha.equals(digest(raf))) return "changed";
            raf.seek(0);
            List<String> cmd = new ArrayList<>(Arrays.asList(BIN + "pm", "install", "-S", String.valueOf(size), "--user", String.valueOf(user)));
            if (test) cmd.add("-t");                     // the flag that lets a test build in, and no other flag
            ProcessBuilder b = new ProcessBuilder(cmd).redirectErrorStream(true);
            Process p = b.start();
            Thread feed = new Thread(() -> {
                try (OutputStream o = p.getOutputStream()) {
                    byte[] buf = new byte[65536];
                    for (long left = size; left > 0; ) {
                        int n = raf.read(buf, 0, (int) Math.min(buf.length, left));
                        if (n < 0) break;
                        o.write(buf, 0, n);
                        left -= n;
                    }
                } catch (IOException ignored) { }        // the installer went away: its answer says what happened
            }, "kit-feed");
            feed.setDaemon(true);
            feed.start();
            Capture out = new Capture(p.getInputStream(), OUT_MAX);
            out.start();
            boolean done;
            try { done = p.waitFor(INSTALL_MS, TimeUnit.MILLISECONDS); }
            catch (InterruptedException e) { p.destroyForcibly(); Thread.currentThread().interrupt(); return "failed"; }
            if (!done) {
                p.destroyForcibly();
                p.waitFor(5, TimeUnit.SECONDS);
                return "timeout";
            }
            out.join(2000);
            feed.join(2000);
            return verdict(out.text());
        } catch (IOException e) {
            Bridge.log("apk install: " + e.getClass().getSimpleName());
            return "failed";
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return "failed";
        }
    }

    /** What the installer's text says: a code after "Failure [", else Success, else nothing known. The text is hostile. */
    static String verdict(String text) {
        int at = text.indexOf("Failure [");
        if (at >= 0) {
            int from = at + 9, end = from;
            while (end < text.length() && end - from <= 60 && text.charAt(end) != ':' && text.charAt(end) != ']') end++;
            String code = text.substring(from, end);
            return CODE.matcher(code).matches() ? code : "failed";
        }
        for (String l : text.split("\n")) if (l.trim().equals("Success")) return null;
        return "failed";
    }

    private void keep(String id, JSONObject m) throws IOException {
        if (again(id)) return;
        String file = text(m.opt("file")), name = text(m.opt("name"));
        if (!Transfers.only(m, "file", "name") || file == null || !FILE.matcher(file).matches()
                || name == null || name.isEmpty() || name.length() > 2000) {     // Transfers makes a fitting one of it, as for "put"
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Answer a = begin(id);
        copies.execute(() -> {                           // slow: the copy to Downloads, not on the control thread
            File f = kitFile(file);
            if (file.equals(installingFile)) { finish(a, said(id, "busy")); return; }   // an install has it open
            if (!f.isFile()) { finish(a, said(id, "gone")); return; }
            if (Bridge.files == null) { finish(a, said(id, "failed")); return; }
            try { finish(a, said(id, null, "listed", Bridge.files.keep(f, name))); }
            catch (Exception e) {
                Bridge.log("apk keep failed: " + e.getClass().getSimpleName());
                finish(a, said(id, "failed"));
            }
        });
    }

    private void drop(String id, JSONObject m) throws IOException {
        if (again(id)) return;
        String file = text(m.opt("file"));
        if (!Transfers.only(m, "file") || file == null || !FILE.matcher(file).matches()) { Bridge.no(id, "bad_argument"); return; }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Answer a = begin(id);
        if (file.equals(installingFile)) { finish(a, said(id, "busy")); return; }   // an install has it open
        kitFile(file).delete();
        finish(a, said(id, null));
    }

    // ---------- kit-open

    private void open(String id, JSONObject m) throws IOException {
        if (again(id)) return;
        String pkg = text(m.opt("package"));
        if (!Transfers.only(m, "package") || pkg == null || pkg.length() > 200 || !PACKAGE.matcher(pkg).matches()) {
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Answer a = begin(id);
        opens.execute(() -> {
            try {
                JSONObject l = ask(Bridge.obj("do", "launch", "package", pkg));
                if (l == null) { finish(a, said(id, "failed")); return; }
                if (!l.optBoolean("ok")) { finish(a, said(id, "gone".equals(l.optString("error")) ? "gone" : "failed")); return; }
                String c = l.optString("component");
                if (!COMPONENT.matcher(c).matches() || c.length() > 300) { finish(a, said(id, "failed")); return; }
                // as the home screen starts it: one that runs comes to the front, no second copy of its first screen
                Out o = run(PROG_MS, BIN + "am", "start", "-a", "android.intent.action.MAIN", "-c",
                        "android.intent.category.LAUNCHER", "-n", c);
                finish(a, said(id, o != null && o.code == 0 && !o.text.contains("Error") ? null : "failed"));
            } catch (Exception e) {
                Bridge.log("kit open failed: " + e.getClass().getSimpleName());
                finish(a, said(id, "failed"));
            }
        });
    }

    // ---------- the look

    private void look(String id, JSONObject m) {
        if (!Transfers.only(m)) { Bridge.no(id, "bad_argument"); return; }
        looks.execute(() -> {
            try { Bridge.send(said(id, null, reply())); }
            catch (Exception e) { Bridge.send(said(id, "failed")); }
        });
    }

    private void lookSet(String id, JSONObject m) throws IOException {
        if (again(id)) return;
        Object d = m.opt("dark"), t = m.opt("text");
        if (!Transfers.only(m, "dark", "text") || !(d == null || d == JSONObject.NULL || d instanceof Boolean)
                || !(t == null || t == JSONObject.NULL || t instanceof Boolean)) {
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Boolean dark = d instanceof Boolean ? (Boolean) d : null, text = t instanceof Boolean ? (Boolean) t : null;
        Answer a = begin(id);
        looks.execute(() -> {
            try {
                set(dark, text);
                finish(a, said(id, null, reply()));
            } catch (Exception e) {
                Bridge.log("look failed: " + e.getClass().getSimpleName());
                finish(a, said(id, "failed"));
            }
        });
    }

    private void lookBack(String id, JSONObject m) throws IOException {
        if (again(id)) return;
        if (!Transfers.only(m)) { Bridge.no(id, "bad_argument"); return; }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Answer a = begin(id);
        looks.execute(() -> {
            try {
                boolean all = restoreLook();
                finish(a, said(id, all ? null : "partly", reply()));
            } catch (Exception e) {
                Bridge.log("look back failed: " + e.getClass().getSimpleName());
                finish(a, said(id, "failed"));
            }
        });
    }

    /** The look as the phone has it now: what it is, what it was, and what we set. */
    private static JSONObject reply() throws IOException, JSONException {
        Boolean dark = nightNow();
        String font = get("system", "font_scale");
        Look L = lookFile().exists() ? Look.load(lookFile()) : null;
        if (dark == null) throw new IOException("night");
        return Bridge.obj("dark", dark, "held", L != null,
                "base", L != null ? (L.baseDark ? "dark" : "light") : (dark ? "dark" : "light"),
                "mine", Bridge.obj("dark", L == null || L.setDark == null ? JSONObject.NULL : L.setDark,
                        "text", L != null && L.setText));
    }

    /** Changes what was asked, when it is not so already. Every change is written down first; a failed one is taken back there. */
    private void set(Boolean wantDark, Boolean wantText) throws IOException {
        File f = lookFile();
        Look L = f.exists() ? Look.load(f) : null;
        Boolean dNow = nightNow();
        if (dNow == null) throw new IOException("night");
        String fontNow = get("system", "font_scale");
        double now = number(fontNow);
        String kept = L != null ? L.font : fontNow;               // the size before us: now, when we change nothing yet
        boolean darkChange = wantDark != null && wantDark.booleanValue() != dNow.booleanValue();
        boolean textChange = false;
        if (wantText != null) {
            double big = number(target(kept));
            if (wantText) textChange = !near(now, big);             // on: unless it is already that size
            else textChange = L != null && L.setText && near(now, big);   // off: only the size that is ours
        }
        if (!darkChange && !textChange) return;
        if (L == null) {                                          // written once, before the first change
            L = new Look();
            L.mode = get("secure", "ui_night_mode");
            L.type = get("secure", "ui_night_mode_custom_type");
            L.start = get("secure", "dark_theme_custom_start_time");
            L.end = get("secure", "dark_theme_custom_end_time");
            L.font = fontNow;
            L.baseDark = dNow;
            Look.save(f, L);
        }
        if (darkChange && L.setDark != null && wantDark == L.baseDark) {     // as it was: that is the kept mode, a schedule too
            if (!darkIsOurs(L) || restoreDark(L)) L.setDark = null;
            else throw new IOException("night");
        } else if (darkChange) {
            Boolean before = L.setDark;
            L.setDark = wantDark;
            Look.save(f, L);
            try { night(wantDark ? "yes" : "no"); }
            catch (IOException e) { L.setDark = before; forget(f, L); throw e; }
        }
        if (textChange) {
            boolean before = L.setText;
            L.setText = wantText;
            Look.save(f, L);
            try { putFont(wantText ? target(L.font) : L.font); }
            catch (IOException e) { L.setText = before; forget(f, L); throw e; }
        }
        forget(f, L);
    }

    /** Keeps the record while something of ours is on the phone; deletes it when nothing is. */
    private static void forget(File f, Look L) throws IOException {
        if (L.setDark == null && !L.setText) f.delete();
        else Look.save(f, L);
    }

    // ---------- putting the look back

    /** Puts back what the look changed. Each part only when it is still what we set. True when nothing is left.
     *  Static: the bridge's start and silence, look-back and KitTool's look-back (without the bridge) all use it. */
    static synchronized boolean restoreLook() {
        File f = lookFile();
        if (!f.exists()) return true;
        try {
            Look L = Look.load(f);
            boolean left = false;
            if (L.setDark != null) {
                try { if (darkIsOurs(L) && !restoreDark(L)) left = true; else L.setDark = null; }
                catch (IOException e) { left = true; }
            }
            if (L.setText) {
                try { if (fontIsOurs(L) && !restoreText(L)) left = true; else L.setText = false; }
                catch (IOException e) { left = true; }
            }
            if (!left) { f.delete(); Bridge.log("look: put back"); return true; }
            Look.save(f, L);                              // what is still ours stays, and the next try takes it up
            Bridge.log("look: not all put back");
            return false;
        } catch (IOException e) {
            Bridge.log("look: not put back: " + e.getClass().getSimpleName());
            return false;
        }
    }

    private static boolean darkIsOurs(Look L) throws IOException {
        return Objects.equals(get("secure", "ui_night_mode"), L.setDark ? "2" : "1");
    }

    /** Puts the night mode back as it was, then checks it: once more when it does not match. */
    private static boolean restoreDark(Look L) throws IOException {
        for (int tries = 0; tries < 2; tries++) {
            applyDark(L);
            if (darkMatches(L)) return true;
        }
        return false;
    }

    private static void applyDark(Look L) throws IOException {
        switch (modeOf(L.mode)) {
            case "1": night("no"); break;
            case "2": night("yes"); break;
            case "3":
                night("1".equals(L.type) ? "custom_bedtime" : "custom_schedule");
                putOrDelete("dark_theme_custom_start_time", L.start);
                putOrDelete("dark_theme_custom_end_time", L.end);
                break;
            default: night("auto");
        }
    }

    private static boolean darkMatches(Look L) throws IOException {
        String mode = modeOf(L.mode);
        if (!mode.equals(get("secure", "ui_night_mode"))) return false;
        if (!mode.equals("3")) return true;
        String type = get("secure", "ui_night_mode_custom_type");
        return ("1".equals(L.type) ? "1" : "0").equals(type == null ? "0" : type)
                && Objects.equals(get("secure", "dark_theme_custom_start_time"), L.start)
                && Objects.equals(get("secure", "dark_theme_custom_end_time"), L.end);
    }

    /** The kept mode as the phone's own value: a missing one is auto, and so is anything unknown. */
    private static String modeOf(String mode) {
        return mode != null && mode.matches("[1-3]") ? mode : "0";
    }

    private static boolean fontIsOurs(Look L) throws IOException {
        return near(number(get("system", "font_scale")), number(target(L.font)));
    }

    private static boolean restoreText(Look L) throws IOException {
        for (int tries = 0; tries < 2; tries++) {
            putFont(L.font);
            if (sameFont(get("system", "font_scale"), L.font)) return true;
        }
        return false;
    }

    // ---------- the look's values

    /** The size we set: the kept one times 1.3, two decimals, 2.0 at most. A missing one is 1.0. */
    static String target(String kept) {
        double v = Math.min(2.0, Math.round(number(kept) * 130) / 100.0);
        return String.format(Locale.ROOT, "%.2f", v);
    }

    static double number(String v) {
        if (v == null) return 1.0;
        try { return Double.parseDouble(v); }
        catch (NumberFormatException e) { return 1.0; }
    }

    static boolean near(double a, double b) { return Math.abs(a - b) < 0.005; }

    static boolean sameFont(String a, String b) {
        if (a == null || b == null) return a == b;
        return near(number(a), number(b));
    }

    private static void putFont(String v) throws IOException {
        if (v != null && !FONT.matcher(v).matches()) throw new IOException("font");   // a number only, whatever the phone holds
        if (v == null) run("settings", "delete", "system", "font_scale");
        else run("settings", "put", "system", "font_scale", v);
    }

    private static void putOrDelete(String key, String v) throws IOException {
        if (v != null && !TIME.matcher(v).matches()) throw new IOException("time");
        if (v == null) run("settings", "delete", "secure", key);
        else run("settings", "put", "secure", key, v);
    }

    static void night(String how) throws IOException { run("cmd", "uimode", "night", how); }

    /** Whether the night mode is on now; null when the phone does not say. */
    static Boolean nightNow() throws IOException {
        Out o = run(PROG_MS, BIN + "cmd", "uimode", "night");
        if (o == null || o.code != 0) throw new IOException("night");
        for (String l : o.text.split("\n")) {
            int c = l.indexOf(':');
            if (l.contains("Night mode") && c >= 0) {
                String v = l.substring(c + 1).trim();
                if (v.equals("yes")) return true;
                if (v.equals("no")) return false;
            }
        }
        JSONObject r = ask(Bridge.obj("do", "night"));      // "auto" or a schedule: how it is at this moment, the phone knows
        return r != null && r.opt("dark") instanceof Boolean ? (Boolean) r.opt("dark") : null;
    }

    /** A setting as the phone has it: null when it is not set (the phone's "null"). */
    static String get(String ns, String key) throws IOException {
        Out o = run(PROG_MS, BIN + "settings", "get", ns, key);
        if (o == null || o.code != 0) throw new IOException("settings");
        String v = o.text.trim();
        return v.isEmpty() || v.equals("null") || v.length() > 200 ? null : v;
    }

    private static void run(String... cmd) throws IOException {
        List<String> c = new ArrayList<>(Arrays.asList(cmd));
        c.set(0, BIN + cmd[0]);
        Out o = run(PROG_MS, c.toArray(new String[0]));
        if (o == null || o.code != 0) throw new IOException(cmd[0]);
    }

    // ---------- the log of an app

    private void logStart(String id, JSONObject m) throws IOException {
        if (!Transfers.only(m, "package", "ticket")) { Bridge.no(id, "bad_argument"); return; }
        String pkg = text(m.opt("package")), ticket = text(m.opt("ticket"));
        if (pkg == null || (!pkg.isEmpty() && (pkg.length() > 200 || !PACKAGE.matcher(pkg).matches()))
                || ticket == null || !TICKET.matcher(ticket).matches()) {
            Bridge.no(id, "bad_argument");
            return;
        }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        int seen;
        synchronized (logLock) { seen = stops; }
        Thread t = new Thread(() -> startLog(id, pkg, ticket, seen), "kit-log");
        t.setDaemon(true);
        t.start();
    }

    /** The log's start: the app, its log program, the answer, the data stream, then the lines. Whatever fails here ends
     *  this log and nothing else; the answer is given once. */
    private void startLog(String id, String asked, String ticket, int seen) {
        Run r = null;
        boolean answered = false;
        try {
            String pkg = asked;
            if (pkg.isEmpty()) {
                JSONObject f = ask(Bridge.obj("do", "front"));
                if (f == null || !f.optBoolean("ok")) { Bridge.no(id, "failed"); return; }
                if (!(f.opt("package") instanceof String) || !PACKAGE.matcher((String) f.opt("package")).matches()) {
                    Bridge.no(id, "none");
                    return;
                }
                pkg = (String) f.opt("package");
            }
            JSONObject app = ask(Bridge.obj("do", "app", "package", pkg));
            if (app == null) { Bridge.no(id, "failed"); return; }
            if (!app.optBoolean("ok")) { Bridge.no(id, "gone".equals(app.optString("error")) ? "gone" : "failed"); return; }
            if (!app.optBoolean("debug")) { Bridge.no(id, "not_test"); return; }
            long uid = app.optLong("uid", -1);
            if (uid < 0 || uid > 10_000_000L) { Bridge.no(id, "failed"); return; }
            String label = clean(app.optString("label"), LABEL_MAX);
            // no shell: the program and its arguments as a list; -T and -d are left out on purpose
            Process p = new ProcessBuilder(Arrays.asList(BIN + "logcat", "-b", "main,crash,system", "-v", "epoch,printable",
                    "--uid=" + uid)).redirectError(DEV_NULL).start();
            p.getOutputStream().close();
            r = new Run();
            Run mine = r;
            mine.attach(p);
            long pid = pidOf(p);
            if (pid > 0) {                               // so that a bridge killed now leaves none behind
                File pidFile = new File(kitDir(), "logcat." + pid);
                try (Writer w = new FileWriter(pidFile)) { w.write(""); }
                mine.pidFile = pidFile;
            }
            new Thread(() -> lines(p.getInputStream(), mine.feed), "kit-log-read").start();
            boolean stopped;
            synchronized (logLock) { stopped = stops != seen; }   // an applog-stop came while this one started
            answered = true;
            if (stopped) { Bridge.no(id, "failed"); return; }     // said without the lock: a slow link holds nobody up
            Bridge.ok(id, "package", pkg, "label", label);
            SSLSocket s = Bridge.dial(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "ticket", ticket));
            if (!mine.attach(s)) { s.close(); return; }
            new Thread(() -> {                           // the layer is gone: the stream ends, so does the log
                try (InputStream in = s.getInputStream()) {
                    byte[] b = new byte[512];
                    while (in.read(b) >= 0) { }
                } catch (IOException ignored) { }
                mine.end();
            }, "kit-log-eof").start();
            synchronized (logLock) {
                if (stops != seen) { mine.end(); return; }   // an applog-stop came meanwhile: it wins
                if (log != null) log.end();                 // a new log ends the old one
                log = mine;
            }
            Bridge.log("log: started");
            try { pump(mine, s); }
            catch (IOException | InterruptedException e) { Bridge.log("log: stream ended"); }
        } catch (Exception e) {
            Bridge.log("log failed: " + e.getClass().getSimpleName());
            if (!answered) Bridge.no(id, "failed");
        } finally {
            if (r != null) {
                r.end();
                synchronized (logLock) { if (log == r) log = null; }
                r.gone();
                Bridge.log("log: ended");
            }
        }
    }

    /** The number of a program that was started; -1 when this Android does not say it. */
    static long pidOf(Process p) {
        try {
            java.lang.reflect.Field f = p.getClass().getDeclaredField("pid");
            f.setAccessible(true);
            return ((Number) f.get(p)).longValue();
        } catch (Throwable e) { return -1; }
    }

    private void logStop(String id, JSONObject m) throws IOException {
        if (!Transfers.only(m)) { Bridge.no(id, "bad_argument"); return; }
        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
        Run r;
        synchronized (logLock) { stops++; r = log; log = null; }
        if (r != null) r.end();
        Bridge.ok(id);
    }

    /** The lines of the log: the last 200 of what the phone holds at the start, once 300 ms have passed without a
     *  new line or 3 s in all; then every line as it comes. Ends when the data stream or the log program ends. */
    private static void pump(Run r, SSLSocket s) throws IOException, InterruptedException {
        OutputStream out = new BufferedOutputStream(s.getOutputStream(), 32_768);
        Deque<String> first = new ArrayDeque<>();
        boolean closed = false;
        long began = System.nanoTime();
        for (;;) {
            long left = LOG_FIRST_MS - (System.nanoTime() - began) / 1_000_000L;
            if (left <= 0) break;
            String l = r.feed.take(Math.min(LOG_BURST_MS, left));
            if (l == Feed.TIMEOUT) break;
            if (l == Feed.CLOSED) { closed = true; break; }
            first.addLast(l);
            if (first.size() > LOG_LINES) first.pollFirst();
        }
        for (String l : first) write(out, l);
        out.flush();                                     // the burst goes now, not with the next line
        while (!closed) {
            String l = r.feed.take(-1);
            if (l == Feed.CLOSED) break;
            write(out, l);
            if (r.feed.empty()) out.flush();
        }
        out.flush();
    }

    private static void write(OutputStream out, String line) throws IOException {
        out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
    }

    /** The log program's output, line by line; a line of LINE_MAX bytes is cut there. */
    private static void lines(InputStream in, Feed feed) {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        try (InputStream src = new BufferedInputStream(in)) {
            for (int x; (x = src.read()) >= 0; ) {
                if (x == '\n') { feed.add(text(b)); b.reset(); }
                else {
                    if (b.size() >= LINE_MAX) { feed.add(text(b)); b.reset(); }
                    b.write(x);
                }
            }
            if (b.size() > 0) feed.add(text(b));
        } catch (IOException ignored) {
        } finally {
            feed.close();
        }
    }

    private static String text(ByteArrayOutputStream b) { return new String(b.toByteArray(), StandardCharsets.UTF_8); }

    /** The lines waiting for the stream, LOG_QUEUE characters of them: when the stream is slow the oldest go. */
    static final class Feed {
        static final String TIMEOUT = new String("timeout"), CLOSED = new String("closed");   // compared by identity
        private final ArrayDeque<String> lines = new ArrayDeque<>();
        private boolean closed;
        private long held;                               // characters, and what a line costs beside them

        synchronized void add(String l) {
            lines.addLast(l);
            held += l.length() + 40;
            while (held > LOG_QUEUE) held -= lines.pollFirst().length() + 40;
            notifyAll();
        }

        synchronized void close() { closed = true; notifyAll(); }

        synchronized boolean empty() { return lines.isEmpty(); }

        /** The next line; TIMEOUT after ms (none when ms is below 0: waits for ever), CLOSED when it has ended. */
        synchronized String take(long ms) throws InterruptedException {
            long end = System.nanoTime() + ms * 1_000_000L;
            while (lines.isEmpty()) {
                if (closed) return CLOSED;
                if (ms < 0) { wait(); continue; }
                long left = (end - System.nanoTime()) / 1_000_000L;
                if (left <= 0) return TIMEOUT;
                wait(left);
            }
            String l = lines.pollFirst();
            held -= l.length() + 40;
            return l;
        }
    }

    /** One log: its program, its data stream, its lines. end() is safe from any thread and never waits. */
    private static final class Run {
        final Feed feed = new Feed();
        private Process proc;
        private SSLSocket data;
        private boolean ended;
        File pidFile;

        /** Keeps the program or the stream; false when the log has ended meanwhile (the caller then closes it). */
        synchronized boolean attach(Object what) {
            if (ended) return false;
            if (what instanceof Process) proc = (Process) what;
            else data = (SSLSocket) what;
            return true;
        }

        synchronized void end() {
            if (ended) return;
            ended = true;
            feed.close();
            if (proc != null) proc.destroyForcibly();
            if (data != null) {
                SSLSocket s = data;
                new Thread(() -> { try { s.close(); } catch (IOException ignored) { } }, "kit-log-close").start();
            }
        }

        /** The program is gone when this returns: killed, waited for, and its pid note removed. */
        void gone() {
            Process p;
            synchronized (this) { p = proc; }
            if (p != null) {
                p.destroyForcibly();
                try { p.waitFor(5, TimeUnit.SECONDS); }
                catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            }
            if (pidFile != null) pidFile.delete();
        }
    }

    /** A logcat that a killed bridge left: stopped when its command line still says logcat; its note goes either way. */
    private static void stopOrphan(File note) {
        String pid = note.getName().substring("logcat.".length());
        if (pid.matches("[0-9]{1,9}") && Bridge.cmdline(pid).contains("logcat")) {
            try {
                Process k = new ProcessBuilder(Arrays.asList(BIN + "kill", "-9", pid)).redirectErrorStream(true).start();
                k.getOutputStream().close();
                k.waitFor(5, TimeUnit.SECONDS);
            } catch (IOException | InterruptedException e) {
                Bridge.log("kit: a log left over was not stopped");
            }
        }
    }

    /** Every log that runs is ended when the bridge does. */
    private void atExit() {
        Run r;
        synchronized (logLock) { r = log; log = null; }
        if (r != null) { r.end(); r.gone(); }
    }

    /** Nothing from the computer for 75 s: the log ends and the look goes back; the option hook calls close(). */
    void silentNow() {
        Bridge.log("kit: nothing from the computer for 75 s: ending the log and putting the look back");
        Run r;
        synchronized (logLock) { r = log; log = null; }
        if (r != null) r.end();
        if (lookFile().exists()) looks.execute(Kit::restoreLook);
    }

    /** The link is gone: a running log ends at once; its programs are reaped when the stream closes. */
    void closeLink() {
        Run r;
        synchronized (logLock) { r = log; log = null; }
        if (r != null) r.end();
    }

    /** The option leaves the phone: end the log program and put the look back. */
    void stop() {
        atExit();
        for (ExecutorService e : new ExecutorService[]{reads, installs, copies, looks, opens})
            try { e.shutdownNow(); } catch (Throwable ignored) { }
        if (lookFile().exists()) restoreLook();
    }

    File folder() {
        File d = kitDir();
        if (!d.isDirectory()) d.mkdirs();
        return d;
    }

    // ---------- the programs

    /** Everything a program writes, up to max bytes; read on its own thread. */
    private static final class Capture extends Thread {
        private final InputStream in;
        private final int max;
        private final ByteArrayOutputStream got = new ByteArrayOutputStream();

        Capture(InputStream in, int max) {
            this.in = in;
            this.max = max;
            setDaemon(true);
        }

        @Override public void run() {
            try {
                byte[] b = new byte[1024];
                for (int n; (n = in.read(b)) >= 0; ) {
                    int room = max - got.size();
                    if (room > 0) got.write(b, 0, Math.min(room, n));
                }
            } catch (IOException ignored) { }
        }

        String text() { return new String(got.toByteArray(), StandardCharsets.UTF_8); }
    }

    private static final class Out {
        final int code;
        final String text;
        Out(int code, String text) { this.code = code; this.text = text; }
    }

    /** A fixed program with its arguments, its output up to OUT_MAX; null when it does not end in time. */
    private static Out run(long ms, String... cmd) throws IOException {
        Process p = new ProcessBuilder(Arrays.asList(cmd)).redirectErrorStream(true).start();
        p.getOutputStream().close();
        Capture c = new Capture(p.getInputStream(), OUT_MAX);
        c.start();
        try {
            if (!p.waitFor(ms, TimeUnit.MILLISECONDS)) {
                p.destroyForcibly();
                Bridge.log("kit: " + cmd[0] + " not done in time");
                return null;
            }
            c.join(1000);
        } catch (InterruptedException e) {
            p.destroyForcibly();
            Thread.currentThread().interrupt();
            return null;
        }
        return new Out(p.exitValue(), c.text());
    }

    /** KitTool: one JSON line in, one out. Null when it does not answer as one line within TOOL_MS. */
    static JSONObject ask(JSONObject q) {
        Process p = null;
        try {
            ProcessBuilder b = new ProcessBuilder(TOOL).redirectError(DEV_NULL);
            b.environment().put("CLASSPATH", System.getProperty("java.class.path"));   // our own dex
            p = b.start();
            try (OutputStream o = p.getOutputStream()) { o.write((q + "\n").getBytes(StandardCharsets.UTF_8)); }
            Capture c = new Capture(p.getInputStream(), TOOL_OUT_MAX);
            c.start();
            if (!p.waitFor(TOOL_MS, TimeUnit.MILLISECONDS)) {
                p.destroyForcibly();
                Bridge.log("kit: the phone's helper did not answer in time");
                return null;
            }
            c.join(1000);
            String all = c.text();
            int end = all.lastIndexOf('\n');
            if (end < 1) return null;
            return new JSONObject(all.substring(all.lastIndexOf('\n', end - 1) + 1, end));
        } catch (Exception e) {
            Bridge.log("kit: the phone's helper: " + e.getClass().getSimpleName());
            if (p != null) p.destroyForcibly();
            return null;
        }
    }

    // ---------- files

    static File kitDir() { return new File(Bridge.DIR, KIT_FOLDER); }
    static File lookFile() { return new File(kitDir(), "look.json"); }

    private static File kitFile(String file) { return new File(kitDir(), file + ".apk"); }

    /** The whole file's SHA-256 in hex, read from its start; null when the file is shorter than it said. */
    private static String digest(RandomAccessFile raf) throws IOException {
        raf.seek(0);
        MessageDigest sum;
        try { sum = MessageDigest.getInstance("SHA-256"); }
        catch (java.security.NoSuchAlgorithmException e) { throw new IOException("no SHA-256"); }
        byte[] b = new byte[65536];
        for (long left = raf.length(); left > 0; ) {
            int n = raf.read(b, 0, (int) Math.min(b.length, left));
            if (n < 0) return null;
            sum.update(b, 0, n);
            left -= n;
        }
        StringBuilder s = new StringBuilder();
        for (byte x : sum.digest()) s.append(String.format(Locale.ROOT, "%02x", x & 255));
        return s.toString();
    }

    private static Awake wake() {
        try {
            Awake w = awake.get();
            return w.acquire(WAKE_TAG) ? w : null;
        } catch (Throwable e) {
            Bridge.log("kit: no wake lock: " + e.getClass().getSimpleName());
            return null;
        }
    }

    private static void unwake(Awake w) {
        if (w == null) return;
        try { w.release(); }
        catch (Throwable e) { Bridge.log("kit: wake lock not let go: " + e.getClass().getSimpleName()); }
    }

    private static String text(Object o) { return o instanceof String ? (String) o : null; }

    /** A name from the phone: control characters become spaces, and it is cut to n code points. */
    static String clean(String s, int n) {
        StringBuilder b = new StringBuilder();
        s.codePoints().forEach(cp -> b.appendCodePoint(Character.isISOControl(cp) ? ' ' : cp));
        return clip(b.toString(), n);
    }

    /** Text cut to n code points, with an ellipsis when it was cut. */
    static String clip(String s, int n) {
        if (s == null) return "";
        int cps = s.codePointCount(0, s.length());
        if (cps <= n) return s;
        return s.substring(0, s.offsetByCodePoints(0, n - 1)) + "\u2026";
    }

    // ---------- the look file

    /** The look's record: what the phone had before us (written once) and what we set (rewritten before each change). */
    static final class Look {
        String mode, type, start, end, font;        // kept: the four secure settings and font_scale; null when missing
        boolean baseDark;                           // the night mode was on before us
        Boolean setDark;                            // what we set: true, false, or null for nothing
        boolean setText;                            // we set the big text

        static Look load(File f) throws IOException {
            try {
                JSONObject o = new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
                Object ko = o.opt("kept"), se = ko instanceof JSONObject ? ((JSONObject) ko).opt("secure") : null,
                        sy = ko instanceof JSONObject ? ((JSONObject) ko).opt("system") : null, to = o.opt("set");
                if (!(ko instanceof JSONObject) || !(se instanceof JSONObject) || !(sy instanceof JSONObject)
                        || !(to instanceof JSONObject)) throw new IOException("the look file");
                JSONObject k = (JSONObject) ko, s = (JSONObject) se, y = (JSONObject) sy, t = (JSONObject) to;
                Look L = new Look();
                L.mode = str(s, "ui_night_mode");
                L.type = str(s, "ui_night_mode_custom_type");
                L.start = str(s, "dark_theme_custom_start_time");
                L.end = str(s, "dark_theme_custom_end_time");
                L.font = str(y, "font_scale");
                String base = k.getString("base");
                if (!base.equals("dark") && !base.equals("light")) throw new JSONException("base");
                L.baseDark = base.equals("dark");
                Object d = t.opt("dark"), txt = t.opt("text");
                if (d instanceof Boolean) L.setDark = (Boolean) d;
                else if (d != null && d != JSONObject.NULL) throw new JSONException("dark");
                if (!(txt instanceof Boolean)) throw new JSONException("text");
                L.setText = (Boolean) txt;
                return L;
            } catch (JSONException e) {
                throw new IOException("the look file");
            }
        }

        static void save(File f, Look L) throws IOException {
            JSONObject s = Bridge.obj("ui_night_mode", nul(L.mode), "ui_night_mode_custom_type", nul(L.type),
                    "dark_theme_custom_start_time", nul(L.start), "dark_theme_custom_end_time", nul(L.end));
            JSONObject k = Bridge.obj("secure", s, "system", Bridge.obj("font_scale", nul(L.font)),
                    "base", L.baseDark ? "dark" : "light");
            JSONObject o = Bridge.obj("kept", k, "set", Bridge.obj("dark", L.setDark == null ? JSONObject.NULL : L.setDark,
                    "text", L.setText));
            // side file, synced, then renamed over: a kill at any moment leaves the old file or the new one, whole
            File side = new File(f.getPath() + ".new");
            try (FileOutputStream out = new FileOutputStream(side)) {
                out.write(o.toString().getBytes(StandardCharsets.UTF_8));
                out.getFD().sync();
            }
            if (!side.renameTo(f)) throw new IOException("rename the look file");
            try (FileChannel c = FileChannel.open(f.getParentFile().toPath(), StandardOpenOption.READ)) { c.force(true); }
            catch (IOException ignored) { }             // the folder's own sync is a help, not a must
        }

        private static Object nul(String v) { return v == null ? JSONObject.NULL : v; }

        private static String str(JSONObject o, String key) throws JSONException {
            Object v = o.opt(key);
            if (v == null || v == JSONObject.NULL) return null;
            if (!(v instanceof String) || ((String) v).length() > 200) throw new JSONException(key);
            return (String) v;
        }
    }
}

/** The option the bridge loads: the testing kit and its local web pages, holding both. */
final class Option_kit implements Option {
    private Kit kit;
    private Doors doors;
    private JSONArray mine;

    @Override
    public synchronized void start(JSONArray can) throws Exception {
        Kit k = new Kit();
        Doors d = null;
        try { d = new Doors(); }
        catch (Throwable e) { Bridge.log("doors are off: " + e.getClass().getSimpleName()); }
        kit = k;
        doors = d;
        mine = can;
        k.greet();
        syncCan();
    }

    private void syncCan() {
        JSONArray can = mine;
        if (can == null) return;
        if (kit != null && kit.ready()) add(can, "kit");
        if (doors != null && doors.ready()) add(can, "doors");
    }

    private static void add(JSONArray can, String word) {
        for (int i = 0; i < can.length(); i++) if (word.equals(can.opt(i))) return;
        can.put(word);
    }

    @Override
    public boolean take(String id, String verb, JSONObject m) throws Exception {
        Kit k;
        Doors d;
        synchronized (this) { k = kit; d = doors; }
        if (k != null && Kit.VERBS.contains(verb)) {
            k.handle(verb, id, m);
            return true;
        }
        if (d != null && Doors.VERBS.contains(verb)) {
            d.handle(verb, id, m);
            return true;
        }
        return false;
    }

    @Override
    public void greet() {
        Kit k;
        Doors d;
        synchronized (this) { k = kit; d = doors; }
        if (k != null) k.greet();
        if (d != null) d.greet();
        syncCan();
    }

    @Override
    public void lost() {
        Kit k;
        synchronized (this) { k = kit; }
        if (k != null) k.closeLink();
    }

    @Override
    public void close() {
        Kit k;
        synchronized (this) { k = kit; }
        if (k != null) k.closeLink();
    }

    @Override
    public void silent() {
        Kit k;
        Doors d;
        synchronized (this) { k = kit; d = doors; }
        if (k != null) k.silentNow();
        if (d != null) d.silent();
        Bridge.close();
    }

    @Override
    public void stop() {
        Kit k;
        Doors d;
        synchronized (this) { k = kit; d = doors; kit = null; doors = null; }
        if (k != null) k.stop();
        if (d != null) d.stop();
    }

    @Override
    public File folder(String to) {
        if (!Kit.KIT_FOLDER.equals(to)) return null;
        Kit k;
        synchronized (this) { k = kit; }
        return k != null ? k.folder() : new File(Bridge.DIR, Kit.KIT_FOLDER);
    }
}
