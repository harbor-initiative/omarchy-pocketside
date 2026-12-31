// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.provider;

import android.content.ContentResolver;

/** Stand-in for the Android class of this name, used only by the quiet option's tests on a computer. */
public final class Settings {
    public static final class Global {
        public static final String BOOT_COUNT = "boot_count";
        public static volatile int boot = 0;

        public static int getInt(ContentResolver cr, String name, int defValue) {
            return BOOT_COUNT.equals(name) ? boot : defValue;
        }
    }
}
