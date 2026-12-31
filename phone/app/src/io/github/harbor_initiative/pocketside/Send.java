// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.database.Cursor;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.OpenableColumns;
import android.util.Log;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;

/**
 * Sends what was shared, one share after the other, on a thread of its own, so that the link goes on carrying
 * alerts. Its notification is the progress; a failure is a notification that stays. What a share says, names or
 * holds is never logged and never stored.
 */
public class Send extends Service implements Outbox.Progress {
    static final String TAG = "Pocketside";
    static final Outbox outbox = new Outbox();
    /** The connection to the computer, given here by the connection once it is up for use. Null until then. */
    static volatile Wire wire;
    static final int ONGOING = 2, FAILED = 100, KEPT = 20, WAITING_MAX = 20;
    private static final long AWAKE_MS = 60_000;
    private static int failures;

    private static final class Job {
        final Outbox.Result why;
        final String kind;
        final List<Outbox.Item> items = new ArrayList<>();
        final long under;                       // the pairing the share was read under, when it was taken
        Job(Outbox.Result why, String kind) {
            this.why = why;
            this.kind = kind;
            Wire w = wire;
            this.under = w == null ? -1 : w.generation();
        }
    }

    private final ArrayDeque<Job> waiting = new ArrayDeque<>();
    private Thread worker;
    private int last;                       // the newest start: stop only if none came after it
    private PowerManager.WakeLock awake;
    private long drawn;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public synchronized int onStartCommand(Intent i, int flags, int id) {
        NotificationManager m = getSystemService(NotificationManager.class);
        m.createNotificationChannel(new NotificationChannel("send", getString(R.string.channel_sending),
                NotificationManager.IMPORTANCE_LOW));
        m.createNotificationChannel(new NotificationChannel("send_failed", getString(R.string.channel_failed),
                NotificationManager.IMPORTANCE_DEFAULT));
        startForeground(ONGOING, progress(0, 1, 0, null), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        if (awake == null) {
            awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Pocketside:share");
            awake.setReferenceCounted(false);
        }
        last = id;
        if (i != null) {
            if (waiting.size() < WAITING_MAX) waiting.add(job(i));
            else failed(Outbox.Result.NOT_ARRIVED);
        }
        if (worker == null) {
            awake.acquire(AWAKE_MS);
            worker = new Thread(this::work, "share");
            worker.start();
        }
        return START_NOT_STICKY;
    }

    @Override public synchronized void onDestroy() {
        waiting.clear();
        if (worker != null) worker.interrupt();
        worker = null;
    }

    private Job job(Intent i) {
        String why = i.getStringExtra("why"), text = i.getStringExtra("text");
        if (why != null) return new Job(Outbox.Result.valueOf(why), null);
        if (text != null) {
            Job j = new Job(null, "text");
            j.items.add(textItem(text.getBytes(StandardCharsets.UTF_8)));
            return j;
        }
        Job j = new Job(null, "files");
        ClipData clip = i.getClipData();
        for (int n = 0; clip != null && n < clip.getItemCount(); n++) {
            Uri u = clip.getItemAt(n).getUri();
            if (u != null && Outbox.mayRead(u.getScheme(), u.getAuthority(), getPackageName())) j.items.add(fileItem(u));
        }
        return j.items.isEmpty() ? new Job(Outbox.Result.NOT_ARRIVED, null) : j;
    }

    private void work() {
        Thread me = Thread.currentThread();
        while (true) {
            Job j;
            synchronized (this) {
                if (worker != me) return;               // the service was taken down
                j = waiting.poll();
                if (j == null) {
                    worker = null;
                    stopForeground(STOP_FOREGROUND_REMOVE);
                    if (awake.isHeld()) awake.release();
                    stopSelf(last);
                    return;
                }
            }
            Outbox.Result why;
            try {
                why = j.why != null ? j.why : share(j);
            } catch (InterruptedException e) {
                return;
            } catch (Throwable e) {                 // an Error too: the next share must still go
                Log.w(TAG, "share " + e.getClass().getSimpleName());
                why = Outbox.Result.NOT_ARRIVED;
            }
            if (why == Outbox.Result.SENT) new Handler(Looper.getMainLooper())
                    .post(() -> Toast.makeText(getApplicationContext(), R.string.sent, Toast.LENGTH_SHORT).show());
            else {
                Log.i(TAG, "share not sent");
                failed(why);
            }
        }
    }

    /** The share as the connection is to be used: null wire means no connection yet, and the share says so. */
    private Outbox.Result share(Job j) throws InterruptedException {
        Wire w = wire;
        return w == null ? Outbox.Result.NOT_CONNECTED : outbox.send(w, this, j.kind, j.items, j.under);
    }

    private void failed(Outbox.Result result) {
        int id;
        synchronized (Send.class) { id = FAILED + failures++ % KEPT; }
        String words = words(result);
        getSystemService(NotificationManager.class).notify(id, new Notification.Builder(this, "send_failed")
                .setSmallIcon(R.drawable.ic_stat_pocketside).setContentTitle(words)
                .setStyle(new Notification.BigTextStyle().bigText(words)).build());
    }

    /** The sentence the user reads for each result. */
    private String words(Outbox.Result result) {
        switch (result) {
            case SENT: return getString(R.string.sent);
            case NOT_CONNECTED: return getString(R.string.not_connected);
            case NOT_ARRIVED: return getString(R.string.not_arrived);
            case REFUSED: return getString(R.string.refused);
            case TOO_BIG: return getString(R.string.too_big);
            case TOO_MANY: return getString(R.string.too_many, Outbox.ITEMS);
            case TOO_LONG: return getString(R.string.too_long);
            case NO_ANSWER: return getString(R.string.no_answer);
            case UPDATE: return getString(R.string.update);
            case NO_ROOM: return getString(R.string.no_room);
            case ENOUGH: return getString(R.string.enough);
        }
        throw new AssertionError(result);
    }

    private Notification progress(int item, int count, long sent, Long size) {
        Notification.Builder b = new Notification.Builder(this, "send").setSmallIcon(R.drawable.ic_stat_pocketside)
                .setContentTitle(getString(R.string.sending)).setOngoing(true).setOnlyAlertOnce(true);
        if (count > 1) b.setContentText(getString(R.string.sending_count, Math.max(1, item), count));
        boolean known = size != null && size > 0;
        b.setProgress(1000, known ? (int) Math.min(1000, sent * 1000 / size) : 0, !known);
        return b.build();
    }

    @Override public void shown(int item, int count, long sent, Long size) {
        awake.acquire(AWAKE_MS);            // a time limit, moved on while something happens
        long now = SystemClock.elapsedRealtime();
        if (now - drawn < 500) return;
        drawn = now;
        getSystemService(NotificationManager.class).notify(ONGOING, progress(item, count, sent, size));
    }

    // ---------- the things shared

    private static Outbox.Item textItem(byte[] text) {
        return new Outbox.Item() {
            @Override public String name() { return ""; }
            @Override public String mime() { return "text/plain"; }
            @Override public Long size() { return (long) text.length; }
            @Override public InputStream open() { return new ByteArrayInputStream(text); }
        };
    }

    /** A file in another app, asked only on the thread that sends it: its provider may be slow or gone. */
    private Outbox.Item fileItem(Uri u) {
        ContentResolver r = getContentResolver();
        return new Outbox.Item() {
            private Object column(String which) {
                try (Cursor c = r.query(u, new String[]{which}, null, null, null)) {
                    if (c == null || !c.moveToFirst() || c.getColumnCount() < 1 || c.isNull(0)) return null;
                    return which.equals(OpenableColumns.SIZE) ? (Object) c.getLong(0) : c.getString(0);
                } catch (RuntimeException e) {
                    return null;            // name and size are courtesies: the bytes are what counts
                }
            }

            @Override public String name() { return (String) column(OpenableColumns.DISPLAY_NAME); }
            @Override public String mime() { return r.getType(u); }
            @Override public Long size() { return (Long) column(OpenableColumns.SIZE); }
            @Override public InputStream open() throws Exception { return r.openInputStream(u); }
        };
    }
}
