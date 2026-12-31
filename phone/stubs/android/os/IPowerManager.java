// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Compile-only: the hidden power service, the calls the core makes (the wake lock is taken by reflection). */
public interface IPowerManager extends IInterface {
    void releaseWakeLock(IBinder lock, int flags);

    abstract class Stub extends Binder implements IPowerManager {
        public static IPowerManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
