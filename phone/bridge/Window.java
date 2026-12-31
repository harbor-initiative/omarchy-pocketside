// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.os.SystemClock;
import java.io.File;
import java.io.IOException;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * "Open on phone": Android lets the alerts app start a chat from behind only while it may draw over other apps.
 * That is on for the moment of one click and no longer: off on "close-window", by this program's own timer, when
 * the link drops, and before it leaves. The command is fixed; nothing from the network goes into it.
 * A helper process takes the permission back if this program is killed while it is on, and keeps trying after a close
 * that gave up, so that the permission is not left on by a refusal.
 */
final class Window {
    private Window() { }

    static final int WINDOW_MS = 3000;
    static final int LEAVE_MS = 10_000;                // the most a leave waits for the permission to go back
    static final String DRAW = "cmd appops set io.github.harbor_initiative.pocketside SYSTEM_ALERT_WINDOW ";
    static final ScheduledExecutorService pool = Executors.newSingleThreadScheduledExecutor();   // in order
    static ScheduledFuture<?> closing;
    static boolean drawing;
    static int failures;
    static java.lang.Process helper;       // takes the permission back should this program be killed while it is on

    static void run(Runnable r) { pool.execute(r); }

    /** Once it is off, the helper has nothing left to do: it must not switch off a later click's. */
    static void endHelper() {
        if (helper != null) helper.destroyForcibly();
        helper = null;
    }

    /** True when the permission is allowed. The reply is the caller's: it is sent outside this lock. */
    static synchronized boolean open() {
        if (closing != null) closing.cancel(false);
        drawing = true;
        failures = 0;
        endHelper();
        try {
            helper = new ProcessBuilder("sh", "-c", "sleep 5; i=0; while [ $i -lt 60 ]; do " + DRAW
                    + "default && exit 0; i=$((i+1)); sleep 2; done").redirectErrorStream(true)
                    .redirectOutput(new File("/dev/null")).start();
        } catch (IOException e) { return false; }
        boolean on = Bridge.call((DRAW + "allow").split(" "));
        closing = pool.schedule(Window::close, WINDOW_MS, TimeUnit.MILLISECONDS);
        if (!on) close();
        return on;
    }

    static synchronized void close() {
        if (closing != null) closing.cancel(false);
        if (!drawing) return;
        // tried again for half a minute, not for ever; the helper goes on after that, so the permission still goes back
        if (Bridge.call((DRAW + "default").split(" "))) {
            drawing = false;
            endHelper();
        }
        else if (++failures >= 30) drawing = false;
        else closing = pool.schedule(Window::close, 1, TimeUnit.SECONDS);
    }

    /** Before the program leaves: the permission goes back, tried for up to LEAVE_MS; the helper goes on if it did not. */
    static void leave() {
        for (long end = SystemClock.elapsedRealtime() + LEAVE_MS; ; ) {
            synchronized (Window.class) {
                if (closing != null) closing.cancel(false);
                if (!drawing) return;
                if (Bridge.call((DRAW + "default").split(" "))) {
                    drawing = false;
                    endHelper();
                    return;
                }
            }
            if (SystemClock.elapsedRealtime() >= end) return;
            SystemClock.sleep(1000);
        }
    }
}
