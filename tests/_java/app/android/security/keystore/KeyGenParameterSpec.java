// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.security.keystore;

import java.security.spec.AlgorithmParameterSpec;

import javax.security.auth.x500.X500Principal;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class KeyGenParameterSpec implements AlgorithmParameterSpec {
    private final String alias;
    private final int purposes;
    private final AlgorithmParameterSpec algorithm;
    private final String[] digests;
    private final X500Principal subject;

    private KeyGenParameterSpec(Builder b) {
        alias = b.alias;
        purposes = b.purposes;
        algorithm = b.algorithm;
        digests = b.digests;
        subject = b.subject;
    }

    public String getKeystoreAlias() { return alias; }
    public int getPurposes() { return purposes; }
    public AlgorithmParameterSpec getAlgorithmParameterSpec() { return algorithm; }
    public String[] getDigests() { return digests.clone(); }
    public X500Principal getCertificateSubject() { return subject; }

    public static final class Builder {
        private final String alias;
        private final int purposes;
        private AlgorithmParameterSpec algorithm;
        private String[] digests = new String[0];
        private X500Principal subject;

        public Builder(String keystoreAlias, int purposes) {
            if (keystoreAlias == null) throw new NullPointerException("keystoreAlias");
            this.alias = keystoreAlias;
            this.purposes = purposes;
        }
        public Builder setAlgorithmParameterSpec(AlgorithmParameterSpec spec) { algorithm = spec; return this; }
        public Builder setDigests(String... digests) { this.digests = digests.clone(); return this; }
        public Builder setCertificateSubject(X500Principal subject) { this.subject = subject; return this; }
        public KeyGenParameterSpec build() {
            if (subject == null) throw new IllegalStateException("certificate subject not set");
            return new KeyGenParameterSpec(this);
        }
    }
}
