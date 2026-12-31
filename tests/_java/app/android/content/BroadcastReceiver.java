// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public abstract class BroadcastReceiver {
    private String resultData;
    private CountDownLatch finished;

    public abstract void onReceive(Context context, Intent intent);

    /** The answer a receiver gives to the sender of the broadcast: a test reads it with getResultData. */
    public final void setResultData(String data) { resultData = data; }
    public final String getResultData() { return resultData; }

    /** As Android: the receiver's work goes on after onReceive, until the pending result is finished. */
    protected final PendingResult goAsync() {
        synchronized (this) {
            if (finished == null) finished = new CountDownLatch(1);
        }
        return new PendingResult(this);
    }

    /** A test waits here for the answer of work that went on after onReceive. True when there was no such work. */
    public final boolean awaitFinished(long ms) throws InterruptedException {
        CountDownLatch l;
        synchronized (this) { l = finished; }
        return l == null || l.await(ms, TimeUnit.MILLISECONDS);
    }

    /** As Android's: the answer and the finish of work that went on after onReceive. */
    public static final class PendingResult {
        private final BroadcastReceiver receiver;

        PendingResult(BroadcastReceiver r) { receiver = r; }

        public void setResultData(String data) { receiver.setResultData(data); }

        public void finish() {
            CountDownLatch l;
            synchronized (receiver) { l = receiver.finished; }
            if (l != null) l.countDown();
        }
    }
}
