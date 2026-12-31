// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.io.*;
import java.util.*;

/**
 * What the camera needs of the phone, for a program run as the shell user (as DoorsDevice and LockDevice are): the
 * app's notice, the warmth, the battery, the programs, and the look at /proc. Each call runs its own short program,
 * and nothing here stays after it returns.
 */
final class CameraDevice implements Option_camera.Device {
    // the app's notice: package and tag, compared exactly (the list prints USER|PACKAGE|ID|TAG|UID, one a line)
    static final String PACKAGE = "io.github.harbor_initiative.pocketside", TAG = "camera";
    static final int BATTERY_CHARGING = 2, BATTERY_FULL = 5;

    public boolean noticeStands() {
        Links.Result r = Links.exec(2, "cmd", "notification", "list");
        if (r.code != 0) return false;                         // not read in time: not shown, so no camera
        for (String line : r.out.split("\n")) {
            String[] f = line.trim().split("\\|", -1);
            if (f.length >= 5 && f[1].equals(PACKAGE) && f[3].equals(TAG)) return true;
        }
        return false;
    }

    public Integer thermal() {
        Links.Result r = Links.exec(3, "dumpsys", "thermalservice");
        return r.code == 0 ? thermalField(r.out) : null;
    }

    public int[] battery() {
        Links.Result r = Links.exec(3, "dumpsys", "battery");
        if (r.code != 0) return new int[]{-1, 0};
        Integer level = batteryField(r.out, "level:");
        return new int[]{level == null ? -1 : level, plugged(r.out) ? 1 : 0};
    }

    /** "level:", "temperature:" and "status:" count only on a line that starts with exactly two spaces. */
    static Integer batteryField(String text, String key) {
        if (text == null) return null;
        for (String l : text.split("\n")) {
            if (!l.startsWith("  " + key)) continue;
            try { return Integer.parseInt(l.substring(2 + key.length()).trim()); }
            catch (NumberFormatException e) { return null; }
        }
        return null;
    }

    /** Plugged in: the battery's status is charging or full. */
    static boolean plugged(String battery) {
        Integer s = batteryField(battery, "status:");
        return s != null && (s == BATTERY_CHARGING || s == BATTERY_FULL);
    }

    static Integer thermalField(String text) {
        if (text == null) return null;
        for (String l : text.split("\n")) {
            String t = l.trim();
            if (!t.startsWith("Thermal Status:")) continue;
            try { return Integer.parseInt(t.substring("Thermal Status:".length()).trim()); }
            catch (NumberFormatException e) { return null; }
        }
        return null;
    }

    /** A program of the phone with its own class path, output merged; its input is closed at once. */
    public Process program(String classpath, String... argv) throws IOException {
        ProcessBuilder b = new ProcessBuilder(argv).redirectErrorStream(true);
        b.environment().put("CLASSPATH", classpath);
        Process p = b.start();
        p.getOutputStream().close();
        return p;
    }

    public void kill(int pid) { android.os.Process.killProcess(pid); }

    /** The camera's server and its sensor program, as /proc has them now: a command line with their own words. */
    public List<Integer> leftovers() {
        List<Integer> out = new ArrayList<>();
        String[] all = new File("/proc").list();
        if (all == null) return out;
        for (String p : all) {
            if (!p.matches("[0-9]+")) continue;
            String c = Bridge.cmdline(p);
            if ((c.contains(Option_camera.SERVER) && c.contains(Option_camera.FILMING)) || c.contains(Option_camera.TILT)) out.add(Integer.parseInt(p));
        }
        return out;
    }
}
