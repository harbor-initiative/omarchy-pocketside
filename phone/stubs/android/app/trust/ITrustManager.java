// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app.trust;

import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the hidden trust service, the lock questions the core asks. */
public interface ITrustManager extends IInterface {
    boolean isDeviceLocked(int userId, int deviceId);
    boolean isDeviceSecure(int userId, int deviceId);

    abstract class Stub extends android.os.Binder implements ITrustManager {
        public static ITrustManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
