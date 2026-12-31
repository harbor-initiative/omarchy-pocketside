// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.net;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Network {
    private final int id;
    /** Android hands networks out itself; the test makes them with a number. */
    public Network(int id) { this.id = id; }
    @Override public boolean equals(Object o) { return o instanceof Network && ((Network) o).id == id; }
    @Override public int hashCode() { return id; }
    @Override public String toString() { return "net" + id; }
}
