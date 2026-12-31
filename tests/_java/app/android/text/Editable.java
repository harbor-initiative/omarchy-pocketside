// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.text;

/** Stand-in for the Android interface of this name, for the tests on a computer only. It is never in a product build. */
public interface Editable {
    CharSequence subSequence(int start, int end);
    int length();
}
