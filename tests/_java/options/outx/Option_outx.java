// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.

import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

/** Its folder is outside the program's folder: the bridge must refuse to use it. */
public class Option_outx implements Option {
    public void start(JSONArray can) { }

    public boolean take(String id, String verb, JSONObject m) { return false; }

    public File folder(String to) {
        if (!to.equals("outx")) return null;
        File dir = new File(System.getenv("PK_PHONE"), "outside");
        dir.mkdirs();
        return dir;
    }

    public void stop() { }
}
