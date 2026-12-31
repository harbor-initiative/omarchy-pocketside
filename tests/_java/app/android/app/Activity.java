// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.os.Bundle;

import java.util.ArrayList;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Activity extends ContextWrapper {
    private Intent intent;
    private boolean finished;
    /** The permission requests made, in order. */
    public final List<String[]> requestedPermissions = new ArrayList<>();
    public final List<Integer> requestCodes = new ArrayList<>();
    public final List<Intent> startedActivities = new ArrayList<>();
    public android.view.View contentView;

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
    protected void onNewIntent(Intent intent) { }
    protected void onResume() { }
    public void setContentView(android.view.View view) { contentView = view; }
    public void requestPermissions(String[] permissions, int requestCode) {
        requestedPermissions.add(permissions);
        requestCodes.add(requestCode);
    }
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) { }
    public void runOnUiThread(Runnable action) { action.run(); }
    public void startActivity(Intent intent) { startedActivities.add(intent); }
}
