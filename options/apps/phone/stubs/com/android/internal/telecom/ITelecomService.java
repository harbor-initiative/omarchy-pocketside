// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package com.android.internal.telecom;

import android.os.IBinder;
import android.os.IInterface;

/** Compile-only stand-in for the hidden telecom service AIDL: the two calls the bridge makes. */
public interface ITelecomService extends IInterface {
    boolean isRinging(String callingPackage);
    boolean isInCall(String callingPackage, String callingFeatureId);

    abstract class Stub extends android.os.Binder implements ITelecomService {
        public static ITelecomService asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
