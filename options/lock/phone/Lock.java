// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.os.SystemClock;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.NoSuchFileException;
import java.nio.file.Files;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.*;

/**
 * The verbs lock-info, lock-page and unlock, and the lock-seen line. Nothing here is Android: what needs the phone
 * goes through Phone, so this file runs as it is in the tests on a computer.
 *
 * The one rule: a key is sent only while the phone is locked, the link that asked is still there and the phone's own
 * PIN page is in front, all looked at again before each key. The secret is a char[] that is overwritten on every path
 * and is never part of a log line, an answer or an error.
 */
final class Lock {
    static final Set<String> VERBS = new HashSet<>(Arrays.asList("lock-info", "lock-page", "unlock"));
    static final int TRIES = 4;            // wrong ones from here, far from the phone's own limits
    static final int ERASE = 32;           // delete keys: as long as the longest secret
    static final int PAGE_MS = 3000, LAST_MS = 150, ANSWER_MS = 2000, STEP_MS = 20, LOOK_MS = 50;
    static final int WAKING_MS = 400;      // the ready sign came 228 to 326 ms after waking
    static final long PAGE_LOOK_MS = 60_000, PAGE_LOOK_EVERY_MS = 1000;

    /** What only the phone can do. The real one is LockDevice; tests put their own in its place. */
    interface Phone {
        boolean locked() throws Exception;                  // it asks for a PIN, password or pattern now
        boolean secure() throws Exception;                  // it has such a lock at all
        boolean swipe() throws Exception;                   // the lock page is up, if only to be swiped away
        boolean awake() throws Exception;
        boolean inCall() throws Exception;                  // ringing or up
        boolean simLocked();                                // the SIM's own PIN page would take the keys
        boolean page();                                     // the phone's own PIN page takes the keys
        boolean other();                                    // something not of the system's screens takes them
        void watch(Consumer<Boolean> changed) throws Exception;     // told true at an unlocking; throws if it cannot
        void wake() throws Exception;
        void askPage() throws Exception;                    // ask Android for the PIN page, only while locked && secure
        boolean erase();                                    // one delete key; false: not taken
        boolean type(char c);
        boolean enter();
        String dump(String service);                        // dumpsys, "" when it cannot be had
    }

    static Function<String, char[]> chars = String::toCharArray;    // replaced by the tests, to see it wiped

    private final Phone phone;
    private ExecutorService keys;
    private ScheduledExecutorService looks;
    private final AtomicBoolean busy = new AtomicBoolean(), looking = new AtomicBoolean();
    private Object greeted;                // the link that has had a hello: changes are told there
    private String told;
    private volatile boolean stopped;
    private ScheduledFuture<?> pageLook;

    private static Thread daemon(Runnable r) {
        Thread t = new Thread(r, "lock");
        t.setDaemon(true);
        return t;
    }

    /** Throws on a phone where something is missing: then there is no `lock` in `can`. */
    Lock(Phone phone) throws Exception {
        this.phone = phone;
        phone.locked(); phone.secure(); phone.swipe(); phone.awake(); phone.inCall(); phone.simLocked();
        keys = Executors.newSingleThreadExecutor(Lock::daemon);
        looks = Executors.newSingleThreadScheduledExecutor(Lock::daemon);
        phone.watch(this::changed);
        changed(false);                    // unlocked while we were not running: the count starts again
    }

    // ---------- the lock-seen line and the count of wrong tries

    /** A listener spoke. Window changes come in bursts, so they are looked at together a moment later. */
    private void changed(boolean unlocked) {
        if (stopped) return;
        if (unlocked) {
            try { looks.execute(this::clear); }          // at once: locked again a moment later, it was still unlocked
            catch (RejectedExecutionException ignored) { }
        }
        if (looking.compareAndSet(false, true)) {
            try {
                looks.schedule(() -> { looking.set(false); look(); }, LOOK_MS, TimeUnit.MILLISECONDS);
            } catch (RejectedExecutionException e) {
                looking.set(false);
            }
        }
    }

    private synchronized void look() {
        try {
            boolean locked = phone.locked();
            if (!locked) clear();
            if (greeted == null || greeted != Bridge.controlOut) return;
            JSONObject o = Bridge.obj("type", "lock-seen", "locked", locked, "awake", phone.awake(),
                    "secure", phone.secure());
            if (o.toString().equals(told)) return;
            told = o.toString();
            Bridge.send(o);
        } catch (Throwable e) {
            Bridge.log("lock state not read: " + e.getClass().getSimpleName());
        }
    }

    /** After the answer to each hello: the state, whether or not it was told on an older link. */
    synchronized void greet() {
        if (stopped) return;
        greeted = Bridge.controlOut;
        told = null;
        look();
    }

    /** The phone woke or slept: its lock state is told again without waiting for a listener. */
    void poke() {
        if (stopped) return;
        try { looks.execute(this::look); } catch (RejectedExecutionException ignored) { }
    }

    void lost() {
        synchronized (this) {
            stopPageLook();
            greeted = null;
            told = null;
        }
    }

    /** No file: none. A file that cannot be read or is no number: all used up. */
    synchronized int tries() {
        try {
            String s = new String(Files.readAllBytes(Bridge.file("tries").toPath()), StandardCharsets.US_ASCII).trim();
            return s.matches("[0-9]{1,3}") ? Math.min(Integer.parseInt(s), TRIES) : TRIES;
        } catch (NoSuchFileException e) {
            return 0;
        } catch (IOException e) {
            return TRIES;
        }
    }

    private synchronized void save(int n) throws IOException {
        Bridge.write(Bridge.file("tries"), (n + "\n").getBytes(StandardCharsets.US_ASCII));
    }

    private synchronized void clear() {
        try { if (tries() != 0) save(0); }
        catch (IOException e) { Bridge.log("try count not cleared: " + e.getClass().getSimpleName()); }
    }

    // ---------- requests

    private interface Job { JSONObject run() throws Exception; }

    /** Called in turn on the options' thread. */
    boolean take(String id, String verb, JSONObject m) {
        if (!VERBS.contains(verb)) return false;
        Object given = m.remove("secret");              // out of the parsed message at once
        // The String behind it, and the line it came in, are Android's JSON's: those copies cannot be wiped.
        char[] secret = given instanceof String ? chars.apply((String) given) : null;
        boolean handed = false;
        try {
            if (m.length() != 2 || (verb.equals("unlock") ? !printable(secret) : given != null)) {   // id and do
                Bridge.no(id, "bad_argument");
                return true;
            }
            final Object link = Bridge.controlOut;
            if (verb.equals("lock-info")) {
                Bridge.power.execute(() -> answer(id, link, this::info));
                return true;
            }
            if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return true; }
            boolean unlock = verb.equals("unlock");
            if (unlock && !busy.compareAndSet(false, true)) { Bridge.no(id, "busy"); return true; }
            Bridge.wakes++;                             // a screen that just ended must not put the phone to sleep
            keys.execute(() -> answer(id, link, unlock ? () -> unlock(link, secret) : () -> page(link)));
            handed = true;
            return true;
        } catch (Exception e) {
            Bridge.log("lock request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
            return true;
        } finally {
            if (!handed && secret != null) Arrays.fill(secret, '\0');
        }
    }

    private static boolean printable(char[] s) {
        if (s == null || s.length < 4 || s.length > 32) return false;
        for (char c : s) if (c < 0x20 || c > 0x7e) return false;
        return true;
    }

    /** null from the job: the link went, and there is nobody to tell. */
    private void answer(String id, Object link, Job job) {
        JSONObject o;
        try { o = job.run(); }
        catch (Throwable e) {                           // the class only: a message could quote what it was given
            Bridge.log("lock failed: " + e.getClass().getSimpleName());
            o = not("failed");
        }
        if (o == null || !there(link)) return;
        try { Bridge.send(o.put("re", id)); } catch (JSONException ignored) { }
    }

    private static JSONObject ok(Object... more) {
        JSONObject o = Bridge.obj(more);
        try { return o.put("ok", true); } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    private static JSONObject not(String why, Object... more) {
        JSONObject o = Bridge.obj(more);
        try { return o.put("ok", false).put("error", why); } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    private static boolean there(Object link) { return link != null && Bridge.controlOut == link; }

    /** The ready sign: the PIN page takes the keys and the phone is awake. */
    private boolean ready() throws Exception { return phone.awake() && phone.page(); }

    /** A phone we wake is awake because of us: an app window darkens it, and puts it back to sleep. */
    private void wake(boolean slept) throws Exception {
        phone.wake();
        if (slept) Options.woke();
    }

    /** Wake, ask for the PIN page while the phone is locked and secure, and return when it is there, or after 3 s. */
    private void wakeToPage(Object link) throws Exception {
        boolean slept = !phone.awake();
        wake(slept);
        if (phone.locked() && phone.secure()) phone.askPage();
        // a page left up through a sleep still counts as in front for a moment, before the waking covers it
        if (slept) SystemClock.sleep(WAKING_MS);
        for (long end = SystemClock.elapsedRealtime() + PAGE_MS;
             there(link) && phone.locked() && !ready() && SystemClock.elapsedRealtime() < end; )
            SystemClock.sleep(STEP_MS);
    }

    private void awaitOpen(int ms) throws Exception {
        for (long end = SystemClock.elapsedRealtime() + ms; phone.locked() && SystemClock.elapsedRealtime() < end; )
            SystemClock.sleep(STEP_MS);
    }

    private JSONObject info() throws Exception {
        String settings = phone.dump("lock_settings");
        boolean locked = phone.locked();
        if (!locked) clear();
        return ok("locked", locked, "awake", phone.awake(), "kind", kind(settings), "why", why(phone.dump("trust")),
                "wait", waiting(settings), "left", TRIES - tries());
    }

    private JSONObject page(Object link) throws Exception {
        startPageLook(link);
        if (phone.inCall() || phone.simLocked()) return not("phone_only");
        if (!there(link)) return null;
        if (!phone.locked() || !phone.secure()) { wake(!phone.awake()); return ok("page", false); }
        wakeToPage(link);
        if (ready()) return ok("page", true);
        return phone.locked() && phone.other() ? not("phone_only") : ok("page", false);
    }

    private JSONObject unlock(Object link, char[] secret) throws Exception {
        try { return attempt(link, secret); }
        finally {
            stopPageLook();
            Arrays.fill(secret, '\0');
            busy.set(false);                            // before the answer: the next one may follow at once
        }
    }

    private JSONObject attempt(Object link, char[] secret) throws Exception {
        if (!there(link)) return null;
        if (!phone.locked()) return ok("typed", false);                 // the computer must not keep a PIN that was never tried
        if (!phone.secure()) { wake(!phone.awake()); return ok("typed", false); }   // swipe page: nothing is dismissed
        if (tries() >= TRIES) return not("phone_only");
        String settings = phone.dump("lock_settings");
        long wait = waiting(settings);
        if (wait > 0) return not("wait", "seconds", wait);
        if (kind(settings).equals("pattern") || phone.inCall() || phone.simLocked()) return not("phone_only");
        if (!there(link)) return null;
        wakeToPage(link);
        if (!there(link)) return null;
        if (!phone.locked()) return ok("typed", false); // a finger was quicker
        if (!ready()) return not(phone.other() ? "phone_only" : "failed");
        if (phone.inCall()) return not("phone_only");
        // From here on an unlocking is our own doing, not a hand's: if the last key went and it opened.
        boolean[] opened = {false};
        Options.typing(true, false);
        try { return enter(link, secret, opened); }
        finally { Options.typing(false, opened[0]); }
    }

    private JSONObject enter(Object link, char[] secret, boolean[] opened) throws Exception {
        // the field is emptied first: what somebody left in it would make a right PIN wrong
        int before = tries(), last = ERASE + secret.length - 1;
        for (int i = 0; i <= last; i++) {
            if (i == last) {
                // Some phones check at the last character already. So it is counted before that one: whatever
                // happens from here on, link lost or page gone, it was a try.
                try { save(before + 1); }
                catch (IOException e) { return gone(link); }        // not written: not typed, the field is emptied
            }
            if (!there(link)) return null;
            if (!phone.locked()) { clear(); return ok("typed", false); }
            if (!ready()) return gone(link);
            if (!(i < ERASE ? phone.erase() : phone.type(secret[i - ERASE]))) return gone(link);
        }
        awaitOpen(LAST_MS);
        if (!there(link)) return null;
        // opened without Enter: by the last character or by a finger, and nobody can say which
        if (!phone.locked()) { clear(); opened[0] = true; return ok("typed", false); }
        if (!ready()) return gone(link);
        boolean taken = phone.enter();
        awaitOpen(ANSWER_MS);
        if (!phone.locked()) { clear(); opened[0] = true; return ok(); }
        return taken ? not("wrong", "left", Math.max(0, TRIES - before - 1)) : not("failed");
    }

    /** The ready sign went: what was typed is taken out again, if the page is still there to take it. */
    private JSONObject gone(Object link) throws Exception {
        for (int i = 0; i < ERASE && there(link) && phone.locked() && phone.page(); i++)
            if (!phone.erase()) break;
        return not("failed");
    }

    // ---------- a look once a second for 60 s after a lock-page, until an unlock ends

    private synchronized void startPageLook(Object link) {
        stopPageLook();
        final long end = SystemClock.elapsedRealtime() + PAGE_LOOK_MS;
        try {
            pageLook = looks.scheduleAtFixedRate(() -> {
                if (!there(link) || SystemClock.elapsedRealtime() > end) { stopPageLook(); return; }
                look();
            }, PAGE_LOOK_EVERY_MS, PAGE_LOOK_EVERY_MS, TimeUnit.MILLISECONDS);
        } catch (RejectedExecutionException ignored) { }
    }

    private synchronized void stopPageLook() {
        if (pageLook != null) {
            pageLook.cancel(false);
            pageLook = null;
        }
    }

    void stop() {
        stopped = true;
        stopPageLook();
        if (keys != null) keys.shutdownNow();
        if (looks != null) looks.shutdownNow();
    }

    // ---------- what dumpsys says

    private static final Pattern KIND =
            Pattern.compile("(?ms)^\\s*User 0\\s*$.*?^\\s*CredentialType: (PIN|PASSWORD|PATTERN|NONE)\\s*$");
    private static final Pattern STRONG = Pattern.compile("\\(id=0,[^\\n]*strongAuthRequired=0x([0-9a-fA-F]{1,8})");

    /** Not told: a password field takes a PIN too. */
    private String kind(String settings) throws Exception {
        Matcher m = KIND.matcher(settings);
        return m.find() ? m.group(1).toLowerCase(Locale.ROOT) : phone.secure() ? "password" : "none";
    }

    /** Seconds Android still makes its user wait. It lists the end as time since boot, per user:
     *  "userId=0, ..." and below it "lockoutEndTime=PT1H2M3.4S". */
    private static long waiting(String settings) {
        long until = 0;
        String user = "";
        for (String line : settings.split("\n")) {
            String t = line.trim();
            if (t.startsWith("userId=")) user = t;
            else if (user.startsWith("userId=0,") && t.startsWith("lockoutEndTime=PT")) {
                try { until = Math.max(until, Duration.parse(t.substring("lockoutEndTime=".length())).toMillis()); }
                catch (RuntimeException ignored) { }
            }
        }
        long left = until - SystemClock.elapsedRealtime();
        return left > 0 ? (left + 999) / 1000 : 0;
    }

    private static Object why(String trust) {
        Matcher m = STRONG.matcher(trust);
        int flags = m.find() ? Integer.parseUnsignedInt(m.group(1), 16) : 0;
        return (flags & 0x1) != 0 ? "restart" : (flags & 0x10) != 0 ? "days" : JSONObject.NULL;
    }
}

/** The option the bridge loads: lock-info, lock-page and unlock, and the lock-seen line. */
final class Option_lock implements Option {
    private Lock lock;

    @Override
    public synchronized void start(JSONArray can) throws Exception {
        Lock old = lock;
        Lock l = new Lock(new LockDevice());
        lock = l;
        if (old != null) old.stop();
        can.put("lock");
    }

    @Override
    public boolean take(String id, String verb, JSONObject m) throws Exception {
        Lock l;
        synchronized (this) { l = lock; }
        return l != null && l.take(id, verb, m);
    }

    @Override
    public synchronized void stop() {
        Lock l = lock;
        lock = null;
        Lock.chars = String::toCharArray;
        if (l != null) l.stop();
    }

    @Override
    public void greet() {
        Lock l = current();
        if (l != null) l.greet();
    }

    @Override
    public void woke() {
        Lock l = current();
        if (l != null) l.poke();
    }

    @Override
    public void slept() {
        Lock l = current();
        if (l != null) l.poke();
    }

    @Override
    public void lost() {
        Lock l = current();
        if (l != null) l.lost();
    }

    private synchronized Lock current() { return lock; }
}
