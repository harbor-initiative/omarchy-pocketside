// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: up() waits until a file is there, and stop() runs beside it.
// Never in a product build.
import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_raceopt implements Option {
    static void log(String what) {
        try {
            java.nio.file.Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("raceopt " + what + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) { throw new IllegalStateException(e); }
    }
    public void start(JSONArray can) { }
    public boolean take(String id, String verb, JSONObject m) { return false; }
    public boolean up() {
        log("up-start");
        File go = new File(System.getenv("PK_PHONE"), "up-go");
        for (int i = 0; i < 120 && !go.exists(); i++) {
            try { Thread.sleep(50); } catch (InterruptedException ignored) { }
        }
        log("up-end");
        return false;
    }
    public boolean running() { log("running"); return false; }
    public void stop() {
        log("stop");
        try { Thread.sleep(1500); } catch (InterruptedException ignored) { }
    }
}
