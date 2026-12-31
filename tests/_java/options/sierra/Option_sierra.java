// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.

import org.json.JSONArray;
import org.json.JSONObject;

public class Option_sierra implements Option {
    public void start(JSONArray can) { }

    /** Takes a second and a half to answer: the bridge must name it in its log. */
    public boolean take(String id, String verb, JSONObject m) throws Exception {
        if (!verb.equals("sierra")) return false;
        Thread.sleep(1500);
        Bridge.ok(id, "word", "late");
        return true;
    }

    public void stop() { }
}
