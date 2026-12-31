// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package com.android.internal.telecom;

import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the hidden telecom service, the call questions the lock option asks. */
public interface ITelecomService extends IInterface {
    boolean isInCall(String callingPackage, String callingFeatureId);
    boolean isRinging(String callingPackage);

    abstract class Stub extends Binder implements ITelecomService {
        public IBinder asBinder() { throw new UnsupportedOperationException(); }
        public static ITelecomService asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
