// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.NotificationManager;
import android.content.Intent;
import android.net.Uri;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * The share's activity (Share) and its service (Send), run with the made-up phone: the notice that says notices are
 * off, what a share hands to the service, a file this app may not read, the queue of waiting shares, and the ring of
 * failure notices. Prints "ok <check>" or "FAIL <check>: <note>" for each check.
 */
public final class ShareSendCheck {
    static int passed, failed;

    static void check(String what, boolean ok, String note) {
        if (ok) {
            passed++;
            System.out.println("ok " + what);
        } else {
            failed++;
            System.out.println("FAIL " + what + ": " + note);
        }
    }

    /** A computer that never answers: its line is up, and nothing comes back. */
    static final class Mute implements Wire {
        @Override public boolean up() { return true; }
        @Override public void dial() { }
        @Override public void redial() { }
        @Override public void say(JSONObject line) { }
        @Override public boolean say(JSONObject line, long under) { return true; }
        @Override public long keep(JSONObject line, long under) { return 0; }
        @Override public long generation() { return 0; }
        @Override public long heardCount() { return 0; }
        @Override public Outbox.Conn open(long under) throws Exception { throw new Exception("no second connection in this check"); }
    }

    static Share share(FakeContext ctx, Intent in) {
        Share s = new Share();
        s.attach(ctx, in);
        s.onCreate(null);
        return s;
    }

    /** The context the intents are made in: the made-up phone's. */
    static FakeContext ctx;

    static Intent failure(String why) {
        return new Intent(ctx, Send.class).putExtra("why", why);
    }

    /** A computer whose first check of the line dies with an Error, and that is never up. */
    static final class ErrorOnce implements Wire {
        final java.util.concurrent.atomic.AtomicInteger ups = new java.util.concurrent.atomic.AtomicInteger();
        @Override public boolean up() {
            if (ups.incrementAndGet() == 1) throw new Error("the first share dies");
            return false;
        }
        @Override public void dial() { }
        @Override public void redial() { }
        @Override public void say(JSONObject line) { }
        @Override public boolean say(JSONObject line, long under) { return true; }
        @Override public long keep(JSONObject line, long under) { return 0; }
        @Override public long generation() { return 0; }
        @Override public long heardCount() { return 0; }
        @Override public Outbox.Conn open(long under) throws Exception { throw new Exception("not up"); }
    }

    static Intent sendOne(Uri what) {
        Intent i = new Intent(Intent.ACTION_SEND);
        if (what != null) i.putExtra(Intent.EXTRA_STREAM, what);
        return i;
    }

    static int failureNotices() {
        int n = 0;
        synchronized (NotificationManager.shown) {
            for (NotificationManager.Shown s : NotificationManager.shown)
                if ("send_failed".equals(s.notification.channel)) n++;
        }
        return n;
    }

    public static void main(String[] args) throws Exception {
        ctx = new FakeContext(LinkCheck.VERSION);
        ctx.runServices = false;                 // the service is started, but not run: a check runs it by hand
        try {
            // the notices of this phone are off: the share's own page says so once, and goes on
            NotificationManager.enabled = false;
            Toast.shown.clear();
            share(ctx, new Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, "hello"));
            List<Integer> toasts = new ArrayList<>(Toast.shown);
            check("with notices off the share page says so once",
                    toasts.size() == 1 && toasts.get(0) == R.string.notices_off, "toasts " + toasts);
            NotificationManager.enabled = true;
            Toast.shown.clear();
            share(ctx, new Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, "hello"));
            check("with notices on the share page says nothing", Toast.shown.isEmpty(), "toasts " + Toast.shown);

            // what a share hands to the service: a text is the text, a file this app may not read is refused
            Intent text = ctx.started.get(ctx.started.size() - 1);
            check("a text share is handed to the service as its text",
                    Send.class.getName().equals(text.getComponent().getClassName())
                            && "hello".equals(text.getStringExtra("text")), "intent " + text.getStringExtra("text"));
            share(ctx, sendOne(Uri.parse("file:///private/notes.txt")));
            Intent refused = ctx.started.get(ctx.started.size() - 1);
            check("a file that this app may not read is refused as not arrived",
                    "NOT_ARRIVED".equals(refused.getStringExtra("why")), "why " + refused.getStringExtra("why"));
            share(ctx, new Intent(Intent.ACTION_SEND));
            check("a share with nothing in it is not arrived",
                    "NOT_ARRIVED".equals(ctx.started.get(ctx.started.size() - 1).getStringExtra("why")), "no why");

            // the service's failure notices: the ring of twenty ids, each notice in its id
            ctx.runServices = true;
            Send ring = new Send();
            ring.attachBaseContext(ctx);
            NotificationManager.shown.clear();
            for (int i = 0; i < 21; i++) {
                ring.onStartCommand(failure("NOT_ARRIVED"), 0, i + 1);
                Thread.sleep(40);
            }
            Thread.sleep(400);
            Set<Integer> ids = new HashSet<>();
            synchronized (NotificationManager.shown) {
                for (NotificationManager.Shown s : NotificationManager.shown)
                    if ("send_failed".equals(s.notification.channel)) ids.add(s.id);
            }
            check("twenty-one failures leave twenty failure notices, the ring of twenty ids",
                    ids.size() == 20, "distinct ids " + ids.size() + ", notices " + failureNotices());

            // a share that dies with an Error does not stop the shares after it: the worker goes on
            ErrorOnce once = new ErrorOnce();
            Send.wire = once;
            Outbox.DIAL_MS = 200;
            Send dies = new Send();
            dies.attachBaseContext(ctx);
            dies.onStartCommand(new Intent(ctx, Send.class).putExtra("text", "first"), 0, 40);
            Thread.sleep(400);
            dies.onStartCommand(new Intent(ctx, Send.class).putExtra("text", "second"), 0, 41);
            Thread.sleep(2000);
            Send.wire = null;
            Outbox.DIAL_MS = 8000;
            check("after a share that dies with an error, the next share is still processed",
                    once.ups.get() >= 2, "share attempts " + once.ups.get());

            // the queue of shares waiting for the computer: twenty wait behind one, and the next is refused
            NotificationManager.shown.clear();
            Send queue = new Send();
            queue.attachBaseContext(ctx);
            Send.wire = new Mute();
            queue.onStartCommand(new Intent(ctx, Send.class).putExtra("text", "blocking"), 0, 1);
            Thread.sleep(300);                   // the worker has the first share, and waits for the computer
            for (int i = 0; i < 20; i++) queue.onStartCommand(failure("NOT_ARRIVED"), 0, i + 2);
            check("twenty shares wait behind the one in progress, with no notice", failureNotices() == 0,
                    "notices " + failureNotices());
            queue.onStartCommand(failure("NOT_ARRIVED"), 0, 22);
            check("the twenty-first waiting share is refused with a failure notice", failureNotices() == 1,
                    "notices " + failureNotices());
            Send.wire = null;
        } catch (Throwable t) {
            check("the share checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
