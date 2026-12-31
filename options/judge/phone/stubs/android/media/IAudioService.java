// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.media;

import android.os.IBinder;

/** Compile-only: the hidden audio service, the sound-mode part of the judge's call check. */
public interface IAudioService {
    int getMode();

    abstract class Stub {
        public static IAudioService asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
