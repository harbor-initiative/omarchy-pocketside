// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

import java.lang.reflect.Array;
import java.util.HashMap;
import java.util.Map;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Bundle {
    private final Map<String, Object> map = new HashMap<>();

    public Bundle() { }

    /** Stores a value under a key; the tests build notifications with it. */
    public Bundle put(String key, Object value) {
        map.put(key, value);
        return this;
    }

    public boolean containsKey(String key) { return map.containsKey(key); }

    public CharSequence getCharSequence(String key) {
        Object v = map.get(key);
        return v instanceof CharSequence ? (CharSequence) v : null;
    }

    public CharSequence[] getCharSequenceArray(String key) {
        Object v = map.get(key);
        return v instanceof CharSequence[] ? (CharSequence[]) v : null;
    }

    public String getString(String key, String fallback) {
        Object v = map.get(key);
        return v instanceof String ? (String) v : fallback;
    }

    public boolean getBoolean(String key) {
        Object v = map.get(key);
        return v instanceof Boolean && (Boolean) v;
    }

    /** The same signature as the platform's, which has no bound on T: an app compiled against it calls it by its erasure. */
    public <T> T[] getParcelableArray(String key, Class<T> clazz) {
        Object v = map.get(key);
        if (!(v instanceof Parcelable[])) return null;
        Parcelable[] from = (Parcelable[]) v;
        @SuppressWarnings("unchecked")
        T[] out = (T[]) Array.newInstance(clazz, from.length);
        for (int i = 0; i < from.length; i++) out[i] = clazz.cast(from[i]);
        return out;
    }

    public <T> T getParcelable(String key, Class<T> clazz) {
        Object v = map.get(key);
        return clazz.isInstance(v) ? clazz.cast(v) : null;
    }
}
