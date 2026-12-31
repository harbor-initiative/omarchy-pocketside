// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;

import javax.net.ssl.KeyManagerFactory;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
import java.security.cert.CertificateException;

/**
 * The computer, made up for the tests: a TLS 1.3 server on this machine. It takes the phone's certificate and no
 * other, and shows its own, or another one when the test says so. A connection whose first line says it is a data
 * stream goes to `data`; any other is a control stream, queued for the test.
 */
final class Computer implements Closeable {
    static final String PASS = "pocketside-test";
    private final ServerSocket server;
    private final SSLContext mine, other;
    private final BlockingQueue<Session> controls = new LinkedBlockingQueue<>();
    final AtomicInteger refused = new AtomicInteger();
    volatile boolean useOther;
    volatile Consumer<Session> data = s -> s.close();
    /** The protocol number the computer's first line of each connection says: 1 is this build's. */
    volatile int firstProto = 1;
    private volatile boolean closed;

    Computer(Path dir, X509Certificate phone) throws Exception {
        server = new ServerSocket(0, 50, InetAddress.getLoopbackAddress());
        mine = context(dir.resolve("computer.p12"), phone);
        other = context(dir.resolve("other.p12"), phone);
        Thread t = new Thread(this::accept, "computer");
        t.setDaemon(true);
        t.start();
    }

    int port() { return server.getLocalPort(); }

    /** The next control stream the phone has greeted on, or null when none came within the time. */
    Session next(long ms) throws InterruptedException { return controls.poll(ms, TimeUnit.MILLISECONDS); }

    private static SSLContext context(Path p12, X509Certificate phone) throws Exception {
        KeyStore ks = KeyStore.getInstance("PKCS12");
        try (InputStream in = Files.newInputStream(p12)) { ks.load(in, PASS.toCharArray()); }
        KeyManagerFactory kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        kmf.init(ks, PASS.toCharArray());
        byte[] paired = phone.getEncoded();
        TrustManager onlyThePhone = new X509TrustManager() {
            @Override public void checkClientTrusted(X509Certificate[] c, String type) throws CertificateException {
                if (c.length == 0 || !Arrays.equals(c[0].getEncoded(), paired)) throw new CertificateException("not the paired phone");
            }
            @Override public void checkServerTrusted(X509Certificate[] c, String type) { }
            @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        };
        SSLContext x = SSLContext.getInstance("TLSv1.3");
        x.init(kmf.getKeyManagers(), new TrustManager[]{onlyThePhone}, null);
        return x;
    }

    private void accept() {
        while (!closed) {
            try {
                Socket plain = server.accept();
                new Thread(() -> serve(plain), "computer connection").start();
            } catch (IOException e) {
                return;                                     // closed
            }
        }
    }

    private void serve(Socket plain) {
        Session session = null;
        try {
            SSLSocket s = (SSLSocket) (useOther ? other : mine).getSocketFactory().createSocket(plain, null, plain.getPort(), true);
            s.setUseClientMode(false);
            s.setNeedClientAuth(true);
            s.setEnabledProtocols(new String[]{"TLSv1.3"});
            s.setSoTimeout(10_000);
            s.startHandshake();
            session = new Session(s);
            session.first = new JSONObject(session.line());
            if (!"data".equals(session.first.optString("stream")))      // the control stream starts with the computer's first line
                session.say("{\"v\":1,\"proto\":" + firstProto + ",\"who\":\"bridge\",\"stream\":\"control\"}");
        } catch (Exception e) {
            refused.incrementAndGet();                      // the phone refused us, or said nothing sensible
            try { plain.close(); } catch (IOException ignored) { }
            return;
        }
        if ("data".equals(session.first.optString("stream"))) data.accept(session);
        else controls.add(session);
    }

    @Override public void close() throws IOException {
        closed = true;
        server.close();
    }

    /** One connection, read line by line from its raw stream, so that a data stream can be read after its lines. */
    static final class Session implements Closeable {
        final Socket sock;
        final InputStream in;
        final OutputStream out;
        JSONObject first;

        Session(Socket s) throws IOException {
            sock = s;
            in = s.getInputStream();
            out = s.getOutputStream();
        }

        /** One line from the phone, or null at its end. */
        String line() throws IOException {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            for (int x; (x = in.read()) >= 0; ) {
                if (x == '\n') return b.toString("UTF-8");
                b.write(x);
            }
            return null;
        }

        /** One line to the phone. */
        void say(String line) throws IOException {
            out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
            out.flush();
        }

        void timeout(int ms) throws IOException { sock.setSoTimeout(ms); }

        @Override public void close() {
            try { sock.close(); } catch (IOException ignored) { }
        }
    }
}
