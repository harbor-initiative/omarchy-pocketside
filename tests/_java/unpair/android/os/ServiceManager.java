// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// A host stand-in for the phone's hidden adb service, for the tests on a computer. Never in a product build.
package android.os;

public final class ServiceManager {
    public static IBinder getService(String name) { return new IBinder() { }; }
}
