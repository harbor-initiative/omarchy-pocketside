// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.net;

import android.os.Parcelable;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class Uri implements Parcelable {
    private final String scheme, authority, path;

    private Uri(String scheme, String authority, String path) {
        this.scheme = scheme;
        this.authority = authority;
        this.path = path;
    }

    /** "scheme://authority/path", "scheme:path": the parts Android names. */
    public static Uri parse(String text) {
        int colon = text.indexOf(':');
        if (colon < 0) throw new IllegalArgumentException("no scheme: " + text);
        String scheme = text.substring(0, colon), rest = text.substring(colon + 1);
        if (!rest.startsWith("//")) return new Uri(scheme, null, rest);
        rest = rest.substring(2);
        int slash = rest.indexOf('/');
        return slash < 0 ? new Uri(scheme, rest, "") : new Uri(scheme, rest.substring(0, slash), rest.substring(slash));
    }

    public String getScheme() { return scheme; }
    public String getAuthority() { return authority; }
    public String getPath() { return path; }
    public String getLastPathSegment() {
        int slash = path.lastIndexOf('/');
        return slash < 0 ? path : path.substring(slash + 1);
    }
    @Override public boolean equals(Object o) {
        return o instanceof Uri && java.util.Objects.equals(((Uri) o).scheme, scheme)
                && java.util.Objects.equals(((Uri) o).authority, authority) && java.util.Objects.equals(((Uri) o).path, path);
    }
    @Override public int hashCode() { return java.util.Objects.hash(scheme, authority, path); }
    @Override public String toString() {
        return authority == null ? scheme + ":" + path : scheme + "://" + authority + path;
    }
}
