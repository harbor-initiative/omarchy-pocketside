// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Context;
import android.content.Intent;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Setup (the broadcast from the computer, over adb), App (the process start) and the link's forget from setup, run
 * against the same made-up computer keys as LinkCheck. Prints "ok <check>" or "FAIL <check>: <note>" for each check.
 * Arguments: the folder with phone.p12, computer.p12 and other.p12, made by keytool.
 */
public final class SetupCheck {
    static int passed, failed;

    static void check(String what, boolean ok, String note) {
        if (ok) {
            passed++;
            System.out.println("ok " + what);
        } else {
            failed++;
            System.out.println("FAIL " + what + ": " + note);
        }
    }

    static KeyStore load(Path p12) throws Exception {
        KeyStore ks = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(p12)) { ks.load(in, Computer.PASS.toCharArray()); }
        return ks;
    }

    static String b64(X509Certificate c) throws Exception {
        return java.util.Base64.getEncoder().encodeToString(c.getEncoded());
    }

    static Intent setup(String host, int port, String cert, boolean replace) {
        Intent i = new Intent();
        if (host != null) i.putExtra("host", host);
        i.putExtra("port", port);
        if (cert != null) i.putExtra("cert", cert);
        if (replace) i.putExtra("replace", true);
        return i;
    }

    /** What the receiver answered: its result data, or null when it answered nothing. */
    static String send(Context ctx, Intent i) throws Exception {
        Setup s = new Setup();
        s.onReceive(ctx, i);
        if (!s.awaitFinished(20_000)) throw new IllegalStateException("the setup answer did not come");
        return s.getResultData();
    }

    /** The link that runs now: the application keeps it in a private field, read here for the busy-thread check. */
    static Link liveLink() throws Exception {
        java.lang.reflect.Field f = Link.class.getDeclaredField("live");
        f.setAccessible(true);
        return (Link) f.get(null);
    }

    static void pairedBy(FakeContext ctx, String host, String cert) {
        Keys.prefs(ctx).edit().putString("host", host).putInt("port", 47561).putString("cert", cert).commit();
    }

    public static void main(String[] args) throws Exception {
        Path dir = Paths.get(args[0]);
        KeyStore phoneStore = load(dir.resolve("phone.p12"));
        X509Certificate phone = (X509Certificate) phoneStore.getCertificate(FakeKeyStore.ALIAS);
        X509Certificate computerCert = (X509Certificate) load(dir.resolve("computer.p12")).getCertificate("computer");
        X509Certificate other = (X509Certificate) load(dir.resolve("other.p12")).getCertificate("other");
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        FakeContext ctx = new FakeContext(LinkCheck.VERSION);
        try {
            PairCheck.run(dir, phoneStore, phone, computerCert, other, new PairCheck.Checker() {
                @Override public void check(String what, boolean ok, String note) { SetupCheck.check(what, ok, note); }
            });
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
            String theirs = b64(computerCert), mine = b64(phone), away = b64(other), host = "100.64.0.5";

            String[] privateOk = {"100.64.0.0", "100.127.255.255", "10.0.0.0", "10.255.255.255",
                    "172.16.0.0", "172.31.255.255", "192.168.0.0", "192.168.255.255",
                    "169.254.0.0", "169.254.255.255"};
            boolean okAll = true;
            for (String a : privateOk) okAll &= Setup.privateAddress(a);
            check("Tailscale, RFC1918 and link-local LAN addresses, at their range edges, are private", okAll,
                    "not accepted");
            String[] privateBad = {"100.63.255.255", "100.128.0.0", "172.15.255.255", "172.32.0.0",
                    "192.167.255.255", "192.169.0.0", "169.253.255.255", "169.255.0.0",
                    "8.8.8.8", "1.1.1.1", "127.0.0.1", "0.0.0.0",
                    "224.0.0.1", "239.255.255.255", "255.255.255.255"};
            boolean rejectedAll = true;
            for (String a : privateBad) rejectedAll &= !Setup.privateAddress(a);
            check("public, loopback, unspecified, multicast and addresses beside the ranges are refused",
                    rejectedAll, "not refused");
            String[] malformed = {null, "", "192.168.1", "192.168.20.256", "192.168.20.1.1", "192.168.01.1",
                    "192.168.20.1 ", " 192.168.20.1", "192.168.20.a", "+192.168.20.1"};
            boolean malformedAll = true;
            for (String a : malformed) malformedAll &= !Setup.privateAddress(a);
            check("malformed addresses are refused", malformedAll, "not refused");
            check("RFC1918 and link-local addresses are LAN addresses that need the local-network permission",
                    Setup.lanAddress("192.168.20.20") && Setup.lanAddress("10.1.2.3") && Setup.lanAddress("172.16.1.1")
                            && Setup.lanAddress("169.254.20.5") && !Setup.lanAddress("100.64.0.5")
                            && !Setup.lanAddress("127.0.0.1") && !Setup.lanAddress("8.8.8.8"), "wrong classification");

            check("a computer outside the private network (100.64.0.0/10) is refused",
                    "bad_argument".equals(send(ctx, setup("192.0.2.5", 47561, theirs, false)))
                            && Keys.prefs(ctx).getString("host", null) == null, "not refused");
            check("a port outside 1..65535 is refused", "bad_argument".equals(send(ctx, setup(host, 0, theirs, false))),
                    "not refused");
            check("setup without a certificate is refused", "bad_argument".equals(send(ctx, setup(host, 47561, null, false))),
                    "not refused");
            String junk = send(ctx, setup(host, 47561, "!!!", false));
            check("a certificate that is not base-64 fails, and nothing is kept",
                    junk != null && junk.startsWith("failed") && Keys.prefs(ctx).getString("host", null) == null, junk);

            String first = send(ctx, setup(host, 47561, theirs, false));
            check("the first setup answers this phone's certificate and keeps the computer's address",
                    mine.equals(first) && host.equals(Keys.prefs(ctx).getString("host", null))
                            && theirs.equals(Keys.prefs(ctx).getString("cert", null)), String.valueOf(first));

            String refused = send(ctx, setup("100.64.0.9", 47561, away, false));
            check("another computer without a yes changes nothing", "other_computer".equals(refused)
                    && host.equals(Keys.prefs(ctx).getString("host", null))
                    && theirs.equals(Keys.prefs(ctx).getString("cert", null)), String.valueOf(refused));

            String secretAtPairing = Keys.prefs(ctx).getString("secret", null);
            check("setup makes the secret the alerts' k is built from, with the pairing",
                    secretAtPairing != null && secretAtPairing.matches("[0-9a-f]{32}"), String.valueOf(secretAtPairing));

            String again = send(ctx, setup("100.64.0.6", 47562, theirs, false));
            check("pairing again with the same computer, at another address, keeps the alert secret",
                    mine.equals(again) && secretAtPairing.equals(Keys.prefs(ctx).getString("secret", null))
                            && "100.64.0.6".equals(Keys.prefs(ctx).getString("host", null))
                            && Keys.prefs(ctx).getInt("port", 0) == 47562, String.valueOf(again));

            String lan = send(ctx, setup("192.168.20.20", 47563, theirs, false));
            check("pairing again with an RFC1918 LAN address keeps the key, certificate and secret",
                    mine.equals(lan) && secretAtPairing.equals(Keys.prefs(ctx).getString("secret", null))
                            && "192.168.20.20".equals(Keys.prefs(ctx).getString("host", null))
                            && Keys.prefs(ctx).getInt("port", 0) == 47563
                            && theirs.equals(Keys.prefs(ctx).getString("cert", null)), String.valueOf(lan));

            // a yes (replace): the old computer is forgotten first, so no key or address of it remains
            send(ctx, setup("100.64.0.9", 47561, away, true));
            check("with a yes, the old computer's address and certificate are forgotten before the new one is kept",
                    !theirs.equals(Keys.prefs(ctx).getString("cert", null)), "the old certificate is still kept");
            // the new key is made after the erase; this stand-in has no AndroidKeyStore, so the answer there is the truthful failure
            check("the forget wipes the secret too: the old secret is gone",
                    !secretAtPairing.equals(Keys.prefs(ctx).getString("secret", null)), "the old secret is still kept");
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());

            pairedBy(ctx, host, theirs);
            Keys.erase();
            check("with the key gone for a computer we know, setup says key_gone and makes no key",
                    "key_gone".equals(send(ctx, setup(host, 47561, theirs, false))), "not key_gone");
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());

            // two pairing broadcasts at once, for two computers: the first holds the write of its certificate while the
            // second starts; it must wait, then see the first computer and be refused
            Keys.prefs(ctx).edit().clear().commit();
            java.util.concurrent.CountDownLatch firstAtWrite = new java.util.concurrent.CountDownLatch(1);
            java.util.concurrent.CountDownLatch releaseFirst = new java.util.concurrent.CountDownLatch(1);
            java.util.concurrent.atomic.AtomicBoolean held = new java.util.concurrent.atomic.AtomicBoolean();
            FakeContext.beforePut = key -> {
                if ("cert".equals(key) && held.compareAndSet(false, true)) {
                    firstAtWrite.countDown();
                    try { releaseFirst.await(5, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                }
            };
            String[] twice = new String[2];
            Thread one = new Thread(() -> {
                try { twice[0] = send(ctx, setup(host, 47561, theirs, false)); }
                catch (Exception e) { twice[0] = "failed " + e; }
            });
            one.start();
            if (!firstAtWrite.await(5, java.util.concurrent.TimeUnit.SECONDS))
                throw new IllegalStateException("the first pairing did not reach its write");
            Thread two = new Thread(() -> {
                try { twice[1] = send(ctx, setup("100.64.0.7", 47561, away, false)); }
                catch (Exception e) { twice[1] = "failed " + e; }
            });
            two.start();
            Thread.sleep(500);
            boolean secondWaited = twice[1] == null;
            releaseFirst.countDown();
            one.join(10_000);
            two.join(10_000);
            FakeContext.beforePut = null;
            check("two pairing broadcasts at once are done one after the other: the second is refused",
                    secondWaited && mine.equals(twice[0]) && "other_computer".equals(twice[1])
                            && theirs.equals(Keys.prefs(ctx).getString("cert", null)),
                    twice[0] + " / " + twice[1] + ", waited " + secondWaited);

            // a forget that cannot finish within 5 s: the link's thread is busy for 6 s, so setup answers failed and writes
            // nothing, and the forget that waited is cancelled, so it does not run once the thread is free
            Keys.prefs(ctx).edit().clear().commit();
            Link.start(ctx);                                       // unpaired at the start, so nothing is dialled
            pairedBy(ctx, host, theirs);
            Link link = liveLink();
            List<String> forgets = Collections.synchronizedList(new ArrayList<>());
            Link.Hook counting2 = new Link.Hook() {
                @Override public void forget(Link l) { forgets.add("forget"); }
            };
            Link.hooks.add(counting2);
            link.run(() -> {
                try { Thread.sleep(6000); } catch (InterruptedException ignored) { }
            });
            long t0 = System.currentTimeMillis();
            String busy = send(ctx, setup("100.64.0.9", 47561, away, true));
            long took = System.currentTimeMillis() - t0;
            Thread.sleep(2500);                                    // past the busy 6 s: a forget still queued would have run
            check("a replace whose forget does not finish in 5 s answers failed, writes nothing, and the forget never runs",
                    "failed".equals(busy) && took >= 4500 && took < 5900 && forgets.isEmpty()
                            && host.equals(Keys.prefs(ctx).getString("host", null))
                            && theirs.equals(Keys.prefs(ctx).getString("cert", null)) && Keys.has(),
                    busy + " after " + took + " ms, forgets " + forgets.size());
            check("a forget with the link free is done when it answers, and the hooks forget once",
                    Link.forgetNow(ctx) && forgets.size() == 1, "forgets " + forgets.size());
            Link.hooks.remove(counting2);
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());

            // a wipe whose key erase dies still clears the computer's address and certificate: the key is the last of it
            pairedBy(ctx, host, theirs);
            FakeKeyStore.killOnDelete = true;
            try {
                Link.forgetNow(ctx);
            } catch (Throwable ignored) {
                // the erase died, as a process killed in the middle of it would
            } finally {
                FakeKeyStore.killOnDelete = false;
            }
            check("a wipe whose key erase dies still clears the computer's address and certificate",
                    Keys.prefs(ctx).getString("host", null) == null && Keys.prefs(ctx).getString("cert", null) == null,
                    "host " + Keys.prefs(ctx).getString("host", null));
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());

            Setup nudged = new Setup();
            nudged.onReceive(ctx, new Intent("io.github.harbor_initiative.pocketside.NUDGE"));
            check("a nudge answers nothing", nudged.getResultData() == null, String.valueOf(nudged.getResultData()));

            List<String> resets = new ArrayList<>();
            Link.Hook counting = new Link.Hook() {
                @Override public void reset(Context c) { resets.add("reset"); }
            };
            Link.hooks.add(counting);
            Setup ended = new Setup();
            ended.onReceive(ctx, new Intent("io.github.harbor_initiative.pocketside.END"));
            check("END before an uninstall answers ended, and each hook is reset", "ended".equals(ended.getResultData())
                    && resets.size() == 1, ended.getResultData() + " " + resets.size());
            Link.hooks.remove(counting);

            App app = new App();
            app.attachBaseContext(ctx);
            app.onCreate();
            check("the application starts the alerts and the link", Link.hooks.stream().anyMatch(h -> h instanceof Alerts)
                    && Link.hooks.size() >= 1, "hooks " + Link.hooks.size());
        } catch (Throwable t) {
            check("the setup checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
