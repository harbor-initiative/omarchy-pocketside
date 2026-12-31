// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Base64;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.cert.Certificate;
import java.util.Arrays;

import javax.net.ssl.SSLException;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * Pairs this phone to a computer from a pairing link. The computer is trusted only by the exact SHA-256 fingerprint of
 * its certificate; the token is sent only over that TLS 1.3 connection, after the certificate is verified. No token,
 * link, endpoint or fingerprint is logged or stored.
 */
final class Pairing {
    static final String OK = "ok";
    static final String NEEDS_REPLACE = "replace";
    static final String PERMISSION = "permission";
    static final String EXPIRED = "expired";
    static final String TOKEN = "token";
    static final String PAIR = "pair";
    static final String PROTOCOL = "protocol";
    static final String TLS = "tls";
    static final String UNREACHABLE = "unreachable";
    static final String FAILED = "failed";

    static final int TIMEOUT_MS = 5000, REPLY_MS = 10_000, LINE_MAX = 4096;

    private Pairing() { }

    /** Whether the link is for a different computer than the one this phone has now. */
    static boolean needsReplace(Context c, PairingUri p) {
        String known = Keys.prefs(c).getString("cert", null);
        if (known == null) return false;
        try {
            byte[] der = Base64.decode(known, Base64.DEFAULT);
            Keys.certificate(der);
            return !p.fp.equals(Keys.fingerprint(der));
        } catch (Exception e) {
            return true;
        }
    }

    /** Whether the link's endpoints need Android 17's local-network permission. */
    static boolean needsPermission(PairingUri p) {
        if (p == null || Build.VERSION.SDK_INT < 37) return false;
        for (String endpoint : p.endpoints) if (Setup.lanAddress(PairingUri.hostOf(endpoint))) return true;
        return false;
    }

    /** Whether pairing may open its sockets now: the local-network permission allows LAN endpoints. */
    static boolean allowed(Context c, PairingUri p) {
        if (!needsPermission(p)) return true;
        return c.checkSelfPermission(Link.LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED;
    }

    /**
     * Connects to the endpoints in order, verifies the computer's certificate by fingerprint, sends PAIR and, on OK,
     * stores the pairing and pokes the link. `replace` must be true only after the person confirmed replacing a
     * different computer; without it nothing is sent, wiped or stored.
     */
    static String pair(Context c, PairingUri p, boolean replace) {
        if (p == null) return FAILED;
        if (p.isExpired(System.currentTimeMillis() / 1000L)) return EXPIRED;
        boolean different = needsReplace(c, p);
        if (different && !replace) return NEEDS_REPLACE;
        if (!allowed(c, p)) return PERMISSION;
        if (different && !Link.forgetNow(c)) return FAILED;

        try {
            Keys.ensure();
        } catch (Exception e) {
            return FAILED;
        }

        final SSLSocketFactory factory;
        try {
            factory = Keys.factoryForFingerprint(p.fp);
        } catch (Exception e) {
            return FAILED;
        }

        byte[] hostCert = null;
        String hostid = null;
        for (String endpoint : p.endpoints) {
            String host = PairingUri.hostOf(endpoint);
            int port = PairingUri.portOf(endpoint);
            Socket plain = new Socket();
            SSLSocket s = null;
            boolean sent = false;
            try {
                plain.connect(new InetSocketAddress(host, port), TIMEOUT_MS);
                plain.setTcpNoDelay(true);
                s = (SSLSocket) factory.createSocket(plain, host, port, true);
                s.setEnabledProtocols(new String[]{"TLSv1.3"});
                s.setSoTimeout(TIMEOUT_MS);
                s.startHandshake();

                // The trust manager already pinned it; check the leaf again before anything is written.
                Certificate[] chain = s.getSession().getPeerCertificates();
                if (chain == null || chain.length == 0) return TLS;
                byte[] der = chain[0].getEncoded();
                if (!p.fp.equals(Keys.fingerprint(der))) return TLS;

                s.setSoTimeout(REPLY_MS);
                OutputStream out = s.getOutputStream();
                String mine = Base64.encodeToString(Keys.ensure(), Base64.NO_WRAP);
                out.write(("PAIR " + p.token + " " + mine + "\n").getBytes(StandardCharsets.UTF_8));
                sent = true;
                out.flush();
                String reply = line(s.getInputStream());
                if (reply == null) return PROTOCOL;
                if (reply.startsWith("OK ")) {
                    String id = reply.substring(3).trim();
                    if (id.isEmpty() || id.length() > 64 || id.indexOf(' ') >= 0 || id.indexOf('\t') >= 0)
                        return PROTOCOL;
                    hostCert = der;
                    hostid = id;
                    break;
                }
                if (reply.startsWith("ERR ")) {
                    String word = reply.substring(4).trim();
                    if ("token".equals(word)) return TOKEN;
                    if ("pair".equals(word)) return PAIR;
                    return PROTOCOL;
                }
                return PROTOCOL;                  // after the token is sent, no second endpoint gets it
            } catch (SSLException e) {
                return TLS;                       // wrong certificate: no other identity is tried
            } catch (SocketTimeoutException e) {
                // before PAIR is sent this endpoint may fail over; after it no second endpoint gets the token
                if (sent) return PROTOCOL;
            } catch (IOException e) {
                // before PAIR is sent this endpoint may fail over; after it no second endpoint gets the token
                if (sent) return UNREACHABLE;
            } catch (Exception e) {
                return TLS;
            } finally {
                try { if (s != null) s.close(); else plain.close(); }
                catch (IOException ignored) { }
            }
        }
        if (hostCert == null) return UNREACHABLE;
        return store(c, p, hostCert, hostid);
    }

    /** Stores the pairing the fixed prefs contract reads, preserving the secret only when the computer is unchanged. */
    static String store(Context c, PairingUri p, byte[] hostCert, String hostid) {
        try {
            if (!p.fp.equals(Keys.fingerprint(hostCert))) return TLS;
            SharedPreferences prefs = Keys.prefs(c);
            String previousCert = prefs.getString("cert", null);
            String previousSecret = prefs.getString("secret", null);
            boolean same = false;
            if (previousCert != null) {
                try { same = Arrays.equals(Base64.decode(previousCert, Base64.DEFAULT), hostCert); }
                catch (Exception ignored) { }
            }
            String secret = same && previousSecret != null ? previousSecret : Keys.makeSecret();
            String cert = Base64.encodeToString(hostCert, Base64.NO_WRAP);
            boolean kept = prefs.edit()
                    .putString("host", p.firstHost())
                    .putInt("port", p.firstPort())
                    .putString("cert", cert)
                    .putString("secret", secret)
                    .putString("hostid", hostid)
                    .putString("endpoints", join(p.endpoints))
                    .commit();
            if (!kept) return FAILED;
        } catch (Exception e) {
            return FAILED;
        }
        Link.poke();
        Setup.bind(c);
        return OK;
    }

    private static String join(java.util.List<String> endpoints) {
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < endpoints.size(); i++) {
            if (i > 0) s.append(',');
            s.append(endpoints.get(i));
        }
        return s.toString();
    }

    private static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream(64);
        for (int x; (x = in.read()) >= 0; ) {
            if (x == '\n') return b.toString("UTF-8");
            if (b.size() >= LINE_MAX) throw new IOException("line too long");
            b.write(x);
        }
        return null;
    }
}
