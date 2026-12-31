// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class NotificationChannel {
    private final String id;
    private final CharSequence name;
    private final int importance;
    public NotificationChannel(String id, CharSequence name, int importance) {
        this.id = id;
        this.name = name;
        this.importance = importance;
    }
    public String getId() { return id; }
    public CharSequence getName() { return name; }
    public int getImportance() { return importance; }
}
