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

/** Stand-in for the Android class of this name, used only by the quiet option's tests on a computer. */
public final class PendingIntent {
    public static final int FLAG_IMMUTABLE = 0x04000000, FLAG_UPDATE_CURRENT = 0x08000000;
    public static final List<String> sent = Collections.synchronizedList(new ArrayList<>());
    public static final List<PendingIntent> broadcasts = Collections.synchronizedList(new ArrayList<>());
    public final String tag;

    public PendingIntent(String tag) { this.tag = tag; }

    public static PendingIntent getBroadcast(Context context, int requestCode, Intent intent, int flags) {
        String name = intent != null && intent.getComponent() != null ? intent.getComponent().getClassName() : "?";
        PendingIntent p = new PendingIntent("broadcast:" + name);
        broadcasts.add(p);
        return p;
    }

    public void send(Context context, int code, Intent intent, OnFinished onFinished, Handler handler, String permission,
            Bundle options) throws CanceledException {
        sent.add(tag);
    }

    public interface OnFinished { }
    public static class CanceledException extends android.util.AndroidException { }
}
