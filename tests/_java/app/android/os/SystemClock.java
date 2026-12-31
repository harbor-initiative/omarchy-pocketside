// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class SystemClock {
    public static long elapsedRealtime() { return System.nanoTime() / 1_000_000L; }
    public static long uptimeMillis() { return System.nanoTime() / 1_000_000L; }
}
