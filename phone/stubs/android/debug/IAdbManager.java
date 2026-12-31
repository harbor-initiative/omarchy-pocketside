// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.debug;

/** Compile-only: the hidden adb service that lists and removes paired computers. The phone has the real class; no stub reaches a dex. */
public interface IAdbManager {
    FingerprintAndPairDevice[] getPairedDevices();

    void unpairDevice(String fingerprint);

    abstract class Stub {
        public static IAdbManager asInterface(android.os.IBinder binder) { throw new UnsupportedOperationException(); }
    }
}
