// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
package android.os;

public final class SystemClock {
    public static long elapsedRealtime() { return System.nanoTime() / 1_000_000L; }

    public static void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
    }
}
