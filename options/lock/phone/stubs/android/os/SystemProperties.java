// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Compile-only: the hidden system properties the lock option reads for the SIM's state. */
public class SystemProperties {
    public static String get(String key, String def) { return def; }
}
