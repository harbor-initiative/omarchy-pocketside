// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.os.IInterface;

/** Compile-only: the listener of clipboard changes; the core extends its Stub. */
public interface IOnPrimaryClipChangedListener extends IInterface {
    void dispatchPrimaryClipChanged();

    abstract class Stub extends android.os.Binder implements IOnPrimaryClipChangedListener {
        public android.os.IBinder asBinder() { throw new UnsupportedOperationException(); }
    }
}
