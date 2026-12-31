// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.Map;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import javax.net.ssl.KeyManagerFactory;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Pairing link parser, fingerprint pinning, one-computer replace and secret checks. */
final class PairCheck {
    interface Checker { void check(String what, boolean ok, String note); }

    private static final String ID = "0123456789abcdef";
    private static final String TOKEN = "0123456789abcdef0123456789abcdef";  // gitleaks:allow

    private PairCheck() { }

    static void run(Path dir, KeyStore phoneStore, X509Certificate phone, X509Certificate computer,  // gitleaks:allow
                    X509Certificate other, Checker checker) throws Exception {
        PairingUri.TEST_LOOPBACK = true;
        long now = System.currentTimeMillis() / 1000L, future = now + 600;
        String fp = Keys.fingerprint(computer.getEncoded());
        String fpOther = Keys.fingerprint(other.getEncoded());
        checker.check("a host certificate's fingerprint is the lowercase SHA-256 of its DER", fp.matches("[0-9a-f]{64}")
                && !fp.equals(fpOther), fp);

        String raw = uri(fp, "127.0.0.1:47561", TOKEN, ID, future);
        PairingUri parsed = PairingUri.parse(raw, now);
        checker.check("a pairing link parses into version one's fields and endpoint order",
                ID.equals(parsed.id) && fp.equals(parsed.fp) && TOKEN.equals(parsed.token) && parsed.exp == future
                        && parsed.endpoints.equals(Arrays.asList("127.0.0.1:47561"))
                        && "127.0.0.1".equals(parsed.firstHost()) && parsed.firstPort() == 47561,
                parsed.id + " " + parsed.endpoints);

        PairingUri encoded = PairingUri.parse(uri(fp, "192.168.20.154%3A5134", TOKEN, ID, future), now);
        checker.check("a percent-encoded endpoint from a QR link parses",
                encoded.endpoints.equals(Arrays.asList("192.168.20.154:5134"))
                        && "192.168.20.154".equals(encoded.firstHost()) && encoded.firstPort() == 5134,
                encoded.endpoints.toString());

        PairingUri many = PairingUri.parse(uri(fp, "10.0.0.2:47561,192.168.20.5:47562,172.16.1.2:47563,169.254.1.2:47564",
                TOKEN, ID, future), now);
        checker.check("one to four endpoints are kept in order", many.endpoints.size() == 4
                && "10.0.0.2".equals(many.firstHost()) && many.firstPort() == 47561, many.endpoints.toString());

        String[] nonLocal = {
                "0.0.0.0:47561", "100.64.0.1:47561", "100.127.255.255:47561", "8.8.8.8:47561",
                "1.1.1.1:47561", "172.15.0.1:47561", "172.32.0.1:47561", "192.169.0.1:47561",
                "224.0.0.1:47561", "239.255.255.255:47561", "255.255.255.255:47561",
                "10.0.0.2:47561,8.8.8.8:47562"
        };
        boolean nonLocalRefused = true;
        String nonLocalAccepted = "";
        for (String ep : nonLocal) {
            try {
                PairingUri.parse(uri(fp, ep, TOKEN, ID, future), now);
                nonLocalRefused = false;
                nonLocalAccepted = ep;
                break;
            } catch (IllegalArgumentException ignored) { }
        }
        checker.check("unspecified, loopback, CGNAT, multicast, broadcast and public endpoints are refused",
                nonLocalRefused, nonLocalAccepted);
        PairingUri.TEST_LOOPBACK = false;
        boolean loopbackRefused = false;
        try { PairingUri.parse(raw, now); }
        catch (IllegalArgumentException e) { loopbackRefused = true; }
        PairingUri.TEST_LOOPBACK = true;
        checker.check("loopback is refused outside the pairing tests", loopbackRefused, "accepted");

        String[] bad = {
                raw.replace("pocketside://", "http://"),
                raw.replace("://pair?", "://other?"),
                raw.replace("?v=1", "?v=2"),
                raw.replace("id=" + ID, "id=0123456789abcde"),
                raw.replace("id=" + ID, "id=0123456789ABCDEF"),
                raw.replace("fp=" + fp, "fp=" + fp.substring(1)),
                raw.replace("fp=" + fp, "fp=" + fp.toUpperCase()),
                raw.replace("token=" + TOKEN, "token=" + TOKEN.substring(1)),
                raw.replace("token=" + TOKEN, "token=" + TOKEN.toUpperCase()),
                raw.replace("exp=" + future, "exp=0"),
                raw.replace("exp=" + future, "exp=-1"),
                raw.replace("exp=" + future, "exp=1"),
                raw.replace("exp=" + future, "exp=soon"),
                raw.replace("ep=127.0.0.1:47561", "ep="),
                raw.replace("ep=127.0.0.1:47561", "ep=127.0.0.1:0"),
                raw.replace("ep=127.0.0.1:47561", "ep=127.0.0.1:65536"),
                raw.replace("ep=127.0.0.1:47561", "ep=127.0.0.1"),
                raw.replace("ep=127.0.0.1:47561", "ep=127.0.0.01:47561"),
                raw.replace("ep=127.0.0.1:47561", "ep=127.0.0.256:47561"),
                raw.replace("ep=127.0.0.1:47561", "ep=127.0.0.1:47561,10.0.0.2:1,10.0.0.3:1,10.0.0.4:1,10.0.0.5:1"),
                raw + "&x=1",
                raw.replace("?v=1", "?v=1&v=1"),
                raw + "#fragment",
                raw.replace("&exp=" + future, "")
        };
        boolean allBad = true;
        String accepted = "";
        for (String text : bad) {
            try { PairingUri.parse(text, now); allBad = false; accepted = text; break; }
            catch (IllegalArgumentException ignored) { }
        }
        checker.check("malformed, wrong-version and expired pairing links are refused", allBad, accepted);
        boolean expiredRefused = false;
        try { PairingUri.parse(raw, future); }
        catch (IllegalArgumentException e) { expiredRefused = "expired".equals(e.getMessage()); }
        checker.check("a link at its expiry second is expired", expiredRefused, "accepted");

        FakeContext c = new FakeContext(LinkCheck.VERSION);
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        String secretBefore = null;
        int firstPort = 0;
        try {
            PairServer server = new PairServer(dir.resolve("computer.p12"), "OK " + ID);
            try {
                firstPort = server.port();
                PairingUri u = PairingUri.parse(uri(fp, "127.0.0.1:" + firstPort, TOKEN, ID, future), now);
                String result = Pairing.pair(c, u, false);
                SharedPreferences prefs = Keys.prefs(c);
                String cert = prefs.getString("cert", null);
                secretBefore = prefs.getString("secret", null);
                boolean noToken = true;
                for (Map.Entry<String, ?> e : prefs.getAll().entrySet())
                    noToken &= !(e.getValue() instanceof String && ((String) e.getValue()).contains(TOKEN));
                checker.check("pairing verifies the pin, sends PAIR, stores the fixed prefs contract and no token",
                        Pairing.OK.equals(result) && pairLine(server.seen(), phone)
                                && "127.0.0.1".equals(prefs.getString("host", null))
                                && prefs.getInt("port", 0) == firstPort
                                && cert != null && Arrays.equals(java.util.Base64.getDecoder().decode(cert), computer.getEncoded())
                                && secretBefore != null && secretBefore.matches("[0-9a-f]{32}")
                                && ID.equals(prefs.getString("hostid", null))
                                && u.endpoints.equals(java.util.Arrays.asList(prefs.getString("endpoints", null)))
                                && noToken,
                        result + " line " + server.seen() + " host " + prefs.getString("host", null));
            } finally {
                server.close();
            }
        } finally {
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        }

        PairServer again = new PairServer(dir.resolve("computer.p12"), "OK " + ID);
        try {
            String next = uri(fp, "127.0.0.1:" + again.port(), TOKEN, ID, future);
            String result = Pairing.pair(c, PairingUri.parse(next), false);
            SharedPreferences prefs = Keys.prefs(c);
            String secretAfter = prefs.getString("secret", null);
            checker.check("pairing again with the same computer keeps the alert secret and updates the address",
                    Pairing.OK.equals(result) && secretBefore != null && secretBefore.equals(secretAfter)
                            && prefs.getInt("port", 0) == again.port(),
                    result + " " + secretBefore + " -> " + secretAfter);
        } finally {
            again.close();
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        }

        String certBefore = Keys.prefs(c).getString("cert", null);
        String hostBefore = Keys.prefs(c).getString("host", null);
        int portBefore = Keys.prefs(c).getInt("port", 0);
        String secretWas = Keys.prefs(c).getString("secret", null);
        PairServer wrong = new PairServer(dir.resolve("other.p12"), "OK " + ID);
        try {
            PairingUri u = PairingUri.parse(uri(fp, "127.0.0.1:" + wrong.port(), TOKEN, ID, future), now);
            String result = Pairing.pair(c, u, false);
            checker.check("a computer showing another certificate is refused before PAIR, and the pairing is unchanged",
                    Pairing.TLS.equals(result) && wrong.seen() == null
                            && certBefore != null && certBefore.equals(Keys.prefs(c).getString("cert", null))
                            && hostBefore != null && hostBefore.equals(Keys.prefs(c).getString("host", null))
                            && portBefore == Keys.prefs(c).getInt("port", 0)
                            && secretWas != null && secretWas.equals(Keys.prefs(c).getString("secret", null)),
                    result + " line " + wrong.seen());
        } finally {
            wrong.close();
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        }

        PairServer drop = new PairServer(dir.resolve("computer.p12"), "OK " + ID, true);
        PairServer next = new PairServer(dir.resolve("computer.p12"), "OK " + ID);
        try {
            String two = uri(fp, "127.0.0.1:" + drop.port() + ",127.0.0.1:" + next.port(), TOKEN, ID, future);
            FakeContext retryCtx = new FakeContext(LinkCheck.VERSION);
            retryCtx.localNetwork = true;
            String result = Pairing.pair(retryCtx, PairingUri.parse(two, now), false);
            checker.check("after PAIR is sent a lost reply does not retry the token on a later endpoint",
                    Pairing.UNREACHABLE.equals(result) && drop.seen() != null && next.seen() == null
                            && Keys.prefs(retryCtx).getString("host", null) == null,
                    result + " first " + drop.seen() + " second " + next.seen());
        } finally {
            drop.close();
            next.close();
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        }

        PairingUri otherLink = PairingUri.parse(uri(fpOther, "192.168.20.20:47561", TOKEN, ID, future), now);
        checker.check("a link for a different computer needs the replace confirmation; the same one does not",
                Pairing.needsReplace(c, otherLink) && !Pairing.needsReplace(c, PairingUri.parse(
                        uri(fp, "127.0.0.1:" + portBefore, TOKEN, ID, future), now)),
                "replace check wrong");
        String refused = Pairing.pair(c, otherLink, false);
        checker.check("without a yes a different computer changes nothing",
                Pairing.NEEDS_REPLACE.equals(refused)
                        && certBefore.equals(Keys.prefs(c).getString("cert", null))
                        && secretWas.equals(Keys.prefs(c).getString("secret", null)),
                refused);

        c.localNetwork = true;
        String replaced = Pairing.pair(c, otherLink, true);
        checker.check("after a yes the old computer is forgotten before pairing the new one",
                Pairing.FAILED.equals(replaced) && Keys.prefs(c).getString("host", null) == null
                        && Keys.prefs(c).getString("cert", null) == null
                        && !secretWas.equals(Keys.prefs(c).getString("secret", null)),
                replaced + " host " + Keys.prefs(c).getString("host", null));
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        String stored = Pairing.store(c, otherLink, other.getEncoded(), ID);
        checker.check("the new computer gets a new secret and its own certificate and first endpoint",
                Pairing.OK.equals(stored)
                        && "192.168.20.20".equals(Keys.prefs(c).getString("host", null))
                        && Keys.prefs(c).getInt("port", 0) == 47561
                        && !secretWas.equals(Keys.prefs(c).getString("secret", null))
                        && Arrays.equals(java.util.Base64.getDecoder().decode(Keys.prefs(c).getString("cert", null)),
                                other.getEncoded()),
                stored);

        FakeContext blocked = new FakeContext(LinkCheck.VERSION);
        blocked.localNetwork = false;
        PairingUri lan = PairingUri.parse(uri(fp, "192.168.20.20:47561", TOKEN, ID, future), now);
        String noPermission = Pairing.pair(blocked, lan, false);
        checker.check("a LAN pairing opens no socket without Android 17's local-network permission",
                Pairing.PERMISSION.equals(noPermission) && Keys.prefs(blocked).getString("host", null) == null
                        && Pairing.needsPermission(lan) && !Pairing.allowed(blocked, lan),
                noPermission);
        blocked.localNetwork = true;
        checker.check("the local-network permission allows a LAN pairing; loopback needs none",
                Pairing.allowed(blocked, lan)
                        && !Pairing.needsPermission(PairingUri.parse(uri(fp, "127.0.0.1:47561", TOKEN, ID, future), now)),
                "wrong permission gate");

        // The pairing screen: deep links, the Pair button, the permission gate and the replace question.
        FakeContext ui = new FakeContext(LinkCheck.VERSION);
        ui.localNetwork = false;
        String lanLink = uri(fp, "192.168.20.20:47561", TOKEN, ID, future);
        PairActivity activity = new PairActivity();
        activity.attach(ui, new Intent(Intent.ACTION_VIEW, Uri.parse(lanLink)));
        activity.onCreate(new android.os.Bundle());
        ViewGroup root = (ViewGroup) ((ScrollView) activity.contentView).children.get(0);
        TextView status = (TextView) root.children.get(6);
        EditText deepPaste = (EditText) root.children.get(2);
        Button deepPair = (Button) root.children.get(3);
        checker.check("a pairing deep link fills the screen and waits for an explicit Pair tap",
                activity.requestedPermissions.isEmpty() && lanLink.equals(deepPaste.getText().toString())
                        && ui.getString(R.string.pair_status_confirm).equals(status.text)
                        && Keys.prefs(ui).getString("host", null) == null,
                String.valueOf(status.text));
        deepPair.click();
        checker.check("the pairing screen asks for the local-network permission before a LAN pairing",
                activity.requestedPermissions.size() == 1
                        && "android.permission.ACCESS_LOCAL_NETWORK".equals(activity.requestedPermissions.get(0)[0])
                        && ui.getString(R.string.pair_permission).equals(status.text)
                        && Keys.prefs(ui).getString("host", null) == null,
                String.valueOf(status.text));
        activity.onRequestPermissionsResult(1, new String[]{Link.LOCAL_NETWORK}, new int[]{-1});
        checker.check("a refused local-network permission is explained and nothing is paired",
                ui.getString(R.string.pair_permission_denied).equals(status.text)
                        && Keys.prefs(ui).getString("host", null) == null, String.valueOf(status.text));

        FakeContext badUi = new FakeContext(LinkCheck.VERSION);
        PairActivity badActivity = new PairActivity();
        badActivity.attach(badUi, new Intent(Intent.ACTION_VIEW, Uri.parse(
                uri(fp, "127.0.0.1:47561", TOKEN, ID, future).replace("?v=1", "?v=2"))));
        badActivity.onCreate(new android.os.Bundle());
        TextView badStatus = (TextView) ((ViewGroup) ((ScrollView) badActivity.contentView).children.get(0)).children.get(6);
        checker.check("a link for a newer version shows the update sentence",
                badUi.getString(R.string.pair_status_version).equals(badStatus.text), String.valueOf(badStatus.text));

        FakeContext replaceUi = new FakeContext(LinkCheck.VERSION);
        replaceUi.localNetwork = true;
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        String oldSecret = Keys.makeSecret();
        Keys.prefs(replaceUi).edit().putString("host", "10.0.0.9").putInt("port", 47561)
                .putString("cert", java.util.Base64.getEncoder().encodeToString(computer.getEncoded()))
                .putString("secret", oldSecret).commit();
        PairActivity ask = new PairActivity();
        ask.attach(replaceUi, new Intent(Intent.ACTION_VIEW,
                Uri.parse(uri(fpOther, "127.0.0.1:47561", TOKEN, ID, future))));
        ask.onCreate(new android.os.Bundle());
        checker.check("a link for another computer waits for the Pair tap before asking",
                (android.app.AlertDialog.last == null || !android.app.AlertDialog.last.shown)
                        && "10.0.0.9".equals(Keys.prefs(replaceUi).getString("host", null))
                        && oldSecret.equals(Keys.prefs(replaceUi).getString("secret", null)),
                String.valueOf(android.app.AlertDialog.last));
        ViewGroup askRoot = (ViewGroup) ((ScrollView) ask.contentView).children.get(0);
        ((Button) askRoot.children.get(3)).click();
        checker.check("tapping Pair for another computer shows the replace question before changing anything",
                android.app.AlertDialog.last != null && android.app.AlertDialog.last.shown
                        && replaceUi.getString(R.string.pair_replace_title).equals(android.app.AlertDialog.last.title)
                        && "10.0.0.9".equals(Keys.prefs(replaceUi).getString("host", null))
                        && oldSecret.equals(Keys.prefs(replaceUi).getString("secret", null)),
                String.valueOf(android.app.AlertDialog.last));
        android.app.AlertDialog.last.click(android.app.AlertDialog.BUTTON_NEGATIVE);
        checker.check("cancelling the replace question keeps the current computer",
                oldSecret.equals(Keys.prefs(replaceUi).getString("secret", null))
                        && "10.0.0.9".equals(Keys.prefs(replaceUi).getString("host", null)),
                String.valueOf(Keys.prefs(replaceUi).getString("host", null)));

        FakeContext deepUi = new FakeContext(LinkCheck.VERSION);
        deepUi.localNetwork = true;
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        PairServer deepServer = new PairServer(dir.resolve("computer.p12"), "OK " + ID);
        try {
            String deepLink = uri(fp, "127.0.0.1:" + deepServer.port(), TOKEN, ID, future);
            PairActivity deepActivity = new PairActivity();
            deepActivity.attach(deepUi, new Intent(Intent.ACTION_VIEW, Uri.parse(deepLink)));
            deepActivity.onCreate(new android.os.Bundle());
            ViewGroup deepRoot = (ViewGroup) ((ScrollView) deepActivity.contentView).children.get(0);
            checker.check("a first pairing deep link opens no socket until Pair is tapped",
                    deepServer.seen() == null && !deepActivity.isFinishing()
                            && Keys.prefs(deepUi).getString("host", null) == null,
                    "line " + deepServer.seen());
            ((Button) deepRoot.children.get(3)).click();
            long untilDeep = System.currentTimeMillis() + 5000;
            while (System.currentTimeMillis() < untilDeep && !deepActivity.isFinishing()) Thread.sleep(20);
            checker.check("tapping Pair on a deep link pairs and closes the screen",
                    deepActivity.isFinishing() && pairLine(deepServer.seen(), phone)
                            && "127.0.0.1".equals(Keys.prefs(deepUi).getString("host", null)),
                    "finished " + deepActivity.isFinishing()
                            + ", host " + Keys.prefs(deepUi).getString("host", null));
        } finally {
            deepServer.close();
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        }

        FakeContext buttonUi = new FakeContext(LinkCheck.VERSION);
        buttonUi.localNetwork = true;
        FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        PairServer uiServer = new PairServer(dir.resolve("computer.p12"), "OK " + ID);
        try {
            PairActivity buttonActivity = new PairActivity();
            buttonActivity.attach(buttonUi, new Intent());
            buttonActivity.onCreate(new android.os.Bundle());
            ViewGroup buttonRoot = (ViewGroup) ((ScrollView) buttonActivity.contentView).children.get(0);
            EditText paste = (EditText) buttonRoot.children.get(2);
            Button pairButton = (Button) buttonRoot.children.get(3);
            paste.setText(uri(fp, "127.0.0.1:" + uiServer.port(), TOKEN, ID, future));
            pairButton.click();
            long until = System.currentTimeMillis() + 5000;
            while (System.currentTimeMillis() < until && !buttonActivity.isFinishing()) Thread.sleep(20);
            checker.check("the Pair button pairs a pasted link through the screen and closes it",
                    buttonActivity.isFinishing() && pairLine(uiServer.seen(), phone)
                            && "127.0.0.1".equals(Keys.prefs(buttonUi).getString("host", null))
                            && Keys.prefs(buttonUi).getString("secret", null) != null,
                    "finished " + buttonActivity.isFinishing()
                            + ", host " + Keys.prefs(buttonUi).getString("host", null));
        } finally {
            uiServer.close();
            FakeKeyStore.install(phoneStore, Computer.PASS.toCharArray());
        }

        boolean leaked = false;
        for (String line : android.util.Log.kept) {
            if (line.contains(TOKEN) || line.contains("pocketside://pair") || line.contains(fp)
                    || line.contains("192.168.20.20") || line.contains("10.0.0.9")
                    || (firstPort > 0 && line.contains(":" + firstPort))) {
                leaked = true;
                break;
            }
        }
        checker.check("no token, link, endpoint or fingerprint is written to the log", !leaked, "leaked");
        PairingUri.TEST_LOOPBACK = false;
    }

    private static boolean pairLine(String seen, X509Certificate phone) {
        String prefix = "PAIR " + TOKEN + " ";
        if (seen == null || !seen.startsWith(prefix)) return false;
        try {
            return Arrays.equals(java.util.Base64.getDecoder().decode(seen.substring(prefix.length())), phone.getEncoded());
        } catch (Exception e) {
            return false;
        }
    }

    private static String uri(String fp, String ep, String token, String id, long exp) {
        return "pocketside://pair?v=1&id=" + id + "&fp=" + fp + "&ep=" + ep + "&token=" + token + "&exp=" + exp;
    }

    /** A made-up computer that takes a TLS 1.3 client, reads its first line and answers once. */
    private static final class PairServer implements Closeable {
        private final ServerSocket server;
        private final SSLContext context;
        private final String reply;
        private final boolean reset;
        private final BlockingQueue<String> lines = new LinkedBlockingQueue<>();
        private final AtomicInteger refused = new AtomicInteger();
        private volatile Socket active;
        private volatile boolean closed;

        PairServer(Path p12, String reply) throws Exception {
            this(p12, reply, false);
        }

        PairServer(Path p12, String reply, boolean reset) throws Exception {
            this.reply = reply;
            this.reset = reset;
            server = new ServerSocket(0, 10, InetAddress.getLoopbackAddress());
            KeyStore ks = KeyStore.getInstance("PKCS12");
            try (InputStream in = java.nio.file.Files.newInputStream(p12)) {
                ks.load(in, Computer.PASS.toCharArray());
            }
            KeyManagerFactory kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
            kmf.init(ks, Computer.PASS.toCharArray());
            TrustManager any = new X509TrustManager() {
                @Override public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException { }
                @Override public void checkServerTrusted(X509Certificate[] chain, String type) { }
                @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            };
            context = SSLContext.getInstance("TLSv1.3");
            context.init(kmf.getKeyManagers(), new TrustManager[]{any}, null);
            Thread t = new Thread(new Runnable() {
                @Override public void run() { accept(); }
            }, "pair-check-server");
            t.setDaemon(true);
            t.start();
        }

        int port() { return server.getLocalPort(); }

        String seen() {
            try { return lines.poll(200, TimeUnit.MILLISECONDS); }
            catch (InterruptedException e) { Thread.currentThread().interrupt(); return null; }
        }

        private void accept() {
            while (!closed) {
                Socket plain = null;
                try {
                    plain = server.accept();
                    active = plain;
                    SSLSocket s = (SSLSocket) context.getSocketFactory()
                            .createSocket(plain, null, plain.getPort(), true);
                    s.setUseClientMode(false);
                    s.setNeedClientAuth(true);
                    s.setEnabledProtocols(new String[]{"TLSv1.3"});
                    s.setSoTimeout(5000);
                    s.startHandshake();
                    String line = line(s.getInputStream());
                    if (line != null) lines.add(line);
                    if (reset) {
                        plain.setSoLinger(true, 0);
                        plain.close();
                        continue;
                    }
                    if (reply != null) {
                        OutputStream out = s.getOutputStream();
                        out.write((reply + "\n").getBytes(StandardCharsets.UTF_8));
                        out.flush();
                    }
                    s.close();
                } catch (Exception e) {
                    refused.incrementAndGet();
                    if (plain != null) try { plain.close(); } catch (IOException ignored) { }
                } finally {
                    active = null;
                }
            }
        }

        private static String line(InputStream in) throws IOException {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            for (int x; (x = in.read()) >= 0; ) {
                if (x == '\n') return b.toString("UTF-8");
                if (b.size() >= 4096) throw new IOException("long");
                b.write(x);
            }
            return null;
        }

        @Override public void close() throws IOException {
            closed = true;
            server.close();
            Socket s = active;
            if (s != null) try { s.close(); } catch (IOException ignored) { }
        }
    }
}
