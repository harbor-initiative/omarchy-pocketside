// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.net.Uri;

import java.net.URLDecoder;
import java.io.UnsupportedEncodingException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * A pairing link from the computer's QR code:
 *   pocketside://pair?v=1&id=16hex&fp=64hex&ep=ipv4:port[,ipv4:port]&token=32hex&exp=unix-seconds
 * Every field is checked strictly; a bad or expired link is refused with a fixed word, never echoing its contents.
 * Every endpoint must be an RFC1918 LAN or link-local (169.254/16) address.
 */
public final class PairingUri {
    /** Set only by the pairing tests so their loopback server can be reached; false in production. */
    static boolean TEST_LOOPBACK = false;
    static final Pattern HEX16 = Pattern.compile("[0-9a-f]{16}");
    static final Pattern HEX32 = Pattern.compile("[0-9a-f]{32}");
    static final Pattern HEX64 = Pattern.compile("[0-9a-f]{64}");
    static final Pattern IPV4_PORT = Pattern.compile("(\\d{1,3}(?:\\.\\d{1,3}){3}):(\\d{1,5})");
    static final Pattern UNIX = Pattern.compile("[1-9][0-9]{0,18}");
    private static final String[] FIELDS = {"v", "id", "fp", "ep", "token", "exp"};

    /** The opaque host id, 16 lowercase hex characters. */
    public final String id;
    /** SHA-256 of the host certificate's DER, 64 lowercase hex characters. */
    public final String fp;
    /** One to four IPv4:port endpoints in the order to try them. */
    public final List<String> endpoints;
    /** The single-use enrollment token, 32 lowercase hex characters. Never stored or logged. */
    public final String token;
    /** Unix seconds after which the link is expired. */
    public final long exp;

    private PairingUri(String id, String fp, List<String> endpoints, String token, long exp) {
        this.id = id;
        this.fp = fp;
        this.endpoints = Collections.unmodifiableList(endpoints);
        this.token = token;
        this.exp = exp;
    }

    public static PairingUri parse(Uri uri) {
        return parse(uri == null ? null : uri.toString());
    }

    public static PairingUri parse(Uri uri, long nowSeconds) {
        return parse(uri == null ? null : uri.toString(), nowSeconds);
    }

    public static PairingUri parse(String raw) {
        return parse(raw, System.currentTimeMillis() / 1000L);
    }

    /** Parses and validates a link, rejecting one that has expired by nowSeconds (or earlier). */
    public static PairingUri parse(String raw, long nowSeconds) {
        if (raw == null || raw.isEmpty()) bad("uri");
        int question = raw.indexOf('?');
        if (question < 0 || raw.indexOf('#') >= 0) bad("uri");
        String head = raw.substring(0, question), query = raw.substring(question + 1);
        if (head.startsWith("pocketside://")) {
            if (!"pocketside://pair".equals(head)) bad("host");
        } else {
            bad("scheme");
        }
        if (query.isEmpty()) bad("uri");

        Map<String, String> found = new HashMap<>();
        String[] parts = query.split("&", -1);
        for (String part : parts) {
            int eq = part.indexOf('=');
            if (eq <= 0) bad("uri");
            String key = part.substring(0, eq), value = decode(part.substring(eq + 1));
            boolean known = false;
            for (String field : FIELDS) known |= field.equals(key);
            if (!known || found.containsKey(key)) bad("uri");
            found.put(key, value);
        }
        for (String field : FIELDS) if (!found.containsKey(field)) bad("uri");

        if (!"1".equals(found.get("v"))) bad("version");
        String id = found.get("id");
        if (!HEX16.matcher(id).matches()) bad("id");
        String fp = found.get("fp");
        if (!HEX64.matcher(fp).matches()) bad("fp");
        String token = found.get("token");
        if (!HEX32.matcher(token).matches()) bad("token");

        String expText = found.get("exp");
        if (!UNIX.matcher(expText).matches()) bad("exp");
        long exp;
        try { exp = Long.parseLong(expText); }
        catch (NumberFormatException e) { bad("exp"); return null; }
        if (exp <= 0) bad("exp");
        if (exp <= nowSeconds) bad("expired");

        String ep = found.get("ep");
        if (ep == null || ep.isEmpty()) bad("ep");
        String[] eps = ep.split(",", -1);
        if (eps.length < 1 || eps.length > 4) bad("ep");
        List<String> endpoints = new ArrayList<>();
        for (String one : eps) {
            java.util.regex.Matcher m = IPV4_PORT.matcher(one);
            if (!m.matches()) bad("ep");
            if (!ipv4(m.group(1)) || !local(m.group(1))) bad("ep");
            String portText = m.group(2);
            if (portText.length() > 1 && portText.charAt(0) == '0') bad("ep");
            int port = Integer.parseInt(portText);
            if (port < 1 || port > 65535) bad("ep");
            endpoints.add(one);
        }
        return new PairingUri(id, fp, endpoints, token, exp);
    }

    public boolean isExpired(long nowSeconds) {
        return exp <= nowSeconds;
    }

    private static String decode(String value) {
        try {
            return URLDecoder.decode(value, "UTF-8");
        } catch (UnsupportedEncodingException e) {
            bad("uri");
            return "";
        } catch (IllegalArgumentException e) {
            bad("uri");
            return "";
        }
    }

    /** The first endpoint's address. */
    public String firstHost() { return hostOf(endpoints.get(0)); }

    /** The first endpoint's port. */
    public int firstPort() { return portOf(endpoints.get(0)); }

    static String hostOf(String endpoint) {
        int colon = endpoint.lastIndexOf(':');
        return endpoint.substring(0, colon);
    }

    static int portOf(String endpoint) {
        return Integer.parseInt(endpoint.substring(endpoint.lastIndexOf(':') + 1));
    }

    /** Whether each endpoint address is private LAN or link-local; loopback only under TEST_LOOPBACK. */
    private static boolean local(String text) {
        String[] octets = text.split("\\.", -1);
        int[] o = new int[4];
        for (int i = 0; i < 4; i++) o[i] = Integer.parseInt(octets[i]);
        if (TEST_LOOPBACK && o[0] == 127) return true;
        return o[0] == 10
                || (o[0] == 172 && o[1] >= 16 && o[1] <= 31)
                || (o[0] == 192 && o[1] == 168)
                || (o[0] == 169 && o[1] == 254);
    }

    private static boolean ipv4(String text) {
        String[] octets = text.split("\\.", -1);
        if (octets.length != 4) return false;
        for (String o : octets) {
            if (o.isEmpty() || o.length() > 3 || (o.length() > 1 && o.charAt(0) == '0')) return false;
            for (int i = 0; i < o.length(); i++) {
                char c = o.charAt(i);
                if (c < '0' || c > '9') return false;
            }
            if (Integer.parseInt(o) > 255) return false;
        }
        return true;
    }

    private static void bad(String word) {
        throw new IllegalArgumentException(word);
    }
}
