// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.net;

import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class LinkProperties {
    private final String address;
    public LinkProperties(String address) { this.address = address; }
    /** Android: a list of LinkAddress; the app compares the text of it only. */
    public List<String> getLinkAddresses() { return List.of(address); }
}
