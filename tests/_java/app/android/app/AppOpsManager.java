// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.os.Build;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class AppOpsManager {
    public static final int MODE_ALLOWED = 0, MODE_IGNORED = 1, MODE_ERRORED = 2, MODE_DEFAULT = 3;
    /** The mode the test gives the sensitive-notifications right: allowed when the phone may read login codes. */
    public static volatile int mode = MODE_ALLOWED;

    /** Android refuses an operation name it does not know with IllegalArgumentException, and Android before 15 does
     *  not know this one. */
    public int unsafeCheckOpNoThrow(String op, int uid, String packageName) {
        if (!"android:receive_sensitive_notifications".equals(op) || Build.VERSION.SDK_INT < 35)
            throw new IllegalArgumentException("Unknown operation string: " + op);
        return mode;
    }
}
