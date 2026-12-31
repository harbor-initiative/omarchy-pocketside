// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content.pm;

import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;
import java.io.IOException;

/** Compile-only: the hidden package manager, the one call the kit's doors make. */
public interface IPackageManager extends IInterface {
    int getPackageUid(String packageName, long flags, int userId) throws IOException;

    abstract class Stub extends Binder implements IPackageManager {
        public static IPackageManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
