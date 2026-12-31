// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Locale;
import java.util.regex.Pattern;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.*;

/**
 * The verb wifi-mark: the first 32 hex digits of HMAC-SHA256 of the phone's Wi-Fi name, or null when it is not on
 * Wi-Fi, on its own hotspot, or on a hidden name. The name never goes into the log or an answer.
 */
class Option_battery implements Option {
    static final Pattern KEY = Pattern.compile("[0-9a-fA-F]{64}");
    static final String CONNECTED = "Wifi is connected to \"";
    static final int EXEC_SECONDS = 8;

    public void start(JSONArray can) {
        can.put("wifi-mark");
    }

    public boolean take(String id, String verb, JSONObject m) {
        if (!verb.equals("wifi-mark")) return false;
        try {
            String key = string(m, "key");
            if (!Transfers.only(m, "key") || key == null || !KEY.matcher(key).matches()) {
                Bridge.no(id, "bad_argument");
                return true;
            }
            if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return true; }
            Bridge.power.execute(() -> later(id, () -> mark(id, key)));
            return true;
        } catch (Exception e) {
            Bridge.log("request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
            return true;
        }
    }

    public void stop() { }

    private interface Job { void run() throws Exception; }

    /** Runs on a worker thread. Any failure is one "failed" answer and a log line with the class name only. */
    private static void later(String id, Job job) {
        try { job.run(); }
        catch (Exception e) {
            Bridge.log("action failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    private static String string(JSONObject m, String key) {
        Object o = m.opt(key);
        return o instanceof String ? (String) o : null;
    }

    // ---------- wifi-mark

    /** The name of the Wi-Fi the phone is on, or null: not on Wi-Fi, the phone's own hotspot, or a hidden name. */
    static String wifiName(String out) {
        String name = null;
        String[] lines = out.split("\n");
        for (String l : lines) {
            String t = l.trim();
            // the name is between the first quote and the last: names may hold quotes and commas
            if (t.startsWith(CONNECTED) && t.length() > CONNECTED.length() + 1 && t.endsWith("\"")) {
                name = t.substring(CONNECTED.length(), t.length() - 1);
                break;
            }
        }
        if (name == null || name.length() > 100 || name.equals("<unknown ssid>")) return null;
        for (int i = 0; i < name.length(); i++) if (name.charAt(i) < 0x20 || name.charAt(i) == 0x7f) return null;
        // best effort: a line about the phone's own access point that carries this name means it is ours
        for (String l : lines) {
            String low = l.toLowerCase(Locale.ROOT);
            if ((low.contains("softap") || low.contains("soft ap") || low.contains("hotspot") || low.contains("tether"))
                    && l.contains("\"" + name + "\"")) return null;
        }
        return name;
    }

    private static String hmac(String keyHex, String name) throws GeneralSecurityException {
        byte[] key = new byte[keyHex.length() / 2];
        for (int i = 0; i < key.length; i++)
            key[i] = (byte) ((Character.digit(keyHex.charAt(2 * i), 16) << 4) | Character.digit(keyHex.charAt(2 * i + 1), 16));
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        byte[] h = mac.doFinal(name.getBytes(StandardCharsets.UTF_8));
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < 16; i++) s.append(String.format(Locale.ROOT, "%02x", h[i] & 255));
        return s.toString();
    }

    private void mark(String id, String key) throws Exception {
        Links.Result r = Links.exec(EXEC_SECONDS, "cmd", "wifi", "status");
        if (r.code != 0) { Bridge.no(id, "failed"); return; }
        String name = wifiName(r.out);
        if (name == null) { Bridge.ok(id, "mark", JSONObject.NULL); return; }
        Bridge.ok(id, "mark", hmac(key, name));
    }
}
