// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.service.notification;

import android.content.ComponentName;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
 * The notifications the listener sees are the test's list `active`; what it cancels is kept in `cancelled`.
 */
public class NotificationListenerService {
    public static final int REASON_CLICK = 1, REASON_APP_CANCEL = 8, REASON_APP_CANCEL_ALL = 9,
            REASON_LISTENER_CANCEL = 10;
    /** Every request for a rebind, in order. */
    public static final List<ComponentName> rebinds = Collections.synchronizedList(new ArrayList<>());

    public final List<StatusBarNotification> active = Collections.synchronizedList(new ArrayList<>());
    public final List<String> cancelled = Collections.synchronizedList(new ArrayList<>());

    public String getPackageName() { return "io.github.harbor_initiative.pocketside"; }

    public StatusBarNotification[] getActiveNotifications() {
        synchronized (active) { return active.toArray(new StatusBarNotification[0]); }
    }

    public StatusBarNotification[] getActiveNotifications(String[] keys) {
        List<StatusBarNotification> out = new ArrayList<>();
        synchronized (active) {
            for (StatusBarNotification s : active) for (String k : keys) if (s.getKey().equals(k)) out.add(s);
        }
        return out.toArray(new StatusBarNotification[0]);
    }

    public void cancelNotification(String key) {
        cancelled.add(key);
        synchronized (active) { active.removeIf(s -> s.getKey().equals(key)); }
    }

    public static void requestRebind(ComponentName name) { rebinds.add(name); }

    public void onListenerConnected() { }

    public void onListenerDisconnected() { }

    public void onNotificationPosted(StatusBarNotification s) { }

    public void onNotificationRemoved(StatusBarNotification s, RankingMap ranking, int reason) { }

    public void onDestroy() { }

    public static class RankingMap { }
}
