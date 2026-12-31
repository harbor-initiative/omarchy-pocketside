// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.widget;

import android.content.Context;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class TextView extends View {
    public final Context context;
    public String text;
    public String hint;
    public float textSize;
    public final List<Object> history = new ArrayList<>();

    public TextView(Context context) { this.context = context; }
    public void setText(CharSequence text) { this.text = text == null ? null : text.toString(); history.add(text); }
    public void setText(int resId) { setText(context.getString(resId)); }
    public void setTextSize(float size) { textSize = size; }
    public void setHint(CharSequence hint) { this.hint = hint == null ? null : hint.toString(); }
    public void setHint(int resId) { setHint(context.getString(resId)); }
    public void setSingleLine(boolean single) { }
    public void setTextIsSelectable(boolean selectable) { }
}
