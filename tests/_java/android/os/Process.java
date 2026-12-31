// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
package android.os;

import java.nio.file.Files;
import java.nio.file.Paths;

public final class Process {
    public static int myPid() {
        try { return Integer.parseInt(Files.readSymbolicLink(Paths.get("/proc/self")).getFileName().toString()); }
        catch (Exception e) { return -1; }
    }

    public static void killProcess(int pid) {
        try { new ProcessBuilder("kill", "-9", String.valueOf(pid)).start(); } catch (java.io.IOException ignored) { }
    }
}
