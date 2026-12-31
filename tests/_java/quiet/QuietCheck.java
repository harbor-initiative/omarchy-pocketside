// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.AlarmManager;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.SharedPreferences;
import android.service.notification.NotificationListenerService;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.List;

/** Checks the quiet option's app side: the lease, its alarm, the user's off, boot and turning the option off. */
public final class QuietCheck {
    static int passed, failed;
    static QuietContext ctx;
    static Link link;
    static Quiet.Riding riding;
    static Listener listener;
    static Field outField;

    static void check(String what, boolean ok, Object note) {
        if (ok) { passed++; System.out.println("ok " + what); }
        else { failed++; System.out.println("FAIL " + what + ": " + note); }
    }

    static void check(String what, boolean ok) { check(what, ok, ""); }

    static void clearQuiet() throws Exception {
        Field f = Quiet.class.getDeclaredField("lease");
        f.setAccessible(true);
        Lease l = (Lease) f.get(null);
        l.on = false;
        l.declined = false;
        l.until = 0;
        l.boot = 0;
        l.applied = 0;
        Field g = Quiet.class.getDeclaredField("loaded");
        g.setAccessible(true);
        g.setBoolean(null, false);
    }

    static void sleep(long ms) throws InterruptedException {
        Thread.sleep(ms);
    }

    static void waitFor(String text, ByteArrayOutputStream buf) throws Exception {
        for (int i = 0; i < 60; i++) {
            if (buf.toString("UTF-8").contains(text)) return;
            sleep(50);
        }
    }

    static JSONObject last(ByteArrayOutputStream buf) {
        try {
            String[] lines = buf.toString("UTF-8").split("\n");
            for (int i = lines.length - 1; i >= 0; i--) if (!lines[i].isEmpty()) return new JSONObject(lines[i]);
        } catch (Exception ignored) { }
        return null;
    }

    static ByteArrayOutputStream buffer() throws Exception {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        outField.set(link, b);
        return b;
    }

    static void reset() throws Exception {
        clearQuiet();
        ctx.prefs.clear();
        SystemClockReset.reset(1_000_000L);
        SettingsReset.boot(1);
        NotificationManager.requests.clear();
        NotificationManager.policy = true;
        NotificationManager.filter = NotificationManager.INTERRUPTION_FILTER_ALL;
        NotificationListenerService.requests.clear();
        NotificationListenerService.currentFilter = NotificationManager.INTERRUPTION_FILTER_ALL;
        AlarmManager.allowExact = true;
        AlarmManager.armed = false;
        AlarmManager.exact = false;
        AlarmManager.cancelled = false;
        AlarmManager.type = -1;
        AlarmManager.at = 0;
        AlarmManager.target = null;
        AlarmManager.calls.clear();
        PendingIntent.broadcasts.clear();
        listener = new Listener();
        listener.onListenerConnected();
        buffer();
        riding.options(Arrays.asList("quiet"));
    }

    static final class SystemClockReset {
        static void reset(long now) { android.os.SystemClock.now = now; }
    }

    static final class SettingsReset {
        static void boot(int n) { android.provider.Settings.Global.boot = n; }
    }

    static boolean request(int on, int seconds) throws Exception {
        JSONObject m = Json.of("on", on == 1 ? Boolean.TRUE : (on == 0 ? Boolean.FALSE : null),
                "for", seconds);
        return riding.command(link, "quiet", "0123456789abcdef", m);
    }

    public static void main(String[] args) throws Exception {
        try {
            check("Lease.seconds accepts whole seconds 1 to 3600 and refuses all else",
                    Lease.seconds(Integer.valueOf(1)) == 1 && Lease.seconds(Long.valueOf(3600)) == 3600
                    && Lease.seconds(Integer.valueOf(0)) == 0 && Lease.seconds(Integer.valueOf(3601)) == 0
                    && Lease.seconds(Integer.valueOf(-5)) == 0 && Lease.seconds("60") == 0
                    && Lease.seconds(1.5) == 0 && Lease.seconds(Boolean.TRUE) == 0 && Lease.seconds(null) == 0
                    && Lease.seconds(Long.valueOf(10000000000L)) == 0, "seconds");
            Lease pure = new Lease();
            pure.take(60, false, 1000L, 1);
            check("a lease runs until its time, renews, and ends by itself",
                    pure.running(1000L, 1) && !pure.running(61000L, 1) && !pure.running(1000L, 2)
                    && pure.take(120, false, 2000L, 1) && pure.until == 122000L, pure.until);
            pure.applied = 1000L;
            pure.heard(true, 3000L, 1);
            check("nothing-on before the settle time is not the user's off", !pure.declined, pure.declined);
            pure.heard(true, 7000L, 1);
            check("nothing-on after the settle time is declined, and a renewal leaves it off",
                    pure.declined && !pure.take(120, true, 8000L, 1) && pure.on, pure.declined);
            pure.anew();
            check("anew clears the user's off", !pure.declined && pure.take(60, false, 9000L, 1), pure.declined);
            pure.end(false);
            check("end without Android keeps the lease marked for another end", pure.on && pure.until == 0, pure.on);
            pure.end(true);
            check("end with Android ends the lease", !pure.on, pure.on);

            ctx = new QuietContext();
            riding = new Quiet.Riding();
            Link.hooks.add(riding);
            Link.start(ctx);
            link = Link.now();
            outField = Link.class.getDeclaredField("out");
            outField.setAccessible(true);

            // with no hello naming quiet yet, on:true is rejected with off
            reset();
            riding.options(Arrays.asList("apps"));
            ByteArrayOutputStream first = buffer();
            request(1, 1800);
            JSONObject firstReply = last(first);
            check("before any hello names quiet, quiet on:true is rejected with off",
                    firstReply != null && !firstReply.optBoolean("ok", true)
                    && "off".equals(firstReply.optString("error", ""))
                    && !Quiet.ours() && AlarmManager.calls.isEmpty(), firstReply);

            // on, renewal, lock cut, alarm and restore
            reset();
            Quiet.start(ctx);
            ByteArrayOutputStream out = buffer();
            check("quiet on for 1800 s is handled", request(1, 1800));
            JSONObject reply = last(out);
            check("the answer is ok with on true", reply != null && reply.optBoolean("ok") && reply.optBoolean("on"), reply);
            check("through the listener, hidden mode only",
                    NotificationListenerService.requests.equals(List.of("listener 2")),
                    NotificationListenerService.requests);
            check("an exact alarm that wakes the phone is armed at the lease's end",
                    AlarmManager.armed && AlarmManager.exact && AlarmManager.type == AlarmManager.ELAPSED_REALTIME_WAKEUP
                    && AlarmManager.at == 1_000_000L + 1_800_000L
                    && AlarmManager.target != null && AlarmManager.target.endsWith("Quiet"),
                    AlarmManager.calls + " " + AlarmManager.at + " " + AlarmManager.target);
            check("the lease is ours and saved in the quiet preferences",
                    Quiet.ours() && ctx.getSharedPreferences("quiet", 0).getBoolean("on", false)
                    && ctx.getSharedPreferences("quiet", 0).getLong("until", 0) == 2_800_000L
                    && ctx.getSharedPreferences("quiet", 0).getInt("boot", 0) == 1, Quiet.ours());

            android.os.SystemClock.now += 600_000L;
            NotificationListenerService.requests.clear();
            out.reset();
            request(1, 1800);
            check("a renewal moves the alarm's end", AlarmManager.armed && AlarmManager.at == 1_600_000L + 1_800_000L,
                    AlarmManager.at);

            NotificationListenerService.requests.clear();
            out.reset();
            request(1, 120);
            check("at a lock it is two minutes", AlarmManager.armed && AlarmManager.at == 1_600_000L + 120_000L,
                    AlarmManager.at);
            android.os.SystemClock.now += 100_000L;
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            new Quiet().onReceive(ctx, new Intent());
            check("before the end the alarm re-arms and nothing ends",
                    Quiet.ours() && AlarmManager.armed && NotificationListenerService.requests.isEmpty(),
                    NotificationListenerService.requests);
            android.os.SystemClock.now += 30_000L;
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            new Quiet().onReceive(ctx, new Intent());
            check("at the end the alarm ends our mode by itself",
                    !Quiet.ours() && NotificationListenerService.requests.equals(List.of("listener 1"))
                    && AlarmManager.calls.contains("cancel") && !AlarmManager.armed,
                    NotificationListenerService.requests + " " + AlarmManager.calls);

            // process start with a running lease and after a phone restart
            reset();
            Quiet.start(ctx);
            request(1, 1800);
            clearQuiet();
            android.os.SystemClock.now += 100_000L;
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            Quiet.start(ctx);
            check("a new process keeps a running lease and arms its alarm again",
                    Quiet.ours() && AlarmManager.armed && NotificationListenerService.requests.isEmpty()
                    && AlarmManager.at == 2_800_000L, AlarmManager.at + " " + NotificationListenerService.requests);
            clearQuiet();
            android.os.SystemClock.now += 5000L;
            SettingsReset.boot(2);
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            Quiet.start(ctx);
            check("after a restart of the phone it ends, whatever the lease said",
                    !Quiet.ours() && NotificationListenerService.requests.equals(List.of("listener 1"))
                    && AlarmManager.calls.contains("cancel"), NotificationListenerService.requests);

            // the user switches ours off on the phone
            reset();
            Quiet.start(ctx);
            request(1, 1800);
            android.os.SystemClock.now += 4000L;
            check("nothing on before five seconds is not the user's off", !Quiet.heard(ctx, NotificationManager.INTERRUPTION_FILTER_ALL), "declined");
            android.os.SystemClock.now += 1000L;
            NotificationListenerService.currentFilter = NotificationManager.INTERRUPTION_FILTER_ALL;
            out = buffer();
            listener.onInterruptionFilterChanged(NotificationManager.INTERRUPTION_FILTER_ALL);
            waitFor("\"type\":\"quiet\"", out);
            String written = out.toString("UTF-8");
            check("the listener hands the off to the computer once",
                    written.contains("\"type\":\"quiet\"") && written.contains("\"on\":false"),
                    written);
            check("switched off on the phone: ours and the saved decline follow",
                    !Quiet.ours() && ctx.getSharedPreferences("quiet", 0).getBoolean("declined", false),
                    Quiet.ours());
            NotificationListenerService.requests.clear();
            out.reset();
            request(1, 1800);
            reply = last(out);
            check("a renewal answered with not on stays off and asks Android nothing",
                    reply != null && reply.optBoolean("ok") && !reply.optBoolean("on", true)
                    && NotificationListenerService.requests.isEmpty() && !Quiet.ours(),
                    reply + " " + NotificationListenerService.requests);
            NotificationListenerService.requests.clear();
            out.reset();
            request(0, 0);
            check("off ends it, takes the alarm away and lifts the decline",
                    NotificationListenerService.requests.equals(List.of("listener 1"))
                    && AlarmManager.calls.contains("cancel") && !Quiet.ours()
                    && !ctx.getSharedPreferences("quiet", 0).getBoolean("declined", false), NotificationListenerService.requests);
            NotificationListenerService.requests.clear();
            out.reset();
            request(1, 1800);
            reply = last(out);
            check("after off, a new quiet switches it on again",
                    reply != null && reply.optBoolean("ok") && reply.optBoolean("on", true)
                    && NotificationListenerService.requests.equals(List.of("listener 2")) && Quiet.ours(),
                    reply + " " + NotificationListenerService.requests);

            // the option is gone from the computer's hello
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            riding.options(Arrays.asList("apps", "camera"));
            check("break: quiet after the option is off: the hello without quiet ends our mode",
                    !Quiet.ours() && NotificationListenerService.requests.equals(List.of("listener 1"))
                    && AlarmManager.calls.contains("cancel"),
                    NotificationListenerService.requests + " " + AlarmManager.calls);
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            out.reset();
            request(1, 1800);
            reply = last(out);
            check("an option that is gone rejects quiet on:true with off and starts nothing",
                    reply != null && !reply.optBoolean("ok", true) && "off".equals(reply.optString("error", ""))
                    && NotificationListenerService.requests.isEmpty() && AlarmManager.calls.isEmpty()
                    && !AlarmManager.armed && !Quiet.ours(), reply);
            NotificationListenerService.requests.clear();
            out.reset();
            request(0, 0);
            reply = last(out);
            check("an option that is gone still accepts quiet on:false",
                    reply != null && reply.optBoolean("ok") && !reply.has("on")
                    && NotificationListenerService.requests.isEmpty() && !Quiet.ours(), reply);
            riding.options(Arrays.asList("quiet", "apps"));
            NotificationListenerService.requests.clear();
            out.reset();
            request(1, 1800);
            reply = last(out);
            check("after the hello names quiet again, a lease is accepted",
                    reply != null && reply.optBoolean("ok") && reply.optBoolean("on", true)
                    && NotificationListenerService.requests.equals(List.of("listener 2")) && Quiet.ours(),
                    reply + " " + NotificationListenerService.requests);
            NotificationListenerService.requests.clear();
            riding.options(Arrays.asList("quiet", "apps"));
            check("a hello that still names quiet changes nothing",
                    Quiet.ours() && NotificationListenerService.requests.isEmpty(), NotificationListenerService.requests);

            // forget and reset end quiet
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            riding.forget(link);
            check("forget ends quiet and its alarm",
                    !Quiet.ours() && NotificationListenerService.requests.equals(List.of("listener 1"))
                    && AlarmManager.calls.contains("cancel"), NotificationListenerService.requests);
            reset();
            Quiet.start(ctx);
            request(1, 1800);
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            riding.reset(ctx);
            check("reset ends quiet and its alarm",
                    !Quiet.ours() && NotificationListenerService.requests.equals(List.of("listener 1"))
                    && AlarmManager.calls.contains("cancel"), NotificationListenerService.requests);

            // off with nothing of ours on touches nothing
            reset();
            Quiet.start(ctx);
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            out = buffer();
            request(0, 0);
            reply = last(out);
            check("off with nothing of ours on touches neither the listener nor the alarm",
                    reply != null && reply.optBoolean("ok") && !reply.has("on")
                    && NotificationListenerService.requests.isEmpty() && AlarmManager.calls.isEmpty(),
                    reply + " " + NotificationListenerService.requests + " " + AlarmManager.calls);

            // bad arguments and no access
            reset();
            Quiet.start(ctx);
            out = buffer();
            String[] bad = {"{}", "{\"on\":\"true\",\"for\":60}", "{\"on\":1,\"for\":60}", "{\"on\":true}",
                    "{\"on\":true,\"for\":0}", "{\"on\":true,\"for\":3601}", "{\"on\":true,\"for\":-5}",
                    "{\"on\":true,\"for\":\"60\"}", "{\"on\":true,\"for\":1.5}", "{\"on\":true,\"for\":true}"};
            boolean allBad = true;
            for (String raw : bad) {
                out.reset();
                boolean handled = riding.command(link, "quiet", "0123456789abcdef", new JSONObject(raw));
                JSONObject r = last(out);
                if (!handled || r == null || !"bad_argument".equals(r.optString("error", ""))) allBad = false;
            }
            check("quiet with a wrong field or time is bad_argument and changes nothing",
                    allBad && NotificationListenerService.requests.isEmpty() && AlarmManager.calls.isEmpty()
                    && !Quiet.ours(), NotificationListenerService.requests + " " + AlarmManager.calls);

            reset();
            Quiet.start(ctx);
            NotificationManager.policy = false;
            NotificationListenerService.requests.clear();
            AlarmManager.calls.clear();
            out = buffer();
            request(1, 60);
            reply = last(out);
            check("without the policy access: no_access, nothing asked, no alarm",
                    reply != null && "no_access".equals(reply.optString("error", ""))
                    && NotificationListenerService.requests.isEmpty() && AlarmManager.calls.isEmpty()
                    && !Quiet.ours(), reply);

            // through the notification service when the listener is not bound, and the inexact fallback
            reset();
            listener.onDestroy();
            Quiet.start(ctx);
            NotificationManager.requests.clear();
            out = buffer();
            request(1, 60);
            check("without the listener the notification service asks for our mode",
                    NotificationManager.requests.equals(List.of("manager 2"))
                    && NotificationManager.filter == NotificationManager.INTERRUPTION_FILTER_PRIORITY && Quiet.ours(),
                    NotificationManager.requests);
            request(0, 0);
            check("without the listener off goes through the notification service too",
                    NotificationManager.requests.equals(List.of("manager 2", "manager 1"))
                    && NotificationManager.filter == NotificationManager.INTERRUPTION_FILTER_ALL, NotificationManager.requests);

            reset();
            AlarmManager.allowExact = false;
            Quiet.start(ctx);
            out = buffer();
            request(1, 60);
            check("without the exact alarm permission an inexact alarm is set rather than none",
                    AlarmManager.armed && !AlarmManager.exact && AlarmManager.calls.contains("inexact")
                    && Quiet.ours(), AlarmManager.calls);
        } catch (Throwable t) {
            check("the checks run to their end", false, t.toString());
        }
        System.out.println("checks " + passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
