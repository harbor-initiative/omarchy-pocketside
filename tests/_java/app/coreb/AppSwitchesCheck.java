// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.pm.PackageManager;

import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Checks that the option components are switched with the options hello names, without killing the app. */
public final class AppSwitchesCheck {
    static int passed, failed;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    static PackageManager manager(FakeContext ctx) { return (PackageManager) ctx.getPackageManager(); }

    static Map<String, PackageManager.Setting> take(PackageManager pm) {
        Map<String, PackageManager.Setting> out = new HashMap<>();
        synchronized (pm.settings) {
            for (PackageManager.Setting s : pm.settings)
                out.put(s.component.getClassName().substring(s.component.getClassName().lastIndexOf('.') + 1), s);
            pm.settings.clear();
        }
        return out;
    }

    static boolean allFlags(Map<String, PackageManager.Setting> m, int state) {
        for (PackageManager.Setting s : m.values())
            if (s.state != state || s.flags != PackageManager.DONT_KILL_APP) return false;
        return true;
    }

    public static void main(String[] args) throws Exception {
        try {
            FakeContext ctx = new FakeContext("0.1.0");
            PackageManager pm = manager(ctx);
            Switches sw = new Switches(ctx);
            List<String> all = Arrays.asList("apps", "camera", "quiet", "ring");

            sw.options(all);
            Map<String, PackageManager.Setting> m = take(pm);
            check("all four components are enabled when their options are named, with DONT_KILL_APP",
                    m.size() == 4 && m.keySet().equals(java.util.Set.of("Door", "Filming$Stop", "Quiet", "Ring"))
                    && allFlags(m, PackageManager.COMPONENT_ENABLED_STATE_ENABLED), m);

            sw.options(Arrays.asList("apps", "music"));
            m = take(pm);
            check("music has no component, and the other components are disabled when their options are gone",
                    m.size() == 4 && m.get("Door").state == PackageManager.COMPONENT_ENABLED_STATE_ENABLED
                    && m.get("Filming$Stop").state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                    && m.get("Quiet").state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                    && m.get("Ring").state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                    && m.values().stream().allMatch(x -> x.flags == PackageManager.DONT_KILL_APP), m);

            sw.options(List.of());
            m = take(pm);
            check("an empty options list disables all components",
                    m.size() == 4 && allFlags(m, PackageManager.COMPONENT_ENABLED_STATE_DISABLED), m);

            sw.options(Arrays.asList("quiet"));
            take(pm);
            sw.forget(null);
            m = take(pm);
            check("forget disables all components, with DONT_KILL_APP",
                    m.size() == 4 && allFlags(m, PackageManager.COMPONENT_ENABLED_STATE_DISABLED), m);

            sw.options(Arrays.asList("ring"));
            take(pm);
            sw.reset(ctx);
            m = take(pm);
            check("reset disables all components",
                    m.size() == 4 && allFlags(m, PackageManager.COMPONENT_ENABLED_STATE_DISABLED), m);

            Switches bare = new Switches();
            bare.options(Arrays.asList("apps"));
            check("a Switches without a context and no link does nothing and does not throw", take(pm).isEmpty(), "settings");
            Link.hooks.add(bare);
            Link.start(ctx);
            bare.options(Arrays.asList("camera"));
            m = take(pm);
            check("a Switches without a context takes it from the running link",
                    m.size() == 4 && m.get("Filming$Stop").state == PackageManager.COMPONENT_ENABLED_STATE_ENABLED
                    && m.get("Door").state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED, m);
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
