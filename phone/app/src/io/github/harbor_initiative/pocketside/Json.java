// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import org.json.JSONObject;

/** The helpers that need nothing from Android: a JSON object from name and value pairs, a text cut to a length, hex. */
final class Json {
    private Json() { }

    /** One JSON object from name and value pairs. */
    static JSONObject of(Object... kv) {
        JSONObject o = new JSONObject();
        try { for (int i = 0; i + 1 < kv.length; i += 2) o.put((String) kv[i], kv[i + 1]); }
        catch (Exception ignored) { }
        return o;
    }

    /** At most max UTF-16 units, never half of a surrogate pair. */
    static String cut(CharSequence c, int max) {
        if (c == null) return "";
        String s = c.toString();
        if (s.length() <= max) return s;
        return s.substring(0, Character.isHighSurrogate(s.charAt(max - 1)) ? max - 1 : max);
    }

    /** Lowercase hex of the bytes, two digits each. */
    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(Character.forDigit(x >> 4 & 15, 16)).append(Character.forDigit(x & 15, 16));
        return s.toString();
    }
}
