// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE

/**
 * Keeps the phone's processor going while one thing is done; the screen stays off. Without it a phone asleep stops in
 * the middle whenever nothing comes in over the network. The wake lock is taken by AndroidDevice.
 */
interface Awake {
    boolean acquire(String tag) throws Exception;     // true when it is held
    void release() throws Exception;

    final class Power implements Awake {
        private Object token;

        public boolean acquire(String tag) throws Exception {
            token = AndroidDevice.acquireWake(tag);
            return true;
        }

        public void release() throws Exception {
            Object t = token;
            token = null;
            if (t != null) AndroidDevice.releaseWake(t);
        }
    }
}
