// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.util;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class Log {
    /** Every line written, so that a test can look for text that must not be in it. */
    public static final java.util.List<String> kept = java.util.Collections.synchronizedList(new java.util.ArrayList<>());

    public static int i(String tag, String msg) { return write("I", tag, msg); }

    public static int w(String tag, String msg) { return write("W", tag, msg); }

    private static int write(String level, String tag, String msg) {
        String line = level + " " + tag + " " + msg;
        kept.add(line);
        System.err.println(line);
        return 0;
    }
}
