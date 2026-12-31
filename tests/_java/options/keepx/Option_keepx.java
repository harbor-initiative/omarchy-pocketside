// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it calls Bridge.files.keep and answers whether the phone listed the file.

import java.io.File;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_keepx implements Option {
    public void start(JSONArray can) { }

    public boolean take(String id, String verb, JSONObject m) throws Exception {
        if (!verb.equals("keepx")) return false;
        Object from = m.opt("from"), name = m.opt("name");
        if (!(from instanceof String) || !(name instanceof String)) {
            Bridge.no(id, "bad_argument");
            return true;
        }
        File source = new File((String) from);
        boolean listed = Bridge.files.keep(source, (String) name);
        Bridge.ok(id, "listed", listed, "source", source.exists());
        return true;
    }

    public void stop() { }
}
