// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ActivityThread;
import android.app.appfunctions.*;
import android.app.appsearch.GenericDocument;
import android.content.*;
import android.os.*;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/**
 * The Gallery's search, run as a program of its own by Option_search.
 *   app_process / SearchApp          {"do":"check"} | {"do":"find","word":W} on the input, one JSON line back.
 * `check` answers {"ok":true}. `find` calls only the Gallery's fixed function findPhotos with queryString and keyword
 * set to the word, walks the answer with limits, and answers {"ok":true,"ids":[...]} with the picture numbers, or
 * {"error":"locked"|"missing"|"failed"}; "most" is true when the Gallery named as many links as it ever does.
 * No other app function is called, nothing is deleted, and no word is logged or printed.
 */
public class SearchApp {
    static final int ALIVE_MS = 10_000, ANSWER_MS = 6000;
    static final String GALLERY = "com.sec.android.gallery3d",
            FIND = "com.samsung.android.gallery.crossapp.function.SearchFunctions#findPhotos";
    static final int FOUND_MAX = 60, WALK_DEPTH = 8, WALK_VALUES = 5000, LINK_MAX = 80, GALLERY_MOST = 50;
    static final java.util.regex.Pattern MEDIA =
            java.util.regex.Pattern.compile("content://media/external/(images|video)/media/([1-9][0-9]{0,17})");
    static final String RETURNED = "androidAppfunctionsReturnValue";

    /** The one door to the Gallery. The tests put their own in its place. */
    interface Link { GenericDocument run(String pkg, String function, GenericDocument params) throws Exception; }
    static Link apps;

    public static void main(String[] a) {
        Thread end = new Thread(() -> { SystemClock.sleep(ALIVE_MS); System.exit(1); });
        end.setDaemon(true);
        end.start();
        if (apps != null) { serve(); return; }
        try { apps = phone(); }
        catch (Throwable e) { say(no("failed")); System.exit(0); }
        new Thread(SearchApp::serve).start();
        Looper.loop();
    }

    // ---------- one action

    static void serve() {
        JSONObject answer;
        try {
            JSONObject m = new JSONObject(line(System.in));
            String what = m.getString("do");
            if (what.equals("check")) answer = yes();
            else if (what.equals("find")) answer = find(m.getString("word"));
            else answer = no("failed");
        } catch (Throwable e) {
            answer = no("failed");
        }
        say(answer);
        System.exit(0);
    }

    /**
     * The Gallery's search. The word goes in twice, as its own app asks, and nothing else goes with it. Only links
     * to pictures (and video links counted for `most`) are kept, as numbers: the answer is hostile, so it is
     * walked with limits. The Gallery's error text is never passed on: it may repeat the word.
     */
    static JSONObject find(String word) {
        try {
            GenericDocument.Builder<?> params = outer();
            params.setPropertyString("queryString", word);
            params.setPropertyString("keyword", word);
            GenericDocument out = apps.run(GALLERY, FIND, params.build());
            Set<String> named = new LinkedHashSet<>();
            walk(out, 0, named, new int[]{WALK_VALUES});
            JSONArray a = new JSONArray();
            for (String link : named)
                if (link.startsWith("images ")) a.put(Long.parseLong(link.substring(7)));
            return named.size() < GALLERY_MOST ? obj("ok", true, "ids", a)
                    : obj("ok", true, "ids", a, "most", true);
        } catch (AppFunctionException e) {
            String m = e.getErrorMessage();
            return no(m != null && m.contains("while the device is locked") ? "locked"
                    : e.getErrorCode() == 1002 || e.getErrorCode() == 1003 ? "missing" : "failed");
        } catch (Throwable e) {
            return no("failed");
        }
    }

    /** Every text value of the answer, up to WALK_DEPTH documents deep and WALK_VALUES values in all. */
    static void walk(GenericDocument d, int depth, Set<String> out, int[] left) {
        if (d == null || depth > WALK_DEPTH) return;
        for (String name : d.getPropertyNames()) {
            Object v = d.getProperty(name);
            if (v instanceof GenericDocument[]) {
                for (GenericDocument x : (GenericDocument[]) v) {
                    if (left[0]-- <= 0) return;
                    walk(x, depth + 1, out, left);
                }
            } else if (v instanceof String[]) {
                for (String s : (String[]) v) {
                    if (left[0]-- <= 0) return;
                    media(s, out);
                }
            }
        }
    }

    /** A whole link to a picture or a video, as the Gallery writes it: its kind and number, once, 60 at most. */
    static void media(String s, Set<String> out) {
        if (s == null || s.length() > LINK_MAX || out.size() >= FOUND_MAX) return;
        java.util.regex.Matcher m = MEDIA.matcher(s);
        if (m.matches()) out.add(m.group(1) + " " + m.group(2));
    }

    // ---------- the documents

    static GenericDocument.Builder<?> outer() { return new GenericDocument.Builder<>("", "p", "p"); }

    static JSONObject obj(Object... kv) {
        JSONObject o = new JSONObject();
        try { for (int i = 0; i + 1 < kv.length; i += 2) o.put((String) kv[i], kv[i + 1]); }
        catch (JSONException e) { throw new IllegalStateException(e); }
        return o;
    }

    static JSONObject yes() { return obj("ok", true); }

    static JSONObject no(String why) { return obj("error", why); }

    static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int x; (x = in.read()) >= 0 && x != '\n' && b.size() < 65536; ) b.write(x);
        return b.toString("UTF-8");
    }

    static void say(JSONObject o) {
        byte[] b = (o + "\n").getBytes(StandardCharsets.UTF_8);
        System.out.write(b, 0, b.length);
        System.out.flush();
    }

    // ---------- the phone's system context (as documented)

    static final class Shell extends ContextWrapper {
        Shell(Context base) { super(base); }
        public String getPackageName() { return "com.android.shell"; }
        public String getOpPackageName() { return "com.android.shell"; }
        public AttributionSource getAttributionSource() {
            return new AttributionSource.Builder(2000).setPackageName("com.android.shell").build();
        }
        public Context getApplicationContext() { return this; }
    }

    static Context system() throws Throwable {
        Class<?> k = ActivityThread.class;
        try {
            Method m = k.getDeclaredMethod("initializeMainlineModules");
            m.setAccessible(true);
            m.invoke(null);
        } catch (NoSuchMethodException ignored) { }
        Constructor<?> n = k.getDeclaredConstructor();
        n.setAccessible(true);
        Object thread = n.newInstance();
        Field f = k.getDeclaredField("sCurrentActivityThread");
        f.setAccessible(true);
        f.set(null, thread);
        f = k.getDeclaredField("mSystemThread");
        f.setAccessible(true);
        f.setBoolean(thread, true);
        Constructor<?> cc = Class.forName("android.app.ConfigurationController")
                .getDeclaredConstructor(Class.forName("android.app.ActivityThreadInternal"));
        cc.setAccessible(true);
        f = k.getDeclaredField("mConfigurationController");
        f.setAccessible(true);
        f.set(thread, cc.newInstance(thread));
        return ((ActivityThread) thread).getSystemContext();
    }

    static Link phone() throws Throwable {
        Looper.prepareMainLooper();
        Context context = new Shell(system());
        Object binder = Class.forName("android.os.ServiceManager").getMethod("getService", String.class)
                .invoke(null, "app_function");
        if (binder == null) throw new IllegalStateException("no app functions");
        Object service = Class.forName("android.app.appfunctions.IAppFunctionManager$Stub")
                .getMethod("asInterface", IBinder.class).invoke(null, binder);
        AppFunctionManager manager = null;
        for (Constructor<?> k : AppFunctionManager.class.getDeclaredConstructors()) {
            Class<?>[] p = k.getParameterTypes();
            if (p.length != 2) continue;
            k.setAccessible(true);
            manager = (AppFunctionManager) k.newInstance(
                    p[0] == Context.class ? new Object[]{context, service} : new Object[]{service, context});
        }
        if (manager == null) throw new IllegalStateException("no manager");
        final AppFunctionManager am = manager;
        return (pkg, function, params) -> {
            BlockingQueue<Object> q = new ArrayBlockingQueue<>(1);
            am.executeAppFunction(new ExecuteAppFunctionRequest.Builder(pkg, function).setParameters(params).build(),
                    Runnable::run, new CancellationSignal(),
                    new OutcomeReceiver<ExecuteAppFunctionResponse, AppFunctionException>() {
                        public void onResult(ExecuteAppFunctionResponse r) { q.add(r.getResultDocument()); }
                        public void onError(AppFunctionException e) { q.add(e); }
                    });
            Object r = q.poll(ANSWER_MS, TimeUnit.MILLISECONDS);
            if (r == null) throw new TimeoutException();
            if (r instanceof Exception) throw (Exception) r;
            return (GenericDocument) r;
        };
    }
}
