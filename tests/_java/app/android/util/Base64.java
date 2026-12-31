// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.util;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class Base64 {
    public static final int DEFAULT = 0, NO_WRAP = 2;

    /** Android refuses a character outside the alphabet with IllegalArgumentException("bad base-64"); line breaks, which
     *  the DEFAULT flag writes, are skipped. */
    public static byte[] decode(String text, int flags) {
        try {
            return java.util.Base64.getDecoder().decode(text.replace("\n", "").replace("\r", ""));
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("bad base-64", e);
        }
    }

    public static String encodeToString(byte[] bytes, int flags) {
        if ((flags & NO_WRAP) != 0) return java.util.Base64.getEncoder().encodeToString(bytes);
        return java.util.Base64.getMimeEncoder(76, "\n".getBytes(java.nio.charset.StandardCharsets.US_ASCII)).encodeToString(bytes);
    }
}
