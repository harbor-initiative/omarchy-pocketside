// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

/**
 * Android binds this while the user allows notification access, and the binding keeps the process alive. What it is
 * told goes to Alerts. Without the access there is no binding, and nothing is read.
 */
public class Listener extends NotificationListenerService {
    private static volatile Listener bound;

    /** The listener that Android has bound now, or null. */
    static Listener bound() { return bound; }

    @Override public void onListenerConnected() {
        bound = this;
        Alerts.listening(true);
    }

    @Override public void onListenerDisconnected() { unbind(); }

    @Override public void onDestroy() {
        unbind();
        super.onDestroy();
    }

    private void unbind() {
        if (bound != this) return;
        bound = null;
        Alerts.listening(false);
    }

    @Override public void onInterruptionFilterChanged(int filter) {
        Link link = Link.now();
        if (link != null) link.filtered(filter);
    }

    @Override public void onNotificationPosted(StatusBarNotification s) {
        if (Rules.allowed(s.getPackageName(), getPackageName())) Alerts.posted(s);
    }

    @Override public void onNotificationRemoved(StatusBarNotification s, RankingMap ranking, int reason) {
        if (Rules.allowed(s.getPackageName(), getPackageName())) Alerts.removed(s.getKey(), reason);
    }
}
