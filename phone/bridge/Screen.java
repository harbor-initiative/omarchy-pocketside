// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.SystemClock;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.SSLSocket;
import org.json.*;

/**
 * The phone's screen: the scrcpy server that carries the picture, the phone's sound and the control, over the link.
 * Only the arguments listed in OPTION may be asked for; the sound can only be the phone's own output.
 */
final class Screen {
    private Screen() { }

    /** What the screen server may be told. Anything else is refused. */
    static final Map<String, String> OPTION = new HashMap<>();
    static {
        OPTION.put("scid", "[0-7][0-9a-f]{7}");
        OPTION.put("log_level", "info|warn|error|debug");
        OPTION.put("video_bit_rate", "[1-9][0-9]{4,7}");
        OPTION.put("audio", "false");
        // With sound, scrcpy names the bit rate and no source: there is no key for a source, so none can be asked
        // for, and start() names the phone's own playback itself. No microphone, no call, ever.
        OPTION.put("audio_bit_rate", "128000|64000");
        OPTION.put("max_size", "[1-9][0-9]{2,3}");
        OPTION.put("max_fps", "[1-9][0-9]?");
        OPTION.put("tunnel_forward", "true");
        OPTION.put("control", "true");
        OPTION.put("power_off_on_close", "true|false");
        OPTION.put("clipboard_autosync", "false");
        OPTION.put("video_codec", "h264|h265");
    }

    static java.lang.Process server;
    static volatile Runnable afterDial;    // a test seam between the dial and the lock check; never set in a product
    static final List<Closeable> streams = new ArrayList<>();
    static int turn;                       // which start this is, so a late ending touches nothing newer
    static LocalSocket sound;              // the server's sound connection, while it carries the phone's sound
    static SSLSocket soundLink;            // and where that goes

    static synchronized boolean running() { return server != null; }

    /** The arguments of screen-start, or null when one is not allowed. Two or more, each in OPTION, the first a version. */
    static List<String> checked(JSONArray a) {
        if (a == null || a.length() < 2 || a.length() > 20) return null;
        List<String> out = new ArrayList<>();
        Set<String> keys = new HashSet<>();
        for (int i = 0; i < a.length(); i++) {
            Object o = a.opt(i);
            if (!(o instanceof String) || ((String) o).length() > 64) return null;
            String s = (String) o;
            if (i == 0) {
                if (!s.matches("[0-9]{1,3}(\\.[0-9]{1,3}){1,3}")) return null;
            } else {
                int e = s.indexOf('=');
                if (e < 1) return null;
                String want = OPTION.get(s.substring(0, e));
                if (want == null || !keys.add(s.substring(0, e)) || !s.substring(e + 1).matches(want)) return null;
            }
            out.add(s);
        }
        // the stream count and the socket name depend on these: no sound, or sound at one of the rates, never both
        return keys.contains("scid") && out.contains("audio=false") != keys.contains("audio_bit_rate")
                && out.contains("tunnel_forward=true") ? out : null;
    }

    /** The camera's server is the same program with another task: it is none of the screen's business. */
    static boolean filming(String pid) { return Bridge.cmdline(pid).contains("video_source=camera"); }

    static boolean leftovers() {           // the last server and its clean-up program
        String[] all = new File("/proc").list();
        if (all != null) for (String p : all)
            if (p.matches("[0-9]+") && !filming(p) && Bridge.cmdline(p).contains("com.genymobile.scrcpy.")) return true;
        return false;
    }

    static void settle(int ms) {
        for (long end = SystemClock.elapsedRealtime() + ms; SystemClock.elapsedRealtime() < end && leftovers(); )
            SystemClock.sleep(100);
    }

    static void start(String id, List<String> args, List<String> tickets) {
        stop(false, "replaced");
        settle(3000);                      // its clean-up would otherwise switch the new picture off
        try {
            File jar = Bridge.file("server-run.jar");                    // the server deletes its own jar: a copy
            Files.copy(Bridge.file("scrcpy-server.jar").toPath(), jar.toPath(), StandardCopyOption.REPLACE_EXISTING);
            List<String> c = new ArrayList<>(Arrays.asList("app_process", "/", "com.genymobile.scrcpy.Server"));
            c.addAll(args);
            final boolean heard = !args.contains("audio=false");
            if (heard) c.add("audio_source=output");     // what the phone plays; the server's default, said anyway
            ProcessBuilder b = new ProcessBuilder(c).redirectErrorStream(true);
            b.environment().put("CLASSPATH", jar.getPath());
            String name = null;
            for (String a : args) if (a.startsWith("scid=")) name = "scrcpy_" + a.substring(5);
            final java.lang.Process p;
            final int mine;
            synchronized (Screen.class) {
                p = server = b.start();
                mine = ++turn;
            }
            Bridge.log("screen started");
            Bridge.ok(id);
            final String socket = name;
            new Thread(() -> connect(mine, socket, tickets, heard)).start();
            new Thread(() -> follow(id, mine, p)).start();
        } catch (Exception e) {
            Bridge.log("screen did not start: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    /** The server takes video first, then sound, then control: keep that order. The local connections come
     *  first and the computer's end of each is dialled at once, so a third stream makes nothing slower. */
    static void connect(int mine, String name, List<String> tickets, boolean heard) {
        try {
            for (int n = 0; n < tickets.size(); n++) {
                LocalSocket u = new LocalSocket();
                for (int i = 0; ; i++) {
                    try { u.connect(new LocalSocketAddress(name, LocalSocketAddress.Namespace.ABSTRACT)); break; }
                    catch (IOException e) {
                        if (i > 100 || mine != turn) throw e;
                        SystemClock.sleep(50);
                    }
                }
                final boolean isSound = heard && n == 1;
                synchronized (Screen.class) {
                    if (mine != turn) { u.close(); return; }
                    streams.add(u);
                    if (isSound) sound = u;
                }
                final String ticket = tickets.get(n);
                new Thread(() -> join(mine, u, ticket, isSound)).start();
            }
        } catch (Exception e) {
            failed(mine, false, e);
        }
    }

    static void join(int mine, LocalSocket u, String ticket, boolean isSound) {
        try {
            SSLSocket s = Bridge.dial(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "ticket", ticket));
            Runnable seam = afterDial;
            if (seam != null) seam.run();
            synchronized (Screen.class) {
                if (mine != turn || (isSound && sound == null)) { s.close(); return; }   // ended while it was dialed
                streams.add(s);
                if (isSound) soundLink = s;
            }
            pump(mine, isSound, u.getInputStream(), s.getOutputStream());
            pump(mine, isSound, s.getInputStream(), u.getOutputStream());
        } catch (Exception e) {
            failed(mine, isSound, e);
        }
    }

    /** A picture or control stream that fails ends the screen. The sound only ends itself. */
    static void failed(int mine, boolean isSound, Exception e) {
        Bridge.log((isSound ? "sound" : "screen") + " stream failed: " + e.getClass().getSimpleName());
        if (mine != turn) return;
        if (isSound) hush("its stream failed");
        else stop(true, "stream failed");
    }

    static void pump(int mine, boolean isSound, InputStream in, OutputStream out) {
        new Thread(() -> {
            byte[] b = new byte[65536];
            try {
                for (int n; (n = in.read(b)) >= 0; ) { out.write(b, 0, n); out.flush(); }
            } catch (IOException ignored) { }
            if (mine != turn) return;
            if (isSound) hush("its stream closed");
            else stop(true, "stream closed");
        }).start();
    }

    /** End the sound alone: the server can no longer write it, lets go of the capture, and the phone plays
     *  its own sound again. The picture goes on. */
    static synchronized void hush(String why) {
        LocalSocket u = sound;
        SSLSocket link = soundLink;
        sound = null;                                  // cleared first: a link that outlived its sound goes too
        soundLink = null;
        if (u == null) {
            if (link != null) new Thread(() -> { try { link.close(); } catch (IOException ignored) { } }).start();
            return;
        }
        Bridge.log("sound stopped: " + why);
        try { u.shutdownInput(); u.shutdownOutput(); } catch (IOException ignored) { }
        try { u.close(); } catch (IOException ignored) { }
        // beside this: closing a link that has gone silent can take its time
        if (link != null) new Thread(() -> { try { link.close(); } catch (IOException ignored) { } }).start();
    }

    /** Wait for the server to end, whatever the reason, then leave the phone dark. */
    static void follow(String id, int mine, java.lang.Process p) {
        int code = -1;
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream()));
            while (r.readLine() != null) { }
            code = p.waitFor();
        } catch (Exception ignored) { }
        boolean current;
        synchronized (Screen.class) {
            current = mine == turn;
            if (current) { server = null; shut(); }
        }
        Bridge.send(Bridge.obj("re", id, "ok", true, "ended", true, "code", code));
        if (!current) return;              // stop() took it over, or a newer one runs
        later(mine);
    }

    /** Sleep the phone, in turn with the other verbs, unless it was asked to wake meanwhile. */
    static void later(int mine) {
        final int w = Bridge.wakes;
        Bridge.work.execute(() -> dark(mine, w));
    }

    static void dark(int mine, int w) {
        settle(5000);
        synchronized (Screen.class) { if (mine != turn || w != Bridge.wakes) return; }
        Bridge.call("cmd", "input", "keyevent", "223");
        Options.slept();
        Bridge.log("screen ended, phone put to sleep");
    }

    static synchronized void shut() {
        for (Closeable c : streams) try { c.close(); } catch (IOException ignored) { }
        streams.clear();
        sound = null;
        soundLink = null;
    }

    static void stopAndDarken(String why) {
        int mine = stop(false, why);
        if (mine > 0) dark(mine, Bridge.wakes);
    }

    /** Returns the turn number of this stop, or 0 when nothing was running. */
    static int stop(boolean sleep, String why) {
        final java.lang.Process p;
        final int mine;
        synchronized (Screen.class) {
            p = server;
            if (p == null) return 0;
            server = null;
            mine = ++turn;
            shut();                        // the server leaves by itself when its streams close
        }
        Bridge.log("screen stopping: " + why);
        try { if (!p.waitFor(1500, TimeUnit.MILLISECONDS)) p.destroy(); } catch (InterruptedException ignored) { }
        if (sleep) later(mine);
        return mine;
    }
}
