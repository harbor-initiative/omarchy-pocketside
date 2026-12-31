// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: a burst of lock looks, and the number of lock reads that the burst made. Never in a product build.

import org.json.JSONArray;
import org.json.JSONObject;

public class Option_stormopt implements Option {
    public void start(JSONArray can) { }

    public boolean take(String id, String verb, JSONObject m) {
        if (!verb.equals("storm")) return false;
        AndroidDevice.lockReads = 0;
        for (int i = 0; i < 30; i++) LockState.post();
        try { Thread.sleep(400); } catch (InterruptedException ignored) { }
        Bridge.ok(id, "reads", AndroidDevice.lockReads);
        return true;
    }

    public void stop() { }
}
