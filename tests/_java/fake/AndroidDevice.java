// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// The phone for the tests on a computer, in place of the real AndroidDevice.java, with the same API. Its media,
// clipboard, lock and device name are files in the folder that POCKETSIDE_TEST_PHONE names. Never in a product build.

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

final class AndroidDevice implements Transfers.Device, Links.Phone {
    private static final long POLL_MS = 50;

    private static File phone() { return new File(System.getenv("POCKETSIDE_TEST_PHONE")); }

    private static File file(String name) { return new File(phone(), name); }

    private static JSONObject json(String name) {
        try {
            File f = file(name);
            if (!f.exists()) return new JSONObject();
            return new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    private static void write(String name, String text) {
        try {
            Files.write(file(name).toPath(), text.getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    // ---------- the lock: the keyguard's listener is a poll of lock.json here

    static int lockReads;                                   // how often the lock was read: a test counts them
    static boolean deviceLocked() { lockReads++; return json("lock.json").optBoolean("locked", true); }

    static boolean deviceSecure() { return json("lock.json").optBoolean("secure", true); }

    static boolean keyguardLocked() { return deviceLocked(); }

    static void listenKeyguard(Runnable changed) throws Exception {
        watch(file("lock.json"), changed);
    }

    /** A daemon thread that calls changed when the file's time or length changes. */
    private static void watch(File f, Runnable changed) {
        Thread t = new Thread(() -> {
            long seen = stamp(f);
            while (true) {
                try { Thread.sleep(POLL_MS); } catch (InterruptedException e) { return; }
                long now = stamp(f);
                if (now != seen) { seen = now; changed.run(); }
            }
        }, "fake-watch");
        t.setDaemon(true);
        t.start();
    }

    private static long stamp(File f) {
        return f.exists() ? f.lastModified() * 1000003L + f.length() : 0L;
    }

    // ---------- wake lock: nothing to hold on a computer

    static Object acquireWake(String tag) throws Exception { return new Object(); }

    static void releaseWake(Object token) throws Exception { }

    static String model() {
        JSONObject d = json("device.json");
        if (d.optBoolean("fail", false)) throw new IllegalStateException("model");
        return d.optString("model", "Example phone");
    }

    static int sdk() { return json("device.json").optInt("sdk", 37); }

    // ---------- files and pictures

    public File downloads() { return new File(phone(), "Download"); }

    public String root() { return new File(phone(), "DCIM").getPath() + "/"; }

    private static boolean wanted(Transfers.Item it) {
        return it.mime != null && (it.mime.startsWith("image/") || "application/pdf".equals(it.mime));
    }

    private static Transfers.Item item(JSONObject o) throws JSONException {
        Transfers.Item it = new Transfers.Item();
        it.id = o.getString("id");
        it.name = o.getString("name");
        it.mime = o.getString("mime");
        it.path = new File(phone(), o.getString("file")).getPath();
        it.when = o.optLong("when", 0L);
        it.size = new File(it.path).length();
        return it;
    }

    private static List<JSONObject> media() {
        List<JSONObject> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(new String(Files.readAllBytes(file("media.json").toPath()), StandardCharsets.UTF_8));
            for (int i = 0; i < a.length(); i++) out.add(a.optJSONObject(i));
        } catch (Exception ignored) { }
        return out;
    }

    public List<Transfers.Item> newest(int max) throws Exception {
        List<Transfers.Item> out = new ArrayList<>();
        for (JSONObject o : media()) {
            if (out.size() >= max) break;
            Transfers.Item it = item(o);
            if (wanted(it)) out.add(it);
        }
        return out;
    }

    public List<Links.Row> pictures() throws Exception {
        List<Links.Row> out = new ArrayList<>();
        for (JSONObject o : media()) {
            Links.Row r = new Links.Row();
            r.id = o.getLong("rowid");
            r.name = o.getString("name");
            r.path = new File(phone(), o.getString("file")).getPath();
            r.mime = o.getString("mime");
            r.dateTaken = o.optLong("taken", 0L);
            r.dateAdded = o.optLong("added", 0L);
            r.pending = o.optBoolean("pending", false);
            r.trashed = o.optBoolean("trashed", false);
            out.add(r);
        }
        return out;
    }

    public Transfers.Item item(String id) throws Exception {
        for (JSONObject o : media()) {
            if (id.equals(o.optString("id", null))) {
                Transfers.Item it = item(o);
                return wanted(it) ? it : null;
            }
        }
        return null;
    }

    public Transfers.Source open(Transfers.Item it) throws Exception {
        File f = new File(it.path);
        return new Transfers.Source(new FileInputStream(f), f.length());
    }

    public byte[] preview(Transfers.Item it) { return null; }

    public void toJpeg(Transfers.Item it, File out) throws Exception {
        try (InputStream in = new FileInputStream(it.path); FileOutputStream o = new FileOutputStream(out)) {
            byte[] b = new byte[8192];
            for (int n; (n = in.read(b)) > 0; ) o.write(b, 0, n);
        }
    }

    /** The scan is a line in indexed.txt; index.txt, when it is there, says the phone did not list the file. */
    public boolean index(File f) {
        if (file("index-refused.txt").exists()) return false;
        try {
            Files.write(file("indexed.txt").toPath(), (f.getName() + "\n").getBytes(StandardCharsets.UTF_8),
                    java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (IOException e) {
            return false;
        }
        return true;
    }

    // ---------- clipboard: clip.json holds the text and whether the phone marks it sensitive

    private static JSONObject clipJson() { return json("clip.json"); }

    public Transfers.Clip clip() throws Exception {
        if (!file("clip.json").exists()) return null;
        JSONObject c = clipJson();
        return new Transfers.Clip(c.optString("text", ""), c.optBoolean("sensitive", false), file("clip.json").lastModified());
    }

    public void setClip(String text) throws Exception {
        write("clip.json", new JSONObject().put("text", text).put("sensitive", false).toString());
    }

    public void watchClip(Runnable changed) throws Exception {
        watch(file("clip.json"), changed);
    }
}
