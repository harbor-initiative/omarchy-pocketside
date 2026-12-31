// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.SystemClock;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.net.ssl.SSLSocket;
import org.json.*;

/**
 * App windows: app-start, app-open, and who wakes, darkens and sleeps the phone meanwhile. Nothing here is
 * Android: what needs the phone goes through Phone or through the phone's own `cmd` and `input`, so this file
 * runs as it is in the tests on a computer. Bridge loads it by name: a phone that cannot do this loses only this.
 *
 * Two rules. A link is sent only with the display number of our own server, while that server runs. Every end
 * of a window goes through end(), once. No alert, title, package or link is ever logged: errors by class only.
 */
final class Apps {
    static final int WATCH_MS = 500, BEAT_MS = 2000, EMPTY_MS = 1000, AGAIN_MS = 300;
    static final int DOOR_MS = 1500, LAND_MS = 1500, OPEN_MS = 2900, POLL_MS = 100;
    static final int READY_MS = 4000;
    static final int CLOSING_MS = 2000;     // the computer closed a stream: its screen-stop is on the way

    /** What only the phone can do. The real one is AppsDevice; tests put their own in its place. */
    interface Phone {
        boolean awake() throws Exception;
        boolean locked() throws Exception;                  // it asks for a PIN, password or pattern now
        boolean ringing() throws Exception;                 // a call, of any app, or an alarm
        boolean buttonSlept() throws Exception;             // it last fell asleep by its power button
        void wake() throws Exception;
        List<Task> tasks() throws Exception;                // of every display, the top one first
        /** Ask the alerts app for the alert's link. */
        Door door(String alert, String seen, String request) throws Exception;
        void send(Object link, int display) throws Exception;
    }

    static final class Task {
        final int id, display;
        final List<String> packages;
        Task(int id, int display, String... packages) {
            this.id = id;
            this.display = display;
            this.packages = Arrays.asList(packages);
        }
    }

    static final class Door {
        final String error;                 // gone, profile, bad, repeat; null with a link
        final Object link;                  // Android's PendingIntent
        Door(String error, Object link) { this.error = error; this.link = link; }
    }

    // Should this program be killed or hang while a window is open, this one, outside it, gives the phone back:
    // at "done" it has nothing to do; at the end of the pipe or 8 s of silence it acts on what it heard last.
    static final String DEADMAN = "last=light; while read -t 8 w; do [ \"$w\" = done ] && exit 0; last=$w; done; "
            + "[ \"$last\" = sleep ] && input keyevent 223; cmd display power-reset 0";

    private static final class Locked extends Exception { }

    private static final class Window {
        final String id;
        final Object link;                  // the control stream it was asked on: nothing is told on a newer one
        final List<Closeable> streams = new ArrayList<>();
        final CountDownLatch done = new CountDownLatch(1);
        volatile java.lang.Process server, dead;
        volatile boolean over, started, landed;
        volatile int display, opens;        // opens: which app-open is the latest
        long emptySince, beatAt;
        Window(String id, Object link) { this.id = id; this.link = link; }
    }

    private final Phone phone;
    private volatile Window win;
    // The phone is awake because of us. It and the two below are changed under this object's monitor.
    private volatile boolean ours;
    private boolean wasLocked, typing;
    private final Object panel = new Object();          // so that no "off" lands after the last "on"
    private final ScheduledExecutorService timers = Executors.newSingleThreadScheduledExecutor();
    private final ExecutorService looks = Executors.newSingleThreadExecutor();
    private final ExecutorService doors = Executors.newCachedThreadPool();
    private final AtomicBoolean looking = new AtomicBoolean(), unlockedSince = new AtomicBoolean();

    Apps() throws Exception { this(new AppsDevice()); }

    Apps(Phone phone) { this.phone = phone; }

    public boolean ready() { return true; }
    public void greet() { }
    public boolean up() { return win != null; }

    public void settle() {
        Window w = win;
        if (w != null && w.over) await(w);
    }

    /** screen-stop, the link lost, stop, a newer instance: end it and tell nothing but that the server ended. */
    public void close() {
        Window w = win;
        if (w != null) end(w, null);
    }

    /** The option is gone: end its window and let its worker threads leave. */
    void shut() {
        close();
        timers.shutdownNow();
        looks.shutdownNow();
        doors.shutdownNow();
    }

    // ---------- requests

    // app-start has its own list: whatever is not here is refused, so no way to keep the display or its apps
    static final Map<String, String> NEEDED = new HashMap<>(), MAY = new HashMap<>();
    static {
        NEEDED.put("scid", "[0-7][0-9a-f]{7}");
        NEEDED.put("log_level", "info|debug");          // quieter, and the server never says the display's number
        NEEDED.put("tunnel_forward", "true");
        NEEDED.put("audio", "false");
        NEEDED.put("cleanup", "false");                 // who darkens and sleeps the phone is this program alone
        NEEDED.put("new_display", "[1-9][0-9]{2,3}x[1-9][0-9]{2,3}/[1-9][0-9]{1,2}");
        NEEDED.put("vd_system_decorations", "false");
        NEEDED.put("display_ime_policy", "local");
        MAY.put("keep_active", "true");
        MAY.put("video_bit_rate", "[1-9][0-9]{4,7}");
        MAY.put("max_fps", "[1-9][0-9]?");
        MAY.put("video_codec", "h264|h265");
        MAY.put("clipboard_autosync", "false");
    }

    static List<String> checked(JSONArray a) {
        if (a == null || a.length() < 2 || a.length() > 20) return null;
        List<String> out = new ArrayList<>();
        Set<String> keys = new HashSet<>();
        for (int i = 0; i < a.length(); i++) {
            Object o = a.opt(i);
            if (!(o instanceof String) || ((String) o).length() > 64) return null;
            String s = (String) o;
            if (i == 0) {
                if (!s.matches("[0-9]{1,3}(\\.[0-9]{1,3}){1,3}")) return null;
            } else {
                int e = s.indexOf('=');
                if (e < 1) return null;
                String key = s.substring(0, e), want = NEEDED.containsKey(key) ? NEEDED.get(key) : MAY.get(key);
                if (want == null || !keys.add(key) || !s.substring(e + 1).matches(want)) return null;
            }
            out.add(s);
        }
        return keys.containsAll(NEEDED.keySet()) ? out : null;
    }

    static final Pattern PACKAGE = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+");
    static final Pattern PRINTABLE = Pattern.compile("[\\x20-\\x7e]{1,128}");

    private static String field(JSONObject o, String key, Pattern shape) {
        Object v = o.opt(key);
        return v instanceof String && ((String) v).length() <= 200 && shape.matcher((String) v).matches() ? (String) v : null;
    }

    /** Called in turn on the control thread. */
    public void handle(String verb, String id, JSONObject m) {
        try {
            if (verb.equals("app-start")) {
                List<String> args = checked(m.optJSONArray("args"));
                List<String> tickets = Bridge.tickets(m.optJSONArray("tickets"));
                if (m.length() != 4 || args == null || tickets == null || tickets.size() != 2) Bridge.no(id, "bad_argument");
                else if (!Bridge.firstTime(id)) Bridge.no(id, "repeat");
                else {
                    Object link = Bridge.controlOut;
                    Bridge.work.execute(() -> start(id, args, tickets, link));      // in turn with screen-start and -stop
                }
                return;
            }
            JSONObject open = m.optJSONObject("open");
            String alert = open == null ? null : field(open, "alert", PRINTABLE);
            String seen = open == null ? null : field(open, "seen", PRINTABLE);
            String pkg = open == null ? null : field(open, "package", PACKAGE);
            if (m.length() != 3 || alert == null || seen == null || pkg == null || open.length() != 3) {
                Bridge.no(id, "bad_argument");
                return;
            }
            if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
            Window w = win;
            if (w == null || w.display <= 0 || stale(w, w.opens)) { Bridge.no(id, "no_window"); return; }
            int turn;
            synchronized (this) {
                turn = ++w.opens;
                w.landed = false;                       // what was there may be gone already: a new one is on its way
                w.emptySince = 0;
            }
            Bridge.ok(id);
            new Thread(() -> open(w, turn, id, alert, seen, pkg)).start();
        } catch (Exception e) {
            Bridge.log("app request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    // ---------- the start

    private void start(String id, List<String> args, List<String> tickets, Object link) {
        Window w = new Window(id, link);
        try {
            settle();                                           // an ending's last steps come first
            if (link == null || link != Bridge.controlOut) return;
            if (win != null || Screen.running()) { Bridge.no(id, "failed"); return; }     // one server at a time
            if (phone.ringing()) { Bridge.no(id, "call"); return; }
            Screen.settle(3000);                                // a phone window just closed: its server leaves first
            Bridge.wakes++;                                     // and its end must not put the phone to sleep now
            boolean woke;
            synchronized (this) {
                File jar = Bridge.file("server-run.jar");
                Files.copy(Bridge.file("scrcpy-server.jar").toPath(), jar.toPath(), StandardCopyOption.REPLACE_EXISTING);
                w.dead = new ProcessBuilder("sh", "-c", DEADMAN).redirectErrorStream(true)
                        .redirectOutput(new File("/dev/null")).start();         // before the screen goes dark
                win = w;
                hands(false);                                   // woken for a lock card and then used: not ours
                woke = !phone.awake();
                long at = SystemClock.elapsedRealtime();
                if (woke) { phone.wake(); ours = true; }
                wasLocked = phone.locked();
                beat(w);
                if (ours) {                                     // a phone awake by its user stays as it is
                    off(w);
                    if (woke) Bridge.log("panel dark after " + (SystemClock.elapsedRealtime() - at) + " ms");
                }
                List<String> c = new ArrayList<>(Arrays.asList("app_process", "/", "com.genymobile.scrcpy.Server"));
                c.addAll(args);
                ProcessBuilder b = new ProcessBuilder(c).redirectErrorStream(true);
                b.environment().put("CLASSPATH", jar.getPath());
                w.server = b.start();
                w.started = true;
            }
        } catch (Throwable e) {
            Bridge.log("app window did not start: " + e.getClass().getSimpleName());
            end(w, null);
            Bridge.no(id, "failed");
            return;
        }
        if (link != Bridge.controlOut) { end(w, null); return; }        // lost while we started
        Bridge.log("app window started");
        Bridge.ok(id);
        String name = null;
        for (String a : args) if (a.startsWith("scid=")) name = "scrcpy_" + a.substring(5);
        final String socket = name;
        timers.schedule(() -> off(w), AGAIN_MS, TimeUnit.MILLISECONDS);     // waking may light it after the first
        timers.schedule(() -> { if (w.display == 0) end(w, "server"); }, READY_MS, TimeUnit.MILLISECONDS);
        new Thread(() -> connect(w, socket, tickets)).start();
        new Thread(() -> follow(w)).start();
        new Thread(() -> watch(w)).start();
    }

    private void off(Window w) {
        synchronized (panel) {
            for (int i = 0; !w.over && ours && !Panel.off(); i++) {     // refused at times right after a wake
                if (i == 3) { Bridge.log("panel not darkened"); return; }
                SystemClock.sleep(50);
            }
        }
    }

    /** The server's own lines: one of them gives the display's number. None is logged: they are the phone's. */
    private static final Pattern DISPLAY =
            Pattern.compile("\\[server\\] INFO: New display: [0-9]{1,5}x[0-9]{1,5}/[0-9]{1,5} \\(id=([0-9]{1,9})\\)");

    private void follow(Window w) {
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(w.server.getInputStream()));
            for (String line; (line = r.readLine()) != null; ) {
                Matcher m = w.display == 0 ? DISPLAY.matcher(line) : null;
                if (m == null || !m.matches()) continue;
                synchronized (this) {
                    if (w.over || !w.server.isAlive()) continue;
                    w.display = Integer.parseInt(m.group(1));       // 0 is the phone's own screen: no display of ours
                }
                if (w.display > 0) tell(w, "type", "app-ready", "of", w.id);
            }
            w.server.waitFor();
        } catch (Throwable ignored) { }
        end(w, "server");
    }

    private static void tell(Window w, Object... kv) {
        if (w.link == Bridge.controlOut) Bridge.send(Bridge.obj(kv));
    }

    // ---------- the streams, in the server's order: video, control

    private void connect(Window w, String name, List<String> tickets) {
        try {
            for (String ticket : tickets) {
                LocalSocket u = new LocalSocket();
                for (int i = 0; ; i++) {
                    try { u.connect(new LocalSocketAddress(name, LocalSocketAddress.Namespace.ABSTRACT)); break; }
                    catch (IOException e) {
                        if (i > 100 || w.over) throw e;
                        SystemClock.sleep(50);
                    }
                }
                if (!keep(w, u)) return;
                new Thread(() -> join(w, u, ticket)).start();
            }
        } catch (Throwable e) {
            failed(w, e);
        }
    }

    private boolean keep(Window w, Closeable c) throws IOException {
        synchronized (w.streams) {
            if (w.over) { c.close(); return false; }
            w.streams.add(c);
            return true;
        }
    }

    private void join(Window w, LocalSocket u, String ticket) {
        try {
            SSLSocket s = Bridge.dial(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "ticket", ticket));
            if (!keep(w, s)) return;
            InputStream in = s.getInputStream(), local = u.getInputStream();
            OutputStream out = s.getOutputStream(), server = u.getOutputStream();
            new Thread(() -> pump(w, in, server, true)).start();
            pump(w, local, out, false);
        } catch (Throwable e) {
            failed(w, e);
        }
    }

    private void pump(Window w, InputStream in, OutputStream out, boolean fromComputer) {
        boolean reading = true;                 // which of the two it was that stopped
        try {
            byte[] b = new byte[65536];
            while (true) {
                reading = true;
                int n = in.read(b);
                if (n < 0) break;
                reading = false;
                out.write(b, 0, n);
                out.flush();
            }
        } catch (IOException ignored) { }
        closed(w, reading == fromComputer);
    }

    /** The server's end of a stream going is the server's end. The computer's end going is mostly the user closing
     *  the window, and then screen-stop follows: told "server" at once, it would be taken for a fault. */
    private void closed(Window w, boolean byComputer) {
        if (w.over) return;
        if (byComputer) timers.schedule(() -> end(w, "server"), CLOSING_MS, TimeUnit.MILLISECONDS);
        else end(w, "server");
    }

    private void failed(Window w, Throwable e) {
        if (w.over) return;
        Bridge.log("app stream failed: " + e.getClass().getSimpleName());
        end(w, "server");
    }

    // ---------- who is using the phone

    /** Rows 6 to 9 of the table: a hand is on the phone, it sleeps, or a call rings. Under the monitor. Null: none. */
    private String hands(boolean unlocked) {
        try {
            boolean awake = phone.awake(), locked = phone.locked();
            String why = phone.ringing() ? "call"
                    : !awake ? (phone.buttonSlept() ? "used" : "slept")
                    : !typing && wasLocked && (unlocked || !locked) ? "used" : null;
            if (!typing) wasLocked = locked;            // our own unlock is judged when it is over
            if (why != null) ours = false;
            return why;
        } catch (Throwable e) {                         // nobody can say who has the phone: the window goes
            Bridge.log("phone state not read: " + e.getClass().getSimpleName());
            return "server";
        }
    }

    /** Something on the phone changed (Lock's listeners). At rest, with nothing of ours, nothing is asked. */
    public void look(boolean unlocked) {
        if (unlocked) unlockedSince.set(true);
        if (!looking.compareAndSet(false, true)) return;
        looks.execute(() -> {
            looking.set(false);
            boolean opened = unlockedSince.getAndSet(false);
            Window w = win;
            String why;
            synchronized (this) {
                if (w == null && !ours) return;
                why = hands(opened);
            }
            if (why != null && w != null) end(w, why);
        });
    }

    public synchronized void woke() {
        ours = true;
        try { wasLocked = phone.locked(); }
        catch (Throwable e) { wasLocked = true; }
    }

    public synchronized void slept() { ours = false; }

    /** Our own unlock: from before the first key until it is known how it ended. */
    public void typing(boolean on, boolean opened) {
        synchronized (this) {
            typing = on;
            if (opened) wasLocked = false;
        }
        if (!on) look(false);
    }

    // ---------- while a window is up

    private void watch(Window w) {
        while (!w.over) {
            SystemClock.sleep(WATCH_MS);
            String why;
            // The heartbeat goes under the monitor, after the phone has been asked: a program that hangs there, or
            // anywhere the monitor is held, falls silent and the dead-man acts.
            synchronized (this) {
                if (w.over) return;
                why = hands(false);
                if (why == null) why = empty(w);
                if (why == null && SystemClock.elapsedRealtime() - w.beatAt >= BEAT_MS - WATCH_MS / 2) {
                    try { beat(w); }
                    catch (IOException e) { why = "server"; }   // the dead-man has gone: no window without it
                }
            }
            if (why != null) end(w, why);
        }
    }

    /** A window whose app has closed itself: only once something has landed in it. */
    private String empty(Window w) {
        if (!w.landed) return null;
        try {
            for (Task t : phone.tasks())
                if (t.display == w.display) { w.emptySince = 0; return null; }
        } catch (Throwable e) {
            return null;
        }
        long now = SystemClock.elapsedRealtime();
        if (w.emptySince == 0) w.emptySince = now;
        return now - w.emptySince >= EMPTY_MS ? "empty" : null;
    }

    private void beat(Window w) throws IOException {
        w.beatAt = SystemClock.elapsedRealtime();
        OutputStream o = w.dead.getOutputStream();
        o.write((ours ? "sleep\n" : "light\n").getBytes(StandardCharsets.US_ASCII));
        o.flush();
    }

    // ---------- every ending

    private static void await(Window w) {
        try { w.done.await(20, TimeUnit.SECONDS); }
        catch (InterruptedException ignored) { }
    }

    /** Once for each window, whoever is first; the others wait until it is done. why: null tells nothing. */
    private void end(Window w, String why) {
        boolean first;
        synchronized (this) {
            first = !w.over;
            w.over = true;
        }
        if (!first) { await(w); return; }
        try {
            // The phone first, all in one go, and only then a word to the computer: that can stick on a link that has
            // gone silent, and neither the dead-man nor a "sleep" that comes late may hit a phone its user has taken.
            boolean sleep;
            synchronized (this) {
                hands(false);                           // picked up as it ended: then it stays awake
                if (w.dead != null) try { beat(w); } catch (IOException ignored) { }
                sleep = ours;
                ours = false;
            }
            synchronized (panel) {
                if (sleep && !Bridge.call("input", "keyevent", "223")) Bridge.log("phone not put to sleep");
                if (!Panel.on()) Bridge.log("panel not lit again");
            }
            if (w.dead != null) try (OutputStream o = w.dead.getOutputStream()) {
                o.write("done\n".getBytes(StandardCharsets.US_ASCII));
            } catch (IOException ignored) { }
            if (why != null) {
                Bridge.log("app window ends: " + why);
                tell(w, "type", "screen-ended", "of", w.id, "why", why);    // before the streams go
            }
            // Only now the streams, and the server leaves by itself. Its own ends first: closing one to the computer on
            // a link that has gone silent can take its time, and neither the phone nor the next window waits for that.
            List<Closeable> far = new ArrayList<>();
            synchronized (w.streams) {
                for (Closeable x : w.streams)
                    if (x instanceof LocalSocket) try { x.close(); } catch (IOException ignored) { }
                    else far.add(x);
                w.streams.clear();
            }
            for (Closeable x : far) new Thread(() -> { try { x.close(); } catch (IOException ignored) { } }).start();
            if (w.server != null) Bridge.file("server-run.jar").delete();   // cleanup=false leaves it
            int code = reap(w.server);
            if (w.started) tell(w, "re", w.id, "ok", true, "ended", true, "code", code);
        } finally {
            synchronized (this) { if (win == w) win = null; }
            w.done.countDown();
        }
    }

    private static int reap(java.lang.Process p) {
        if (p == null) return -1;
        try {
            if (!p.waitFor(1500, TimeUnit.MILLISECONDS)) p.destroy();
            return p.waitFor(500, TimeUnit.MILLISECONDS) ? p.exitValue() : -1;
        } catch (InterruptedException e) {
            return -1;
        }
    }

    // ---------- app-open

    private static boolean stale(Window w, int turn) {
        return w.over || w.opens != turn || !w.server.isAlive();
    }

    /** Send the alert's link to our display and say where it landed. A newer app-open takes this one's place. */
    private void open(Window w, int turn, String id, String alert, String seen, String pkg) {
        long t0 = SystemClock.elapsedRealtime();
        String result = "failed";
        boolean moved = false;
        try {
            if (phone.locked()) throw new Locked();     // Android does not guard an app window: the bridge does
            List<Task> before = phone.tasks();
            Door door = ask(alert, seen);
            if (stale(w, turn)) return;
            String sent = null;                         // the result, should a task land
            if ("gone".equals(door.error)) {            // no such alert, or no link: the app's first screen
                String first = first(pkg);
                if (first != null) {
                    synchronized (this) {
                        if (stale(w, turn)) return;
                        if (phone.locked()) throw new Locked();
                        Links.exec(1, "cmd", "activity", "start-activity", "--user", "0",
                                "--display", String.valueOf(w.display), "-n", first, "-f", "0x10200000");
                        sent = "gone";
                    }
                }
            } else if ("profile".equals(door.error)) {
                result = door.error;                    // nothing is started
            } else if (door.error == null && door.link != null) {
                synchronized (this) {                   // no ending comes between the look and the send
                    if (stale(w, turn)) return;
                    if (phone.locked()) throw new Locked();
                    phone.send(door.link, w.display);
                    sent = "ok";
                }
            }
            if (sent != null) {
                Set<Integer> had = new HashSet<>();
                for (Task t : before) if (t.display == w.display) had.add(t.id);
                long until = Math.min(SystemClock.elapsedRealtime() + LAND_MS, t0 + OPEN_MS);
                Task landed = null;
                List<Task> after;
                do {
                    SystemClock.sleep(POLL_MS);
                    after = phone.tasks();
                    // ours: a new task on our display, or the alert's app's own, brought up again
                    for (Task t : after)
                        if (t.display == w.display && (!had.contains(t.id) || t.packages.contains(pkg))) { landed = t; break; }
                } while (landed == null && SystemClock.elapsedRealtime() < until && !stale(w, turn));
                if (landed != null) {
                    result = sent;
                    for (Task t : before) moved |= t.id == landed.id && t.display == 0;
                    synchronized (this) { w.landed = true; w.emptySince = 0; }
                } else {
                    int now = top(after);
                    result = now >= 0 && now != top(before) ? "elsewhere" : "blocked";
                }
            }
        } catch (Locked e) {                            // it locked since the computer looked
            result = "locked";
        } catch (Throwable e) {                         // the class only: a message could quote the link
            Bridge.log("app not opened: " + e.getClass().getSimpleName());
            result = "failed";
        }
        if (stale(w, turn)) return;
        Bridge.log("app open " + result + " in " + (SystemClock.elapsedRealtime() - t0) + " ms");
        tell(w, "type", "opened", "of", id, "result", result, "moved", moved);
    }

    /** The task on top of the phone's own screen, -1 when there is none. */
    private static int top(List<Task> tasks) {
        for (Task t : tasks) if (t.display == 0) return t.id;
        return -1;
    }

    private Door ask(String alert, String seen) throws Exception {
        String request = Bridge.hex(16);
        Future<Door> f = doors.submit(() -> phone.door(alert, seen, request));
        try { return f.get(DOOR_MS, TimeUnit.MILLISECONDS); }
        finally { f.cancel(true); }
    }

    /** The app's first screen, as the launcher would start it; null when it has none. */
    private static String first(String pkg) {
        Links.Result r = Links.exec(1, "cmd", "package", "resolve-activity", "--brief", "--user", "0",
                "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", pkg);
        String[] lines = r.out.trim().split("\n");
        String last = lines[lines.length - 1].trim();
        return r.code == 0 && last.matches(Pattern.quote(pkg) + "/[A-Za-z0-9_.$]{1,200}") ? last : null;
    }
}

/** The bridge's option: app-start and app-open, and the window's hooks. */
final class Option_apps implements Option {
    private Apps apps;

    @Override
    public void start(JSONArray can) throws Exception {
        Apps old = apps;
        Apps now = new Apps();
        apps = now;
        if (old != null) old.shut();
        can.put("apps");
    }

    @Override
    public boolean take(String id, String verb, JSONObject m) {
        Apps a = apps;
        if (a == null || !(verb.equals("app-start") || verb.equals("app-open"))) return false;
        a.handle(verb, id, m);
        return true;
    }

    @Override
    public void stop() {
        Apps a = apps;
        apps = null;
        if (a != null) a.shut();
    }

    @Override public void greet() { }
    @Override public void linked() { }
    @Override public boolean up() { Apps a = apps; return a != null && a.up(); }

    @Override
    public void settle() {
        Apps a = apps;
        if (a != null) a.settle();
    }

    @Override
    public void close() {
        Apps a = apps;
        if (a != null) a.close();
    }

    @Override
    public void lost() {
        Apps a = apps;
        if (a != null) a.close();
    }

    @Override
    public void silent() {
        Apps a = apps;
        if (a != null) a.close();
    }

    @Override public void look(boolean unlocked) { Apps a = apps; if (a != null) a.look(unlocked); }
    @Override public void woke() { Apps a = apps; if (a != null) a.woke(); }
    @Override public void slept() { Apps a = apps; if (a != null) a.slept(); }
    @Override public void typing(boolean on, boolean opened) { Apps a = apps; if (a != null) a.typing(on, opened); }
}
