// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.media;

import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the hidden audio service, the one call the lock option makes. */
public interface IAudioService extends IInterface {
    int getMode();

    abstract class Stub extends Binder implements IAudioService {
        public IBinder asBinder() { throw new UnsupportedOperationException(); }
        public static IAudioService asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
