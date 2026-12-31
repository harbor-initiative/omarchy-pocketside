// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content.pm;

import android.os.IInterface;

/** Compile-only: the hidden package manager, the one call the lock option makes. */
public interface IPackageManager extends IInterface {
    int getPackageUid(String packageName, long flags, int userId);
}
