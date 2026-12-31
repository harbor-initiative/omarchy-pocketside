// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.view;

import android.os.IBinder;
import android.os.IInterface;
import com.android.internal.policy.IKeyguardLockedStateListener;

/** Compile-only: the hidden window service, the keyguard questions and the keyguard listener of the core. */
public interface IWindowManager extends IInterface {
    boolean isKeyguardLocked();
    void addKeyguardLockedStateListener(IKeyguardLockedStateListener listener);

    abstract class Stub extends android.os.Binder implements IWindowManager {
        public static IWindowManager asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
