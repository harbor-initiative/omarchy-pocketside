// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.media.RingtoneManager;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;

import org.json.JSONObject;

import java.util.List;

/** A short foreground service: the alarm sound for 30 s, then the alarm volume as it was. */
public class Ring extends Service {
    private static final int LENGTH_MS = 30_000;
    private final Handler later = new Handler(Looper.getMainLooper());
    private MediaPlayer player;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        NotificationManager m = getSystemService(NotificationManager.class);
        m.createNotificationChannel(new NotificationChannel("ring", "Ringing", NotificationManager.IMPORTANCE_LOW));
        startForeground(1, new Notification.Builder(this, "ring").setSmallIcon(R.drawable.ic_stat_pocketside)
                .setContentTitle("Ringing").build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        if (i == null) { stopSelf(); return START_NOT_STICKY; }
        silence();
        try {
            AudioManager a = getSystemService(AudioManager.class);
            int want = a.getStreamMaxVolume(AudioManager.STREAM_ALARM);
            SharedPreferences p = Keys.prefs(this);
            int old = p.getInt("vol_old", a.getStreamVolume(AudioManager.STREAM_ALARM));   // keep the first one
            p.edit().putInt("vol_old", old).putInt("vol_set", want).commit();
            a.setStreamVolume(AudioManager.STREAM_ALARM, want, 0);
            player = new MediaPlayer();
            player.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
            player.setWakeMode(this, PowerManager.PARTIAL_WAKE_LOCK);
            player.setDataSource(this, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM));
            player.setLooping(true);
            player.prepare();
            player.start();
            ringing(true);
            later.postDelayed(this::stopSelf, LENGTH_MS);
        } catch (Exception e) {
            Log.w("Pocketside", "ring failed " + e.getClass().getSimpleName());
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    private void silence() {
        later.removeCallbacksAndMessages(null);
        if (player != null) player.release();
        player = null;
    }

    @Override public void onDestroy() {
        silence();
        restore(this);
        ringing(false);
    }

    /** Tell the computer the alarm started or stopped, if a link is running. */
    static void ringing(boolean on) {
        Link l = Link.now();
        if (l != null) l.run(() -> l.write(Json.of("type", "ringing", "on", on)));
    }

    /** Put the alarm volume back, unless the user has changed it since. Also run at start, after a crash. */
    static void restore(Context c) {
        SharedPreferences p = Keys.prefs(c);
        int old = p.getInt("vol_old", -1);
        if (old < 0) return;
        try {
            AudioManager a = c.getSystemService(AudioManager.class);
            if (a.getStreamVolume(AudioManager.STREAM_ALARM) == p.getInt("vol_set", -1))
                a.setStreamVolume(AudioManager.STREAM_ALARM, old, 0);
            p.edit().remove("vol_old").remove("vol_set").commit();
        } catch (Exception e) {
            Log.w("Pocketside", "volume not put back " + e.getClass().getSimpleName());
        }
    }

    /** The computer's ring command: starts or stops the service while the option is on. */
    public static final class Ringing implements Link.Hook {
        private volatile boolean enabled;

        @Override public String can() { return "ring"; }

        @Override public void options(List<String> names) {
            enabled = names.contains("ring");
            if (!enabled) {
                Link l = Link.now();
                if (l != null) stop(l.ctx);
            }
        }

        @Override public boolean command(Link l, String verb, String id, JSONObject m) {
            if (!verb.equals("ring")) return false;
            Object on = m.opt("on");
            if (!(on instanceof Boolean)) {
                l.no(id, "bad_argument");
                return true;
            }
            if (!enabled) {
                l.no(id, "off");
                return true;
            }
            try {
                Intent i = new Intent(l.ctx, Ring.class);
                if (Boolean.TRUE.equals(on)) l.ctx.startForegroundService(i);
                else l.ctx.stopService(i);
                l.ok(id);
            } catch (RuntimeException e) {
                l.no(id, "off");
            }
            return true;
        }

        @Override public void forget(Link l) { stop(l.ctx); }

        @Override public void reset(Context c) { stop(c); }

        private static void stop(Context c) {
            c.stopService(new Intent(c, Ring.class));
            restore(c);
        }
    }
}
