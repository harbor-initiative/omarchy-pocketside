// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.os.Bundle;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Activity extends ContextWrapper {
    private Intent intent;
    private boolean finished;

    public Activity() { super(null); }

    /** What the system does when it starts the activity: the base context and the intent that started it. */
    public void attach(Context base, Intent started) {
        attachBaseContext(base);
        intent = started;
    }

    public Intent getIntent() { return intent; }
    public void finish() { finished = true; }
    public boolean isFinishing() { return finished; }
    protected void onCreate(Bundle saved) { }
}
