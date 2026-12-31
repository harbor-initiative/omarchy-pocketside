// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The phone's players, as a notification listener may see them: told of changes, never polling. Titles are not
 * logged.
 */
final class Players implements Link.Hook {
    // one watch for each link: a link that is ending must not take down the one after it
    private final Map<Link, Watch> watches = new ConcurrentHashMap<>();
    private volatile boolean music;    // the computer named "music" in its last hello
    private volatile boolean access;   // the notification access is bound

    @Override public String can() { return "media"; }

    @Override public void start(Link l) {
        if (music && access && Link.paired(l.ctx)) begin(l);
    }

    /** The computer's hello says which options may run; music has no component, only this hook. */
    @Override public void options(List<String> names) {
        boolean on = names != null && names.contains("music");
        if (on == music) return;
        music = on;
        if (!on) {
            for (Link l : new ArrayList<>(watches.keySet())) end(l);
        } else {
            Link l = Link.now();
            if (l != null && access) begin(l);
        }
    }

    private void begin(Link l) {
        if (!music || !access || watches.containsKey(l)) return;
        Watch w = new Watch(l);
        watches.put(l, w);
        l.run(w::begin);
    }

    private void end(Link l) {
        Watch w = watches.remove(l);
        if (w != null) w.end();
    }

    /** The notification access went away: the player goes, and so does the watch, until the access comes back. */
    @Override public void listening(Link l, boolean on) {
        access = on;
        if (!on) {
            end(l);
            if (music && l.up()) l.write(blank());
        } else if (music) {
            begin(l);
        }
    }

    @Override public void lost(Link l) {
        end(l);
    }

    @Override public void forget(Link l) {
        end(l);
    }

    @Override public void reset(Context c) {
        for (Link l : new ArrayList<>(watches.keySet())) end(l);
    }

    @Override public void greeted(Link l) {
        if (music && access && !watches.containsKey(l)) {
            begin(l);
            return;
        }
        Watch w = watches.get(l);
        if (w != null) w.greeted();
    }

    private static JSONObject blank() {
        return Json.of("type", "media", "title", "", "artist", "", "app", "", "state", "none",
                "can", new JSONArray());
    }

    @Override public boolean command(Link l, String verb, String id, JSONObject m) {
        if (!verb.equals("media")) return false;
        if (!music) {
            l.no(id, "off");
            return true;
        }
        Object key = m.opt("key");
        if (!"play".equals(key) && !"pause".equals(key) && !"next".equals(key) && !"previous".equals(key)) {
            l.no(id, "bad_argument");
            return true;
        }
        if (!l.firstTime(id)) {
            l.no(id, "repeat");
            return true;
        }
        Watch w = watches.get(l);
        MediaController c = w == null ? null : w.chosen();
        if (c == null) {
            l.no(id, "no_player");
            return true;
        }
        // the player's own controls: a media key event could answer a call
        MediaController.TransportControls t = c.getTransportControls();
        switch ((String) key) {
            case "play": t.play(); break;
            case "pause": t.pause(); break;
            case "next": t.skipToNext(); break;
            default: t.skipToPrevious();
        }
        l.ok(id);
        return true;
    }

    /** All of its state is on its link's thread. */
    private static final class Watch {
        private final Link link;
        private MediaSessionManager sessions;
        private boolean over;
        private final List<MediaController> players = new ArrayList<>();
        private String sent = "";               // the last message, so that only news goes out
        private long sentAt;
        private boolean waiting;                // a later look is on its way

        private final MediaSessionManager.OnActiveSessionsChangedListener listed = now -> on(() -> watch(now));

        private final MediaController.Callback changes = new MediaController.Callback() {
            @Override public void onPlaybackStateChanged(PlaybackState s) { on(Watch.this::changed); }
            @Override public void onMetadataChanged(MediaMetadata m) { on(Watch.this::changed); }
            @Override public void onSessionDestroyed() { on(Watch.this::changed); }
        };

        Watch(Link link) { this.link = link; }

        void begin() {
            Handler main = new Handler(Looper.getMainLooper());
            ComponentName us = new ComponentName(link.ctx, Listener.class);
            sessions = link.ctx.getSystemService(MediaSessionManager.class);
            sessions.addOnActiveSessionsChangedListener(listed, us, main);
            watch(sessions.getActiveSessions(us));
        }

        void end() {
            over = true;
            try {
                if (sessions != null) sessions.removeOnActiveSessionsChangedListener(listed);
            } finally {
                for (MediaController c : players) c.unregisterCallback(changes);
                players.clear();
            }
        }

        void greeted() {                        // a new connection knows nothing: say it, changed or not
            sent = "";
            send(message().toString());
        }

        /** Android's callbacks arrive on the main thread. */
        private void on(Runnable r) {
            link.run(r);
        }

        private void watch(List<MediaController> now) {
            if (over) return;
            for (MediaController c : players) c.unregisterCallback(changes);
            players.clear();
            if (now != null) {
                Handler main = new Handler(Looper.getMainLooper());
                for (MediaController c : now) {
                    if (!Rules.allowed(c.getPackageName(), link.ctx.getPackageName())) continue;   // before anything is read
                    players.add(c);
                    c.registerCallback(changes, main);
                }
            }
            changed();
        }

        private void changed() {
            if (over) return;
            String m = message().toString();
            if (m.equals(sent)) return;         // a player that chatters does not keep the phone awake
            if (link.up()) link.wake();
            long wait = sentAt + Playing.EVERY_MS - SystemClock.elapsedRealtime();
            if (wait <= 0) send(m);
            else if (!waiting) {                // the last state always arrives: look again when the second is up
                waiting = true;
                link.wake();
                link.later(() -> {
                    waiting = false;
                    changed();
                }, wait);
            }
        }

        private void send(String m) {
            if (!link.up()) return;             // the next greeting says it
            sent = m;
            sentAt = SystemClock.elapsedRealtime();
            try { link.write(new JSONObject(m)); }
            catch (Exception e) { Log.w(Link.TAG, "media " + e.getClass().getSimpleName()); }
        }

        MediaController chosen() {
            List<String> states = new ArrayList<>();
            for (MediaController c : players) {
                PlaybackState s = c.getPlaybackState();
                states.add(s == null ? null : Playing.state(s.getState()));
            }
            int i = Playing.choose(states);
            return i < 0 ? null : players.get(i);
        }

        private JSONObject message() {
            MediaController c = chosen();
            PlaybackState s = c == null ? null : c.getPlaybackState();
            String state = s == null ? null : Playing.state(s.getState());
            if (state == null) return blank();
            MediaMetadata d = c.getMetadata();
            return Json.of("type", "media",
                    "title", text(d, MediaMetadata.METADATA_KEY_TITLE, MediaMetadata.METADATA_KEY_DISPLAY_TITLE),
                    "artist", text(d, MediaMetadata.METADATA_KEY_ARTIST, MediaMetadata.METADATA_KEY_ALBUM_ARTIST),
                    "app", Json.cut(label(c.getPackageName()), Playing.TEXT),
                    "state", state, "can", new JSONArray(Playing.can(s.getActions())));
        }

        private static String text(MediaMetadata d, String key, String other) {
            if (d == null) return "";
            CharSequence t = d.getText(key);
            if (t == null || t.length() == 0) t = d.getText(other);
            return Json.cut(t, Playing.TEXT);
        }

        private CharSequence label(String pkg) {
            try {
                PackageManager pm = link.ctx.getPackageManager();
                return pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0));
            } catch (Exception e) {
                return pkg;
            }
        }
    }
}
