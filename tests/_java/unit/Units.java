// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Checks of single functions of the phone program, for the tests on a computer. Each function is called by reflection,
// so one that is missing is one FAIL line and not a failed build. Never in a product build.

import java.io.File;
import java.lang.reflect.Method;
import java.nio.file.Files;

public class Units {
    static int failed;

    static void check(String what, boolean ok, Object note) {
        String shown = String.valueOf(note).codePoints().mapToObj(c -> c < 128 ? String.valueOf((char) c)
                : String.format("\\u%04x", c)).reduce("", String::concat);
        System.out.println((ok ? "PASS" : "FAIL") + "\t" + what + "\t" + (ok ? "" : shown));
        if (!ok) failed++;
    }

    static Object call(Class<?> c, String name, Object... args) throws Exception {
        for (Method m : c.getDeclaredMethods()) {
            if (!m.getName().equals(name) || m.getParameterCount() != args.length) continue;
            m.setAccessible(true);
            try { return m.invoke(null, args); }
            catch (java.lang.reflect.InvocationTargetException e) { return "threw " + e.getCause(); }
        }
        return "no method " + name;
    }

    static final String CORNERS = "  DisplayDeviceInfo{\"Built-in screen\": 1080 x 2340}\n"
            + "    RoundedCorner{position=TopLeft, radius=113, center=Point(113, 113)}\n"
            + "    RoundedCorner{position=TopRight, radius=99, center=Point(967, 113)}\n"
            + "    RoundedCorner{position=BottomLeft, radius=44, center=Point(44, 2296)}\n";
    static final String NO_CORNERS = "  DisplayDeviceInfo{\"Built-in screen\": 1080 x 2340}\n  mBaseDisplayInfo=x\n";
    static final String ZERO_CORNER = "    RoundedCorner{position=TopLeft, radius=0, center=Point(0, 0)}\n";

    public static void main(String[] a) throws Exception {
        Class<?> status = Class.forName("Status");
        Object corner = call(status, "corner", CORNERS);
        check("corner: the largest radius of the RoundedCorner lines, in px", Integer.valueOf(113).equals(corner), corner);
        Object none = call(status, "corner", NO_CORNERS);
        check("corner: null when no RoundedCorner line is there", none == null, none);
        Object zero = call(status, "corner", ZERO_CORNER);
        check("corner: null when the only radius is 0", zero == null, zero);

        Class<?> options = Class.forName("Options");
        Class<?> bridge = Class.forName("Bridge");
        File dir = new File("/tmp");
        bridge.getDeclaredField("DIR").set(null, dir);
        File own = File.createTempFile("pk-unit-", ".dex", dir);
        own.deleteOnExit();
        Object usable = call(options, "usable", own);
        check("a file of this program's user is usable, in a folder that another user owns", Boolean.TRUE.equals(usable), usable);
        Object theirs = call(options, "usable", new File("/etc/passwd"));
        check("a file that another user owns is not usable", Boolean.FALSE.equals(theirs), theirs);

        int[] wait = (int[]) bridge.getDeclaredField("WAIT").get(null);
        check("the reconnect waits end at 60 s, and no later", wait[wait.length - 1] == 60, wait[wait.length - 1]);
        long silent = bridge.getDeclaredField("SILENT_MS").getLong(null);
        check("the silence limit is about 270 s: the computer pings every 240 s", silent >= 240_000 && silent <= 300_000, silent);
        int stall = Class.forName("Transfers").getDeclaredField("STALL").getInt(null);
        check("a data stream that stands still is closed after 10 to 60 s", stall >= 10_000 && stall <= 60_000, stall);

        File sub = java.nio.file.Files.createTempDirectory(dir.toPath(), "pk-unit-").toFile();
        sub.deleteOnExit();
        Object inside = call(options, "inside", sub);
        Object self = call(options, "inside", dir);
        check("a folder strictly inside the program's folder is inside; the folder itself is not",
                Boolean.TRUE.equals(inside) && Boolean.FALSE.equals(self), inside + " " + self);

        Object stallShort = call(bridge, "stallMs", 100);
        Object stallLong = call(bridge, "stallMs", 65536);
        check("a write's stall limit is 10 s, and 1 s more for each 4 KB of the line",
                Long.valueOf(10_000).equals(stallShort) && Long.valueOf(26_000).equals(stallLong), stallShort + " " + stallLong);

        Class<?> window = Class.forName("Window");
        window.getDeclaredField("failures").setInt(null, 29);
        window.getDeclaredField("drawing").setBoolean(null, true);
        call(window, "close");
        check("the alert permission's helper gives up after 30 failed tries",
                window.getDeclaredField("drawing").getBoolean(null) == false, window.getDeclaredField("failures").getInt(null));

        Object name = call(status, "clean", "Example\u202ePhone\u0001 name", 40);
        check("a phone name drops control and right-to-left characters", "ExamplePhone name".equals(name), name);
        Object long40 = call(status, "clean", "abcdefghijklmnopqrstuvwxyzabcdefghijklmnopq", 40);
        check("a phone name is at most 40 characters", "abcdefghijklmnopqrstuvwxyzabcdefghijklmn".equals(long40), long40);

        System.out.println(failed == 0 ? "all passed" : failed + " FAILED");
        System.exit(failed == 0 ? 0 : 1);
    }
}
