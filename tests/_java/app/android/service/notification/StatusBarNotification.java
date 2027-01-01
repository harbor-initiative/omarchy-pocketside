// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.service.notification;

import android.app.Notification;
import android.os.UserHandle;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class StatusBarNotification {
    private final String pkg, key, groupKey;
    private final long postTime;
    private final Notification notification;
    private final UserHandle user;
    private final boolean clearable;

    public StatusBarNotification(String pkg, String key, String groupKey, long postTime, Notification notification,
            UserHandle user, boolean clearable) {
        this.pkg = pkg;
        this.key = key;
        this.groupKey = groupKey == null ? key : groupKey;      // as Android does: ungrouped is a group of one
        this.postTime = postTime;
        this.notification = notification;
        this.user = user;
        this.clearable = clearable;
    }

    public String getPackageName() { return pkg; }

    public String getKey() { return key; }

    public String getGroupKey() { return groupKey; }

    public long getPostTime() { return postTime; }

    public Notification getNotification() { return notification; }

    public UserHandle getUser() { return user; }

    public boolean isClearable() { return clearable; }
}
