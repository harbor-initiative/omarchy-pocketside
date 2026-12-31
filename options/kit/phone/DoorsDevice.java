// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ActivityThread;
import android.app.IActivityManager;
import android.content.pm.IPackageManager;
import android.os.ServiceManager;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/**
 * Doors.Phone on the phone, for a program run as the shell user (as AppsDevice and LockDevice): the present user,
 * the standard browser for http, Chrome's number in that user, and the connections of /proc/net/tcp. Nothing else
 * of the phone is read.
 */
final class DoorsDevice implements Doors.Phone {
    static final String CHROME = "com.android.chrome", BROWSER = "android.app.role.BROWSER";
    // a package name, as the role command prints it; anything else it prints (a warning) is not a holder
    private static final Pattern PACKAGE = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+");

    private final IActivityManager am = IActivityManager.Stub.asInterface(ServiceManager.getService("activity"));

    /** Throws on a phone where something is missing: then there is no `doors` in `can`. */
    DoorsDevice() throws Exception {
        // what is used only later must be there now
        IActivityManager.class.getMethod("getCurrentUserId");
        IPackageManager.class.getMethod("getPackageUid", String.class, long.class, int.class);
    }

    /** Chrome's number in the present user when Chrome is the standard browser for http there, else -1. */
    public int browser() throws Exception {
        int user = (Integer) IActivityManager.class.getMethod("getCurrentUserId").invoke(am);
        Links.Result r = Links.exec(3, "cmd", "role", "get-role-holders", "--user", String.valueOf(user), BROWSER);
        if (r.code != 0) throw new IOException("role");
        return chromeOnly(r.out) ? ActivityThread.getPackageManager().getPackageUid(CHROME, 0, user) : -1;
    }

    /** True when Chrome is the one holder of the browser role. */
    static boolean chromeOnly(String out) {
        List<String> holders = new ArrayList<>();
        for (String line : out.split("\n")) {
            String t = line.trim();
            if (PACKAGE.matcher(t).matches()) holders.add(t);
        }
        return holders.size() == 1 && holders.get(0).equals(CHROME);
    }

    public int owner(InetSocketAddress peer, InetSocketAddress ours) throws IOException {
        return Doors.ownerIn(table("/proc/net/tcp"), table("/proc/net/tcp6"), peer, ours);
    }

    private static String table(String path) throws IOException {
        return new String(Files.readAllBytes(Paths.get(path)), StandardCharsets.US_ASCII);
    }
}
