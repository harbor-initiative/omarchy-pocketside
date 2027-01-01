// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.telecom;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class TelecomManager {
    /** The default dialer the test says the phone has; none by default. */
    public static volatile String dialer;
    public String getDefaultDialerPackage() { return dialer; }
}
