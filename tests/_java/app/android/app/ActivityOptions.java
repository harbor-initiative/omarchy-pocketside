// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.os.Bundle;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ActivityOptions {
    public static final int MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED = 0, MODE_BACKGROUND_ACTIVITY_START_ALLOWED = 1,
            MODE_BACKGROUND_ACTIVITY_START_DENIED = 2, MODE_BACKGROUND_ACTIVITY_START_ALLOW_ALWAYS = 3,
            MODE_BACKGROUND_ACTIVITY_START_ALLOW_IF_VISIBLE = 4;
    /** The mode the app last set, for the tests to read. */
    public int startMode = MODE_BACKGROUND_ACTIVITY_START_SYSTEM_DEFINED;
    public static ActivityOptions makeBasic() { return new ActivityOptions(); }
    public ActivityOptions setPendingIntentBackgroundActivityStartMode(int mode) {
        if (mode < 0 || mode > MODE_BACKGROUND_ACTIVITY_START_ALLOW_IF_VISIBLE) throw new IllegalArgumentException("mode " + mode);
        startMode = mode;
        return this;
    }
    public Bundle toBundle() { return new Bundle(); }
}
