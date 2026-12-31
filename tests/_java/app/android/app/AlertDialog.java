// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.Context;
import android.content.DialogInterface;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class AlertDialog implements DialogInterface {
    public static final int BUTTON_POSITIVE = -1, BUTTON_NEGATIVE = -2;
    /** The last dialog shown, for tests to answer. */
    public static AlertDialog last;
    public String title, message;
    public OnClickListener positive, negative;
    public boolean shown, dismissed;

    private AlertDialog() { }

    public void click(int which) {
        OnClickListener l = which == BUTTON_POSITIVE ? positive : negative;
        if (l != null) l.onClick(this, which);
    }

    @Override public void dismiss() { dismissed = true; }
    @Override public void cancel() { dismissed = true; }

    public static final class Builder {
        private final Context context;
        private final AlertDialog dialog = new AlertDialog();

        public Builder(Context context) { this.context = context; }
        public Builder setTitle(int resId) { dialog.title = context.getString(resId); return this; }
        public Builder setMessage(int resId) { dialog.message = context.getString(resId); return this; }
        public Builder setTitle(CharSequence text) { dialog.title = String.valueOf(text); return this; }
        public Builder setMessage(CharSequence text) { dialog.message = String.valueOf(text); return this; }
        public Builder setPositiveButton(int resId, OnClickListener listener) { dialog.positive = listener; return this; }
        public Builder setNegativeButton(int resId, OnClickListener listener) { dialog.negative = listener; return this; }
        public AlertDialog create() { return dialog; }
        public AlertDialog show() {
            dialog.shown = true;
            last = dialog;
            return dialog;
        }
    }
}
