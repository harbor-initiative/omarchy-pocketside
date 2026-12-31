// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.content.pm.PackageManager;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public abstract Context getApplicationContext();
    public abstract String getPackageName();
    public abstract PackageManager getPackageManager();
    public abstract SharedPreferences getSharedPreferences(String name, int mode);
    public abstract <T> T getSystemService(Class<T> serviceClass);
    public abstract Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter);
    public abstract void unregisterReceiver(BroadcastReceiver receiver);
    /** Runtime permissions: the connection tests' context overrides this; by default none is granted. */
    public int checkSelfPermission(String permission) { return -1; }

    /** What the code asks for beyond these is refused, as Android refuses a service it does not have. */
    public ContentResolver getContentResolver() { throw new UnsupportedOperationException("getContentResolver"); }
    public ComponentName startForegroundService(Intent service) { throw new UnsupportedOperationException("startForegroundService"); }
    /** The alerts and share tests give the words of res/values (Texts.java); the connection tests never ask for one. */
    public String getString(int resId, Object... formatArgs) { throw new UnsupportedOperationException("getString"); }
    public String getString(int resId) { return getString(resId, new Object[0]); }
}
