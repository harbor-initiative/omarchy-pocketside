// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Compile-only: the hidden service lookup. The phone has the real class; no stub reaches a dex. */
public final class ServiceManager {
    public static IBinder getService(String name) { throw new UnsupportedOperationException(); }
}
