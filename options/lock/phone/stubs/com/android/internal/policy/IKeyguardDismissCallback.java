// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package com.android.internal.policy;

import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the answer to asking the window service for the lock page. */
public interface IKeyguardDismissCallback extends IInterface {
    void onDismissError();
    void onDismissSucceeded();
    void onDismissCancelled();

    abstract class Stub extends Binder implements IKeyguardDismissCallback {
        public IBinder asBinder() { throw new UnsupportedOperationException(); }
    }
}
