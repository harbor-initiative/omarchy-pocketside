// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.widget;

import android.content.Context;
import android.view.View;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Button extends TextView {
    public View.OnClickListener listener;

    public Button(Context context) { super(context); }
    @Override public void setOnClickListener(View.OnClickListener listener) { this.listener = listener; }
    public void click() { if (listener != null) listener.onClick(this); }
}
