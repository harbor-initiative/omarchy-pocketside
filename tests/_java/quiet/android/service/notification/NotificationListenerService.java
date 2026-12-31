// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.service.notification;

import android.app.NotificationManager;
import android.content.ComponentName;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Stand-in for the Android class of this name, used only by the quiet option's tests on a computer. */
public class NotificationListenerService {
    public static final int REASON_CLICK = 1, REASON_APP_CANCEL = 8, REASON_APP_CANCEL_ALL = 9,
            REASON_LISTENER_CANCEL = 10;
    public static final List<ComponentName> rebinds = Collections.synchronizedList(new ArrayList<>());
    public static volatile int currentFilter = NotificationManager.INTERRUPTION_FILTER_ALL;
    public static final List<String> requests = Collections.synchronizedList(new ArrayList<>());

    public final List<StatusBarNotification> active = Collections.synchronizedList(new ArrayList<>());
    public final List<String> cancelled = Collections.synchronizedList(new ArrayList<>());

    public String getPackageName() { return "io.github.harbor_initiative.pocketside"; }

    public void requestInterruptionFilter(int filter) {
        requests.add("listener " + filter);
        currentFilter = filter;
    }

    public int getCurrentInterruptionFilter() { return currentFilter; }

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
