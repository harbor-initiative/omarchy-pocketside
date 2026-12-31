// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.ComponentName;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Stand-in for the Android class of this name, used only by the quiet option's tests on a computer. */
public class NotificationManager {
    public static final int IMPORTANCE_LOW = 2, IMPORTANCE_DEFAULT = 3;
    public static final int INTERRUPTION_FILTER_ALL = 1, INTERRUPTION_FILTER_PRIORITY = 2,
            INTERRUPTION_FILTER_NONE = 3, INTERRUPTION_FILTER_ALARMS = 4;
    public static volatile boolean granted = true;
    public static volatile boolean enabled = true;
    public static volatile boolean policy = true;
    public static volatile int filter = INTERRUPTION_FILTER_ALL;
    public static final List<String> requests = Collections.synchronizedList(new ArrayList<>());
    public static final List<Shown> shown = Collections.synchronizedList(new ArrayList<>());
    public static final List<NotificationChannel> channels = Collections.synchronizedList(new ArrayList<>());

    public static final class Shown {
        public final int id;
        public final Notification notification;
        Shown(int id, Notification notification) {
            this.id = id;
            this.notification = notification;
        }
    }

    static void record(int id, Notification n) {
        synchronized (shown) { shown.removeIf(s -> s.id == id); }
        shown.add(new Shown(id, n));
    }

    static void forget(int id) {
        synchronized (shown) { shown.removeIf(s -> s.id == id); }
    }

    public boolean isNotificationListenerAccessGranted(ComponentName listener) { return granted; }
    public boolean areNotificationsEnabled() { return enabled; }
    public boolean isNotificationPolicyAccessGranted() { return policy; }
    public void setInterruptionFilter(int f) {
        requests.add("manager " + f);
        filter = f;
    }
    public void createNotificationChannel(NotificationChannel channel) { channels.add(channel); }
    public void notify(int id, Notification notification) { record(id, notification); }
    public void cancel(int id) { forget(id); }
}
