// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Stand-in for the Android class of this name, used only by the quiet option's tests on a computer. */
public class AlarmManager {
    public static final int RTC_WAKEUP = 0, RTC = 1, ELAPSED_REALTIME_WAKEUP = 2, ELAPSED_REALTIME = 3;
    /** When false, the exact call throws SecurityException as Android does without the battery exemption. */
    public static volatile boolean allowExact = true;
    public static volatile boolean armed, exact, cancelled;
    public static volatile int type;
    public static volatile long at;
    public static volatile String target;
    public static final List<String> calls = Collections.synchronizedList(new ArrayList<>());

    public void setExactAndAllowWhileIdle(int type, long triggerAtMillis, PendingIntent operation) {
        if (!allowExact) throw new SecurityException("no exact alarm");
        set("exact", type, triggerAtMillis, operation);
        exact = true;
    }

    public void setAndAllowWhileIdle(int type, long triggerAtMillis, PendingIntent operation) {
        set("inexact", type, triggerAtMillis, operation);
        exact = false;
    }

    private static void set(String kind, int t, long when, PendingIntent operation) {
        calls.add(kind);
        type = t;
        at = when;
        target = operation == null ? null : operation.tag;
        armed = true;
        cancelled = false;
    }

    public void cancel(PendingIntent operation) {
        calls.add("cancel");
        armed = false;
        cancelled = true;
    }
}
