// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import org.json.*;

/**
 * The smallest option: one verb, "template", that answers the word it was sent, and one log line when it is stopped.
 * Copy this folder to start an option. The class is Option_<name> with the folder's name without its leading "_".
 */
public class Option_template implements Option {
    public void start(JSONArray can) {
        can.put("template");
    }

    public boolean take(String id, String verb, JSONObject m) {
        if (!verb.equals("template")) return false;
        Object word = m.opt("word");
        if (!Transfers.only(m, "word") || !(word instanceof String) || ((String) word).length() > 40) {
            Bridge.no(id, "bad_argument");
            return true;
        }
        Bridge.ok(id, "word", word);
        return true;
    }

    public void stop() {
        Bridge.log("template stopped");
    }
}
