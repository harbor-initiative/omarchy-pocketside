// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.view;

import java.util.ArrayList;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ViewGroup extends View {
    public final List<View> children = new ArrayList<>();
    public void addView(View child) { children.add(child); }
    public void addView(View child, int index) { children.add(index, child); }
}
