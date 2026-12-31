// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;
import java.io.IOException;
import java.util.List;

/** Compile-only: the hidden task service the kit asks for the app in front. */
public interface IActivityTaskManager extends IInterface {
    List<ActivityManager.RunningTaskInfo> getTasks(int maxNum, boolean filterOnlyVisibleRecents,
                                                   boolean keepIntentExtra, int displayId) throws IOException;

    abstract class Stub extends Binder implements IActivityTaskManager {
        public static IActivityTaskManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
