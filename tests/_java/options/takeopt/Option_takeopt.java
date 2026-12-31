// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.
import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_takeopt implements Option {
    static void log(String what) {
        try {
            java.nio.file.Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("takeopt " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }

    static void forever() {
        try { Thread.sleep(Long.MAX_VALUE); } catch (InterruptedException ignored) { }
    }
    public void start(JSONArray can) { log("start"); }
    public boolean take(String id, String verb, JSONObject m) {
        log("take " + verb);
        switch (verb) {
            case "slow": pause(15_000); Bridge.ok(id); return true;
            case "okfalse": Bridge.ok(id); return false;
            case "twice": Bridge.ok(id); Bridge.ok(id); return true;
            case "late": pause(22_000); Bridge.ok(id); return true;
            default: return false;
        }
    }
    static void pause(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { }
    }
    public void stop() { log("stop"); }
}
