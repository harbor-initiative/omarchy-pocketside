// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.view;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class View {
    public interface OnClickListener { void onClick(View v); }
    public void setOnClickListener(OnClickListener listener) { }
    public void setPadding(int left, int top, int right, int bottom) { }
}
