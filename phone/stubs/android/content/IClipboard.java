// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.os.IBinder;
import android.os.IInterface;

/** Compile-only: the hidden clipboard service, the calls the core makes. */
public interface IClipboard extends IInterface {
    ClipData getPrimaryClip(String pkg, String attributionTag, int userId, int deviceId);
    void setPrimaryClip(ClipData clip, String pkg, String attributionTag, int userId, int deviceId);
    void addPrimaryClipChangedListener(IOnPrimaryClipChangedListener listener, String pkg, String attributionTag,
            int userId, int deviceId);

    abstract class Stub extends android.os.Binder implements IClipboard {
        public static IClipboard asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
