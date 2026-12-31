// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.security.keystore;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public abstract class KeyProperties {
    public static final int PURPOSE_SIGN = 4;
    public static final String KEY_ALGORITHM_EC = "EC";
    public static final String DIGEST_NONE = "NONE", DIGEST_SHA256 = "SHA-256", DIGEST_SHA384 = "SHA-384",
            DIGEST_SHA512 = "SHA-512";
}
