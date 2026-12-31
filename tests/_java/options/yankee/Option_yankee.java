// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.

import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_yankee implements Option {
    static void log(String what) {
        try {
            java.nio.file.Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("yankee " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }

    /** Changes something on the phone, then fails: what it changed must be put back by stop. */
    public void start(JSONArray can) throws Exception {
        log("changed-phone-state");
        throw new IllegalStateException("start");
    }

    public boolean take(String id, String verb, JSONObject m) { return false; }

    public void stop() { log("stop"); }
}
