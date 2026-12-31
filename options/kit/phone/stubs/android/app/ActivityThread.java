// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.Context;
import android.content.pm.IPackageManager;

/** Compile-only: the hidden entry the kit asks for the system context and package manager. */
public final class ActivityThread {
    public static IPackageManager getPackageManager() { throw new UnsupportedOperationException(); }

    public Context getSystemContext() { throw new UnsupportedOperationException(); }
}
