// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Stand-in for the Android class of this name, used only by the quiet option's tests on a computer. */
public final class SystemClock {
    public static volatile long now = 1_000_000L;

    public static long elapsedRealtime() { return now; }
    public static long uptimeMillis() { return now; }
}
