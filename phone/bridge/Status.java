// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.*;

/** What the phone says of itself: the answer to ping and to hello, the battery, the network and the name. */
final class Status {
    private Status() { }

    static final long BATTERY_MS = 60_000;
    static volatile int level = -1;
    static volatile boolean charging;
    static volatile long batteryAt;
    static final Pattern SIZE = Pattern.compile("(Physical|Override) size: ([0-9]{1,5})x([0-9]{1,5})");

    /** The answer to ping, with the battery as last read. */
    static JSONObject status() {
        return Bridge.obj("build", Bridge.build, "battery", level < 0 ? JSONObject.NULL : level, "charging", charging,
                "net", addresses().contains("wlan0=") ? "wifi" : "cell", "screen", Screen.running(), "sound", true,
                "can", Options.can(), "zone", zone());
    }

    /** The answer to hello: the status, the phone's name, model, Android version, size and dialer. */
    static JSONObject hello(JSONArray failed) {
        String model = clean(AndroidDevice.model(), 40);
        String name = clean(Links.output(4, "settings", "get", "global", "device_name"), 40);
        int[] size = size();
        Integer corner = corner(Links.output(4, "dumpsys", "display"));
        return Bridge.with(status(), "name", name != null ? name : model, "model", model,
                "sdk", AndroidDevice.sdk(),
                "width", size == null ? JSONObject.NULL : size[0],
                "height", size == null ? JSONObject.NULL : size[1],
                "corner", corner == null ? JSONObject.NULL : corner, "dialer", dialer(), "failed", failed);
    }

    private static final Pattern RADIUS = Pattern.compile("RoundedCorner\\{[^}]*radius=([0-9]{1,5})");

    /** The largest rounded-corner radius, in px, from the lines of dumpsys display; null when there is none, or 0. */
    static Integer corner(String dump) {
        if (dump == null) return null;
        int best = 0;
        Matcher m = RADIUS.matcher(dump);
        while (m.find()) best = Math.max(best, Integer.parseInt(m.group(1)));
        return best > 0 ? best : null;
    }

    /** A character that changes how a line of text is read or shown: a control, or a mark that turns the direction. */
    static boolean unsafe(int c) {
        return Character.isISOControl(c) || c == 0x061C || c == 0x200E || c == 0x200F
                || (c >= 0x202A && c <= 0x202E) || (c >= 0x2066 && c <= 0x2069);
    }

    /** The same text with each unsafe character in its place replaced by an underscore. */
    static String underscored(String s) {
        return s.codePoints().map(c -> unsafe(c) ? '_' : c)
                .collect(StringBuilder::new, StringBuilder::appendCodePoint, StringBuilder::append).toString();
    }

    /** A line of text as the phone shows it: no unsafe characters, at most max characters, null when empty. */
    static String clean(String s, int max) {
        if (s == null) return null;
        StringBuilder b = new StringBuilder();
        s.codePoints().filter(c -> !unsafe(c)).limit(max).forEach(b::appendCodePoint);
        String t = b.toString().trim();
        return t.isEmpty() || t.equals("null") ? null : t;
    }

    /** The screen's size in its own portrait pixels, the override when there is one; null when it is not said. */
    static int[] size() {
        String out = Links.output(4, "wm", "size");
        if (out == null) return null;
        int[] found = null;
        for (String l : out.split("\n")) {
            Matcher m = SIZE.matcher(l.trim());
            if (m.matches() && (found == null || m.group(1).equals("Override")))
                found = new int[]{Integer.parseInt(m.group(2)), Integer.parseInt(m.group(3))};
        }
        return found;
    }

    /** The package that holds the dialer role, or null. */
    static String dialer() {
        String out = Links.output(4, "cmd", "role", "get-role-holders", "--user", "0", "android.app.role.DIALER");
        if (out == null) return null;
        String first = out.split("\n")[0].trim();
        return first.matches("[A-Za-z0-9_.]{1,200}") ? first : null;
    }

    /** Starts a fresh battery reading when the last one is older than a minute. */
    static void refresh() {
        if (SystemClock.elapsedRealtime() - batteryAt >= BATTERY_MS) {
            batteryAt = SystemClock.elapsedRealtime();
            Bridge.power.execute(Status::battery);
        }
    }

    /** Starts a program, so never on the thread that reads commands. Keeps the last reading when this one fails. */
    static void battery() {
        batteryAt = SystemClock.elapsedRealtime();
        try {
            java.lang.Process p = new ProcessBuilder("dumpsys", "battery").start();
            if (!p.waitFor(4, java.util.concurrent.TimeUnit.SECONDS)) { p.destroyForcibly(); return; }
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream()));
            int now = -1;
            boolean on = false;
            for (String l; (l = r.readLine()) != null; ) {
                l = l.trim();
                if (l.startsWith("level:") && now < 0) now = Integer.parseInt(l.substring(6).trim());
                if (l.endsWith("powered: true")) on = true;
            }
            p.destroy();
            level = now;
            charging = on;
        } catch (Exception e) {
            if (!batteryReported) { batteryReported = true; Bridge.log("battery not read: " + e.getClass().getSimpleName()); }
        }
    }

    private static boolean batteryReported;

    /** The phone's zone by name, asked of the system each time: a program that has run for a week keeps the one
     *  it started with. */
    static String zone() {
        try {
            Object z = Class.forName("android.os.SystemProperties").getMethod("get", String.class)
                    .invoke(null, "persist.sys.timezone");
            if (z instanceof String && !((String) z).isEmpty()) return (String) z;
        } catch (Throwable ignored) { }                         // not on a phone
        return TimeZone.getDefault().getID();
    }

    static String addresses() {
        StringBuilder s = new StringBuilder();
        try {
            for (NetworkInterface i : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!i.isUp() || i.isLoopback()) continue;
                for (InetAddress a : Collections.list(i.getInetAddresses()))
                    if (a instanceof Inet4Address) s.append(i.getName()).append('=').append(a.getHostAddress()).append(';');
            }
        } catch (Exception e) { Bridge.once("addresses", "network addresses not read: " + e.getClass().getSimpleName()); }
        return s.toString();
    }
}
