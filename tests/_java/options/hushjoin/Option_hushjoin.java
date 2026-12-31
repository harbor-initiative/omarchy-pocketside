// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// An option for the tests on a computer: it drives one screen sound stream and a hush at the seam.
// Never in a product build.
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import android.net.LocalSocket;
import org.json.JSONArray;
import org.json.JSONObject;

public class Option_hushjoin implements Option {
    static final class Blocking extends LocalSocket {
        @Override public InputStream getInputStream() {
            return new InputStream() {
                @Override public int read() { try { Thread.sleep(60_000); } catch (InterruptedException ignored) { } return -1; }
                @Override public int read(byte[] b, int o, int l) {
                    try { Thread.sleep(60_000); } catch (InterruptedException ignored) { }
                    return -1;
                }
            };
        }
        @Override public OutputStream getOutputStream() { return new ByteArrayOutputStream(); }
    }
    static void log(String what) {
        try {
            Files.write(new File(System.getenv("PK_CALLS"), "options.log").toPath(),
                ("hushjoin " + what + "\n").getBytes(StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (IOException e) { throw new IllegalStateException(e); }
    }
    public void start(JSONArray can) { }
    public boolean take(String id, String verb, JSONObject m) {
        if (verb.equals("start")) {
            final String ticket = m.optString("ticket");
            Screen.turn = 7;
            Screen.sound = new Blocking();
            Screen.soundLink = null;
            Screen.afterDial = () -> {
                File go = new File(System.getenv("PK_PHONE"), "dial-go");
                for (int i = 0; i < 200 && !go.exists(); i++) {
                    try { Thread.sleep(25); } catch (InterruptedException ignored) { }
                }
            };
            Thread t = new Thread(() -> Screen.join(7, new Blocking(), ticket, true), "hushjoin");
            t.setDaemon(true);
            t.start();
            Bridge.ok(id);
            return true;
        }
        if (verb.equals("hush")) {
            Screen.hush("test hush");
            Bridge.ok(id);
            return true;
        }
        if (verb.equals("state")) {
            Bridge.ok(id, "link", Screen.soundLink != null);
            return true;
        }
        return false;
    }
    public void stop() { }
}
