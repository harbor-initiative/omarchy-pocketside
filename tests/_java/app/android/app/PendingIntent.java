// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
 * The signature of send is the real one: the app's code is compiled against the real class.
 */
public final class PendingIntent {
    /** The tag of each intent that was sent, in order: what the test looks at. */
    public static final List<String> sent = Collections.synchronizedList(new ArrayList<>());
    public final String tag;
    public PendingIntent(String tag) { this.tag = tag; }
    public void send(Context context, int code, Intent intent, OnFinished onFinished, Handler handler, String permission,
            Bundle options) throws CanceledException {
        sent.add(tag);
    }
    public interface OnFinished { }
    public static class CanceledException extends android.util.AndroidException { }
}
