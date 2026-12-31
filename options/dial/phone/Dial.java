// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.util.regex.Pattern;
import org.json.*;

/**
 * The dial verb: fills the phone's dialler with a number, never places a call. The number is not logged.
 */
class Option_dial implements Option {
    static final Pattern NUMBER = Pattern.compile("\\+?[0-9][0-9*#]{1,19}");

    @Override
    public void start(JSONArray can) {
        can.put("dial");
    }

    @Override
    public boolean take(String id, String verb, JSONObject m) throws Exception {
        if (!verb.equals("dial")) return false;
        try {
            String number = string(m, "number");
            Boolean wake = flag(m, "wake");
            if (!Transfers.only(m, "number", "wake") || number == null || wake == null
                    || number.length() > 20 || !NUMBER.matcher(number).matches()) {
                Bridge.no(id, "bad_argument");
                return true;
            }
            if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return true; }
            Bridge.work.execute(() -> {
                try { dial(id, number, wake); }
                catch (Exception e) {
                    Bridge.log("action failed: " + e.getClass().getSimpleName());
                    Bridge.no(id, "failed");
                }
            });
            return true;
        } catch (Exception e) {
            Bridge.log("request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
            return true;
        }
    }

    private static String string(JSONObject m, String key) {
        Object o = m.opt(key);
        return o instanceof String ? (String) o : null;
    }

    private static Boolean flag(JSONObject m, String key) {
        Object o = m.opt(key);
        return o instanceof Boolean ? (Boolean) o : null;
    }

    private static void dial(String id, String number, boolean wakeUp) {
        boolean locked = LockState.locked();
        Links.wake(wakeUp);
        // "#" in a tel: address must be %23, or the rest of the number is taken for a fragment
        Links.Result r = Links.exec(Links.EXEC_SECONDS, "cmd", "activity", "start-activity", "--user", "0",
                "-a", "android.intent.action.DIAL", "-f", "0x10000000", "-d", "tel:" + number.replace("#", "%23"));
        Links.answer(id, r, "dial", locked);
    }

    @Override
    public void stop() { }
}
