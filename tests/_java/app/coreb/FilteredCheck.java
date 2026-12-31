// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/** Checks Link.now() and that Listener hands Do Not Disturb changes to the hooks on the link's thread. */
public final class FilteredCheck {
    static int passed, failed;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    public static void main(String[] args) throws Exception {
        try {
            Listener listener = new Listener();
            check("Link.now() is null before the link starts", Link.now() == null, String.valueOf(Link.now()));
            boolean noLinkOk = true;
            try { listener.onInterruptionFilterChanged(2); }
            catch (Throwable t) { noLinkOk = false; }
            check("a Do Not Disturb change with no link does nothing and does not throw", noLinkOk, "threw");

            FakeContext ctx = new FakeContext("0.1.0");
            AtomicReference<Link> seenLink = new AtomicReference<>();
            AtomicInteger seenFilter = new AtomicInteger(-1);
            AtomicReference<Thread> seenThread = new AtomicReference<>();
            CountDownLatch got = new CountDownLatch(1);
            Link.hooks.add(new Link.Hook() { });
            Link.hooks.add(new Link.Hook() {
                @Override public void filtered(Link l, int filter) {
                    seenLink.set(l);
                    seenFilter.set(filter);
                    seenThread.set(Thread.currentThread());
                    got.countDown();
                }
            });
            Link.start(ctx);
            Link link = Link.now();
            check("Link.now() is the running link", link != null, "null");

            listener.onInterruptionFilterChanged(3);
            boolean arrived = got.await(3, TimeUnit.SECONDS);
            check("the listener hands the filter and the link to the hook",
                    arrived && seenLink.get() == link && seenFilter.get() == 3,
                    arrived + " " + seenFilter.get());

            AtomicReference<Thread> pipe = new AtomicReference<>();
            CountDownLatch onPipe = new CountDownLatch(1);
            link.run(() -> { pipe.set(Thread.currentThread()); onPipe.countDown(); });
            onPipe.await(3, TimeUnit.SECONDS);
            check("the hook hears it on the link's thread, not on the listener's",
                    seenThread.get() != null && seenThread.get() == pipe.get()
                    && seenThread.get() != Thread.currentThread(), seenThread.get() + " / " + pipe.get());
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
