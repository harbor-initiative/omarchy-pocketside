// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it writes what happens to it to options.log in PK_CALLS. Never in a product build.

import org.json.JSONArray;
import org.json.JSONObject;

/** Loaded from a link in the program's folder: the bridge must refuse a link. */
public class Option_linkx implements Option {
    public void start(JSONArray can) { }

    public boolean take(String id, String verb, JSONObject m) { return false; }

    public void stop() { }
}
