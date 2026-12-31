// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ComponentName {
    private final String packageName, className;
    public ComponentName(Context pkg, Class<?> cls) { this(pkg.getPackageName(), cls.getName()); }
    public ComponentName(String pkg, String cls) { this.packageName = pkg; this.className = cls; }
    public String getPackageName() { return packageName; }
    public String getClassName() { return className; }
    @Override public String toString() { return packageName + "/" + className; }
}
