// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.net;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ConnectivityManager {
    /** The default network now and its addresses: what a callback is told when it registers, as Android tells it. */
    public Network current = new Network(1);
    public String addresses = "192.0.2.2/24";
    /** The callback of the default network. */
    public NetworkCallback callback;

    public void registerDefaultNetworkCallback(NetworkCallback callback) {
        this.callback = callback;
        if (current != null) {
            callback.onAvailable(current);
            callback.onLinkPropertiesChanged(current, new LinkProperties(addresses));
        }
    }

    public void unregisterNetworkCallback(NetworkCallback callback) {
        if (this.callback == callback) this.callback = null;
    }

    /** The test's network events, as Android sends them: a new default network, its addresses changed, or one lost. */
    public void available(Network n, String addresses) {
        current = n;
        this.addresses = addresses;
        callback.onAvailable(n);
        callback.onLinkPropertiesChanged(n, new LinkProperties(addresses));
    }

    public void properties(Network n, String addresses) {
        this.addresses = addresses;
        callback.onLinkPropertiesChanged(n, new LinkProperties(addresses));
    }

    public void lost(Network n) {
        if (n.equals(current)) current = null;
        callback.onLost(n);
    }

    public static class NetworkCallback {
        public NetworkCallback() { }
        public void onAvailable(Network network) { }
        public void onLost(Network network) { }
        public void onLinkPropertiesChanged(Network network, LinkProperties properties) { }
    }
}
