// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content.pm;

import android.content.ComponentName;
import android.content.res.Resources;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
 * This one replaces the connection tests' copy: it adds the app labels and the pictures of the alerts tests.
 */
public class PackageManager {
    public static final int PERMISSION_GRANTED = 0;
    public static final int PERMISSION_DENIED = -1;
    public static final int COMPONENT_ENABLED_STATE_DEFAULT = 0;
    public static final int COMPONENT_ENABLED_STATE_ENABLED = 1;
    public static final int COMPONENT_ENABLED_STATE_DISABLED = 2;
    public static final int DONT_KILL_APP = 1;

    /** One setComponentEnabledSetting call: which component, the state asked and the flags. */
    public static final class Setting {
        public final ComponentName component;
        public final int state, flags;
        Setting(ComponentName component, int state, int flags) {
            this.component = component;
            this.state = state;
            this.flags = flags;
        }
    }

    /** Every component switch, in order: what the tests look at. */
    public final List<Setting> settings = Collections.synchronizedList(new ArrayList<>());

    public void setComponentEnabledSetting(ComponentName component, int state, int flags) {
        settings.add(new Setting(component, state, flags));
    }

    /** The label of each app, by its package file: the test's own names. */
    public static final Map<String, String> labels = new ConcurrentHashMap<>();
    private final String version;

    public PackageManager(String version) { this.version = version; }

    public PackageInfo getPackageInfo(String packageName, int flags) throws NameNotFoundException {
        PackageInfo info = new PackageInfo();
        info.versionName = version;
        return info;
    }

    public CharSequence getApplicationLabel(ApplicationInfo app) {
        return labels.getOrDefault(app.publicSourceDir, app.publicSourceDir);
    }

    public Resources getResourcesForApplication(ApplicationInfo app) throws NameNotFoundException {
        if (app.publicSourceDir == null || app.publicSourceDir.isEmpty()) throw new NameNotFoundException(app.publicSourceDir);
        return new Resources();
    }

    public static class NameNotFoundException extends Exception {
        public NameNotFoundException(String name) { super(name); }
    }
}
