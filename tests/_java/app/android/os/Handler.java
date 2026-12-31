// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Handler {
    /** One thread, as the main looper is: what is posted runs there, after the posting thread has let go of it. */
    private static final ExecutorService MAIN = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "main");
        t.setDaemon(true);
        return t;
    });

    public Handler(Looper looper) { }

    public final boolean post(Runnable r) {
        MAIN.execute(r);
        return true;
    }
}
