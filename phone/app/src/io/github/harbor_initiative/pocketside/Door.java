// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.PendingIntent;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;

import java.util.LinkedHashSet;
import java.util.regex.Pattern;

/**
 * The door: the one way to get an alert's own link out of this app, for the shell (uid 2000) to start that chat in a
 * window of its own. Declared exported with DUMP, so only the shell and the system may call it at all; the caller's
 * uid is then checked here, first, because a permission granted by hand over adb would not be enough.
 * Nothing here is logged: an alert and its link are the user's.
 */
public class Door extends ContentProvider {
    static final int SHELL = 2000;
    static final int KEPT = 64;
    private static final Pattern ALERT = Pattern.compile("[0-9a-f]{8}:[1-9][0-9]{0,8}");
    private static final Pattern SEEN = Pattern.compile("[0-9]{1,9}\\.[0-9a-f]{16}");
    private static final Pattern REQUEST = Pattern.compile("[0-9a-f]{32}");
    private static final LinkedHashSet<String> asked = new LinkedHashSet<>();

    @Override public boolean onCreate() { return true; }

    /** The only verb: "link". Answers a bundle with "error" (a word) or with "link" (the PendingIntent). */
    @Override public Bundle call(String method, String arg, Bundle extras) {
        if (Binder.getCallingUid() != SHELL) throw new SecurityException();
        if (!"link".equals(method) || extras == null || extras.size() != 3) return answer("bad");
        String alert = text(extras, "alert"), seen = text(extras, "seen"), request = text(extras, "request");
        if (alert == null || seen == null || request == null || !ALERT.matcher(alert).matches()
                || !SEEN.matcher(seen).matches() || !REQUEST.matcher(request).matches()) return answer("bad");
        if (!remember(request)) return answer("repeat");
        int colon = alert.indexOf(':'), dot = seen.indexOf('.');
        Alerts.Give g = Alerts.door(alert.substring(0, colon), Integer.parseInt(alert.substring(colon + 1)),
                Integer.parseInt(seen.substring(0, dot)), seen.substring(dot + 1));
        if (g.error != null) return answer(g.error);
        PendingIntent link = g.link;
        if (link == null || !link.isActivity()) return answer("gone");     // a screen, not a broadcast or a service
        String by = link.getCreatorPackage();                            // made by the alert's own app, or the system
        if (by == null || !(by.equals(g.pkg) || by.equals("android"))) return answer("gone");
        Bundle out = new Bundle();
        out.putParcelable("link", link);
        return out;
    }

    /** A value that is a string of the right kind, or null. */
    private static String text(Bundle extras, String key) {
        try {
            Object v = extras.get(key);
            return v instanceof String ? (String) v : null;
        } catch (RuntimeException e) {
            return null;
        }
    }

    private static Bundle answer(String error) {
        Bundle b = new Bundle();
        b.putString("error", error);
        return b;
    }

    /** Each request once, the last 64 kept. A second click on the same alert comes with a new one. */
    private static synchronized boolean remember(String request) {
        if (!asked.add(request)) return false;
        if (asked.size() > KEPT) asked.remove(asked.iterator().next());
        return true;
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) { return null; }
    @Override public Uri insert(Uri uri, ContentValues values) { return null; }
    @Override public int delete(Uri uri, String selection, String[] args) { return 0; }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { return 0; }
    @Override public String getType(Uri uri) { return null; }

    /** Offers the door's option to the alerts app; the component itself is switched by Switches. */
    public static final class Offer implements Link.Hook {
        @Override public String can() { return "apps"; }
    }
}
