// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.service.notification.NotificationListenerService;
import android.util.Base64;

import java.util.Arrays;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;

/**
 * Setup from the computer, over adb: takes the computer's address and certificate, makes this
 * phone's key if there is none, and answers with this phone's certificate.
 *   am broadcast --include-stopped-packages -n io.github.harbor_initiative.pocketside/.Setup --es host A.B.C.D --ei port N --es cert BASE64
 *
 * With the action io.github.harbor_initiative.pocketside.NUDGE it asks a link that is down to try now, and Android to bind
 * the notification listener when it is not bound (the computer's bridge sends it). With
 * io.github.harbor_initiative.pocketside.END, before an uninstall, it ends what is ours on the phone and answers "ended".
 * The manifest lets nobody but the shell and the system send to this receiver.
 */
public class Setup extends BroadcastReceiver {
    /** One pairing at a time: the check, an optional forget and the write are one operation. A second broadcast waits for
     *  this long, then answers failed, so it still answers within the broadcast's time even if a forget hangs. */
    private static final ReentrantLock PAIRING = new ReentrantLock();
    private static final long PAIR_WAIT_MS = 5000;

    @Override public void onReceive(Context c, Intent i) {
        if ("io.github.harbor_initiative.pocketside.NUDGE".equals(i.getAction())) {
            Link.nudge();
            bind(c);
            return;
        }
        if ("io.github.harbor_initiative.pocketside.END".equals(i.getAction())) {
            end(c);
            setResultData("ended");
            return;
        }
        // the answer can wait for a forget on the link's thread, so the work is done off the main thread
        PendingResult pending = goAsync();
        new Thread(() -> {
            String answer;
            try { answer = pair(c, i); }
            catch (Throwable t) { answer = "failed " + t.getClass().getSimpleName(); }
            pending.setResultData(answer);
            pending.finish();
        }, "setup").start();
    }

    /** The pairing: the answer is what happened. */
    private static String pair(Context c, Intent i) {
        String host = i.getStringExtra("host"), cert = i.getStringExtra("cert");
        int port = i.getIntExtra("port", 47561);
        if (!privateAddress(host) || port < 1 || port > 65535 || cert == null) return "bad_argument";
        String mine;
        try {
            byte[] given = Base64.decode(cert, Base64.DEFAULT);
            Keys.certificate(given);                                        // must parse
            if (!PAIRING.tryLock(PAIR_WAIT_MS, TimeUnit.MILLISECONDS)) return "failed";
            try {
                // one computer at a time: another certificate changes nothing, unless the person said yes (replace), and
                // then the old computer is forgotten first
                String known = Keys.prefs(c).getString("cert", null);
                if (known != null && !Arrays.equals(given, Base64.decode(known, Base64.DEFAULT))) {
                    if (!i.getBooleanExtra("replace", false)) return "other_computer";
                    if (!Link.forgetNow(c)) return "failed";        // the old computer is not forgotten: the new one is not kept
                    known = null;
                }
                // the key is gone for a computer we know: this phone cannot prove itself, so it makes no key of its own
                if (known != null && !Keys.has()) return "key_gone";
                SharedPreferences p = Keys.prefs(c);
                // the secret belongs to the pairing: a pairing again with the same computer keeps it, a new pairing makes one
                String secret = known == null ? null : p.getString("secret", null);
                if (secret == null) secret = Keys.makeSecret();
                mine = Base64.encodeToString(Keys.ensure(), Base64.NO_WRAP);
                p.edit().putString("host", host).putInt("port", port).putString("cert", cert)
                        .putString("secret", secret).commit();
            } finally {
                PAIRING.unlock();
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return "failed";
        } catch (Exception e) {
            return "failed " + e.getClass().getSimpleName();
        }
        Link.poke();
        bind(c);
        return mine;
    }

    /** Asks Android to bind the notification listener, which carries the alerts, unless it is bound already. */
    private static void bind(Context c) {
        if (Listener.bound() == null) NotificationListenerService.requestRebind(new ComponentName(c, Listener.class));
    }

    /** The computer is reached over the private network only: Tailscale's addresses, 100.64.0.0/10. */
    static boolean privateAddress(String host) {
        if (host == null || !host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) return false;
        String[] p = host.split("\\.");
        for (String part : p) if (Integer.parseInt(part) > 255) return false;
        int second = Integer.parseInt(p[1]);
        return p[0].equals("100") && second >= 64 && second <= 127;
    }

    private static void end(Context c) {
        for (Link.Hook h : Link.hooks) h.reset(c.getApplicationContext());
    }
}
