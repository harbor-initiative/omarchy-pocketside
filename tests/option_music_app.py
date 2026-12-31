#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The app's music hook and the Playing rules against stand-in media sessions: the first player that plays else the
first listed, at most one media message a second with the last state arriving, the four keys going to the player's
own TransportControls, no_player, bad_argument and repeat, the notification access taken away sending none and ending
the watch, listening true watching again, the hook only answering while music is in the options and lost ending it."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()
import app_link as K  # noqa: E402

TIMEOUT = 120
CHECK_LINE = re.compile(r"checks (\d+) passed, (\d+) failed")


def timed(cmd):
    p = subprocess.run(["timeout", str(TIMEOUT), *map(str, cmd)], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    if p.returncode == 124:
        return None
    return p


def step(what, cmd):
    p = timed(cmd)
    if p is None:
        L.check(what, False, f"stopped after {TIMEOUT} s")
        L.finish()
    if p.returncode != 0:
        L.check(what, False, (p.stdout + p.stderr)[-800:].strip())
        L.finish()
    return p


PACKAGE_MANAGER = r'''package android.content.pm;
import android.content.ComponentName;
import android.content.res.Resources;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
public class PackageManager {
    public static final int COMPONENT_ENABLED_STATE_DEFAULT = 0;
    public static final int COMPONENT_ENABLED_STATE_ENABLED = 1;
    public static final int COMPONENT_ENABLED_STATE_DISABLED = 2;
    public static final int DONT_KILL_APP = 1;
    public static final class Setting {
        public final ComponentName component;
        public final int state, flags;
        Setting(ComponentName component, int state, int flags) {
            this.component = component; this.state = state; this.flags = flags;
        }
    }
    public final List<Setting> settings = Collections.synchronizedList(new ArrayList<>());
    public void setComponentEnabledSetting(ComponentName component, int state, int flags) {
        settings.add(new Setting(component, state, flags));
    }
    public static final Map<String, String> labels = new ConcurrentHashMap<>();
    private final String version;
    public PackageManager(String version) { this.version = version; }
    public PackageInfo getPackageInfo(String packageName, int flags) throws NameNotFoundException {
        PackageInfo info = new PackageInfo();
        info.versionName = version;
        return info;
    }
    public ApplicationInfo getApplicationInfo(String packageName, int flags) throws NameNotFoundException {
        if (packageName == null || packageName.isEmpty()) throw new NameNotFoundException("package");
        return new ApplicationInfo(packageName, 0);
    }
    public CharSequence getApplicationLabel(ApplicationInfo app) {
        return labels.getOrDefault(app.publicSourceDir, app.publicSourceDir);
    }
    public Resources getResourcesForApplication(ApplicationInfo app) throws NameNotFoundException {
        if (app.publicSourceDir == null || app.publicSourceDir.isEmpty()) throw new NameNotFoundException(app.publicSourceDir);
        return new Resources();
    }
    public static class NameNotFoundException extends Exception {
        public NameNotFoundException(String name) { super(name); }
    }
}
'''

MEDIA_STUBS = {
    "android/media/session/PlaybackState.java": r'''package android.media.session;
public class PlaybackState {
    public static final int STATE_NONE = 0, STATE_STOPPED = 1, STATE_PAUSED = 2, STATE_PLAYING = 3,
            STATE_FAST_FORWARDING = 4, STATE_REWINDING = 5, STATE_BUFFERING = 6, STATE_ERROR = 7,
            STATE_CONNECTING = 8, STATE_SKIPPING_TO_NEXT = 9, STATE_SKIPPING_TO_PREVIOUS = 10,
            STATE_SKIPPING_TO_QUEUE_ITEM = 11;
    public static final long ACTION_STOP = 1L, ACTION_PAUSE = 2L, ACTION_PLAY = 4L, ACTION_REWIND = 8L,
            ACTION_SKIP_TO_PREVIOUS = 16L, ACTION_SKIP_TO_NEXT = 32L, ACTION_FAST_FORWARD = 64L,
            ACTION_PLAY_PAUSE = 512L;
    private final int state;
    private final long actions;
    public PlaybackState(int state, long actions) { this.state = state; this.actions = actions; }
    public int getState() { return state; }
    public long getActions() { return actions; }
}
''',
    "android/media/MediaMetadata.java": r'''package android.media;
import java.util.HashMap;
import java.util.Map;
public class MediaMetadata {
    public static final String METADATA_KEY_TITLE = "android.media.metadata.TITLE";
    public static final String METADATA_KEY_DISPLAY_TITLE = "android.media.metadata.DISPLAY_TITLE";
    public static final String METADATA_KEY_ARTIST = "android.media.metadata.ARTIST";
    public static final String METADATA_KEY_ALBUM_ARTIST = "android.media.metadata.ALBUM_ARTIST";
    private final Map<String, String> texts = new HashMap<>();
    public MediaMetadata put(String key, String value) { if (value != null) texts.put(key, value); return this; }
    public CharSequence getText(String key) { return texts.get(key); }
}
''',
    "android/media/session/MediaController.java": r'''package android.media.session;
import android.media.MediaMetadata;
import android.os.Handler;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
public class MediaController {
    public static final List<String> CALLS = Collections.synchronizedList(new ArrayList<>());
    public static class Callback {
        public void onPlaybackStateChanged(PlaybackState s) { }
        public void onMetadataChanged(MediaMetadata m) { }
        public void onSessionDestroyed() { }
    }
    private final String pkg;
    private PlaybackState state;
    private MediaMetadata meta;
    private Callback callback;
    private final TransportControls controls = new TransportControls();
    public MediaController(String pkg, PlaybackState state, MediaMetadata meta) {
        this.pkg = pkg; this.state = state; this.meta = meta;
    }
    public String getPackageName() { return pkg; }
    public PlaybackState getPlaybackState() { return state; }
    public MediaMetadata getMetadata() { return meta; }
    public void registerCallback(Callback c, Handler h) {
        if (c == null) throw new IllegalArgumentException("callback");
        callback = c;
    }
    public void unregisterCallback(Callback c) { if (callback == c) callback = null; }
    public boolean registered() { return callback != null; }
    public void setState(PlaybackState s) { state = s; if (callback != null) callback.onPlaybackStateChanged(s); }
    public void setMetadata(MediaMetadata m) { meta = m; if (callback != null) callback.onMetadataChanged(m); }
    public void destroy() { if (callback != null) callback.onSessionDestroyed(); }
    public TransportControls getTransportControls() { return controls; }
    public final class TransportControls {
        private void note(String what) { CALLS.add(pkg + ":" + what); }
        public void play() { note("play"); }
        public void pause() { note("pause"); }
        public void skipToNext() { note("next"); }
        public void skipToPrevious() { note("previous"); }
    }
    public static List<String> calls() { synchronized (CALLS) { return new ArrayList<>(CALLS); } }
    public static void clearCalls() { CALLS.clear(); }
}
''',
    "android/media/session/MediaSessionManager.java": r'''package android.media.session;
import android.content.ComponentName;
import android.os.Handler;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
public class MediaSessionManager {
    public interface OnActiveSessionsChangedListener {
        void onActiveSessionsChanged(List<MediaController> controllers);
    }
    private final List<OnActiveSessionsChangedListener> listeners =
            Collections.synchronizedList(new ArrayList<>());
    private List<MediaController> active = new ArrayList<>();
    public volatile boolean granted = true;
    public synchronized void addOnActiveSessionsChangedListener(OnActiveSessionsChangedListener l,
            ComponentName c, Handler h) {
        if (l == null || c == null) throw new IllegalArgumentException("listener");
        if (!granted) throw new SecurityException("no notification access");
        listeners.add(l);
    }
    public void removeOnActiveSessionsChangedListener(OnActiveSessionsChangedListener l) {
        if (l != null) listeners.remove(l);
    }
    public synchronized List<MediaController> getActiveSessions(ComponentName c) {
        if (c == null || !granted) throw new SecurityException("no notification access");
        return new ArrayList<>(active);
    }
    public synchronized void setActive(List<MediaController> now) {
        active = new ArrayList<>(now);
    }
    public synchronized void fireChanged() {
        List<MediaController> now = new ArrayList<>(active);
        List<OnActiveSessionsChangedListener> ls;
        synchronized (listeners) { ls = new ArrayList<>(listeners); }
        for (OnActiveSessionsChangedListener l : ls) l.onActiveSessionsChanged(new ArrayList<>(now));
    }
    public int listenerCount() { return listeners.size(); }
}
''',
}

APP_TEST_SOURCES = {
    "io/github/harbor_initiative/pocketside/MusicContext.java": r'''package io.github.harbor_initiative.pocketside;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.media.session.MediaSessionManager;
final class MusicPackageManager extends PackageManager {
    MusicPackageManager() { super("0.1.0"); }
    public ApplicationInfo getApplicationInfo(String packageName, int flags) throws NameNotFoundException {
        if (packageName == null || packageName.isEmpty()) throw new NameNotFoundException("package");
        return new ApplicationInfo(packageName, 0);
    }
}
final class MusicContext extends FakeContext {
    final MediaSessionManager sessions = new MediaSessionManager();
    private final PackageManager pm = new MusicPackageManager();
    MusicContext() { super("0.1.0"); }
    @Override public <T> T getSystemService(Class<T> serviceClass) {
        if (serviceClass == MediaSessionManager.class) return serviceClass.cast(sessions);
        return super.getSystemService(serviceClass);
    }
    @Override public PackageManager getPackageManager() { return pm; }
}
''',
    "io/github/harbor_initiative/pocketside/MusicCheck.java": r'''package io.github.harbor_initiative.pocketside;
import android.content.pm.PackageManager;
import android.media.session.MediaController;
import android.media.MediaMetadata;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

public final class MusicCheck {
    static int passed, failed;
    static final List<JSONObject> INCOMING = Collections.synchronizedList(new ArrayList<>());
    static final Object LOCK = new Object();

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    static void check(String what, boolean ok) { check(what, ok, ""); }

    static KeyStore load(Path p12) throws Exception {
        KeyStore ks = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(p12)) { ks.load(in, Computer.PASS.toCharArray()); }
        return ks;
    }

    static String b64(X509Certificate c) throws Exception {
        return java.util.Base64.getEncoder().encodeToString(c.getEncoded());
    }

    static void startReader(Computer.Session s) {
        Thread t = new Thread(() -> {
            try {
                while (true) {
                    String line = s.line();
                    if (line == null) return;
                    JSONObject m = new JSONObject(line);
                    synchronized (LOCK) { INCOMING.add(m); LOCK.notifyAll(); }
                }
            } catch (Exception ignored) { }
        }, "music-reader");
        t.setDaemon(true);
        t.start();
    }

    static JSONObject awaitMedia(String state, String title, long ms) throws Exception {
        long end = System.currentTimeMillis() + ms;
        synchronized (LOCK) {
            while (true) {
                for (JSONObject o : INCOMING) {
                    if (!"media".equals(o.optString("type"))) continue;
                    if (state != null && !state.equals(o.optString("state"))) continue;
                    if (title != null && !title.equals(o.optString("title"))) continue;
                    return o;
                }
                long left = end - System.currentTimeMillis();
                if (left <= 0) return null;
                LOCK.wait(left);
            }
        }
    }

    static JSONObject awaitReply(String id, long ms) throws Exception {
        long end = System.currentTimeMillis() + ms;
        synchronized (LOCK) {
            while (true) {
                for (JSONObject o : INCOMING)
                    if (id.equals(o.optString("re"))) return o;
                long left = end - System.currentTimeMillis();
                if (left <= 0) return null;
                LOCK.wait(left);
            }
        }
    }

    static JSONObject awaitHello(long ms) throws Exception {
        long end = System.currentTimeMillis() + ms;
        synchronized (LOCK) {
            while (true) {
                for (JSONObject o : INCOMING)
                    if ("hello".equals(o.optString("type"))) return o;
                long left = end - System.currentTimeMillis();
                if (left <= 0) return null;
                LOCK.wait(left);
            }
        }
    }

    static int countMedia() {
        int n = 0;
        synchronized (LOCK) {
            for (JSONObject o : INCOMING) if ("media".equals(o.optString("type"))) n++;
        }
        return n;
    }

    static void clearMedia() {
        synchronized (LOCK) { INCOMING.removeIf(o -> "media".equals(o.optString("type"))); }
    }

    static boolean waitFor(java.util.function.BooleanSupplier f, long ms) throws Exception {
        long end = System.currentTimeMillis() + ms;
        while (System.currentTimeMillis() < end) {
            if (f.getAsBoolean()) return true;
            Thread.sleep(20);
        }
        return f.getAsBoolean();
    }

    static MediaMetadata meta(String title, String artist) {
        return new MediaMetadata().put(MediaMetadata.METADATA_KEY_TITLE, title)
                .put(MediaMetadata.METADATA_KEY_ARTIST, artist);
    }

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        KeyStore phoneStore = load(dir.resolve("phone.p12"));
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        X509Certificate computerCert = (X509Certificate) load(dir.resolve("computer.p12")).getCertificate("computer");
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        PackageManager.labels.put("com.example.one", "Example Player One");
        PackageManager.labels.put("com.example.two", "Example Player Two");
        Computer comp = new Computer(dir, phone);
        MusicContext ctx = new MusicContext();
        try {
            check("Playing.state maps Android's numbers to playing, paused or a player that is gone",
                    "paused".equals(Playing.state(PlaybackState.STATE_PAUSED))
                            && "playing".equals(Playing.state(PlaybackState.STATE_PLAYING))
                            && "playing".equals(Playing.state(PlaybackState.STATE_BUFFERING))
                            && "playing".equals(Playing.state(PlaybackState.STATE_SKIPPING_TO_NEXT))
                            && Playing.state(PlaybackState.STATE_NONE) == null
                            && Playing.state(PlaybackState.STATE_STOPPED) == null
                            && Playing.state(PlaybackState.STATE_ERROR) == null, "state map");
            check("Playing.choose picks the first that plays, else the first listed, else -1",
                    Playing.choose(Arrays.asList("paused", "playing")) == 1
                            && Playing.choose(Arrays.asList("paused", "paused")) == 0
                            && Playing.choose(Arrays.asList(null, "paused", "playing")) == 2
                            && Playing.choose(Arrays.asList(null, null)) == -1, "choose");
            List<String> all = Playing.can(PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE
                    | PlaybackState.ACTION_SKIP_TO_NEXT | PlaybackState.ACTION_SKIP_TO_PREVIOUS);
            List<String> pp = Playing.can(PlaybackState.ACTION_PLAY_PAUSE);
            check("Playing.can reads the action bits, 512 as play and pause, and no action as none",
                    all.equals(Arrays.asList("play", "pause", "next", "previous"))
                            && pp.equals(Arrays.asList("play", "pause")) && Playing.can(0).isEmpty(), all + " " + pp);

            Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", comp.port())
                    .putString("cert", b64(computerCert)).commit();
            Players players = new Players();
            Link.hooks.add(players);
            Link.start(ctx);
            Computer.Session s = comp.next(10_000);
            if (s == null) { check("the link connects to the made-up computer", false, "no connection"); return; }
            s.timeout(60_000);
            check("the app's first line is the app control stream",
                    "app".equals(s.first.optString("who")) && "control".equals(s.first.optString("stream")), s.first);
            startReader(s);
            JSONObject hello = awaitHello(3000);
            boolean canMedia = false;
            if (hello != null) {
                JSONArray can = hello.optJSONArray("can");
                for (int i = 0; can != null && i < can.length(); i++)
                    if ("media".equals(can.optString(i))) canMedia = true;
            }
            check("the greeting offers share and media", hello != null && canMedia, hello);

            // the option hello gates the watch; with access bound and options music it starts watching
            Link link = Link.now();
            players.listening(link, true);
            s.say(new JSONObject().put("do", "hello").put("id", "11111111")
                    .put("options", new JSONArray().put("music")).put("codes", false).toString());
            JSONObject no = awaitMedia("none", "", 3000);
            check("with no players the watch says state none with no keys",
                    no != null && no.optJSONArray("can") != null && no.optJSONArray("can").length() == 0
                            && ctx.sessions.listenerCount() == 1, no);

            MediaController c1 = new MediaController("com.example.one",
                    new PlaybackState(PlaybackState.STATE_PAUSED, PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_PLAY),
                    meta("First Song", "First Artist"));
            MediaController c2 = new MediaController("com.example.two",
                    new PlaybackState(PlaybackState.STATE_PLAYING, PlaybackState.ACTION_PLAY
                            | PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_SKIP_TO_NEXT
                            | PlaybackState.ACTION_SKIP_TO_PREVIOUS),
                    meta("Second Song", "Second Artist"));
            List<MediaController> both = Arrays.asList(c1, c2);
            ctx.sessions.setActive(both);
            long fired = System.currentTimeMillis();
            ctx.sessions.fireChanged();
            JSONObject playing = awaitMedia("playing", "Second Song", 3000);
            long took = System.currentTimeMillis() - fired;
            boolean hasNext = false;
            if (playing != null) {
                JSONArray pcan = playing.optJSONArray("can");
                for (int i = 0; pcan != null && i < pcan.length(); i++)
                    if ("next".equals(pcan.optString(i))) hasNext = true;
            }
            check("the first player that plays is chosen and its title, artist and app go out",
                    playing != null && "Second Artist".equals(playing.optString("artist"))
                            && "Example Player Two".equals(playing.optString("app")) && hasNext, playing);
            check("the change was paced by the second already running, not sent at once",
                    playing != null && took >= 600, took);

            // keys go to the chosen controller's TransportControls; bad key, repeat and no player answer no
            MediaController.clearCalls();
            String[][] keys = {{"play", "play"}, {"pause", "pause"}, {"next", "next"}, {"previous", "previous"}};
            for (int i = 0; i < keys.length; i++) {
                MediaController.clearCalls();
                String id = "2" + i + "00000" + i;
                s.say(new JSONObject().put("do", "media").put("id", id).put("key", keys[i][0]).toString());
                JSONObject re = awaitReply(id, 3000);
                check("media " + keys[i][0] + " answers ok and calls the player's own " + keys[i][1],
                        re != null && re.optBoolean("ok")
                                && MediaController.calls().equals(Arrays.asList("com.example.two:" + keys[i][1])),
                        re + " " + MediaController.calls());
            }
            MediaController.clearCalls();
            s.say(new JSONObject().put("do", "media").put("id", "33333333").put("key", "stop").toString());
            JSONObject bad = awaitReply("33333333", 3000);
            check("a key outside the four is bad_argument and calls nothing",
                    bad != null && "bad_argument".equals(bad.optString("error")) && MediaController.calls().isEmpty(),
                    bad);
            s.say(new JSONObject().put("do", "media").put("id", "44444444").put("key", "play").toString());
            JSONObject first = awaitReply("44444444", 3000);
            s.say(new JSONObject().put("do", "media").put("id", "44444444").put("key", "play").toString());
            boolean repeated = waitFor(() -> {
                int n = 0;
                synchronized (LOCK) {
                    for (JSONObject o : INCOMING) if ("44444444".equals(o.optString("re"))) n++;
                }
                return n >= 2;
            }, 3000);
            JSONObject last = null;
            synchronized (LOCK) {
                for (JSONObject o : INCOMING) if ("44444444".equals(o.optString("re"))) last = o;
            }
            check("the same id twice is answered ok once and repeat the second time",
                    first != null && first.optBoolean("ok") && repeated && last != null
                            && "repeat".equals(last.optString("error")),
                    first + " " + last);

            // no player
            ctx.sessions.setActive(Collections.emptyList());
            ctx.sessions.fireChanged();
            check("an empty session list unregisters both players",
                    waitFor(() -> !c1.registered() && !c2.registered(), 2000),
                    c1.registered() + " " + c2.registered());
            MediaController.clearCalls();
            s.say(new JSONObject().put("do", "media").put("id", "55555555").put("key", "next").toString());
            JSONObject np = awaitReply("55555555", 3000);
            check("with no player the command says no_player and calls nothing",
                    np != null && "no_player".equals(np.optString("error")) && MediaController.calls().isEmpty(), np);

            // access taken away: callbacks and listener go, state none goes out; true watches again
            ctx.sessions.setActive(both);
            ctx.sessions.fireChanged();
            check("the players are watched again", waitFor(() -> c2.registered(), 2000));
            clearMedia();
            players.listening(link, false);
            JSONObject blank = awaitMedia("none", "", 3000);
            check("the notification access taken away removes the listener and callbacks and sends state none",
                    blank != null && ctx.sessions.listenerCount() == 0
                            && !c1.registered() && !c2.registered(),
                    blank + " " + ctx.sessions.listenerCount());
            clearMedia();
            ctx.sessions.fireChanged();
            Thread.sleep(250);
            check("with the access gone a player change sends nothing", countMedia() == 0, countMedia());

            clearMedia();
            players.listening(link, true);
            JSONObject back = awaitMedia("playing", "Second Song", 3000);
            check("listening true watches again and says the current player",
                    back != null && ctx.sessions.listenerCount() == 1 && c2.registered(), back);

            // the hook only answers while music is in the options
            s.say(new JSONObject().put("do", "hello").put("id", "66666666")
                    .put("options", new JSONArray()).put("codes", false).toString());
            check("options without music ends the watch",
                    waitFor(() -> ctx.sessions.listenerCount() == 0 && !c2.registered(), 2000),
                    ctx.sessions.listenerCount() + " " + c2.registered());
            s.say(new JSONObject().put("do", "media").put("id", "77777777").put("key", "play").toString());
            JSONObject off = awaitReply("77777777", 3000);
            check("with music not in the options a media command answers off", off != null
                    && "off".equals(off.optString("error")), off);
            clearMedia();
            s.say(new JSONObject().put("do", "hello").put("id", "88888888")
                    .put("options", new JSONArray().put("music")).put("codes", false).toString());
            JSONObject restarted = awaitMedia("playing", "Second Song", 3000);
            check("music in the options again watches and sends the current player", restarted != null, restarted);

            // a lost connection ends the watch
            comp.close();
            s.close();
            check("lost ends the watch and its listener",
                    waitFor(() -> ctx.sessions.listenerCount() == 0 && !c2.registered(), 3000),
                    ctx.sessions.listenerCount() + " " + c2.registered());
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
            t.printStackTrace();
        } finally {
            try { comp.close(); } catch (Exception ignored) { }
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
''',
}


def make_keys(folder):
    keytool = J.jdk_bin() / "keytool"
    for name in ("phone", "computer", "other"):
        step(f"the {name} key is made for the test",
             ["nice", "-n", "15", keytool, "-genkeypair", "-alias", "link" if name == "phone" else name,
              "-keyalg", "EC", "-groupname", "secp256r1", "-sigalg", "SHA256withECDSA",
              "-dname", "CN=pocketside-test", "-validity", "30", "-keystore", folder / f"{name}.p12",
              "-storetype", "PKCS12", "-storepass", "pocketside-test", "-noprompt"])


def main():
    scratch = J.scratch() / "option-music-app"
    shutil.rmtree(scratch, ignore_errors=True)
    keys, gen, out, java = scratch / "keys", scratch / "gen", scratch / "classes", scratch / "java"
    keys.mkdir(parents=True)
    gen.mkdir(parents=True)
    plat = K.platform_jar()
    K.write_r(gen / "R.java")
    K.write_texts(gen / "Texts.java")
    for name, text in MEDIA_STUBS.items():
        p = java / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    for name, text in APP_TEST_SOURCES.items():
        p = java / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    javac = [J.jdk_bin() / "javac", "--release", "17", "-nowarn", "-Xlint:-options", "-proc:none",
             "-encoding", "UTF-8", "-d"]
    step("the made-up library compiles", [*javac, out / "org", *sorted((HERE / "_java/org").rglob("*.java"))])
    pm_src = java / "override" / "android/content/pm/PackageManager.java"
    pm_src.parent.mkdir(parents=True, exist_ok=True)
    pm_src.write_text(PACKAGE_MANAGER, encoding="utf-8")
    step("the media session stand-ins compile",
         [*javac, out / "med", *sorted((java / "android").rglob("*.java")), "-cp", plat])
    step("the app's classes compile",
         [*javac, out / "main", *sorted(K.SRC.glob("*.java")), gen / "R.java", gen / "Texts.java",
          "-cp", f"{out / 'org'}:{out / 'med'}:{plat}"])
    step("the app's Android stand-ins compile",
         [*javac, out / "standin", *sorted((HERE / "_java/app/android").rglob("*.java")), "-cp", out / "org"])
    step("the package manager override compiles",
         [*javac, out / "override", pm_src, "-cp", f"{out / 'standin'}:{plat}"])
    step("the context, check and made-up computer compile",
         [*javac, out / "test", HERE / "_java/app/link/Computer.java", HERE / "_java/app/link/FakeContext.java",
          HERE / "_java/app/link/FakeKeyStore.java", *sorted((java / "io").rglob("*.java")),
          "-cp", f"{out / 'override'}:{out / 'standin'}:{out / 'med'}:{out / 'main'}:{out / 'org'}:{plat}"])
    make_keys(keys)
    path = f"{out / 'test'}:{out / 'override'}:{out / 'standin'}:{out / 'med'}:{out / 'main'}:{out / 'org'}:{plat}"
    p = timed([J.jdk_bin() / "java", "-Xmx700m", "-cp", path,
               "io.github.harbor_initiative.pocketside.MusicCheck", str(keys)])
    if p is None:
        L.check("the checks run to their end", False, f"stopped after {TIMEOUT} s")
        L.finish()
    lines = p.stdout.splitlines()
    summary = [x for x in lines if x.startswith("checks ")]
    for x in lines:
        if x.startswith("ok "):
            L.check(x[3:], True)
        elif x.startswith("FAIL "):
            name, _, note = x[5:].partition(": ")
            L.check(name, False, note + (" | " + p.stderr[-300:] if p.stderr else ""))
    counted = CHECK_LINE.fullmatch(summary[-1]) if summary else None
    L.check("the checks run to their end", counted is not None and p.returncode == 0 and int(counted[2]) == 0
            and int(counted[1]) >= 20, f"exit {p.returncode}: " + (summary[-1] if summary else p.stderr[-500:]))


if __name__ == "__main__":
    main()
    L.finish()
