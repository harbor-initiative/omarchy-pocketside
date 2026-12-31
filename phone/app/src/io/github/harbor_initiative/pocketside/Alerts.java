// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.ActivityOptions;
import android.app.AppOpsManager;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Person;
import android.content.ComponentName;
import android.content.Context;
import android.content.LocusId;
import android.content.pm.ApplicationInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.os.StrictMode;
import android.os.UserHandle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;
import android.telecom.TelecomManager;
import android.util.Base64;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * The phone's notifications as the computer gets them: each one an alert with its number and version, the summaries
 * that wait for their children, the app's icon when the computer asks, and what Clear and Open need. Held in memory:
 * the queue keeps the text of an alert until the computer has acknowledged it. Nothing from an alert is logged.
 * Nothing is read while the phone has no computer. Everything here runs on the link's thread, except the listener's
 * calls, which pass on to it.
 */
final class Alerts implements Link.Hook {
    static final int ICON = 96, ICON_MAX = 47_000;      // its answer has to fit one line
    static final long SUMMARY_WAIT_MS = 700;
    static final int MAX_ALERTS = 500, MAX_INCOMING = 50;   // alerts held at once; messages of one conversation kept
    private static final int OPEN_WAIT_MS = 1500;       // the computer gives an "open" five seconds
    private static volatile Alerts live;                 // the one the listener's calls reach

    private Link link;
    private Context ctx;
    private final LinkedHashMap<String, Alert> alerts = new LinkedHashMap<>();    // by the notification's key
    private final Map<String, StatusBarNotification> held = new HashMap<>();      // summaries waiting for children
    private final Map<String, String> labels = new HashMap<>();
    private final Map<String, Icon> icons = new HashMap<>();                      // of the apps whose alerts we have passed on
    private int numbers;
    private volatile String checking;                    // the notification a clear or an open is about to act on
    private volatile boolean stirred;                    // Android has said something about it since
    private Opening opening;                             // an "open" whose answer is not yet known
    private final TreeSet<Long> pending = new TreeSet<>(); // numbers of the lines queued for the computer, until acknowledged

    @Override public void start(Link l) {
        link = l;
        ctx = l.ctx;
        live = this;
        if (Build.VERSION.SDK_INT >= 36) watchBlocked();
    }

    /** The trouble that the phone's settings name, then everything on the phone now. */
    @Override public void greeted(Link l) {
        if (!granted()) l.write(Json.of("type", "trouble", "code", "right_missing"));
        else if (Listener.bound() == null) l.write(Json.of("type", "trouble", "code", "listener_off"));
        snapshot();
    }

    /** The computer's hello says whether it keeps login codes (`codes`). Only then, and only from Android 15 (where the
     *  right exists), a hidden code is a trouble. Where the phone cannot tell, nothing is said. */
    @Override public void heard(Link l, JSONObject hello) {
        if (!hello.optBoolean("codes") || Build.VERSION.SDK_INT < 35) return;
        if (Boolean.FALSE.equals(codesReadable())) l.write(Json.of("type", "trouble", "code", "codes_off"));
    }

    /** Forgotten: nothing of the old computer stays, and the alert numbers start again. */
    @Override public void forget(Link l) {
        dropAll();
        numbers = 0;
    }

    @Override public void acked(long upto) { pending.removeIf(x -> x <= upto); }

    @Override public void reset(Context c) {
        if (link != null) link.run(this::dropAll);
    }

    @Override public boolean command(Link l, String verb, String id, JSONObject m) throws Exception {
        switch (verb) {
            case "clear": case "open":
                if (!wellFormed(verb, m)) l.no(id, "bad_argument");
                else if (!l.firstTime(id)) l.no(id, "repeat");
                else change(id, verb, m);
                return true;
            case "icon": {                          // only of an app whose alerts went to the computer
                if (!(m.opt("pkg") instanceof String)) {
                    l.no(id, "bad_argument");
                    return true;
                }
                Icon icon = icons.get(m.optString("pkg"));
                String png = icon == null ? null : picture(icon.app);
                if (png == null) l.no(id, "no_icon");
                else l.write(Json.of("re", id, "ok", true, "png", png));
                return true;
            }
            default:
                return false;
        }
    }

    // ---------- from the listener, on any thread

    /** The listener is bound, or is let go. A new binding is a new connection, so the computer hears the alerts afresh. */
    static void listening(boolean on) {
        Alerts a = live;
        if (a != null) a.link.run(() -> a.listen(on));
    }

    /** A notification that the listener may pass on. Its content is read on the link's thread, and only while the
     *  phone has a computer: without one nothing is read, kept or sent. */
    static void posted(StatusBarNotification s) {
        Alerts a = live;
        if (a == null || !Link.paired(a.ctx)) return;
        if (s.getKey().equals(a.checking)) a.stirred = true;
        final long under = a.link.generation();          // the pairing it is read under: a forget after this drops it
        a.link.wake();
        a.link.run(() -> a.take(s, under));
        a.link.dialSoon();
    }

    /** A notification went away. Without a computer there is nothing of it to pass on, and nothing to keep awake for. */
    static void removed(String key, int reason) {
        Alerts a = live;
        if (a == null || !Link.paired(a.ctx)) return;
        if (key.equals(a.checking)) a.stirred = true;
        a.link.wake();
        a.link.run(() -> a.gone(key, reason));
    }

    /** The alert's k: the first 16 hex digits of HMAC-SHA256, under the pairing's secret, over the notification's key, its
     *  own time and what the alert says. The same alert has the same k after a restart, however often it had been updated
     *  before (`ver` starts again then, so it is no part of k); one that says something else has another. Never logged. */
    static String kOf(Context c, StatusBarNotification s, String content) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(Keys.secret(c), "HmacSHA256"));
            String said = s.getKey() + '\u0000' + s.getNotification().when + '\u0000' + content;
            return Json.hex(mac.doFinal(said.getBytes(StandardCharsets.UTF_8))).substring(0, 16);
        } catch (Exception e) {
            throw new IllegalStateException("no key for an alert");
        }
    }

    // ---------- on the link's thread

    private void listen(boolean on) {
        for (Link.Hook h : Link.hooks) {
            try { h.listening(link, on); }
            catch (Throwable t) { Log.w(Link.TAG, "error " + t.getClass().getSimpleName()); }
        }
        if (on) {
            if (link.up()) link.redial();
            return;
        }
        dropAll();
        if (link.up()) {
            link.write(Json.of("type", "synced", "ids", new JSONArray()));       // nothing of the phone is up now
            link.write(Json.of("type", "trouble", "code", granted() ? "listener_off" : "right_missing"));
        }
    }

    /** The alerts are gone from memory: the listener is off, the computer is forgotten, or another one is paired. The
     *  lines queued for them are taken back, so that a reconnect does not give the same notifications twice; an open
     *  still waiting is answered as gone. */
    private void dropAll() {
        for (long seq : pending) link.unqueue(seq);
        pending.clear();
        alerts.clear();
        held.clear();
        if (opening != null) link.no(opening.id, "gone");
        opening = null;
    }

    /** A line for the computer that it must get: kept with the others, and the oldest of ours goes when the queue does. */
    private void queued(JSONObject m) {
        pending.add(link.queue(m, link.generation()));
        while (pending.size() > Link.QUEUE_MAX) pending.pollFirst();
    }

    /** A notification the listener passes on. A summary waits for its children; a child takes its summary's place. */
    private void take(StatusBarNotification s, long under) {
        // read under a pairing that a forget has ended since (the forget runs on this thread, before this call): not passed on
        if (under != link.generation() || !Link.paired(ctx)) return;
        Notification n = s.getNotification();
        if (media(n)) return;
        if (summary(n)) {                       // its children may still be on the way
            held.put(s.getKey(), s);
            link.later(() -> {
                StatusBarNotification last = held.remove(s.getKey());
                if (last != null && under == link.generation()) keep(last, true);
            }, SUMMARY_WAIT_MS);
            return;
        }
        for (Iterator<Alert> i = alerts.values().iterator(); i.hasNext(); ) {   // a summary that got a child
            Alert a = i.next();
            if (a.summary && same(a.group, s.getGroupKey())) {
                i.remove();
                queued(Json.of("type", "gone", "n", a.n));
            }
        }
        keep(s, true);
    }

    /** Android took a notification away: its alert leaves, and an "open" that its own app has answered is seen. */
    private void gone(String key, int reason) {
        held.remove(key);
        Alert a = alerts.remove(key);
        if (a != null) queued(Json.of("type", "gone", "n", a.n));
        // taken away by its own app just after we opened it: the app has seen it opened
        if (opening != null && key.equals(opening.key) && (reason == NotificationListenerService.REASON_APP_CANCEL
                || reason == NotificationListenerService.REASON_APP_CANCEL_ALL)) opened(opening, true);
    }

    /** Notes the alert; when `tell`, sends it unless it is a repeat. */
    private void keep(StatusBarNotification s, boolean tell) {
        if (!Link.paired(ctx)) return;
        Notification n = s.getNotification();
        String group = s.getGroupKey();
        if (Rules.skipped(media(n), summary(n), summary(n) && hasChildren(group))) return;
        JSONObject body = read(s);
        String chat = body.optString("chat"), content = content(body);
        Set<String> incoming = strings(body.optJSONArray("_incoming"));
        boolean ongoing = body.optBoolean("ongoing"), mine = body.optBoolean("_mine");
        for (String local : new String[]{"_mine", "_incoming", "_stamp"}) body.remove(local);
        String stamp = stamp(s);                // no part of what makes an alert news
        if (stamp != null) try { body.put("icon", stamp); } catch (Exception ignored) { }
        String shown = content + '\u0000' + body.optBoolean("clear") + ongoing;
        Alert a = alerts.get(s.getKey());
        boolean repeat = a != null && Rules.repeat(ongoing, a.shown, shown);
        if (a == null) {
            if (alerts.size() >= MAX_ALERTS) {        // the oldest leaves, as if Android had taken it away
                Map.Entry<String, Alert> oldest = alerts.entrySet().iterator().next();
                alerts.remove(oldest.getKey());
                queued(Json.of("type", "gone", "n", oldest.getValue().n));
            }
            a = new Alert();
            a.n = ++numbers;
            a.ver = 1;
            a.own = mine && incoming.isEmpty();
            a.since = s.getPostTime();
            alerts.put(s.getKey(), a);
        } else if (!content.equals(a.content)) {
            a.ver++;
            a.since = s.getPostTime();
            // the user's own message is no news, unless something of another's came in with it
            a.own = mine && a.incoming.containsAll(incoming);
        }
        if (!a.versions.containsKey(a.ver)) {
            a.versions.put(a.ver, ongoing);
            while (a.versions.size() > 40) a.versions.remove(a.versions.keySet().iterator().next());
        }
        if (!incoming.isEmpty()) a.incoming = incoming;
        a.group = group;
        a.summary = summary(n);
        a.ongoing = ongoing;
        a.post = s.getPostTime();
        a.chat = chat;
        a.content = content;
        a.shown = shown;
        try { body.put("n", a.n).put("ver", a.ver).put("own", a.own).put("when", a.since / 1000); }
        catch (Exception ignored) { }
        try { body.put("k", kOf(ctx, s, content)); }
        catch (Exception e) { Log.w(Link.TAG, "an alert has no k"); }      // the computer refuses it like a broken line
        a.body = body;
        if (tell && !repeat) {
            JSONObject m = copy(body);
            try { m.put("type", "alert"); } catch (Exception ignored) { }
            queued(m);
        }
    }

    /** Everything on the phone now: each alert once, marked active, then "synced" with their numbers. */
    private void snapshot() {
        Listener l = Listener.bound();
        StatusBarNotification[] now;
        if (l == null) now = new StatusBarNotification[0];
        else {
            try { now = l.getActiveNotifications(); }
            catch (Exception e) { return; }
        }
        if (now == null) return;
        List<StatusBarNotification> ours = new ArrayList<>(), summaries = new ArrayList<>();
        Map<String, Alert> here = new LinkedHashMap<>();
        for (StatusBarNotification s : now) {
            if (!Rules.allowed(s.getPackageName(), ctx.getPackageName())) continue;       // before anything is read
            (summary(s.getNotification()) ? summaries : ours).add(s);
        }
        ours.addAll(summaries);                  // children first, so a summary knows it has them
        for (StatusBarNotification s : ours) {
            keep(s, false);
            Alert a = alerts.get(s.getKey());
            if (a != null && !(a.summary && hasChildren(a.group))) here.put(s.getKey(), a);
        }
        alerts.keySet().retainAll(here.keySet());
        JSONArray ids = new JSONArray();
        for (Alert a : alerts.values()) {
            JSONObject m = copy(a.body);
            try { m.put("type", "alert").put("active", true); } catch (Exception ignored) { }
            link.write(m);
            ids.put(a.n);
        }
        link.write(Json.of("type", "synced", "ids", ids));
    }

    /** Types and ranges of a clear or an open: a number is a whole number, an alert is one or more, a version zero or
     *  more, and the boot id and the chat are words when they are given. */
    private static boolean wellFormed(String verb, JSONObject m) {
        if (m.has("boot") && !(m.opt("boot") instanceof String)) return false;
        if (verb.equals("clear")) {
            if (m.opt("alerts") == null) return true;
            if (!(m.opt("alerts") instanceof JSONArray)) return false;
            JSONArray want = (JSONArray) m.opt("alerts");
            for (int i = 0; i < want.length(); i++) {
                if (!(want.opt(i) instanceof JSONArray) || ((JSONArray) want.opt(i)).length() != 2) return false;
                JSONArray w = (JSONArray) want.opt(i);
                if (!(w.opt(0) instanceof Integer) || (Integer) w.opt(0) < 1) return false;
                if (!(w.opt(1) instanceof Integer) || (Integer) w.opt(1) < 0) return false;
            }
            return true;
        }
        if (!(m.opt("alert") instanceof Integer) || (Integer) m.opt("alert") < 1) return false;
        if (m.has("ver") && (!(m.opt("ver") instanceof Integer) || (Integer) m.opt("ver") < 0)) return false;
        return !m.has("chat") || m.opt("chat") instanceof String;
    }

    /** Clear and open act only on what the computer was shown: each says which version that was. */
    private void change(String id, String verb, JSONObject m) throws Exception {
        if (!link.boot.equals(m.optString("boot"))) { link.no(id, "gone"); return; }      // numbers from before a restart
        if (verb.equals("clear")) clear(id, m);
        else open(id, m);
    }

    private void clear(String id, JSONObject m) {
        Listener l = Listener.bound();
        JSONArray want = m.optJSONArray("alerts");               // [number, version] each
        int done = 0;
        List<StatusBarNotification> other = new ArrayList<>();
        for (int i = 0; want != null && i < want.length(); i++) {
            JSONArray w = want.optJSONArray(i);
            String key = w == null ? null : keyOf(w.optInt(0));     // no alert has the number 0
            Alert a = key == null ? null : alerts.get(key);
            if (a == null || !a.body.optBoolean("clear")) continue;     // only alerts we forwarded ourselves
            stirred = false;
            checking = key;
            StatusBarNotification s = live(l, key);
            if (s == null) continue;
            if (!unchanged(a, s, w.optInt(1), false)) { other.add(s); continue; }
            StatusBarNotification last = live(l, key);           // and once more, as for an open
            if (last == null) continue;
            if (!unchanged(a, last, w.optInt(1), false) || stirred) { other.add(last); continue; }
            l.cancelNotification(key);
            done++;
        }
        for (StatusBarNotification s : other) keep(s, true);
        if (done == 0 && !other.isEmpty()) link.no(id, "changed");
        else link.write(Json.of("re", id, "ok", done > 0 || want != null && want.length() == 0, "cleared", done));
    }

    /** Opens the chat as a tap on the phone would. The answer comes later: Android says nothing to the sender. */
    private void open(String id, JSONObject m) throws PendingIntent.CanceledException {
        Listener l = Listener.bound();
        String key = keyOf(m.optInt("alert", -1));
        Alert a = key == null ? null : alerts.get(key);
        stirred = false;
        checking = key;                                 // from here on, word of any change to it is noted
        StatusBarNotification s = a == null ? null : live(l, key);
        if (s == null) { link.no(id, "gone"); return; }
        int ver = m.optInt("ver", 0);
        PendingIntent tap = s.getNotification().contentIntent;
        if (!unchanged(a, s, ver, true) || !a.chat.equals(m.optString("chat"))) { changed(id, s); return; }
        if (tap == null) { link.no(id, "no_open"); return; }
        StatusBarNotification again = live(l, key);
        if (again == null) { link.no(id, "gone"); return; }
        if (!unchanged(a, again, ver, true) || stirred) { changed(id, again); return; }
        if (opening != null) opened(opening, false);     // one at a time
        send(tap);
        Opening o = opening = new Opening(id, key);
        link.later(() -> opened(o, false), OPEN_WAIT_MS);
    }

    /** What the door answers: `error` (null when there is an alert to open), else the alert's own notification's
     *  `link` and the package that posted it. Default "gone". */
    static final class Give {
        volatile String error = "gone";
        volatile PendingIntent link;
        volatile String pkg;
    }

    /**
     * For the door, on another thread: the same checks as open, on the link's thread; the link and the package come
     * back instead of the intent being sent. Newer messages in the chat are fine. Nothing answered within a second is
     * "gone". Nothing here is logged.
     */
    static Give door(String boot, int number, int ver, String chat) {
        Alerts a = live;
        if (a == null || a.link == null) return new Give();
        Give answer = new Give();
        CountDownLatch done = new CountDownLatch(1);
        a.link.run(() -> {
            try { a.doorCheck(answer, boot, number, ver, chat); }
            finally { done.countDown(); }
        });
        try {
            if (done.await(1, TimeUnit.SECONDS)) return answer;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return new Give();
    }

    private void doorCheck(Give g, String boot, int number, int ver, String chat) {
        if (link == null || !link.boot.equals(boot)) return;
        Listener l = Listener.bound();
        String key = keyOf(number);
        Alert a = key == null ? null : alerts.get(key);
        stirred = false;
        checking = key;
        StatusBarNotification s = a == null ? null : live(l, key);
        if (s == null) return;
        if (!s.getUser().equals(android.os.Process.myUserHandle())) { g.error = "profile"; return; }
        PendingIntent tap = s.getNotification().contentIntent;
        if (!unchanged(a, s, ver, true) || !a.chat.equals(chat)) { g.error = "changed"; return; }
        if (tap == null) { g.error = "no_open"; return; }
        StatusBarNotification again = live(l, key);
        if (again == null) return;
        if (!unchanged(a, again, ver, true) || stirred) { g.error = "changed"; return; }
        g.link = tap;
        g.pkg = s.getPackageName();
        g.error = null;
    }

    /** Refuses, and then tells the computer what is there instead. */
    private void changed(String id, StatusBarNotification s) {
        link.no(id, "changed");
        keep(s, true);
    }

    /** "seen" only where the app of the alert itself took its notification away, with the screen on and unlocked.
     *  Behind a lock screen the chat may be open but is not to be seen: the computer says so. */
    private void opened(Opening o, boolean itsAppActed) {
        if (opening != o) return;
        opening = null;
        boolean locked = ctx.getSystemService(KeyguardManager.class).isKeyguardLocked();
        boolean seen = itsAppActed && !locked && ctx.getSystemService(PowerManager.class).isInteractive();
        Log.i(Link.TAG, seen ? "open: seen" : locked ? "open: locked" : "open: maybe");
        link.write(Json.of("re", o.id, "ok", true, "locked", locked, "seen", seen));
    }

    /** From Android 16 the sender of a blocked start is told of it; before that nobody is. */
    private void watchBlocked() {
        try {
            StrictMode.setVmPolicy(new StrictMode.VmPolicy.Builder().detectBlockedBackgroundActivityLaunch()
                    .penaltyListener(Runnable::run, v -> link.run(this::blocked)).build());
        } catch (Throwable t) { Log.w(Link.TAG, "blocked starts are not reported"); }
    }

    private void blocked() {
        Opening o = opening;
        if (o == null) return;
        opening = null;
        Log.i(Link.TAG, "open: blocked");
        link.no(o.id, "blocked");
    }

    /** Starts the chat as a tap would, with the start from the background that Android allows this app for one click.
     *  From Android 16 the mode is the one Android names for it; that the phone accepts it is a phone check. */
    private void send(PendingIntent p) throws PendingIntent.CanceledException {
        Bundle how = ActivityOptions.makeBasic()
                .setPendingIntentBackgroundActivityStartMode(Build.VERSION.SDK_INT >= 36
                        ? ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOW_ALWAYS
                        : ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();
        p.send(ctx, 0, null, null, null, null, how);
    }

    /** For clear and open: the version the computer showed is the one here, and nothing has happened to it. One
     *  that redraws by the second is sent once, so `redrawn` lets an older version of it stand, for opening only. */
    private boolean unchanged(Alert a, StatusBarNotification s, int ver, boolean redrawn) {
        JSONObject now = read(s);
        if (!a.chat.equals(now.optString("chat"))) return false;
        if (redrawn && Boolean.TRUE.equals(a.versions.get(ver)) && a.ongoing && now.optBoolean("ongoing")) return true;
        if (ver != a.ver) return false;
        return s.getPostTime() == a.post && a.content.equals(content(now));
    }

    /** The notification as it is now, or null. */
    private StatusBarNotification live(Listener l, String key) {
        if (l == null) return null;
        StatusBarNotification[] found = l.getActiveNotifications(new String[]{key});
        if (found == null || found.length == 0 || !Rules.allowed(found[0].getPackageName(), ctx.getPackageName())) return null;
        return found[0];
    }

    private String keyOf(int number) {
        for (Map.Entry<String, Alert> e : alerts.entrySet()) if (e.getValue().n == number) return e.getKey();
        return null;
    }

    // ---------- what an alert says

    /** The only place where an alert's content is read. Names beginning with "_" stay on the phone. */
    private JSONObject read(StatusBarNotification s) {
        Notification n = s.getNotification();
        Bundle e = n.extras;
        CharSequence title = e.getCharSequence(Notification.EXTRA_TITLE);
        CharSequence text = e.getCharSequence(Notification.EXTRA_BIG_TEXT);
        if (text == null) text = e.getCharSequence(Notification.EXTRA_TEXT);
        CharSequence[] lines = e.getCharSequenceArray(Notification.EXTRA_TEXT_LINES);
        if (lines != null && lines.length > 0) {
            StringBuilder b = new StringBuilder();
            for (CharSequence l : lines) if (l != null) b.append(b.length() > 0 ? "\n" : "").append(l);
            text = b;
        }
        CharSequence room = e.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE);
        if (room != null && room.toString().trim().isEmpty()) room = null;
        boolean messaging = false;
        CharSequence person = null;                          // who last wrote to the user
        String personKey = null, stamp = "";
        JSONArray incoming = new JSONArray();                // every message there that somebody else wrote
        boolean mine = false;
        android.os.Parcelable[] raw = e.getParcelableArray(Notification.EXTRA_MESSAGES, android.os.Parcelable.class);
        if (raw != null && raw.length > 0) {                  // a conversation: the latest message and its sender
            List<Notification.MessagingStyle.Message> all = Notification.MessagingStyle.Message.getMessagesFromBundleArray(raw);
            if (!all.isEmpty()) {
                messaging = true;
                Person self = e.getParcelable(Notification.EXTRA_MESSAGING_PERSON, Person.class);
                Notification.MessagingStyle.Message last = all.get(all.size() - 1);
                mine = isOwner(last.getSenderPerson(), self);
                CharSequence who = mine ? null : last.getSenderPerson().getName();
                text = last.getText();
                if (mine) text = ctx.getString(R.string.you_wrote, text);
                else if (room != null && who != null) text = ctx.getString(R.string.from_person, who, text);
                if (room != null) title = room;
                else if (who != null) title = who;
                stamp = last.getTimestamp() > 0 ? String.valueOf(last.getTimestamp()) : "#" + all.size();
                for (Notification.MessagingStyle.Message m : all) {
                    Person from = m.getSenderPerson();
                    if (isOwner(from, self)) continue;
                    person = from.getName() == null || from.getName().toString().trim().isEmpty() ? null : from.getName();
                    personKey = from.getKey() != null ? from.getKey() : from.getUri();
                    if (incoming.length() < MAX_INCOMING)
                        incoming.put(person + "\u0000" + personKey + "\u0000" + Json.cut(m.getText(), 2000) + "\u0000" + m.getTimestamp());
                }
                if (room == null && person != null) title = person;
            }
        } else if (Notification.CATEGORY_MESSAGE.equals(n.category) && (n.flags & Notification.FLAG_ONLY_ALERT_ONCE) == 0) {
            stamp = String.valueOf(n.when);                   // the same words again are another message
        }
        String app = label(s), shownTitle = Json.cut(title, 300), shownText = Json.cut(text, 2000);
        UserHandle user = s.getUser();                       // a work profile's app, or a cloned one, is another app
        String profile = user.equals(android.os.Process.myUserHandle()) ? "" : String.valueOf(user.hashCode());
        LocusId locus = n.getLocusId();
        String id = n.getShortcutId() != null ? n.getShortcutId() : locus != null ? locus.getId() : null;
        boolean group = e.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION);
        String conversation = messaging && room != null ? room.toString() : null;
        String who = person == null ? null : person.toString();
        String chat = Rules.chat(s.getPackageName(), profile, id, group, conversation, who, personKey, shownTitle, app,
                shownText);
        boolean callStyle = e.getString(Notification.EXTRA_TEMPLATE, "").endsWith("$CallStyle");
        String category = Rules.category(n.category, callStyle, s.getPackageName(), dialer());
        return Json.of("pkg", s.getPackageName(), "app", profile.isEmpty() ? app : ctx.getString(R.string.other_profile, app),
                "title", shownTitle, "text", shownText, "when", s.getPostTime() / 1000, "posted_ms", s.getPostTime(),
                "ongoing", (n.flags & (Notification.FLAG_ONGOING_EVENT | Notification.FLAG_FOREGROUND_SERVICE)) != 0,
                "category", category == null ? JSONObject.NULL : category,
                "reply", false, "clear", s.isClearable(), "open", n.contentIntent != null,
                "chat", chat, "_mine", mine, "_incoming", incoming, "_stamp", stamp);
    }

    /** Messaging style gives no sender, or the user's own name card, for what the user wrote. */
    private static boolean isOwner(Person from, Person self) {
        if (from == null) return true;
        if (self == null) return false;
        if ((from.getKey() != null && from.getKey().equals(self.getKey()))
                || (from.getUri() != null && from.getUri().equals(self.getUri()))) return true;
        // the user's name card with neither: then the name is all there is
        return from.getKey() == null && from.getUri() == null && self.getKey() == null && self.getUri() == null
                && from.getName() != null && from.getName().toString().contentEquals(String.valueOf(self.getName()));
    }

    private String dialer() {
        try { return ctx.getSystemService(TelecomManager.class).getDefaultDialerPackage(); }
        catch (Exception e) { return null; }
    }

    private String label(StatusBarNotification s) {
        String known = labels.get(s.getPackageName());
        if (known != null) return known;
        String name = s.getPackageName();
        try {
            ApplicationInfo a = s.getNotification().extras.getParcelable("android.appInfo", ApplicationInfo.class);
            if (a != null) name = Json.cut(ctx.getPackageManager().getApplicationLabel(a), 120);
        } catch (Exception ignored) { }
        labels.put(s.getPackageName(), name);
        return name;
    }

    /** The system puts the app's own record into every notification, so no permission to see apps is needed. */
    private String stamp(StatusBarNotification s) {
        try {
            ApplicationInfo a = s.getNotification().extras.getParcelable("android.appInfo", ApplicationInfo.class);
            if (a == null || a.icon == 0 || a.publicSourceDir == null) return null;
            Icon known = icons.get(s.getPackageName());
            if (known == null || !a.publicSourceDir.equals(known.app.publicSourceDir) || a.icon != known.app.icon) {
                File apk = new File(a.publicSourceDir);         // an update moves or rewrites it
                byte[] mark = MessageDigest.getInstance("SHA-256").digest((a.publicSourceDir + ' ' + apk.lastModified()
                        + ' ' + apk.length() + ' ' + a.icon).getBytes(StandardCharsets.UTF_8));
                known = new Icon(a, Json.hex(Arrays.copyOf(mark, 8)));
                icons.put(s.getPackageName(), known);
            }
            return known.stamp;
        } catch (Exception e) {
            return null;
        }
    }

    /** The launcher icon as a 96 x 96 PNG in base 64, or null. Drawn only when the computer asks. */
    private String picture(ApplicationInfo a) {
        try {
            Drawable d = ctx.getPackageManager().getResourcesForApplication(a).getDrawable(a.icon, null);
            Bitmap b = Bitmap.createBitmap(ICON, ICON, Bitmap.Config.ARGB_8888);
            d.setBounds(0, 0, ICON, ICON);
            d.draw(new Canvas(b));
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            boolean done = b.compress(Bitmap.CompressFormat.PNG, 100, o);
            b.recycle();
            return done && o.size() <= ICON_MAX ? Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP) : null;
        } catch (Throwable e) {                 // whatever another app's picture does, the link goes on
            return null;
        }
    }

    /** Whether the phone may read the login codes: without it, Android hides them from the app. Null when this Android
     *  does not know the right (an error: the name is unknown, or the phone is before 15), so nothing is said of it. */
    private Boolean codesReadable() {
        try {
            return ctx.getSystemService(AppOpsManager.class).unsafeCheckOpNoThrow("android:receive_sensitive_notifications",
                    android.os.Process.myUid(), ctx.getPackageName()) == AppOpsManager.MODE_ALLOWED;
        } catch (RuntimeException e) {
            return null;
        }
    }

    /** Whether the user allows this app to read notifications. Without that Android binds the listener to nothing. */
    private boolean granted() {
        return ctx.getSystemService(NotificationManager.class)
                .isNotificationListenerAccessGranted(new ComponentName(ctx, Listener.class));
    }

    private boolean hasChildren(String group) {
        for (Alert a : alerts.values()) if (!a.summary && same(a.group, group)) return true;
        return false;
    }

    /** Two group keys are the same group; a notification with no group key is in no group. */
    private static boolean same(String group, String other) {
        return group != null && group.equals(other);
    }

    private static boolean media(Notification n) {
        Bundle e = n.extras;
        String template = e.getString(Notification.EXTRA_TEMPLATE, "");
        return Notification.CATEGORY_TRANSPORT.equals(n.category) || e.containsKey(Notification.EXTRA_MEDIA_SESSION)
                || template.contains("MediaStyle") || template.contains("MediaCustomViewStyle");
    }

    private static boolean summary(Notification n) { return (n.flags & Notification.FLAG_GROUP_SUMMARY) != 0; }

    private static String content(JSONObject body) {
        return body.optString("title") + '\u0000' + body.optString("text") + '\u0000' + body.optString("_stamp");
    }

    private static Set<String> strings(JSONArray a) {
        Set<String> out = new HashSet<>();
        for (int i = 0; a != null && i < a.length(); i++) out.add(a.optString(i));
        return out;
    }

    private static JSONObject copy(JSONObject from) {
        JSONObject o = new JSONObject();
        try { for (Iterator<String> k = from.keys(); k.hasNext(); ) { String key = k.next(); o.put(key, from.get(key)); } }
        catch (Exception ignored) { }
        return o;
    }

    /** One alert: its number, its version, and what the computer was last given of it. */
    private static final class Alert {
        int n, ver;
        long post, since;               // since: the post that brought this version; a re-post without news keeps it
        String group, shown;            // shown: what the user sees, to tell a real update from a repeat
        String content, chat;           // content: what a new version is; chat: see Rules.chat
        Set<String> incoming = new HashSet<>();
        boolean summary, ongoing, own;
        final LinkedHashMap<Integer, Boolean> versions = new LinkedHashMap<>();    // version -> ongoing when it came
        JSONObject body;
    }

    /** An app's icon: where it is drawn from, and a mark that changes with every version of the app. */
    private static final class Icon {
        final ApplicationInfo app;
        final String stamp;
        Icon(ApplicationInfo app, String stamp) {
            this.app = app;
            this.stamp = stamp;
        }
    }

    /** An "open" whose answer is not yet known. */
    private static final class Opening {
        final String id, key;
        Opening(String id, String key) {
            this.id = id;
            this.key = key;
        }
    }
}
