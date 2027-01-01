// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content.pm;

import android.os.Parcelable;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ApplicationInfo implements Parcelable {
    public final String publicSourceDir;
    public final int icon;

    public ApplicationInfo(String publicSourceDir, int icon) {
        this.publicSourceDir = publicSourceDir;
        this.icon = icon;
    }
}
