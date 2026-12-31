// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class PowerManager {
    public static final int PARTIAL_WAKE_LOCK = 1;

    public WakeLock newWakeLock(int levelAndFlags, String tag) { return new WakeLock(tag); }

    /** Whether the screen is on: the alerts tests say so. */
    public boolean isInteractive() { return true; }

    public static class WakeLock {
        private final String tag;
        private boolean held;
        private long since;                 // when the lock was taken, while it is held
        private long until;                 // when a timed hold lapses by itself; Long.MAX_VALUE for an untimed one

        /** Time all locks were held, for the battery check: the finished holds, and the holds now in progress. */
        private static long finished;
        private static final Object TOTAL = new Object();
        private static final java.util.List<WakeLock> all = new java.util.ArrayList<>();

        public WakeLock(String tag) { this.tag = tag; synchronized (all) { all.add(this); } }

        public void setReferenceCounted(boolean value) { }

        public void acquire() { hold(Long.MAX_VALUE); }

        /** As Android: held for the timeout, then let go by itself. A new timeout runs from now. */
        public void acquire(long timeout) {
            hold(timeout);
            new java.util.Timer(true).schedule(new java.util.TimerTask() {
                @Override public void run() { lapse(); }
            }, timeout);
        }

        private synchronized void hold(long timeout) {
            long now = System.nanoTime();
            if (!held) {
                held = true;
                since = now;
                until = Long.MAX_VALUE;
            }
            if (timeout == Long.MAX_VALUE) until = Long.MAX_VALUE;
            else until = Math.max(until == Long.MAX_VALUE ? 0 : until, now + timeout * 1_000_000L);
        }

        private synchronized void lapse() {
            if (held && until != Long.MAX_VALUE && System.nanoTime() >= until) stop();
        }

        private void stop() {
            long now = System.nanoTime();
            synchronized (TOTAL) { finished += now - since; }
            held = false;
            until = 0;
        }

        public synchronized void release() { if (held) stop(); }

        public synchronized boolean isHeld() { return held; }

        /** The total time, in nanoseconds, that the locks have been held so far. */
        public static long heldNanos() {
            long now = System.nanoTime(), total;
            synchronized (TOTAL) { total = finished; }
            java.util.List<WakeLock> locks;
            synchronized (all) { locks = new java.util.ArrayList<>(all); }
            for (WakeLock l : locks) synchronized (l) { if (l.held) total += now - l.since; }
            return total;
        }
    }
}
