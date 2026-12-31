// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.util.Log;

import java.io.ByteArrayInputStream;
import java.net.Socket;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.KeyStoreException;
import java.security.MessageDigest;
import java.security.Principal;
import java.security.PrivateKey;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.SecureRandom;
import java.security.spec.ECGenParameterSpec;
import java.util.Arrays;

import javax.net.ssl.KeyManager;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLEngine;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509ExtendedKeyManager;
import javax.net.ssl.X509TrustManager;
import javax.security.auth.x500.X500Principal;

/** This phone's key (in the Android key store, never exported) and the computer's pinned certificate. */
final class Keys {
    static final String ALIAS = "link";

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("settings", Context.MODE_PRIVATE); }

    /** The secret of the alerts' k: 16 random bytes, as hex. The pairing makes it and keeps it with its address, so it is the
     *  same after a restart and forget wipes it with the rest. */
    static String makeSecret() {
        byte[] b = new byte[16];
        new SecureRandom().nextBytes(b);
        return Json.hex(b);
    }

    /** The secret as bytes. One is made here when the pairing did not make one, and kept. */
    static byte[] secret(Context c) throws Exception {
        SharedPreferences p = prefs(c);
        String hex = p.getString("secret", null);
        if (hex == null) {
            hex = makeSecret();
            if (!p.edit().putString("secret", hex).commit()) Log.w(Link.TAG, "the secret was not kept");
        }
        byte[] out = new byte[hex.length() / 2];
        for (int i = 0; i < out.length; i++) out[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16);
        return out;
    }

    static KeyStore store() throws Exception {
        KeyStore s = KeyStore.getInstance("AndroidKeyStore");
        s.load(null);
        return s;
    }

    /** Make the key once. Returns our certificate. */
    static byte[] ensure() throws Exception {
        if (!store().containsAlias(ALIAS)) {
            KeyPairGenerator g = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore");
            g.initialize(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA256,
                            KeyProperties.DIGEST_SHA384, KeyProperties.DIGEST_SHA512)
                    .setCertificateSubject(new X500Principal("CN=pocketside-app"))
                    .build());
            g.generateKeyPair();
        }
        return store().getCertificate(ALIAS).getEncoded();
    }

    static void erase() throws Exception { store().deleteEntry(ALIAS); }

    /** Whether the key is still in the key store. Without it this phone cannot prove who it is. */
    static boolean has() {
        try { return store().containsAlias(ALIAS); }
        catch (Exception e) { return false; }
    }

    static X509Certificate certificate(byte[] der) throws CertificateException {
        return (X509Certificate) CertificateFactory.getInstance("X.509").generateCertificate(new ByteArrayInputStream(der));
    }

    /** The phone's key and certificate for the client side of TLS. */
    private static KeyManager keyManager() throws Exception {
        KeyStore s = store();
        final PrivateKey key = (PrivateKey) s.getKey(ALIAS, null);
        if (key == null) throw new KeyStoreException("the phone's key is gone");
        final X509Certificate mine = (X509Certificate) s.getCertificate(ALIAS);
        return new X509ExtendedKeyManager() {
            public String chooseClientAlias(String[] t, Principal[] p, Socket x) { return ALIAS; }
            public String chooseEngineClientAlias(String[] t, Principal[] p, SSLEngine e) { return ALIAS; }
            public String[] getClientAliases(String t, Principal[] p) { return new String[]{ALIAS}; }
            public String chooseServerAlias(String t, Principal[] p, Socket x) { return null; }
            public String[] getServerAliases(String t, Principal[] p) { return null; }
            public X509Certificate[] getCertificateChain(String a) { return new X509Certificate[]{mine}; }
            public PrivateKey getPrivateKey(String a) { return key; }
        };
    }

    private static SSLSocketFactory socketFactory(KeyManager ours, TrustManager only) throws Exception {
        SSLContext x = SSLContext.getInstance("TLSv1.3");
        x.init(new KeyManager[]{ours}, new TrustManager[]{only}, null);
        return x.getSocketFactory();
    }

    /** TLS 1.3 with our key, accepting exactly the computer's certificate and no other. */
    static SSLSocketFactory factory(String pinnedBase64) throws Exception {
        final byte[] pinned = certificate(Base64.decode(pinnedBase64, Base64.DEFAULT)).getEncoded();
        KeyManager ours = keyManager();
        TrustManager only = new X509TrustManager() {
            public void checkClientTrusted(X509Certificate[] c, String t) throws CertificateException { throw new CertificateException(); }
            public void checkServerTrusted(X509Certificate[] c, String t) throws CertificateException {
                if (c.length == 0 || !Arrays.equals(c[0].getEncoded(), pinned)) throw new CertificateException("not the computer");
            }
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        };
        return socketFactory(ours, only);
    }

    /** Lowercase SHA-256 hex of a certificate's DER. */
    static String fingerprint(byte[] der) throws Exception {
        return Json.hex(MessageDigest.getInstance("SHA-256").digest(der));
    }

    /** TLS 1.3 with our key, accepting only a server whose leaf certificate's DER has exactly this SHA-256 hex. */
    static SSLSocketFactory factoryForFingerprint(final String fingerprintHex) throws Exception {
        if (fingerprintHex == null || !fingerprintHex.matches("[0-9a-f]{64}"))
            throw new CertificateException("bad fingerprint");
        final byte[] want = new byte[32];
        for (int i = 0; i < want.length; i++) want[i] = (byte) Integer.parseInt(fingerprintHex.substring(2 * i, 2 * i + 2), 16);
        ensure();
        KeyManager ours = keyManager();
        TrustManager only = new X509TrustManager() {
            public void checkClientTrusted(X509Certificate[] c, String t) throws CertificateException { throw new CertificateException("client"); }
            public void checkServerTrusted(X509Certificate[] c, String t) throws CertificateException {
                if (c == null || c.length == 0) throw new CertificateException("not the computer");
                byte[] got;
                try { got = MessageDigest.getInstance("SHA-256").digest(c[0].getEncoded()); }
                catch (java.security.NoSuchAlgorithmException e) { throw new CertificateException("digest"); }
                if (!MessageDigest.isEqual(got, want)) throw new CertificateException("not the computer");
            }
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        };
        return socketFactory(ours, only);
    }
}
