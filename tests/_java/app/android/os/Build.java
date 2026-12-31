// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Build {
    public static class VERSION {
        /** Set by a test: the Android the app believes it runs on. 37 by default, so the blocked-start check runs. */
        public static int SDK_INT = 37;
    }
}
