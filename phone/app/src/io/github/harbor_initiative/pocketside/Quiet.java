// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.AlarmManager;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;

import org.json.JSONObject;

import java.util.List;

/**
 * The phone quiet together with the computer. An app of ours may not touch the user's Do Not Disturb: since
 * Android 15 its request switches a mode of its own on and off (NotificationManagerService,
 * requestInterruptionFilterFromListener), and that mode is all we ever change. The alarm ends it when the lease
 * runs out, also in deep sleep and after our process has died.
 */
public class Quiet extends BroadcastReceiver {
    private static final Lease lease = new Lease();
    private static boolean loaded;

    @Override public void onReceive(Context c, Intent i) { start(c.getApplicationContext()); }

    /** As restore, from where a fault must not take the process down. */
    static void start(Context c) {
        try {
            restore(c);
        } catch (RuntimeException e) {
            Log.w(Link.TAG, "quiet " + e.getClass().getSimpleName());
        }
    }

    /** At the alarm, at every start of the process and of the listener: keep a running lease, end any other. */
    static synchronized void restore(Context c) {
        load(c);
        if (!lease.on) return;
        if (lease.running(SystemClock.elapsedRealtime(), boot(c))) arm(c);
        else end(c);
    }

    static synchronized void take(Context c, int seconds) {
        load(c);
        boolean ask = lease.take(seconds, nothingOn(c), SystemClock.elapsedRealtime(), boot(c));
        save(c);                            // first: what is asked for must be known to be ours to end
        arm(c);
        if (ask) ask(c, NotificationManager.INTERRUPTION_FILTER_PRIORITY);
    }

    /** Quiet is over on the computer (or there is another computer): the next one starts afresh. */
    static synchronized void over(Context c) {
        load(c);
        lease.anew();
        end(c);
        save(c);
    }

    static synchronized void end(Context c) {
        load(c);
        if (!lease.on) return;              // nothing of ours is on, so nothing is touched
        alarms(c).cancel(alarm(c));
        lease.end(ask(c, NotificationManager.INTERRUPTION_FILTER_ALL));
        save(c);
    }

    /** True: the user has just switched ours off on the phone. */
    static synchronized boolean heard(Context c, int filter) {
        load(c);
        boolean was = lease.declined;
        lease.heard(filter == NotificationManager.INTERRUPTION_FILTER_ALL, SystemClock.elapsedRealtime(), boot(c));
        if (lease.declined != was) save(c);
        return lease.declined && !was;
    }

    /** Is the phone quiet because of us? Not when the user has switched ours off. */
    static synchronized boolean ours() { return lease.on && !lease.declined; }

    /** Through the listener; without it through the notification service, which switches the same mode of ours. */
    private static boolean ask(Context c, int filter) {
        try {
            Listener l = Listener.bound();
            if (l != null) {
                l.requestInterruptionFilter(filter);
                return true;
            }
            NotificationManager m = c.getSystemService(NotificationManager.class);
            if (!m.isNotificationPolicyAccessGranted()) return false;
            m.setInterruptionFilter(filter);
            return true;
        } catch (RuntimeException e) {
            Log.w(Link.TAG, "quiet " + e.getClass().getSimpleName());
            return false;
        }
    }

    private static boolean nothingOn(Context c) {
        Listener l = Listener.bound();
        return l != null && l.getCurrentInterruptionFilter() == NotificationManager.INTERRUPTION_FILTER_ALL;
    }

    private static void arm(Context c) {
        try {
            // allowed without a permission because setup puts the app on the battery exemption
            alarms(c).setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, lease.until, alarm(c));
        } catch (SecurityException e) {     // not exempt: a later end is better than none
            Log.w(Link.TAG, "quiet: no exact alarm");
            alarms(c).setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, lease.until, alarm(c));
        }
    }

    private static AlarmManager alarms(Context c) { return c.getSystemService(AlarmManager.class); }

    private static PendingIntent alarm(Context c) {
        return PendingIntent.getBroadcast(c, 0, new Intent(c, Quiet.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static int boot(Context c) {
        return Settings.Global.getInt(c.getContentResolver(), Settings.Global.BOOT_COUNT, 0);
    }

    // its own file: `forget` wipes the settings, and what is still on must outlast that
    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("quiet", Context.MODE_PRIVATE); }

    private static void load(Context c) {
        if (loaded) return;
        SharedPreferences p = prefs(c);
        lease.on = p.getBoolean("on", false);
        lease.declined = p.getBoolean("declined", false);
        lease.until = p.getLong("until", 0);
        lease.boot = p.getInt("boot", 0);
        loaded = true;
    }

    private static void save(Context c) {
        prefs(c).edit().putBoolean("on", lease.on).putBoolean("declined", lease.declined).putLong("until", lease.until)
                .putInt("boot", lease.boot).commit();
    }

    /** `quiet {"on", "for"}` from the computer. */
    static final class Riding implements Link.Hook {
        private Context ctx;
        private volatile boolean quiet;     // the computer named "quiet" in its last hello

        @Override public String can() { return "quiet"; }

        @Override public void start(Link l) {
            ctx = l.ctx;
            restore(l.ctx);
        }

        @Override public void forget(Link l) {
            if (ctx == null && l != null) ctx = l.ctx;
            over(l.ctx);
        }

        @Override public void reset(Context c) {
            ctx = c;
            over(c);
        }

        /** The option is no longer in the computer's hello: end quiet at once, before Switches disables the receiver. */
        @Override public void options(List<String> names) {
            quiet = names != null && names.contains("quiet");
            if (quiet) return;
            Context c = ctx;
            if (c == null) {
                Link l = Link.now();
                c = l == null ? null : l.ctx;
            }
            if (c != null) over(c);
        }

        @Override public void filtered(Link l, int filter) {
            l.run(() -> { if (Quiet.heard(l.ctx, filter)) l.write(Json.of("type", "quiet", "on", false)); });
        }

        @Override public boolean command(Link l, String verb, String id, JSONObject m) {
            if (!verb.equals("quiet")) return false;
            Object on = m.opt("on");
            if (Boolean.FALSE.equals(on)) {             // ending is never refused
                over(l.ctx);
                l.ok(id);
                return true;
            }
            if (!quiet) {                               // the option is not in the last options list
                l.no(id, "off");
                return true;
            }
            int seconds = Lease.seconds(m.opt("for"));
            if (!Boolean.TRUE.equals(on) || seconds == 0) {
                l.no(id, "bad_argument");
            } else if (!l.ctx.getSystemService(NotificationManager.class).isNotificationPolicyAccessGranted()) {
                l.no(id, "no_access");
            } else {
                take(l.ctx, seconds);
                l.write(Json.of("re", id, "ok", true, "on", ours()));     // off: the user's word on the phone holds
            }
            return true;
        }
    }
}
