// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.media;

import android.os.IBinder;
import android.os.IInterface;
import java.util.List;

/** Compile-only stand-in for the hidden audio service AIDL: the calls the bridge makes. */
public interface IAudioService extends IInterface {
    int getMode();
    List<AudioPlaybackConfiguration> getActivePlaybackConfigurations();

    abstract class Stub extends android.os.Binder implements IAudioService {
        public static IAudioService asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
