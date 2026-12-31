// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.widget;

import android.content.Context;
import android.text.Editable;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class EditText extends TextView {
    private String value = "";

    public EditText(Context context) { super(context); }

    public Editable getText() {
        final String v = value;
        return new Editable() {
            @Override public CharSequence subSequence(int start, int end) { return v.substring(start, end); }
            @Override public int length() { return v.length(); }
            @Override public String toString() { return v; }
        };
    }

    @Override public void setText(CharSequence text) {
        this.value = text == null ? "" : text.toString();
        super.setText(text);
    }
}
