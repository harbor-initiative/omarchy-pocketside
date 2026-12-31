// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.widget;

import android.content.Context;
import android.view.ViewGroup;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class LinearLayout extends ViewGroup {
    public static final int HORIZONTAL = 0, VERTICAL = 1;
    public int orientation;

    public LinearLayout(Context context) { }
    public void setOrientation(int orientation) { this.orientation = orientation; }
}
