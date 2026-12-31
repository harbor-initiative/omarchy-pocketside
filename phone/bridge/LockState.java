// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import org.json.*;

/**
 * Says whether the phone is locked, and whether a lock is set at all: after hello, and at each change. It never
 * unlocks and never asks Android to dismiss the lock page. Unknown counts as locked.
 * A change comes from the keyguard's own listener (every Android from 14 to 17) and from a look at each tick of the
 * watchdog, which also catches a change that the listener did not report.
 */
final class LockState {
    private LockState() { }

    /** What was last said; null until hello has been answered on this link. */
    private static Boolean lastLocked, lastSecure;

    /** The one thread that looks: a listener or the watchdog only asks for a look, so neither waits on the link. */
    private static final ScheduledExecutorService lane = Executors.newSingleThreadScheduledExecutor();
    private static ScheduledFuture<?> pending;
    static final long DEBOUNCE_MS = 50;
    /** Guards only the asking: the watchdog asks here, and never waits for a line that is being sent. */
    private static final Object asks = new Object();

    static boolean locked() {
        try { return AndroidDevice.deviceLocked(); }
        catch (Throwable e) {
            try { return AndroidDevice.keyguardLocked(); }
            catch (Throwable f) { return true; }
        }
    }

    static boolean secure() {
        try { return AndroidDevice.deviceSecure(); }
        catch (Throwable e) { return false; }
    }

    /** Called once, at the start: the keyguard tells of its changes from now on. */
    static void listen() throws Exception { AndroidDevice.listenKeyguard(LockState::post); }

    /** Asks for a look on the lane; a look already asked for, not yet made, stands for this one. */
    static void post() {
        synchronized (asks) {
            if (pending != null && !pending.isDone()) return;
            pending = lane.schedule(LockState::check, DEBOUNCE_MS, TimeUnit.MILLISECONDS);
        }
    }

    /** After hello: the answer's lock line, then the changes. */
    static synchronized void greet() {
        lastLocked = lastSecure = null;
        say();
    }

    /** Sends the lock line when it changed since it was last sent, and only after a greet on this link. */
    static synchronized void check() {
        if (lastLocked != null) say();
    }

    static synchronized void lost() { lastLocked = lastSecure = null; }

    /** The options hear of a change of the locked flag only: a change of secure alone is only in the lock line. */
    private static void say() {
        boolean locked = locked(), secure = secure();
        if (lastLocked != null && lastLocked == locked && lastSecure == secure) return;
        boolean lockedChanged = lastLocked != null && lastLocked != locked;
        lastLocked = locked;
        lastSecure = secure;
        Bridge.send(Bridge.obj("type", "lock", "locked", locked, "secure", secure));
        if (lockedChanged) Options.look(!locked);
    }
}
