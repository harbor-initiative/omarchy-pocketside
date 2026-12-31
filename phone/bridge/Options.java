// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.io.File;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import android.os.SystemClock;
import org.json.*;

/**
 * What an option may do on the phone. The core calls each hook for every loaded option and names none.
 * Static fields: the program never loads an option's class twice, so a static field an option changes must be put
 * back by stop(); what stop() does not put back stays changed until the program leaves.
 */
interface Option {
    /** Adds what this phone can really do to can; adds nothing when it cannot. A throw stops the option at once. */
    void start(JSONArray can) throws Exception;

    /**
     * true when the verb is this option's (it then answers it, or says why not); false: not mine. Runs on the link's
     * thread: slow work goes to Bridge.work. Answers the request once; a throw after an answer is only logged.
     */
    boolean take(String id, String verb, JSONObject m) throws Exception;

    /** Puts back everything that was changed on the phone. Called once, when the option goes or the program leaves. */
    void stop();

    /** Before the answer to hello. A repeated hello on the same link greets again: it must be harmless to repeat. */
    default void greet() { }
    default void linked() { }                                   // the link is up
    default void lost() { }                                     // the link is gone, or the program leaves: do not wait
    default void silent() { }                                   // 75 s without a word from the computer
    default void close() { }                                    // end what is shown now: a screen stop, a lost link, a leave
    default boolean up() { return false; }                      // a window of this option is on the phone's screen
    default boolean running() { return false; }                 // it needs the link as it is: a new network does not close it
    default void settle() { }                                   // a window that is ending has ended when this returns
    default void look(boolean unlocked) { }                     // the phone's lock changed
    default void woke() { }                                     // the computer woke the phone
    default void slept() { }                                    // the computer put the phone to sleep
    default void typing(boolean on, boolean opened) { }         // the program itself starts or ends an unlock
    /** The folder a put with this name as its folder goes to, inside the program's folder; null when it has none. */
    default File folder(String to) { return null; }
}

/** The options that are loaded now, from the folder of the program, one dex for each name. */
final class Options {
    private Options() { }

    static final Pattern NAME = Pattern.compile("[a-z]{2,12}");
    static final int MAX = 20;
    static final long SLOW_MS = 1000;                                    // a take that takes longer is named in the log

    /** One loaded option, with the names it added to can. */
    private static final class Live {
        final String name;
        final Option option;
        final JSONArray can;
        /** The last answers of up() and running(), read by the watch and the link without a call into the option. */
        volatile boolean up, running;
        /** When the question under way was asked (elapsedRealtime); 0: none is under way. Set and cleared under this. */
        volatile long asked;
        /** The one log line of a question over 10 s: once, until it is answered. */
        boolean overdue;
        volatile boolean gone;
        /** True once this option's stop has been taken: put back only once. Guarded by this. */
        boolean stopped;
        /** One permit for each question: the option's own thread asks, and nothing else is waited for. */
        final Semaphore questions = new Semaphore(0);
        Live(String name, Option option, JSONArray can) { this.name = name; this.option = option; this.can = can; }
        /** Ends the question thread. A question under way is over now: nothing waits for it, and none is asked again. */
        void end() {
            synchronized (this) { gone = true; asked = 0; notifyAll(); }
            questions.release();
        }
    }

    private static volatile List<Live> live = Collections.emptyList();   // replaced whole, never changed in place
    private static final Map<String, Live> starting = new HashMap<>();   // loaded but not yet in live
    private static final Object loading = new Object();                  // waits for a hello that is still loading
    private static boolean helloing;
    private static volatile boolean stopping;                           // the program is leaving: load no more
    private static final Set<String> added = new HashSet<>();            // the dex files given to the class loader
    private static final Set<String> reported = new HashSet<>();         // the faults already in the log, once each
    /** Every call to an option runs on this one thread, one after the other: a call that never returns holds only it. */
    private static final ExecutorService turns = Executors.newSingleThreadExecutor(Options::daemon);
    private static final ScheduledExecutorService clock = Executors.newSingleThreadScheduledExecutor(Options::daemon);
    /** The most a call may take: a take is answered failed after it; a hook or start that is not over is named in the log. */
    static final long CALL_MS = 20_000;
    static final long OVERDUE_MS = 10_000;                               // a window question this old counts as not up
    private static volatile String calling = "";                         // the option whose call is on the thread now
    private static volatile String doing = "";                           // what call is on the options' thread now

    private static Thread daemon(Runnable r) {
        Thread t = new Thread(r, "options");
        t.setDaemon(true);
        return t;
    }

    /** The core's own names, then the names of the loaded options. */
    static JSONArray can() {
        JSONArray all = new JSONArray(Arrays.asList(Links.CAN));
        for (Live l : live) for (int i = 0; i < l.can.length(); i++) all.put(l.can.opt(i));
        return all;
    }

    /**
     * Loads the wanted options that are not loaded yet, and stops the loaded ones that are no longer wanted.
     * Returns the names that could not be loaded. Safe to repeat on the same link.
     */
    static synchronized JSONArray hello(JSONArray wanted) {
        synchronized (loading) { helloing = true; }
        try { return helloLoad(wanted); }
        finally {
            synchronized (loading) { helloing = false; loading.notifyAll(); }
        }
    }

    private static JSONArray helloLoad(JSONArray wanted) {
        LinkedHashSet<String> want = new LinkedHashSet<>();
        JSONArray failed = new JSONArray();
        for (int i = 0; i < wanted.length(); i++) {
            Object n = wanted.opt(i);
            if (n instanceof String) want.add((String) n);
            else failed.put(String.valueOf(n));
        }
        Map<String, Live> have = new HashMap<>();
        for (Live l : live) have.put(l.name, l);
        for (Live l : live) if (!want.contains(l.name)) gone(l);
        List<Live> next = new ArrayList<>();
        for (String name : want) {
            Live l = have.get(name);
            if (l == null) {
                try { l = load(name); }
                catch (Throwable e) { Bridge.log("option " + name + " could not be loaded: " + e.getClass().getSimpleName()); l = null; }
            }
            if (l == null) failed.put(name);
            else next.add(l);
        }
        live = next;
        return failed;
    }

    private static void gone(Live l) {
        l.end();                                      // no more questions while it closes
        callOn(l, "close", o -> o.close());
        callOn(l, "stop", o -> { if (markStopped(l)) o.stop(); });
    }

    /** Takes the one stop of an option; false when stop was already called for it. */
    private static boolean markStopped(Live l) {
        synchronized (l) {
            if (l.stopped) return false;
            l.stopped = true;
            return true;
        }
    }

    /** start on the options' thread, waited for at most CALL_MS: a start that is not over fails the option. */
    private static void startOn(Option o, String name, JSONArray mine) throws Exception {
        Future<?> f = turns.submit(() -> {
            calling = name; doing = "start";
            try { o.start(mine); return null; } finally { doing = ""; }
        });
        try { f.get(CALL_MS, TimeUnit.MILLISECONDS); }
        catch (TimeoutException e) { throw new IllegalStateException("start did not finish within 20 s"); }
        catch (ExecutionException e) {
            Throwable c = e.getCause();
            if (c instanceof Exception) throw (Exception) c;
            throw new IllegalStateException(c);
        }
    }

    /** One call of a loaded option on the options' thread, waited for at most CALL_MS; a call that is over is named. */
    private static void callOn(Live l, String what, Hook h) {
        Future<?> f = turns.submit(() -> {
            calling = l.name; doing = what;
            try { step(l, what, h); } finally { doing = ""; }
        });
        try { f.get(CALL_MS, TimeUnit.MILLISECONDS); }
        catch (TimeoutException e) { Bridge.log("option " + l.name + " " + what + " did not finish within 20 s"); }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        catch (ExecutionException ignored) { }
    }

    /** One step of an option's end. A step that throws is logged, and the steps after it still run. */
    private static void step(Live l, String what, Hook h) {
        try { h.run(l.option); }
        catch (Throwable e) { Bridge.log("option " + l.name + " " + what + " failed: " + e.getClass().getSimpleName()); }
    }

    /** Null when the name is not valid or its dex is not there, or is not the program's own file. */
    private static Live load(String name) throws Exception {
        if (!NAME.matcher(name).matches()) return null;
        File f = Bridge.file("option-" + name + ".dex");
        if (!usable(f)) return null;
        ClassLoader loader = Options.class.getClassLoader();
        if (added.add(f.getPath())) loader.getClass().getMethod("addDexPath", String.class).invoke(loader, f.getPath());
        Option o = (Option) Class.forName("Option_" + name, true, loader).getDeclaredConstructor().newInstance();
        JSONArray mine = new JSONArray();
        Live l = new Live(name, o, mine);
        synchronized (starting) { starting.put(name, l); }
        try {
            startOn(o, name, mine);
            if (l.gone) return null;             // stopped while its start was still running
            if (stopping) {
                if (markStopped(l)) step(l, "stop", x -> x.stop());
                return null;
            }
            File mineFolder = o.folder(name);
            if (mineFolder != null && inside(mineFolder)) Transfers.sweepParts(mineFolder);   // what a broken put left there
        } catch (Throwable e) {                  // it may have changed the phone before it threw: put it back
            if (!l.gone && markStopped(l)) {
                try { o.stop(); }
                catch (Throwable s) { Bridge.log("option " + name + " stop failed: " + s.getClass().getSimpleName()); }
            }
            throw e;
        } finally {
            synchronized (starting) { if (starting.get(name) == l) starting.remove(name); }
        }
        Thread t = new Thread(() -> asker(l), "option " + name);
        t.setDaemon(true);
        t.start();
        refresh(l);                    // after the start, before hello's answer goes out
        return l;
    }

    /** A regular file of this program's user (the process's own uid), that no one else can write to. */
    private static boolean usable(File f) throws Exception {
        Path p = f.toPath();
        if (!Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS) || !Files.isReadable(p)) return false;
        return Files.getOwner(p).equals(Files.getOwner(Paths.get("/proc/self")));
    }

    /** true when the folder is inside the program's folder: a real folder, not a link to somewhere else. */
    static boolean inside(File d) {
        try {
            Path dir = Bridge.DIR.toPath().toRealPath();
            Path real = d.toPath().toRealPath();
            return Files.isDirectory(d.toPath(), LinkOption.NOFOLLOW_LINKS) && real.startsWith(dir) && !real.equals(dir);
        } catch (Exception e) {
            return false;
        }
    }

    /** The folder of the loaded option with this name for a put, when it is inside the program's folder; else null. */
    static File folder(String to) {
        for (Live l : live) {
            if (!l.name.equals(to)) continue;
            try {
                File f = l.option.folder(to);
                return f != null && inside(f) ? f : null;
            } catch (Throwable e) {
                report(l.name, "folder", e);
                return null;
            }
        }
        return null;
    }

    /** Runs a verb that an option may take, on the options' thread: the link's thread does not wait. The first option that
        takes it answers, and when none does the program answers unknown_verb. A take not over after CALL_MS is answered
        failed; its answer that comes later is dropped by Bridge. */
    static void take(String id, String verb, JSONObject m) {
        Bridge.beginTake(id);
        Future<?> f = turns.submit(() -> {
            doing = "take";
            try {
                if (!takeHere(id, verb, m)) Bridge.no(id, "unknown_verb");
            } finally {
                Bridge.endTake(id);
                doing = "";
            }
        });
        clock.schedule(() -> {
            if (f.isDone()) return;
            Bridge.flushHeld(id);                  // an answer the option gave and held: it goes out now
            if (Bridge.timeoutTake(id, f)) {
                Bridge.log("option " + calling + " did not answer within 20 s");
                Bridge.send(Bridge.obj("re", id, "ok", false, "error", "failed"));
            }
        }, CALL_MS, TimeUnit.MILLISECONDS);
    }

    /** true when a loaded option took the verb (answered or failed). Each option checks its own fields. */
    private static boolean takeHere(String id, String verb, JSONObject m) {
        for (Live l : live) {
            calling = l.name;
            long t0 = System.nanoTime();
            boolean mine = true;
            Bridge.hold(id);                       // the answer of this turn goes out after its window is known
            try {
                mine = l.option.take(id, verb, m);
                long ms = (System.nanoTime() - t0) / 1_000_000;
                if (ms > SLOW_MS) Bridge.log("option " + l.name + " took " + ms + " ms in take");
            } catch (Throwable e) {
                Bridge.log("option " + l.name + " failed in take: " + e.getClass().getSimpleName());
                if (!Bridge.answered(id)) Bridge.no(id, "failed");   // an answer already sent stands: no second one
            }
            refresh(l);
            Bridge.release(id);
            if (mine) return true;
        }
        return false;
    }

    static void greet() { eachWait(o -> o.greet()); }
    static void linked() { each(o -> o.linked()); }
    static void lost() { each(o -> o.lost()); }
    static void silent() { each(o -> o.silent()); }
    static void close() { each(o -> o.close()); }
    static void settle() { eachWait(o -> o.settle()); }
    static void woke() { each(o -> o.woke()); }
    static void slept() { each(o -> o.slept()); }
    static void look(boolean unlocked) { each(o -> o.look(unlocked)); }
    static void typing(boolean on, boolean opened) { each(o -> o.typing(on, opened)); }

    /** true when a window of a loaded option is up, as the option last said. Calls no option: the watch needs no wait. */
    static boolean up() {
        for (Live l : live) if (!l.gone && fresh(l) && l.up) return true;
        return false;
    }

    static boolean running() {
        for (Live l : live) if (!l.gone && fresh(l) && l.running) return true;
        return false;
    }

    /** For the watch, once in each round: asks each option, on its own thread, whether its window is up. No option, no thread. */
    static void poll() {
        for (Live l : live) ask(l);
    }

    /** false when a question has been under way for more than 10 s: the option then counts as not up and not running. */
    private static boolean fresh(Live l) {
        long t = l.asked;
        if (t == 0 || SystemClock.elapsedRealtime() - t <= OVERDUE_MS) return true;
        synchronized (l) {
            if (!l.overdue) {
                l.overdue = true;
                Bridge.log("option " + l.name + " has not answered up() for more than 10 s: it counts as not up");
            }
        }
        return false;
    }

    /** Starts a question unless one is under way; false when one is. */
    private static boolean ask(Live l) {
        synchronized (l) {
            if (l.gone || l.asked != 0) return false;
            l.asked = Math.max(1, SystemClock.elapsedRealtime());
        }
        l.questions.release();
        return true;
    }

    /** The option's own thread: answers each question in turn. A call that never returns keeps only this thread. */
    private static void asker(Live l) {
        while (true) {
            try { l.questions.acquire(); }
            catch (InterruptedException e) { return; }
            if (l.gone) return;
            boolean u = false, r = false;
            try { u = l.option.up(); }
            catch (Throwable e) { report(l.name, "up", e); }
            if (l.gone) return;                       // ended while up() ran: do not ask running() after stop()
            try { r = l.option.running(); }
            catch (Throwable e) { report(l.name, "running", e); }
            synchronized (l) {
                if (l.gone) return;
                l.up = u;
                l.running = r;
                l.asked = 0;
                l.overdue = false;
                l.notifyAll();
            }
        }
    }

    /**
     * At the end of a turn of this option, on the options' thread and before its answer goes out: the window as it is
     * now. A question under way may predate the turn, so it is waited for, then a new one is asked. Each wait is a second
     * at most; an option whose question is over 10 s is not waited for.
     */
    private static void refresh(Live l) {
        if (l.gone || !fresh(l)) return;
        waitAnswer(l);
        ask(l);
        waitAnswer(l);
    }

    private static void waitAnswer(Live l) {
        long end = SystemClock.elapsedRealtime() + 1000;
        synchronized (l) {
            while (l.asked != 0 && SystemClock.elapsedRealtime() < end) {
                try { l.wait(Math.max(1, end - SystemClock.elapsedRealtime())); }
                catch (InterruptedException e) { Thread.currentThread().interrupt(); return; }
            }
        }
    }

    /**
     * Before the program leaves: each option's windows end, and each puts back what it changed. Waits for a hello that
     * is loading options, so that an option it loads is stopped too.
     */
    static void stopAll() {
        stopping = true;
        long end = SystemClock.elapsedRealtime() + 2800;      // the program leaves after 3 s at most
        synchronized (loading) {                              // let a start that is nearly done finish and be stopped
            long left;
            while (helloing && (left = end - SystemClock.elapsedRealtime()) > 0) {
                try { loading.wait(Math.min(left, 1500)); } catch (InterruptedException e) { break; }
            }
        }
        List<Live> loaded = new ArrayList<>(live);
        List<Live> beginning;
        synchronized (starting) { beginning = new ArrayList<>(starting.values()); }
        LinkedHashSet<Live> all = new LinkedHashSet<>(loaded);
        all.addAll(beginning);
        for (Live l : all) l.end();                           // no more questions from here on
        // A start still running holds the options' thread: its stop runs here, beside it.
        for (Live l : beginning) {
            if (markStopped(l)) step(l, "stop", o -> o.stop());
        }
        if (loaded.isEmpty()) return;
        Future<?> f = turns.submit(() -> {                    // one after the other with a take still running
            for (Live l : loaded) {
                step(l, "lost", o -> o.lost());
                if (markStopped(l)) step(l, "stop", o -> o.stop());
            }
        });
        boolean finished = false;
        if (doing.equals("take")) {
            long left = end - SystemClock.elapsedRealtime();
            try { f.get(Math.max(1, left), TimeUnit.MILLISECONDS); finished = true; }
            catch (Exception ignored) { }
        } else {
            try { f.get(500, TimeUnit.MILLISECONDS); finished = true; }
            catch (TimeoutException e) {
                if (!doing.equals("take") && !doing.isEmpty()) {    // a close or hook is stuck: stop beside it
                    for (Live l : loaded) {
                        step(l, "lost", o -> o.lost());
                        if (markStopped(l)) step(l, "stop", o -> o.stop());
                    }
                    finished = true;
                }
            } catch (Exception ignored) { finished = true; }
        }
        if (!finished) {
            long left = end - SystemClock.elapsedRealtime();
            try { f.get(Math.max(1, left), TimeUnit.MILLISECONDS); }
            catch (Exception ignored) { }
        }
    }

    private interface Hook { void run(Option o); }

    /** A hook of each option, on the options' thread, without a wait: a call not over after CALL_MS is named in the log. */
    private static void each(Hook h) {
        Future<?> f = turns.submit(() -> {
            doing = "hook";
            try { runEach(h); } finally { doing = ""; }
        });
        clock.schedule(() -> {
            if (!f.isDone()) Bridge.log("option " + calling + " did not finish a call within 20 s");
        }, CALL_MS, TimeUnit.MILLISECONDS);
    }

    /** The same, and the caller waits for it at most CALL_MS: for the hooks whose order the caller depends on. */
    private static void eachWait(Hook h) {
        Future<?> f = turns.submit(() -> {
            doing = "hook";
            try { runEach(h); } finally { doing = ""; }
        });
        try { f.get(CALL_MS, TimeUnit.MILLISECONDS); }
        catch (TimeoutException e) { Bridge.log("option " + calling + " did not finish a call within 20 s"); }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        catch (ExecutionException ignored) { }
    }

    private static void runEach(Hook h) {
        for (Live l : live) {
            calling = l.name;
            try { h.run(l.option); }
            catch (Throwable e) { report(l.name, "hook", e); }
            refresh(l);
        }
    }

    /** One log line for a fault of an option, the first time it happens. */
    private static void report(String name, String what, Throwable e) {
        String key = name + " " + what + " " + e.getClass().getName();
        synchronized (reported) {
            if (!reported.add(key)) return;
        }
        Bridge.log("option " + name + " " + what + " failed: " + e.getClass().getSimpleName());
    }
}
