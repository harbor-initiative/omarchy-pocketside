// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.hardware.input;

import android.view.InputEvent;

/** Compile-only: the hidden input injector the lock option types PIN keys with. */
public final class InputManagerGlobal {
    public static InputManagerGlobal getInstance() { throw new UnsupportedOperationException(); }
    public boolean injectInputEvent(InputEvent event, int mode, int targetUid) { throw new UnsupportedOperationException(); }
}
