// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// A host stand-in for the phone's hidden adb service, for the tests on a computer. Never in a product build.
package android.debug;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/** The list is the file named by PK_UNPAIR_LIST: one entry a line, the MD5 and the listed form, separated by a tab. */
public interface IAdbManager {
    FingerprintAndPairDevice[] getPairedDevices();

    void unpairDevice(String fingerprint);

    final class Stub {
        public static IAdbManager asInterface(android.os.IBinder binder) { return new Host(); }
    }

    /** Like the phone's adb here: it removes an entry by its MD5 form only; the listed form does nothing. */
    final class Host implements IAdbManager {
        private final Path file = Paths.get(System.getenv("PK_UNPAIR_LIST"));

        private List<String[]> entries() throws IOException {
            List<String[]> out = new ArrayList<>();
            for (String line : Files.readAllLines(file, StandardCharsets.UTF_8)) {
                if (!line.isEmpty()) out.add(line.split("\t", 2));
            }
            return out;
        }

        public FingerprintAndPairDevice[] getPairedDevices() {
            try {
                List<String[]> all = entries();
                FingerprintAndPairDevice[] out = new FingerprintAndPairDevice[all.size()];
                for (int i = 0; i < out.length; i++) out[i] = new FingerprintAndPairDevice(all.get(i)[1]);
                return out;
            } catch (IOException e) { throw new IllegalStateException(e); }
        }

        public void unpairDevice(String fingerprint) {
            try {
                List<String> kept = new ArrayList<>();
                for (String[] e : entries()) {
                    if (!e[0].equalsIgnoreCase(fingerprint)) kept.add(e[0] + "\t" + e[1]);
                }
                Files.write(file, kept, StandardCharsets.UTF_8);
            } catch (IOException e) { throw new IllegalStateException(e); }
        }
    }
}
