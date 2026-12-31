// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.

import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_delta implements Option {
    static void log(String what) {
        try {
            java.nio.file.Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("delta " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }

    /** While delta-slow.txt is in the phone's folder, start takes a second and a half. */
    public void start(JSONArray can) throws Exception {
        if (new File(System.getenv("PK_PHONE"), "delta-slow.txt").exists()) Thread.sleep(1500);
        log("start");
    }

    public boolean take(String id, String verb, JSONObject m) { return false; }

    public void stop() { log("stop"); }
}
