// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.

import org.json.JSONArray;
import org.json.JSONObject;

public class Option_zulu implements Option {
    public void start(JSONArray can) { }

    /** "zulu" answers and then fails; "zero" fails without an answer. */
    public boolean take(String id, String verb, JSONObject m) {
        if (verb.equals("zulu")) {
            Bridge.ok(id, "word", "first");
            throw new IllegalStateException("after the answer");
        }
        if (verb.equals("zero")) throw new IllegalStateException("before any answer");
        return false;
    }

    public void stop() { }
}
