// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.net.Uri;
import android.os.Parcelable;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Intent {
    public static final String ACTION_BATTERY_CHANGED = "android.intent.action.BATTERY_CHANGED";
    public static final String ACTION_SEND = "android.intent.action.SEND";
    public static final String ACTION_SEND_MULTIPLE = "android.intent.action.SEND_MULTIPLE";
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String EXTRA_STREAM = "android.intent.extra.STREAM";
    public static final String EXTRA_TEXT = "android.intent.extra.TEXT";
    public static final int FLAG_GRANT_READ_URI_PERMISSION = 1;

    private String action;
    private ComponentName component;
    private ClipData clip;
    private int flags;
    private Uri data;
    private final Map<String, Object> extras = new HashMap<>();

    public Intent() { }
    public Intent(String action) { this.action = action; }
    public Intent(String action, Uri uri) { this.action = action; this.data = uri; }
    public Intent(Context packageContext, Class<?> cls) { this.component = new ComponentName(packageContext, cls); }

    public Intent putExtra(String name, int value) { extras.put(name, value); return this; }
    public Intent putExtra(String name, boolean value) { extras.put(name, value); return this; }
    public Intent putExtra(String name, String value) { extras.put(name, value); return this; }
    public Intent putExtra(String name, Parcelable value) { extras.put(name, value); return this; }

    public String getAction() { return action; }
    public ComponentName getComponent() { return component; }
    public Uri getData() { return data; }
    public ClipData getClipData() { return clip; }
    public void setClipData(ClipData clip) { this.clip = clip; }
    public Intent addFlags(int flags) { this.flags |= flags; return this; }
    public int getFlags() { return flags; }

    public int getIntExtra(String name, int fallback) {
        Object v = extras.get(name);
        return v instanceof Integer ? (Integer) v : fallback;
    }
    public boolean getBooleanExtra(String name, boolean fallback) {
        Object v = extras.get(name);
        return v instanceof Boolean ? (Boolean) v : fallback;
    }
    public String getStringExtra(String name) {
        Object v = extras.get(name);
        return v instanceof String ? (String) v : null;
    }
    public CharSequence getCharSequenceExtra(String name) {
        Object v = extras.get(name);
        return v instanceof CharSequence ? (CharSequence) v : null;
    }
    /** The signatures are the real ones, so the app's calls link to these (erasure: ArrayList and Object). */
    public <T> ArrayList<T> getParcelableArrayListExtra(String name, Class<? extends T> clazz) {
        Object v = extras.get(name);
        return v instanceof ArrayList ? (ArrayList<T>) v : null;
    }
    public <T> T getParcelableExtra(String name, Class<T> clazz) {
        Object v = extras.get(name);
        return clazz.isInstance(v) ? clazz.cast(v) : null;
    }
}
