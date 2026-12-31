// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;

import java.util.List;

/**
 * Switches the app components of the options with the options the computer names. All of them are off in the
 * manifest; a component is enabled only while its option is in the last hello.
 */
final class Switches implements Link.Hook {
    private static final String[] OPTIONS = {"apps", "camera", "quiet", "ring"};
    private static final Class<?>[] COMPONENTS = {Door.class, Filming.Stop.class, Quiet.class, Ring.class};

    private Context ctx;

    Switches() { }

    Switches(Context c) { ctx = c; }

    @Override public void start(Link l) {
        if (ctx == null) ctx = l.ctx;
    }

    @Override public void options(List<String> names) {
        Context c = context();
        if (c == null) return;
        for (int i = 0; i < OPTIONS.length; i++) set(c, COMPONENTS[i], names.contains(OPTIONS[i]));
    }

    @Override public void forget(Link l) {
        if (ctx == null && l != null) ctx = l.ctx;
        disableAll();
    }

    @Override public void reset(Context c) {
        if (ctx == null) ctx = c;
        disableAll();
    }

    private Context context() {
        if (ctx != null) return ctx;
        Link l = Link.now();
        return l == null ? null : l.ctx;
    }

    private void disableAll() {
        Context c = context();
        if (c == null) return;
        for (Class<?> component : COMPONENTS) set(c, component, false);
    }

    private static void set(Context c, Class<?> component, boolean on) {
        c.getPackageManager().setComponentEnabledSetting(new ComponentName(c, component),
                on ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                PackageManager.DONT_KILL_APP);
    }
}
