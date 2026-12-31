// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.content.pm.PackageManager;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ContextWrapper extends Context {
    private Context base;

    public ContextWrapper(Context base) { this.base = base; }

    /** Android's attachBaseContext is protected; the stand-in makes it public, so that a test can start a component. */
    public void attachBaseContext(Context base) { this.base = base; }

    @Override public Context getApplicationContext() { return base.getApplicationContext(); }
    @Override public String getPackageName() { return base.getPackageName(); }
    @Override public PackageManager getPackageManager() { return base.getPackageManager(); }
    @Override public SharedPreferences getSharedPreferences(String name, int mode) { return base.getSharedPreferences(name, mode); }
    @Override public <T> T getSystemService(Class<T> serviceClass) { return base.getSystemService(serviceClass); }
    @Override public Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter) {
        return base.registerReceiver(receiver, filter);
    }
    @Override public void unregisterReceiver(BroadcastReceiver receiver) { base.unregisterReceiver(receiver); }
    @Override public ContentResolver getContentResolver() { return base.getContentResolver(); }
    @Override public ComponentName startForegroundService(Intent service) { return base.startForegroundService(service); }
    @Override public String getString(int resId, Object... formatArgs) { return base.getString(resId, formatArgs); }
}
