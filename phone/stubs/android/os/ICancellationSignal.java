// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Compile-only: the hidden cancellation signal of the content providers. */
public interface ICancellationSignal extends IInterface {
    abstract class Stub extends Binder implements ICancellationSignal {
        public static ICancellationSignal asInterface(IBinder obj) { throw new UnsupportedOperationException(); }
    }
}
