// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.os.IBinder;
import android.os.IInterface;
import java.util.List;

/** Compile-only stand-in for the hidden task service AIDL: the one call the bridge makes. */
public interface IActivityTaskManager extends IInterface {
    List<ActivityManager.RunningTaskInfo> getTasks(int maxNum, boolean filterOnlyVisibleRecents,
            boolean keepIntentExtra, int displayId);

    abstract class Stub extends android.os.Binder implements IActivityTaskManager {
        public static IActivityTaskManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
