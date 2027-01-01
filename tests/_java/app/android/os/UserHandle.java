// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class UserHandle {
    public static final UserHandle OWNER = new UserHandle(0);
    private final int id;

    public UserHandle(int id) { this.id = id; }

    @Override public boolean equals(Object o) { return o instanceof UserHandle && ((UserHandle) o).id == id; }

    @Override public int hashCode() { return id; }
}
