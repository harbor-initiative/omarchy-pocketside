// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes each thing that happens to it to options.log in PK_CALLS.
// Never in a product build.

import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_alpha implements Option {
    private static void log(String what) {
        try {
            java.nio.file.Files.write(new java.io.File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("alpha " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }

    public void start(JSONArray can) {
        log("start");
        can.put("alpha");
    }

    public boolean take(String id, String verb, JSONObject m) {
        if (!verb.equals("alpha")) return false;
        Bridge.ok(id, "word", m.optString("word", ""));
        return true;
    }

    public void greet() { log("greet"); }

    public void look(boolean unlocked) { log("look " + unlocked); }

    public void close() { log("close"); }

    public void stop() { log("stop"); }
}
