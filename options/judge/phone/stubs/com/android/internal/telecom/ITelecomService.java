// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package com.android.internal.telecom;

import android.os.IBinder;

/** Compile-only: the hidden telecom service, the call check the judge makes. */
public interface ITelecomService {
    boolean isRinging(String callingPackage);
    boolean isInCall(String callingPackage, String callingFeatureId);

    abstract class Stub {
        public static ITelecomService asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
