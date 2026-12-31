// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.os.PowerManager;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** The app's context, made up for the tests: preferences in memory, the services the link asks for, and a version. */
class FakeContext extends Context {
    static final String PACKAGE = "io.github.harbor_initiative.pocketside";
    final Map<String, MapPrefs> prefs = new HashMap<>();
    final PowerManager power = new PowerManager();
    final ConnectivityManager connectivity = new ConnectivityManager();
    final PackageManager packages;
    final List<BroadcastReceiver> receivers = Collections.synchronizedList(new ArrayList<>());
    /** The sticky battery intent the phone has now: what registerReceiver gives the link's battery receiver at once. */
    volatile Intent sticky;
    /** The content resolver of the phone: the providers of the files the share reads. */
    volatile ContentResolver resolver = new ContentResolver();
    /** Every service started, in order. Each is run at once, as Android starts it, when runServices is set. */
    final List<Intent> started = Collections.synchronizedList(new ArrayList<>());
    volatile boolean runServices = true;
    /** Whether Android has granted ACCESS_LOCAL_NETWORK to this phone (Android 17). */
    volatile boolean localNetwork;
    /** Makes SharedPreferences.Editor.commit() answer false: a write the phone refused. */
    static volatile boolean commitFails;
    /** Called with a key before an editor stores it: a test holds one write while another runs. */
    static volatile java.util.function.Consumer<String> beforePut;

    FakeContext(String version) { packages = new PackageManager(version); }

    @Override public Context getApplicationContext() { return this; }

    @Override public String getPackageName() { return PACKAGE; }

    @Override public PackageManager getPackageManager() { return packages; }

    @Override public synchronized SharedPreferences getSharedPreferences(String name, int mode) {
        return prefs.computeIfAbsent(name, k -> new MapPrefs());
    }

    @Override public <T> T getSystemService(Class<T> serviceClass) {
        if (serviceClass == PowerManager.class) return serviceClass.cast(power);
        if (serviceClass == ConnectivityManager.class) return serviceClass.cast(connectivity);
        if (serviceClass == NotificationManager.class) return serviceClass.cast(new NotificationManager());
        throw new IllegalArgumentException(serviceClass.getName());
    }

    @Override public Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter) {
        receivers.add(receiver);
        return sticky;
    }

    @Override public ContentResolver getContentResolver() { return resolver; }

    @Override public int checkSelfPermission(String permission) {
        if ("android.permission.ACCESS_LOCAL_NETWORK".equals(permission))
            return localNetwork ? 0 : -1;
        return -1;
    }

    /** The words of res/values, as the phone has them (Texts.java, written by the driver for each run). */
    @Override public String getString(int resId, Object... formatArgs) {
        return String.format(Texts.of(resId), formatArgs);
    }

    @Override public ComponentName startForegroundService(Intent service) {
        started.add(service);
        if (runServices) {
            Send s = new Send();
            s.attachBaseContext(this);
            s.onStartCommand(service, 0, started.size());
        }
        return service.getComponent();
    }

    @Override public void unregisterReceiver(BroadcastReceiver receiver) { receivers.remove(receiver); }

    /** Preferences in memory: what the app keeps across its starts. Edits take effect at once. */
    static final class MapPrefs implements SharedPreferences {
        private final Map<String, Object> map = new HashMap<>();

        @Override public synchronized Map<String, ?> getAll() { return new HashMap<>(map); }

        @Override public synchronized String getString(String key, String defValue) {
            Object v = map.get(key);
            return v instanceof String ? (String) v : defValue;
        }

        @Override public synchronized int getInt(String key, int defValue) {
            Object v = map.get(key);
            return v instanceof Integer ? (Integer) v : defValue;
        }

        @Override public synchronized long getLong(String key, long defValue) {
            Object v = map.get(key);
            return v instanceof Long ? (Long) v : defValue;
        }

        @Override public synchronized boolean getBoolean(String key, boolean defValue) {
            Object v = map.get(key);
            return v instanceof Boolean ? (Boolean) v : defValue;
        }

        @Override public Editor edit() { return new Editor(); }

        private final class Editor implements SharedPreferences.Editor {
            @Override public Editor putString(String key, String value) { put(key, value); return this; }
            @Override public Editor putInt(String key, int value) { put(key, value); return this; }
            @Override public Editor putLong(String key, long value) { put(key, value); return this; }
            @Override public Editor putBoolean(String key, boolean value) { put(key, value); return this; }
            @Override public Editor remove(String key) { synchronized (MapPrefs.this) { map.remove(key); } return this; }
            @Override public Editor clear() { synchronized (MapPrefs.this) { map.clear(); } return this; }
            @Override public boolean commit() { return !commitFails; }
            @Override public void apply() { }

            private void put(String key, Object value) {
                java.util.function.Consumer<String> hook = beforePut;
                if (hook != null) hook.accept(key);
                synchronized (MapPrefs.this) { map.put(key, value); }
            }
        }
    }
}
