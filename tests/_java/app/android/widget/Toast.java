// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.widget;

import android.content.Context;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Toast {
    public static final int LENGTH_SHORT = 0, LENGTH_LONG = 1;
    /** The text resources of each toast that was shown, in order: what the tests look at. */
    public static final List<Integer> shown = Collections.synchronizedList(new ArrayList<>());
    private final int text;

    private Toast(int text) { this.text = text; }

    public static Toast makeText(Context context, int resId, int duration) {
        if (duration != LENGTH_SHORT && duration != LENGTH_LONG) throw new IllegalArgumentException("duration " + duration);
        return new Toast(resId);
    }

    public void show() { shown.add(text); }
}
