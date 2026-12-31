// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package com.android.internal.policy;

import android.os.IInterface;

/** Compile-only: the keyguard listener; the core extends its Stub. */
public interface IKeyguardLockedStateListener extends IInterface {
    void onKeyguardLockedStateChanged(boolean isKeyguardLocked);

    abstract class Stub extends android.os.Binder implements IKeyguardLockedStateListener {
        public android.os.IBinder asBinder() { throw new UnsupportedOperationException(); }
    }
}
