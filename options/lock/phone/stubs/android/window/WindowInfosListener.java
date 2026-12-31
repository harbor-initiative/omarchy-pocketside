// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.window;

import android.util.Pair;
import android.view.InputWindowHandle;

/** Compile-only: the hidden listener of the windows' input order, told of changes by the window service. */
public abstract class WindowInfosListener {
    public static final class DisplayInfo {
    }

    public abstract void onWindowInfosChanged(InputWindowHandle[] all, DisplayInfo[] displays);

    public Pair<InputWindowHandle[], DisplayInfo[]> register() { throw new UnsupportedOperationException(); }
}
