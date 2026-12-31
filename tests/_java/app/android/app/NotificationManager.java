// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.ComponentName;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class NotificationManager {
    public static final int IMPORTANCE_LOW = 2, IMPORTANCE_DEFAULT = 3;
    /** Whether the test's user allows the listener: the right that setup gives and the user may take away. */
    public static volatile boolean granted = true;
    /** Whether the user allows notices from this app at all. */
    public static volatile boolean enabled = true;
    /** Every notice shown, in order, and the channels made: what the tests look at. */
    public static final List<Shown> shown = Collections.synchronizedList(new ArrayList<>());
    public static final List<NotificationChannel> channels = Collections.synchronizedList(new ArrayList<>());

    /** A notice as it was shown: its id and what it says. */
    public static final class Shown {
        public final int id;
        public final Notification notification;
        Shown(int id, Notification notification) {
            this.id = id;
            this.notification = notification;
        }
    }

    /** Records a notice as Service.startForeground shows it. */
    static void record(int id, Notification n) {
        synchronized (shown) { shown.removeIf(s -> s.id == id); }
        shown.add(new Shown(id, n));
    }

    static void forget(int id) {
        synchronized (shown) { shown.removeIf(s -> s.id == id); }
    }

    public boolean isNotificationListenerAccessGranted(ComponentName listener) { return granted; }
    public boolean areNotificationsEnabled() { return enabled; }
    public void createNotificationChannel(NotificationChannel channel) { channels.add(channel); }
    public void notify(int id, Notification notification) { record(id, notification); }
    public void cancel(int id) { forget(id); }
    public void cancel(String tag, int id) { forget(id); }
}
