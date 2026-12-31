// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package com.android.internal.policy;

import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the listener of the device's lock state; the lock option extends its Stub. */
public interface IDeviceLockedStateListener extends IInterface {
    void onDeviceLockedStateChanged(boolean locked);

    abstract class Stub extends Binder implements IDeviceLockedStateListener {
        public IBinder asBinder() { throw new UnsupportedOperationException(); }
    }
}
