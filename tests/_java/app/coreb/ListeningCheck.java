// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Checks that the hooks hear the notification access come and go through Alerts.listen, on the link's thread. */
public final class ListeningCheck {
    static int passed, failed;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    public static void main(String[] args) throws Exception {
        try {
            FakeContext ctx = new FakeContext("0.1.0");
            List<Boolean> heard = Collections.synchronizedList(new ArrayList<>());
            List<Link> links = Collections.synchronizedList(new ArrayList<>());
            List<Thread> threads = Collections.synchronizedList(new ArrayList<>());
            Object lock = new Object();
            Link.hooks.add(new Alerts());
            Link.hooks.add(new Link.Hook() { });
            Link.hooks.add(new Link.Hook() {
                @Override public void listening(Link l, boolean on) {
                    synchronized (lock) {
                        heard.add(on);
                        links.add(l);
                        threads.add(Thread.currentThread());
                        lock.notifyAll();
                    }
                }
            });
            Link.start(ctx);
            Link link = Link.now();
            Listener listener = new Listener();

            listener.onListenerConnected();
            boolean gotTrue = waitHeard(lock, heard, 1, 3000);
            check("a connected listener tells the hooks the access came back",
                    gotTrue && heard.get(0) && links.get(0) == link, heard + " " + links);

            listener.onListenerDisconnected();
            boolean gotFalse = waitHeard(lock, heard, 2, 3000);
            check("a disconnected listener tells the hooks the access went away",
                    gotFalse && !heard.get(1) && links.get(1) == link, heard);

            listener.onListenerConnected();
            waitHeard(lock, heard, 3, 3000);
            listener.onDestroy();
            boolean gotAgain = waitHeard(lock, heard, 4, 3000);
            check("the access coming back and going away again is heard each time",
                    gotAgain && heard.get(2) && !heard.get(3) && heard.size() == 4, heard);

            AtomicReference<Thread> pipe = new AtomicReference<>();
            CountDownLatch onPipe = new CountDownLatch(1);
            link.run(() -> { pipe.set(Thread.currentThread()); onPipe.countDown(); });
            onPipe.await(3, TimeUnit.SECONDS);
            check("the hooks hear it on the link's thread",
                    threads.get(0) == pipe.get() && threads.get(0) != Thread.currentThread(),
                    threads.get(0) + " / " + pipe.get());
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }

    static boolean waitHeard(Object lock, List<Boolean> heard, int n, long ms) throws InterruptedException {
        long end = System.currentTimeMillis() + ms;
        synchronized (lock) {
            while (heard.size() < n) {
                long left = end - System.currentTimeMillis();
                if (left <= 0) return false;
                lock.wait(left);
            }
        }
        return true;
    }
}
