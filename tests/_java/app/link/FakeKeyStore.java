// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import java.io.InputStream;
import java.io.OutputStream;
import java.security.Key;
import java.security.KeyStore;
import java.security.KeyStoreException;
import java.security.KeyStoreSpi;
import java.security.NoSuchAlgorithmException;
import java.security.Provider;
import java.security.Security;
import java.security.UnrecoverableKeyException;
import java.security.cert.Certificate;
import java.util.Collections;
import java.util.Date;
import java.util.Enumeration;
import java.util.List;

/**
 * The app's Android key store, made up for the tests: the one key the phone keeps, taken from a PKCS12 file that the
 * test made with keytool, and held in memory. It is installed as the provider of "AndroidKeyStore"; `deleteEntry` is
 * what forget does to it, and after that the key is gone.
 */
public final class FakeKeyStore extends KeyStoreSpi {
    static final String ALIAS = "link";
    private static KeyStore backing;
    private static char[] password;
    private static volatile boolean present;

    /** Makes the phone's key the one in the PKCS12 store, and the key store of the app. Call once, first. */
    static void install(KeyStore pkcs12, char[] pass) {
        backing = pkcs12;
        password = pass;
        present = true;
        Security.insertProviderAt(new Provider("pocketside-test", "1", "the app's key store, made up for the tests") {
            {
                put("KeyStore.AndroidKeyStore", FakeKeyStore.class.getName());
            }
        }, 1);
    }

    @Override public void engineLoad(InputStream stream, char[] pass) { }

    @Override public Key engineGetKey(String alias, char[] unused) throws UnrecoverableKeyException, NoSuchAlgorithmException {
        if (!engineContainsAlias(alias)) return null;
        try { return backing.getKey(alias, password); }
        catch (KeyStoreException e) { throw new UnrecoverableKeyException(e.getMessage()); }
    }

    @Override public Certificate[] engineGetCertificateChain(String alias) {
        Certificate c = engineGetCertificate(alias);
        return c == null ? null : new Certificate[]{c};
    }

    @Override public Certificate engineGetCertificate(String alias) {
        if (!engineContainsAlias(alias)) return null;
        try { return backing.getCertificate(alias); }
        catch (KeyStoreException e) { return null; }
    }

    @Override public Date engineGetCreationDate(String alias) { return new Date(0); }

    @Override public void engineSetKeyEntry(String alias, Key key, char[] pass, Certificate[] chain) throws KeyStoreException {
        throw new KeyStoreException("made up for the tests: the app makes its key on the phone");
    }

    @Override public void engineSetKeyEntry(String alias, byte[] key, Certificate[] chain) throws KeyStoreException {
        throw new KeyStoreException("made up for the tests: the app makes its key on the phone");
    }

    @Override public void engineSetCertificateEntry(String alias, Certificate cert) throws KeyStoreException {
        throw new KeyStoreException("made up for the tests: the app makes its key on the phone");
    }

    /** Set by a test: the next delete ends as a process killed in the middle of the wipe would. */
    static volatile boolean killOnDelete;

    @Override public void engineDeleteEntry(String alias) {
        if (killOnDelete) throw new Error("killed in the middle of the wipe");
        present = false;
    }

    @Override public Enumeration<String> engineAliases() {
        return Collections.enumeration(present ? List.of(ALIAS) : List.of());
    }

    @Override public boolean engineContainsAlias(String alias) { return present && ALIAS.equals(alias); }

    @Override public int engineSize() { return present ? 1 : 0; }

    @Override public boolean engineIsKeyEntry(String alias) { return engineContainsAlias(alias); }

    @Override public boolean engineIsCertificateEntry(String alias) { return false; }

    @Override public String engineGetCertificateAlias(Certificate cert) { return present ? ALIAS : null; }

    @Override public void engineStore(OutputStream stream, char[] pass) { }
}
