// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: "open" opens its window in the take, and the answer says so; "close" ends it.
// Its window is up while it is open. It writes what happens to it to options.log in PK_CALLS. Never in a product build.
import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_winopt implements Option {
    static volatile boolean shown;

    static void log(String what) {
        try {
            java.nio.file.Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("winopt " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }

    public void start(JSONArray can) { log("start"); }
    public boolean take(String id, String verb, JSONObject m) {
        if (verb.equals("open")) { shown = true; Bridge.ok(id); return true; }
        if (verb.equals("close")) { shown = false; Bridge.ok(id); return true; }
        return false;
    }
    public boolean up() { return shown; }
    public void stop() { shown = false; log("stop"); }
}
