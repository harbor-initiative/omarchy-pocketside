// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ActivityManager;
import android.app.ActivityThread;
import android.app.IActivityTaskManager;
import android.app.trust.ITrustManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.Looper;
import android.os.ServiceManager;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.json.*;

/**
 * The part of the testing kit that needs the phone's own services. Kit asks it, one JSON line in and one out:
 *   app_process / KitTool        {"do":"check"} | {"do":"state"} | {"do":"file","path":P} | {"do":"app","package":P}
 *                                | {"do":"front"} | {"do":"launch","package":P} | {"do":"night"}
 *   app_process / KitTool look-back   puts the look back without the bridge: prints {"ok":true} or {"ok":false}
 * Every answer is {"ok":true,...} or {"ok":false,"error":CODE}. Names are cut here, and nothing else of an app is read.
 */
public class KitTool {
    static final int LINE_MAX = 4096, LABEL_MAX = 200, VERSION_MAX = 60;
    /** The bridge's folder, when the program was started without a class path of its own (setup.py names one). */
    static final String FOLDER = "/data/local/tmp/pocketside";
    private static Context system;

    public static void main(String[] a) {
        if (a.length == 1 && a[0].equals("look-back")) { lookBack(); return; }
        if (a.length != 0) System.exit(2);
        JSONObject answer;
        try { answer = answer(new JSONObject(line(System.in))); }
        catch (Throwable e) { answer = fail("failed"); }     // never the message: it may quote what was asked
        System.out.println(answer);
        System.out.flush();
        System.exit(0);
    }

    /** Puts the look back in the bridge's folder: the same code as the bridge's own, with no bridge. */
    static void lookBack() {
        String cp = System.getProperty("java.class.path");
        File dir = new File(FOLDER);
        if (cp != null && !cp.isEmpty()) {              // CLASSPATH=bridge.dex:option-kit.dex: the last entry is ours
            String[] parts = cp.split(":");
            String last = parts[parts.length - 1];
            if (!last.isEmpty()) {
                File f = new File(last).getAbsoluteFile();
                if (f.getParentFile() != null) dir = f.getParentFile();
            }
        }
        boolean ok;
        try {
            Bridge.DIR = dir;
            ok = Kit.restoreLook();
        } catch (Throwable e) {
            ok = false;
        }
        System.out.println(ok ? "{\"ok\":true}" : "{\"ok\":false}");
        System.out.flush();
        System.exit(0);
    }

    static JSONObject answer(JSONObject m) throws Exception {
        String what = m.getString("do");
        switch (what) {
            case "check":
                return ok();
            case "state": {
                int user = currentUser();
                boolean locked = ITrustManager.Stub.asInterface(ServiceManager.getService("trust")).isDeviceLocked(user, 0);
                return ok().put("locked", locked).put("user", user);
            }
            case "night": {                              // on a schedule the setting does not say how it is now
                int mode = Resources.getSystem().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
                return mode == Configuration.UI_MODE_NIGHT_UNDEFINED ? fail("failed")
                        : ok().put("dark", mode == Configuration.UI_MODE_NIGHT_YES);
            }
            case "file":
                return file(m.getString("path"));
            case "app": {
                String pkg = packageOf(m);
                if (pkg == null) return fail("failed");
                ApplicationInfo ai;
                try { ai = pm().getApplicationInfo(pkg, 0); }
                catch (PackageManager.NameNotFoundException e) { return fail("gone"); }
                return ok().put("uid", ai.uid).put("debug", (ai.flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0)
                        .put("label", label(ai));
            }
            case "front": {
                List<ActivityManager.RunningTaskInfo> tasks = IActivityTaskManager.Stub.asInterface(
                        ServiceManager.getService("activity_task")).getTasks(1, false, false, -1);
                ComponentName top = tasks.isEmpty() ? null : tasks.get(0).topActivity;
                return ok().put("package", top == null ? JSONObject.NULL : top.getPackageName());
            }
            case "launch": {
                String pkg = packageOf(m);
                if (pkg == null) return fail("failed");
                Intent i = pm().getLaunchIntentForPackage(pkg);
                if (i == null || i.getComponent() == null) return fail("gone");
                return ok().put("component", i.getComponent().flattenToShortString());
            }
            default:
                return fail("failed");
        }
    }

    private static JSONObject file(String path) throws Exception {
        if (!path.endsWith(".apk") || path.indexOf('\n') >= 0) return fail("failed");
        PackageManager pm = pm();
        PackageInfo p = pm.getPackageArchiveInfo(path, PackageManager.GET_SIGNING_CERTIFICATES);
        if (p == null || p.packageName == null || p.signingInfo == null || p.applicationInfo == null) return fail("broken");
        ApplicationInfo ai = p.applicationInfo;
        ai.sourceDir = path;
        ai.publicSourceDir = path;
        Object have = JSONObject.NULL;                     // null in JSON when not installed
        try {
            PackageInfo h = pm.getPackageInfo(p.packageName, PackageManager.GET_SIGNING_CERTIFICATES);
            have = new JSONObject().put("code", h.getLongVersionCode()).put("signer", signer(h));
        } catch (PackageManager.NameNotFoundException ignored) { }   // not installed: have is null
        return ok().put("package", p.packageName).put("label", label(ai))
                .put("version", clip(p.versionName == null ? "" : p.versionName, VERSION_MAX))
                .put("code", p.getLongVersionCode()).put("signer", signer(p))
                .put("test", (ai.flags & ApplicationInfo.FLAG_TEST_ONLY) != 0)
                .put("debug", (ai.flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0).put("have", have);
    }

    /** One SHA-256 per signer, as hex when there is one; several are joined in order and hashed again. */
    static String signer(PackageInfo p) throws Exception {
        Signature[] sigs = p.signingInfo.getApkContentsSigners();
        if (sigs == null || sigs.length == 0) throw new IllegalStateException("no signer");
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        if (sigs.length == 1) return hex(md.digest(sigs[0].toByteArray()));
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        for (Signature s : sigs) all.write(md.digest(s.toByteArray()));
        return hex(md.digest(all.toByteArray()));
    }

    private static String label(ApplicationInfo ai) {
        try {
            CharSequence l = ai.loadLabel(pm());
            return clean(l == null ? "" : l.toString(), LABEL_MAX);
        } catch (Throwable e) {
            return "";
        }
    }

    /** Control characters become spaces; the text is cut to n code points. */
    static String clean(String s, int n) {
        StringBuilder b = new StringBuilder();
        s.codePoints().forEach(cp -> b.appendCodePoint(Character.isISOControl(cp) ? ' ' : cp));
        return clip(b.toString(), n);
    }

    /** Text cut to n code points; an ellipsis when it was cut. */
    static String clip(String s, int n) {
        int cps = s.codePointCount(0, s.length());
        if (cps <= n) return s;
        return s.substring(0, s.offsetByCodePoints(0, n - 1)) + "\u2026";
    }

    private static int currentUser() throws Exception {
        return ((Number) ActivityManager.class.getMethod("getCurrentUser").invoke(null)).intValue();
    }

    private static String packageOf(JSONObject m) {
        String pkg = m.optString("package", "");
        return pkg.matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+") && pkg.length() <= 200 ? pkg : null;
    }

    private static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format(Locale.ROOT, "%02x", x & 255));
        return s.toString();
    }

    private static JSONObject ok() {
        try { return new JSONObject().put("ok", true); }
        catch (JSONException e) { return new JSONObject(); }
    }

    /** An answer that says what went wrong; it cannot fail itself, as it is the last word of a failing program. */
    private static JSONObject fail(String error) {
        try { return new JSONObject().put("ok", false).put("error", error); }
        catch (JSONException e) { return new JSONObject(); }
    }

    private static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int x; (x = in.read()) >= 0 && x != '\n'; ) {
            if (b.size() >= LINE_MAX) throw new IOException("line too long");
            b.write(x);
        }
        return b.toString("UTF-8");
    }

    // ---------- the phone's own package manager: a system context, made as documented

    static PackageManager pm() throws Exception {
        if (system == null) {
            try { system = systemContext(); }
            catch (Throwable e) { throw new Exception("no system context"); }   // the class of it only: never a message
        }
        return system.getPackageManager();
    }

    private static Context systemContext() throws Throwable {
        Looper.prepareMainLooper();
        Class<?> k = ActivityThread.class;
        try { Method m = k.getDeclaredMethod("initializeMainlineModules"); m.setAccessible(true); m.invoke(null); }
        catch (NoSuchMethodException ignored) { }
        Constructor<?> n = k.getDeclaredConstructor();
        n.setAccessible(true);
        Object thread = n.newInstance();
        Field f = k.getDeclaredField("sCurrentActivityThread");
        f.setAccessible(true);
        f.set(null, thread);
        f = k.getDeclaredField("mSystemThread");
        f.setAccessible(true);
        f.setBoolean(thread, true);
        Constructor<?> cc = Class.forName("android.app.ConfigurationController").getDeclaredConstructor(
                Class.forName("android.app.ActivityThreadInternal"));
        cc.setAccessible(true);
        f = k.getDeclaredField("mConfigurationController");
        f.setAccessible(true);
        f.set(thread, cc.newInstance(thread));
        return ((ActivityThread) thread).getSystemContext();
    }
}
