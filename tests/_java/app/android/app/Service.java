// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.ContextWrapper;
import android.content.Intent;
import android.os.IBinder;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public abstract class Service extends ContextWrapper {
    public static final int START_STICKY_COMPATIBILITY = 0, START_STICKY = 1, START_NOT_STICKY = 2;
    public static final int STOP_FOREGROUND_LEGACY = 0, STOP_FOREGROUND_REMOVE = 1, STOP_FOREGROUND_DETACH = 2;
    /** The ids the service stopped itself with, in order: what the tests look at. */
    public final java.util.List<Integer> stopped = java.util.Collections.synchronizedList(new java.util.ArrayList<>());
    private int foregroundId = -1;

    public Service() { super(null); }

    public abstract IBinder onBind(Intent intent);

    public int onStartCommand(Intent intent, int flags, int startId) { return START_STICKY_COMPATIBILITY; }

    public void startForeground(int id, Notification notification) { startForeground(id, notification, 0); }

    public void startForeground(int id, Notification notification, int type) {
        foregroundId = id;
        NotificationManager.record(id, notification);
    }

    public void stopForeground(int flags) {
        if (flags == STOP_FOREGROUND_REMOVE && foregroundId >= 0) NotificationManager.forget(foregroundId);
        foregroundId = -1;
    }

    public void stopForeground(boolean removeNotification) {
        stopForeground(removeNotification ? STOP_FOREGROUND_REMOVE : STOP_FOREGROUND_LEGACY);
    }

    public void onDestroy() { }

    public void stopSelf() { stopSelf(-1); }

    public void stopSelf(int startId) { stopped.add(startId); }
}
