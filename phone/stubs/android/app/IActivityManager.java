// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the hidden activity service, the one call the core makes. */
public interface IActivityManager extends IInterface {
    ContentProviderHolder getContentProviderExternal(String name, int userId, IBinder token, String tag);

    abstract class Stub extends android.os.Binder implements IActivityManager {
        public static IActivityManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
