// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;
import org.json.*;

/**
 * The verbs open-link and newest. Each verb takes its own fields and checks each one. Programs run with fixed
 * arguments as separate elements, never as a shell string, each with a time limit. No name, address or number goes
 * into the log or into an answer, except the address that the phone's own browser is given.
 */
final class Links {
    static final Set<String> VERBS = new HashSet<>(Arrays.asList("open-link", "newest"));
    static final String[] CAN = {"open-link", "newest"};
    static final String DCIM = "/storage/emulated/0/DCIM/";
    static final int EXEC_SECONDS = 8;

    // An address goes to the browser as one argument. Only http and https, and no character that could end
    // an argument or a quoted string: no space, quote or backslash. "intent:" and the like never match.
    static final Pattern URL = Pattern.compile("https?://[\\x21\\x23-\\x5B\\x5D-\\x7E]+");
    static final int URL_MAX = 4000;
    static final Pattern MIME = Pattern.compile("image/[a-z0-9.+-]{1,60}");

    /** What the phone must tell us: the media store's pictures under the picture folder, newest added first. */
    interface Phone {
        String root();
        List<Row> pictures() throws Exception;
    }

    /** One row of the media store, as it is listed. */
    static final class Row {
        long id, dateTaken, dateAdded;
        String name, path, mime;
        boolean pending, trashed;
        long when() { return dateTaken > 0 ? dateTaken : dateAdded * 1000; }
    }

    static final class Result {
        final int code;                    // -1: it did not start, or did not end in time
        final String out;
        Result(int code, String out) { this.code = code; this.out = out; }
    }

    private final Phone phone;
    Links(Phone phone) { this.phone = phone; }

    /** Runs a program with a time limit. Its output is read on its own thread, so a program that waits cannot hold us. */
    static Result exec(int seconds, String... argv) {
        java.lang.Process p;
        try { p = new ProcessBuilder(argv).redirectErrorStream(true).start(); }
        catch (IOException e) { return new Result(-1, ""); }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        Thread reader = new Thread(() -> {
            byte[] b = new byte[4096];
            try (InputStream in = p.getInputStream()) {
                for (int n; (n = in.read(b)) >= 0; ) if (out.size() < 65536) out.write(b, 0, Math.min(n, 65536 - out.size()));
            } catch (IOException ignored) { }
        });
        reader.start();
        try {
            if (!p.waitFor(seconds, TimeUnit.SECONDS)) { p.destroyForcibly(); return new Result(-1, ""); }
            reader.join(2000);
        } catch (InterruptedException e) {
            p.destroyForcibly();
            Thread.currentThread().interrupt();
            return new Result(-1, "");
        }
        return new Result(p.exitValue(), new String(out.toByteArray(), StandardCharsets.UTF_8));
    }

    /** The program's output without its ends, or null when it failed. */
    static String output(int seconds, String... argv) {
        Result r = exec(seconds, argv);
        return r.code == 0 ? r.out.trim() : null;
    }

    /** `am start` often exits 0 after "Error: ..." (no activity, no class, refused). Warnings are not failures. */
    static boolean failed(Result r) {
        if (r.code != 0) return true;
        for (String l : r.out.split("\n")) {
            String t = l.trim();
            if (t.startsWith("Error") || t.startsWith("Exception") || t.startsWith("java.lang.")) return true;
        }
        return false;
    }

    private static String string(JSONObject m, String key) {
        Object o = m.opt(key);
        return o instanceof String ? (String) o : null;
    }

    private static Boolean flag(JSONObject m, String key) {
        Object o = m.opt(key);
        return o instanceof Boolean ? (Boolean) o : null;
    }

    private interface Job { void run() throws Exception; }

    /** Runs on a worker thread. Any failure is one "failed" answer and a log line with the class name only. */
    private static void later(String id, Job job) {
        try { job.run(); }
        catch (Exception e) {
            Bridge.log("action failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    /** Called in turn on the control thread. Checks the fields here; the work goes to a worker. */
    void handle(String verb, String id, JSONObject m) {
        try {
            switch (verb) {
                case "open-link": {
                    String url = string(m, "url");
                    Boolean wake = flag(m, "wake");
                    if (!Transfers.only(m, "url", "wake") || url == null || wake == null
                            || url.length() > URL_MAX || !URL.matcher(url).matches()) break;
                    if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
                    Bridge.work.execute(() -> later(id, () -> openLink(id, url, wake)));
                    return;
                }
                case "newest": {
                    if (!Transfers.only(m)) break;
                    if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
                    Bridge.power.execute(() -> later(id, () -> newest(id)));
                    return;
                }
            }
            Bridge.no(id, "bad_argument");
        } catch (Exception e) {
            Bridge.log("request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    // ---------- open-link

    /** The screen is woken first, unless the phone's window is open here (then it is awake already). */
    static void wake(boolean wanted) {
        if (wanted && !Screen.running()) exec(4, "cmd", "input", "keyevent", "224");
    }

    private void openLink(String id, String url, boolean wakeUp) {
        boolean locked = LockState.locked();
        wake(wakeUp);
        Result r = exec(EXEC_SECONDS, "cmd", "activity", "start-activity", "--user", "0",
                "-a", "android.intent.action.VIEW", "-c", "android.intent.category.BROWSABLE",
                "-f", "0x10000000", "-d", url);
        answer(id, r, "open-link", locked);
    }

    /** The answer of a program that was asked to start something; the locked flag is as it was before. */
    static void answer(String id, Result r, String what, boolean locked) {
        if (failed(r)) {
            Bridge.log(what + " not started, exit " + r.code);      // the output may hold the address: not logged
            Bridge.no(id, "failed");
        } else Bridge.ok(id, "locked", locked);
    }

    // ---------- newest

    /** The newest picture by date taken, else by date added. Hidden (a dot in the path), pending, trashed,
     *  other folders and other kinds are left out. Ties go to the larger id. */
    static Row pick(List<Row> rows, String root) {
        Row best = null;
        for (Row r : rows) {
            if (r.pending || r.trashed || r.path == null || r.mime == null || !MIME.matcher(r.mime).matches()) continue;
            if (!r.path.startsWith(root)) continue;
            String rest = r.path.substring(root.length());
            if (rest.startsWith(".") || rest.contains("/.")) continue;
            if (best == null || r.when() > best.when() || (r.when() == best.when() && r.id > best.id)) best = r;
        }
        return best;
    }

    private void newest(String id) throws Exception {
        Row r = pick(phone.pictures(), phone.root());
        if (r == null) { Bridge.no(id, "empty"); return; }
        String name = r.name == null ? "" : Status.underscored(r.name);
        if (name.length() > 200) name = name.substring(0, 200);
        Bridge.ok(id, "item", "img:" + r.id, "kind", "image", "name", name, "mime", r.mime, "when", r.when() / 1000);
    }
}
