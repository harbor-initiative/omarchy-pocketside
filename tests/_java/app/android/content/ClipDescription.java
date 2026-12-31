// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ClipDescription {
    private final CharSequence label;
    private final String[] mimeTypes;
    public ClipDescription(CharSequence label, String[] mimeTypes) {
        this.label = label;
        this.mimeTypes = mimeTypes.clone();
    }
    public CharSequence getLabel() { return label; }
    public String[] getMimeTypes() { return mimeTypes.clone(); }
}
