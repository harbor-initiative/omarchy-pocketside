// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class KeyguardManager {
    /** Whether the test's phone is locked now. */
    public static volatile boolean locked;

    public boolean isKeyguardLocked() { return locked; }
}
