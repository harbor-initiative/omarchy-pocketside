// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Intent;
import android.os.PowerManager;
import android.util.Log;

import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.net.ServerSocket;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.Base64;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

/** Measures what the phone's connection costs per hour, with the production constants and real time. Arguments: the
 *  folder with the keys, the mode, the warm-up in seconds, and the measured window in seconds. Modes:
 *  rest     a computer that stays connected and pings every 240 s;
 *  off      the computer is off (nothing listens) and nothing else happens;
 *  alerts   the computer is off, and a notice every 20 s (the wake and the dial, as the alerts make them);
 *  storm    the computer is off, and a network change every 3 s (20 a minute);
 *  drop     a computer that answers each connection with its first line and a ping, then closes at once.
 *  Prints one line: the tries, the wake-ups of the link's threads and the wake-lock time in the window, and the same per hour. */
public final class BatteryRun {
    static long tries() {
        synchronized (Log.kept) {
            long n = 0;
            for (String l : Log.kept) if (l.contains("no link:") || l.contains("closed by the computer")) n++;
            return n;
        }
    }

    /** Scheduler time slices of the link's own threads, by thread name: a wake-up is a slice that starts after a sleep. */
    static Map<String, Long> slices() throws IOException {
        Map<String, Long> out = new TreeMap<>();
        try (DirectoryStream<Path> tasks = Files.newDirectoryStream(Paths.get("/proc/self/task"))) {
            for (Path t : tasks) {
                String name;
                try {
                    name = Files.readString(t.resolve("comm")).trim();
                    if (!(name.equals("link") || name.equals("link watch") || name.matches("pool-\\d+-thread-\\d+"))) continue;
                    String[] f = Files.readString(t.resolve("schedstat")).trim().split(" ");
                    out.merge(name, Long.parseLong(f[2]), Long::sum);
                } catch (IOException gone) {
                    // the thread ended between the listing and the read
                }
            }
        }
        return out;
    }

    static int freePort() throws IOException {
        try (ServerSocket s = new ServerSocket(0)) { return s.getLocalPort(); }
    }

    static void sleepTo(long at) throws InterruptedException {
        long left = at - System.nanoTime();
        if (left > 0) Thread.sleep(Math.max(1, left / 1_000_000L));
    }

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        String mode = args[1];
        long warm = Long.parseLong(args[2]), window = Long.parseLong(args[3]);
        KeyStore phoneStore = KeyStore.getInstance("PKCS12");
        try (InputStream in = java.nio.file.Files.newInputStream(dir.resolve("phone.p12"))) { phoneStore.load(in, Computer.PASS.toCharArray()); }
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        KeyStore computerStore = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(dir.resolve("computer.p12"))) { computerStore.load(in, Computer.PASS.toCharArray()); }
        X509Certificate computerCert = (X509Certificate) computerStore.getCertificate("computer");
        Computer comp = new Computer(dir, phone);
        FakeContext ctx = new FakeContext(LinkCheck.VERSION);
        ctx.sticky = new Intent(Intent.ACTION_BATTERY_CHANGED).putExtra("level", 80).putExtra("scale", 100)
                .putExtra("plugged", 1);
        boolean answering = mode.equals("rest") || mode.equals("drop");
        int port = answering ? comp.port() : freePort();
        Keys.prefs(ctx).edit().putString("host", "127.0.0.1").putInt("port", port)
                .putString("cert", Base64.getEncoder().encodeToString(computerCert.getEncoded())).commit();
        Link.start(ctx);
        Field live = Link.class.getDeclaredField("live");
        live.setAccessible(true);
        Link link = null;
        while (link == null) { Thread.sleep(20); link = (Link) live.get(null); }

        if (mode.equals("rest")) {
            Thread keep = new Thread(() -> {
                try {
                    Computer.Session s = null;
                    while (s == null) s = comp.next(1000);
                    while (true) {
                        Thread.sleep(240_000);
                        s.say("{\"do\":\"ping\",\"id\":\"0123456789abcdef\"}");
                    }
                } catch (Exception ignored) {
                    // the run ends with the process
                }
            }, "battery computer");
            keep.setDaemon(true);
            keep.start();
        } else if (mode.equals("drop")) {
            Thread drops = new Thread(() -> {
                try {
                    while (true) {
                        Computer.Session t = comp.next(1000);
                        if (t == null) continue;
                        t.say("{\"v\":1,\"proto\":1,\"version\":\"0.1.0\",\"who\":\"computer\",\"stream\":\"control\"}");
                        t.say("{\"do\":\"ping\",\"id\":\"0123456789abcdef\"}");
                        t.close();
                    }
                } catch (Exception ignored) {
                    // the run ends with the process
                }
            }, "battery computer");
            drops.setDaemon(true);
            drops.start();
        }

        long start = System.nanoTime();
        long measureFrom = start + warm * 1_000_000_000L, end = measureFrom + window * 1_000_000_000L;
        boolean scheduled = mode.equals("alerts") || mode.equals("storm");     // the modes with events on a schedule
        long step = mode.equals("alerts") ? 20_000_000_000L : 3_000_000_000L;
        long nextEvent = start + step;
        int changes = 0;
        boolean measuring = false;
        long tries0 = 0, lock0 = 0, measured0 = 0;
        Map<String, Long> slices0 = null;
        while (true) {
            long now = System.nanoTime();
            if (!measuring && now >= measureFrom) {
                measuring = true;
                tries0 = tries();
                lock0 = PowerManager.WakeLock.heldNanos();
                slices0 = slices();
                measured0 = now;
            }
            if (now >= end) break;
            if (scheduled && nextEvent <= now) {
                if (mode.equals("alerts")) {
                    link.wake();                       // a notice wakes the phone for the computer
                    link.dialSoon();                   // and asks for a try, as Alerts does
                } else if (mode.equals("storm")) {
                    ctx.connectivity.properties(ctx.connectivity.current, "192.0.2." + (changes % 200 + 10) + "/24");
                    changes++;
                }
                nextEvent += step;
            }
            long edge = measuring ? end : measureFrom;
            sleepTo(scheduled ? Math.min(nextEvent, edge) : edge);
        }
        long measured1 = System.nanoTime();
        long tries1 = tries(), lock1 = PowerManager.WakeLock.heldNanos();
        Map<String, Long> slices1 = slices();
        double secs = (measured1 - measured0) / 1e9;
        long tryCount = tries1 - tries0;
        long wakeCount = 0;
        StringBuilder names = new StringBuilder();
        for (Map.Entry<String, Long> e : slices1.entrySet()) {
            long d = e.getValue() - slices0.getOrDefault(e.getKey(), 0L);
            wakeCount += d;
            names.append(String.format(Locale.ROOT, " %s=%d", e.getKey().replace(' ', '_'), d));
        }
        double lockSecs = (lock1 - lock0) / 1e9;
        System.out.println(String.format(Locale.ROOT,
                "battery mode=%s window=%.1f s: tries=%d wakeups=%d lock=%.2f s; per hour: tries=%.1f wakeups=%.1f lock=%.1f s;%s",
                mode, secs, tryCount, wakeCount, lockSecs, tryCount * 3600 / secs, wakeCount * 3600 / secs,
                lockSecs * 3600 / secs, names));
        System.exit(0);
    }
}
