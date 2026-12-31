// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.PowerManager;
import android.os.SystemClock;
import android.service.notification.StatusBarNotification;
import java.util.Iterator;
import java.util.List;
import org.json.JSONObject;

/**
 * The phone's camera, as the computer asks for it. While the phone's camera is on for the computer, a notice stands on
 * the phone: "Your computer is using the camera", with Stop, also on the lock screen. The
 * computer's program looks for the notice before it opens the camera, and ends the camera when it is gone, so the
 * notice is what the user can see and press. Stop, or swiping the notice away, is a Stop.
 *   command  camera {"on": bool}: on shows the notice and answers ok only when it stands; off takes it down.
 *   Stop     the notice goes and {"type":"camera","stop":true} goes to the computer. Without a link it is kept, and sent
 *            after the next greeting when that comes within 5 minutes and no "on" came first.
 * The notice gone in any other way (the user switches the app's notifications off) is a Stop too, seen within 5 s.
 * The link gone for 30 s, the listener stopped, the app's data cleared or the app removed: the notice goes.
 */
public final class Filming implements Link.Hook {
    static final int ID = 7;
    static final String TAG = "camera", CHANNEL = "camera", STOP = "io.github.harbor_initiative.pocketside.CAMERA_STOP";
    static final long GONE_MS = 30_000, KEPT_MS = 300_000, SHOW_MS = 1500, STEP_MS = 100, CHECK_MS = 5_000;

    // all of it under `lock`: the hooks run on the link's thread, the Stop on the broadcast's
    private static final Object lock = new Object();
    private static boolean on;                  // the notice is up for the computer
    private static boolean kept, linked;        // a Stop waits for a link; the link is greeted
    private static long keptAt;                 // when that Stop came (elapsedRealtime)
    private static int shown;                   // counts the "on"s: only the newest one is looked after
    private static int gen;                     // counts the link's changes: an old 30 s timer does nothing
    private static boolean camera;              // the computer's last options list names camera
    private static PowerManager.WakeLock awake; // the processor, while the notice stands

    @Override public String can() { return "camera"; }

    @Override public void start(Link l) { clearLeftover(l.ctx); }

    /** The computer's hello says which options may run; when camera is not named, its notice goes and later ons are off. */
    @Override public void options(List<String> names) {
        boolean on = names != null && names.contains("camera");
        synchronized (lock) {
            camera = on;
            if (!on) { kept = false; gen++; }
        }
        if (!on) {
            Link l = Link.now();
            if (l != null) takeDown(l.ctx);
        }
    }

    @Override public void greeted(Link l) {
        synchronized (lock) { linked = true; gen++; }
        flush(l);
    }

    @Override public void lost(Link l) {
        Context c = l.ctx;
        int g;
        synchronized (lock) {
            linked = false;
            if (!on) return;
            g = ++gen;
        }
        l.later(() -> expire(c, g), GONE_MS);
    }

    /** The notification access is gone: the notice goes, and nothing of the link is left to wait for. */
    @Override public void listening(Link l, boolean on) {
        if (on) return;
        synchronized (lock) { linked = false; gen++; }
        takeDown(l.ctx);
    }

    @Override public void reset(Context c) { forget(c); }

    @Override public void forget(Link l) { forget(l.ctx); }

    private static void forget(Context c) {
        synchronized (lock) { kept = false; gen++; }
        takeDown(c);
    }

    @Override public boolean command(Link l, String verb, String id, JSONObject m) {
        if (!verb.equals("camera")) return false;
        if (!onlyOn(m) || !(m.opt("on") instanceof Boolean)) { l.no(id, "bad_argument"); return true; }
        if ((Boolean) m.opt("on")) {
            synchronized (lock) {
                if (!camera) { l.no(id, "off"); return true; }
                kept = false;                                    // an "on" that comes first: the Stop before it is not sent
            }
            String refused = show(l.ctx);
            if (refused == null) { l.ok(id); int n; synchronized (lock) { n = ++shown; } after(l, n); }
            else l.no(id, refused);
        } else {
            synchronized (lock) { kept = false; }
            takeDown(l.ctx);
            l.ok(id);
        }
        return true;
    }

    /** The Stop of the notice (its button, or swiped away). Explicit and not exported: only our notice sends it. */
    public static final class Stop extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) {
            if (STOP.equals(i.getAction())) stopped(c.getApplicationContext());
        }
    }

    /** From the Stop: the notice goes, and the computer is told, now or after the next greeting. */
    static void stopped(Context c) {
        boolean was;
        synchronized (lock) { was = on; }
        takeDown(c);
        if (!was) return;
        Link l = Link.now();
        synchronized (lock) { kept = true; keptAt = SystemClock.elapsedRealtime(); }
        if (l != null) l.run(() -> flush(l));
    }

    /** Every 5 s while it is on: does the notice still stand? Android tells nobody when it takes one away itself. */
    private static void after(Link l, int n) {
        l.later(() -> {
            synchronized (lock) { if (!on || n != shown) return; }
            if (standing(l.ctx.getSystemService(NotificationManager.class))) after(l, n); else stopped(l.ctx);
        }, CHECK_MS);
    }

    /** Sends a kept Stop: only on a greeted link, once, and only within KEPT_MS of the press. */
    private static void flush(Link l) {
        synchronized (lock) {
            if (!kept || !linked) return;
            kept = false;
            if (SystemClock.elapsedRealtime() - keptAt > KEPT_MS) return;
        }
        l.write(Json.of("type", "camera", "stop", true));
    }

    /** The 30 s without a link ran out: the notice goes, unless a link came back or the camera was turned off. */
    private static void expire(Context c, int g) {
        synchronized (lock) {
            if (g != gen || linked || !on) return;
        }
        takeDown(c);
    }

    /** Shows the notice, and says so only when it stands: null, or the reason it does not. */
    static String show(Context c) {
        NotificationManager m = c.getSystemService(NotificationManager.class);
        if (!m.areNotificationsEnabled()) return "no_notice";
        m.createNotificationChannel(channel());
        NotificationChannel ch = m.getNotificationChannel(CHANNEL);
        if (ch == null || ch.getImportance() == NotificationManager.IMPORTANCE_NONE) return "no_notice";
        if (!standing(m)) {
            m.notify(TAG, ID, build(c));
            long end = SystemClock.elapsedRealtime() + SHOW_MS;
            while (!standing(m)) {
                if (SystemClock.elapsedRealtime() > end) { m.cancel(TAG, ID); return "no_notice"; }
                SystemClock.sleep(STEP_MS);
            }
        }
        synchronized (lock) { on = true; }
        keepAwake(c);
        return null;
    }

    /** A verb takes its own field and no others. */
    private static boolean onlyOn(JSONObject m) {
        for (Iterator<String> k = m.keys(); k.hasNext(); ) {
            String key = k.next();
            if (!key.equals("id") && !key.equals("do") && !key.equals("on")) return false;
        }
        return m.has("on");
    }

    /** Takes the notice down and lets the processor go; true when the notice had been up for the computer. */
    static boolean takeDown(Context c) {
        boolean was;
        synchronized (lock) {                    // one piece: an "on" in between would lose its notice
            was = on;
            on = false;
            c.getSystemService(NotificationManager.class).cancel(TAG, ID);
            if (awake != null && awake.isHeld()) awake.release();
        }
        return was;
    }

    /** At the start of the app: a notice that a killed app left goes, since nothing of it can be on now. */
    static void clearLeftover(Context c) {
        c.getSystemService(NotificationManager.class).cancel(TAG, ID);
    }

    private static boolean standing(NotificationManager m) {
        for (StatusBarNotification s : m.getActiveNotifications())
            if (s.getId() == ID && TAG.equals(s.getTag())) return true;
        return false;
    }

    private static NotificationChannel channel() {
        NotificationChannel ch = new NotificationChannel(CHANNEL, "Camera in use", NotificationManager.IMPORTANCE_DEFAULT);
        ch.setSound(null, null);                 // no sound, no vibration: the notice is for seeing
        ch.enableVibration(false);
        ch.setShowBadge(false);
        return ch;
    }

    private static Notification build(Context c) {
        return new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_pocketside)
                .setContentTitle("Your computer is using the camera")
                .setOngoing(true)
                .setVisibility(Notification.VISIBILITY_PUBLIC)       // on the lock screen too
                .setWhen(System.currentTimeMillis()).setShowWhen(true).setUsesChronometer(true)
                .setDeleteIntent(stopIntent(c, 2))                   // swiped away: a Stop
                .addAction(new Notification.Action.Builder(0, "Stop", stopIntent(c, 1)).build())
                .build();
    }

    /** Explicit, immutable, to our receiver, which is not exported: nothing else can send it. */
    private static PendingIntent stopIntent(Context c, int request) {
        Intent i = new Intent(c, Stop.class).setAction(STOP);
        return PendingIntent.getBroadcast(c, request, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static void keepAwake(Context c) {
        synchronized (lock) {
            if (awake == null) {
                awake = c.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Pocketside:camera");
                awake.setReferenceCounted(false);
            }
            if (!awake.isHeld()) awake.acquire();
        }
    }
}
