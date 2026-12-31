// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: a take that takes time. Never in a product build.
import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_workopt implements Option {
    static void log(String what) {
        try {
            java.nio.file.Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("workopt " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }
    public void start(JSONArray can) { }
    public boolean take(String id, String verb, JSONObject m) throws Exception {
        if (!verb.equals("slow")) return false;
        log("take-start");
        Thread.sleep(1500);
        log("take-end");
        Bridge.ok(id);
        return true;
    }
    public void stop() { log("stop"); }
}
