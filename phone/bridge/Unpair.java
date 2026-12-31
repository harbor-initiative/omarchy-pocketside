// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.debug.FingerprintAndPairDevice;
import android.debug.IAdbManager;
import android.os.ServiceManager;

/**
 * Takes this computer out of the phone's list of paired devices. Run by the setup as the shell user:
 * Unpair KEY MD5 [go]. KEY is the computer's public key (the first word of its line); MD5 is that key's MD5 in colon form.
 * The list names a computer by its key or by the key's MD5, and both are compared. The first line says how many entries
 * are listed and how many match. With go and exactly one match, that entry is removed: first by the form it is listed
 * with, then by its MD5. Prints counts only, never a key, a name or a device.
 */
public final class Unpair {
    private Unpair() { }

    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.out.println("usage: Unpair KEY MD5 [go]");
            return;
        }
        String key = args[0], md5 = args[1];
        IAdbManager m = IAdbManager.Stub.asInterface(ServiceManager.getService("adb"));
        FingerprintAndPairDevice[] all = m.getPairedDevices();
        int hit = 0;
        FingerprintAndPairDevice only = null;
        for (FingerprintAndPairDevice d : all) {
            if (names(d, key, md5)) { hit++; only = d; }
        }
        System.out.println("listed " + all.length + ", matching " + hit);
        if (hit != 1 || args.length < 3 || !args[2].equals("go")) return;
        m.unpairDevice(only.keyFingerprint);                  // the form it is listed with
        Thread.sleep(1500);
        if (report(m, "as listed: ", key, md5) == 0) return;
        m.unpairDevice(md5);                                  // the phone may want the MD5 instead
        Thread.sleep(1500);
        report(m, "as MD5: ", key, md5);
    }

    /** Prints the counts after one removal, and returns how many entries still name this computer. */
    private static int report(IAdbManager m, String label, String key, String md5) throws Exception {
        FingerprintAndPairDevice[] all = m.getPairedDevices();
        int left = 0;
        for (FingerprintAndPairDevice d : all) {
            if (names(d, key, md5)) left++;
        }
        System.out.println(label + "listed " + all.length + ", matching " + left);
        return left;
    }

    /** True when the entry names this computer: its key (the first word of the entry) or the key's MD5. */
    private static boolean names(FingerprintAndPairDevice d, String key, String md5) {
        if (d.keyFingerprint == null) return false;
        String listed = d.keyFingerprint.trim();
        return listed.split("\\s+")[0].equals(key) || listed.equalsIgnoreCase(md5);
    }
}
