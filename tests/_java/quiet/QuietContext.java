// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.AlarmManager;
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

/** The app's context for the quiet option's tests: preferences in memory and the services it asks for. */
final class QuietContext extends Context {
    final Map<String, MapPrefs> prefs = new HashMap<>();
    final PowerManager power = new PowerManager();
    final ConnectivityManager connectivity = new ConnectivityManager();
    final PackageManager packages = new PackageManager("0.1.0");
    final ContentResolver resolver = new ContentResolver();
    final List<BroadcastReceiver> receivers = Collections.synchronizedList(new ArrayList<>());

    @Override public Context getApplicationContext() { return this; }
    @Override public String getPackageName() { return "io.github.harbor_initiative.pocketside"; }
    @Override public PackageManager getPackageManager() { return packages; }
    @Override public ContentResolver getContentResolver() { return resolver; }

    @Override public synchronized SharedPreferences getSharedPreferences(String name, int mode) {
        return prefs.computeIfAbsent(name, k -> new MapPrefs());
    }

    @Override public <T> T getSystemService(Class<T> serviceClass) {
        if (serviceClass == PowerManager.class) return serviceClass.cast(power);
        if (serviceClass == ConnectivityManager.class) return serviceClass.cast(connectivity);
        if (serviceClass == NotificationManager.class) return serviceClass.cast(new NotificationManager());
        if (serviceClass == AlarmManager.class) return serviceClass.cast(new AlarmManager());
        throw new IllegalArgumentException(serviceClass.getName());
    }

    @Override public Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter) {
        receivers.add(receiver);
        return null;
    }

    @Override public void unregisterReceiver(BroadcastReceiver receiver) { receivers.remove(receiver); }

    @Override public ComponentName startForegroundService(Intent service) { return service.getComponent(); }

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
            @Override public Editor putString(String key, String value) { map.put(key, value); return this; }
            @Override public Editor putInt(String key, int value) { map.put(key, value); return this; }
            @Override public Editor putLong(String key, long value) { map.put(key, value); return this; }
            @Override public Editor putBoolean(String key, boolean value) { map.put(key, value); return this; }
            @Override public Editor remove(String key) { map.remove(key); return this; }
            @Override public Editor clear() { map.clear(); return this; }
            @Override public boolean commit() { return true; }
            @Override public void apply() { }
        }
    }
}
