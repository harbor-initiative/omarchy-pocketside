// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

import android.os.strictmode.Violation;

import java.util.concurrent.Executor;

/**
 * Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
 * `fire` makes the policy's listener see one blocked start, as Android does, on the policy's executor.
 */
public final class StrictMode {
    public static volatile VmPolicy current;

    public static void setVmPolicy(VmPolicy policy) { current = policy; }

    public interface OnVmViolationListener {
        void onVmViolation(Violation violation);
    }

    public static final class VmPolicy {
        private final Executor executor;
        private final OnVmViolationListener listener;

        private VmPolicy(Executor executor, OnVmViolationListener listener) {
            this.executor = executor;
            this.listener = listener;
        }

        public void fire() {
            executor.execute(() -> listener.onVmViolation(new Violation("the start from the background is blocked") { }));
        }

        public static final class Builder {
            private Executor executor;
            private OnVmViolationListener listener;

            public Builder detectBlockedBackgroundActivityLaunch() { return this; }

            public Builder penaltyListener(Executor executor, OnVmViolationListener listener) {
                this.executor = executor;
                this.listener = listener;
                return this;
            }

            public VmPolicy build() { return new VmPolicy(executor, listener); }
        }
    }
}
