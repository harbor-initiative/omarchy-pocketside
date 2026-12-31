// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ActivityThread;
import android.app.appfunctions.*;
import android.app.appsearch.GenericDocument;
import android.content.*;
import android.os.*;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/**
 * Quick add: one action in one of the phone's own apps, then this program ends.
 *   app_process / Adds          one JSON line on the input, one JSON line back
 *     {"do":"check"}                                    can the apps be reached at all?
 *     {"do":"add","order":{...}}                        the order as documented (the bridge has checked it)
 *     {"do":"delete","kind":"timer","id":"..."}         takes back what an "add" made
 *   {"ok":true} or {"ok":true,"id":"..."}, else {"error":"exists"|"locked"|"missing"|"gone"|"failed"|"unsure"};
 *   "unsure": the app got it and did not answer, so it may have been made.
 *
 * Not part of the bridge's process: the trick that makes the apps listen (a system context made by hand) can
 * harm nothing else, and nothing of it stays in memory. Eight fixed functions and no others. No word of an order
 * goes into a log, an argument or a message.
 */
public class Adds {
    static final int ANSWER_MS = 6000;          // under the bridge's 7 s, so that it hears "unsure" from us
    static final int ALIVE_MS = 10_000;         // the longest this program lives, whoever has gone meanwhile
    static final int ID_MAX = 200;
    static final String RETURNED = "androidAppfunctionsReturnValue";

    static final class App {
        final String pkg, make, param, remove, ids;
        App(String pkg, String functions, String make, String param, String remove, String ids) {
            this.pkg = pkg; this.make = functions + make; this.param = param; this.ids = ids;
            this.remove = remove == null ? null : functions + remove;
        }
    }

    static final String CLOCK = "com.sec.android.app.clockpackage", REMINDER = "com.samsung.android.app.reminder",
            NOTES = "com.samsung.android.app.notes", CALENDAR = "com.samsung.android.calendar";
    static final Map<String, App> APPS = new HashMap<>();
    static {
        APPS.put("timer", new App(CLOCK, CLOCK + ".crossappactions#TimerCrossAppFunctions_",
                "createTimer", "createTimerParams", "deleteTimers", "timerIds"));
        APPS.put("alarm", new App(CLOCK, CLOCK + ".crossappactions#AlarmCrossAppActions_",
                "createAlarm", "createAlarmParams", "deleteAlarms", "alarmIds"));
        APPS.put("reminder", new App(REMINDER, REMINDER + ".data.crossappactions#TaskFunctions_",
                "createTask", "createTaskParams", "deleteTasks", "taskIds"));
        APPS.put("event", new App(CALENDAR, "com.samsung.android.app.calendar.crossapp#CrossAppEvent_",
                "createEvent", "createEventParams", null, null));
        APPS.put("note", new App(NOTES, "com.samsung.android.support.senl.nt.app.main.appfunction#NoteFunctions_",
                "createNote", "createNoteParams", null, null));
    }

    /** The one door to the apps. The tests put their own in its place. */
    interface Link { GenericDocument run(String pkg, String function, GenericDocument params) throws Exception; }
    static Link apps;

    public static void main(String[] a) {
        Thread end = new Thread(() -> { SystemClock.sleep(ALIVE_MS); System.exit(1); });
        end.setDaemon(true);
        end.start();
        if (apps != null) serve();
        try { apps = phone(); }
        catch (Throwable e) { say(no("failed")); System.exit(0); }
        new Thread(Adds::serve).start();
        Looper.loop();
    }

    // ---------- one action

    static void serve() {
        JSONObject answer;
        String kind = "";
        boolean undoing = false;
        try {
            JSONObject m = new JSONObject(line(System.in));
            String what = m.getString("do");
            if (what.equals("check")) answer = yes(null);
            else if (what.equals("add")) {
                JSONObject order = m.getJSONObject("order");
                kind = order.getString("kind");
                answer = add(APPS.get(kind), kind, order);
            } else if (what.equals("delete")) {
                undoing = true;
                kind = m.getString("kind");
                answer = delete(APPS.get(kind), m.getString("id"));
            } else answer = no("failed");
        } catch (AppFunctionException e) {
            answer = no(why(kind, undoing, e.getErrorCode(), e.getErrorMessage()));
        } catch (TimeoutException e) {
            answer = no("unsure");
        } catch (Throwable e) {                 // never its message: it may repeat what was typed
            answer = no("failed");
        }
        say(answer);
        System.exit(0);
    }

    /** What the app's error means. 3000 is any app's own trouble; to a delete they all say it while the phone is locked. */
    static String why(String kind, boolean undoing, int code, String message) {
        if (code == 3000 && undoing || message != null && message.contains("while the device is locked")) return "locked";
        if (code == 1002 || code == 1003) return "missing";            // switched off, or no such function or app
        if (code == 1500) return "gone";                               // nothing by that id
        if (code >= 2000 && code < 3000 && !undoing) return "unsure";  // the system's: the app may have it already
        if (code == 1502 && (kind.equals("alarm") || kind.equals("timer"))) return "exists";
        return "failed";
    }

    static JSONObject add(App app, String kind, JSONObject order) throws Exception {
        GenericDocument.Builder<?> p = part();
        String title = order.getString("title");
        switch (kind) {
            case "timer":
                p.setPropertyString("label", title);
                p.setPropertyLong("originalDurationMillis", order.getLong("seconds") * 1000);
                break;
            case "alarm": {
                JSONObject at = order.getJSONObject("start");         // the app takes the time alone: the next one
                p.setPropertyString("label", title);
                p.setPropertyDocument("time", clock(at.getInt("hour"), at.getInt("minute")));
                break;
            }
            case "reminder": {
                p.setPropertyString("title", title);
                if (!order.isNull("start")) {
                    boolean whole = order.getBoolean("allDay");
                    p.setPropertyDocument("dateTime", when(order.getJSONObject("start"), whole));
                    if (whole) p.setPropertyBoolean("allDay", true);
                }
                break;
            }
            case "event": {
                boolean whole = order.getBoolean("allDay");
                p.setPropertyString("title", title);
                p.setPropertyDocument("startDate", when(order.getJSONObject("start"), whole));
                p.setPropertyDocument("endDate", whole ? after(order.getJSONObject("end")) : when(order.getJSONObject("end"), false));
                if (whole) p.setPropertyBoolean("allDay", true);
                break;
            }
            case "note":
                p.setPropertyString("title", title);
                p.setPropertyString("content", order.getString("text"));
                break;
            default:
                return no("failed");
        }
        GenericDocument.Builder<?> params = outer();
        params.setPropertyDocument(app.param, p.build());
        GenericDocument out = apps.run(app.pkg, app.make, params.build());
        // made. An id counts only when there is exactly one: without it the thing stays, there is just no undo
        GenericDocument[] made = out == null ? null : out.getPropertyDocumentArray(RETURNED);
        // An event or a note has none on purpose: deleted within seconds, the calendar's sync or the notes app writes it
        // again after having said "deleted"
        String id = app.remove != null && made != null && made.length == 1 ? made[0].getId() : "";
        return yes(id.isEmpty() || id.length() > 2 * ID_MAX ? null : id);
    }

    /** Calendars count whole days up to the midnight after the last one; the order names the last day itself. */
    static GenericDocument after(JSONObject last) throws JSONException {
        java.time.LocalDate d = java.time.LocalDate.of(last.getInt("year"), last.getInt("month"), last.getInt("day")).plusDays(1);
        return when(Bridge.obj("year", d.getYear(), "month", d.getMonthValue(), "day", d.getDayOfMonth()), true);
    }

    static JSONObject delete(App app, String id) throws Exception {
        if (app.remove == null) return no("gone");
        GenericDocument.Builder<?> params = outer();
        params.setPropertyString(app.ids, id);
        GenericDocument out = apps.run(app.pkg, app.remove, params.build());
        String[] gone = out == null ? null : out.getPropertyStringArray(RETURNED);
        return gone != null && Arrays.asList(gone).contains(id) ? yes(null) : no("gone");
    }

    // ---------- the documents, shaped as documented

    static GenericDocument.Builder<?> outer() { return new GenericDocument.Builder<>("", "p", "p"); }
    static GenericDocument.Builder<?> part() { return new GenericDocument.Builder<>("", UUID.randomUUID().toString(), "x"); }

    static GenericDocument clock(int hours, int minutes) {
        GenericDocument.Builder<?> b = part();
        b.setPropertyLong("hours", hours);
        b.setPropertyLong("minutes", minutes);
        b.setPropertyLong("seconds", 0);
        b.setPropertyLong("nanos", 0);
        return b.build();
    }

    /** The wall time in the phone's own zone. A whole day is midnight: the apps refuse a date without a time of day,
     *  "allDay" beside it says the rest. */
    static GenericDocument when(JSONObject at, boolean whole) throws JSONException {
        GenericDocument.Builder<?> date = part();
        date.setPropertyLong("year", at.getInt("year"));
        date.setPropertyLong("month", at.getInt("month"));
        date.setPropertyLong("day", at.getInt("day"));
        GenericDocument.Builder<?> b = part();
        b.setPropertyString("timeZone", Status.zone());
        b.setPropertyDocument("date", date.build());
        b.setPropertyDocument("timeOfDay", whole ? clock(0, 0) : clock(at.getInt("hour"), at.getInt("minute")));
        return b.build();
    }

    // ---------- in and out

    static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int x; (x = in.read()) >= 0 && x != '\n' && b.size() < 65536; ) b.write(x);
        return b.toString("UTF-8");
    }

    static JSONObject yes(String id) {
        return id == null ? Bridge.obj("ok", true) : Bridge.obj("ok", true, "id", id);
    }

    static JSONObject no(String why) { return Bridge.obj("error", why); }

    static void say(JSONObject o) {
        byte[] b = (o + "\n").getBytes(StandardCharsets.UTF_8);
        System.out.write(b, 0, b.length);
        System.out.flush();
    }

    // ---------- the phone

    static final class Shell extends ContextWrapper {
        Shell(Context base) { super(base); }
        public String getPackageName() { return "com.android.shell"; }
        public String getOpPackageName() { return "com.android.shell"; }
        public AttributionSource getAttributionSource() {
            return new AttributionSource.Builder(2000).setPackageName("com.android.shell").build();
        }
        public Context getApplicationContext() { return this; }
    }

    static Context system() throws Throwable {
        Class<?> k = ActivityThread.class;
        try {
            Method m = k.getDeclaredMethod("initializeMainlineModules");
            m.setAccessible(true);
            m.invoke(null);
        } catch (NoSuchMethodException ignored) { }
        Constructor<?> n = k.getDeclaredConstructor();
        n.setAccessible(true);
        Object thread = n.newInstance();
        Field f = k.getDeclaredField("sCurrentActivityThread");
        f.setAccessible(true);
        f.set(null, thread);
        f = k.getDeclaredField("mSystemThread");
        f.setAccessible(true);
        f.setBoolean(thread, true);
        Constructor<?> cc = Class.forName("android.app.ConfigurationController")
                .getDeclaredConstructor(Class.forName("android.app.ActivityThreadInternal"));
        cc.setAccessible(true);
        f = k.getDeclaredField("mConfigurationController");
        f.setAccessible(true);
        f.set(thread, cc.newInstance(thread));
        return ((ActivityThread) thread).getSystemContext();
    }

    static Link phone() throws Throwable {
        Looper.prepareMainLooper();
        Context context = new Shell(system());
        Object binder = Class.forName("android.os.ServiceManager").getMethod("getService", String.class)
                .invoke(null, "app_function");
        if (binder == null) throw new IllegalStateException("no app functions");
        Object service = Class.forName("android.app.appfunctions.IAppFunctionManager$Stub")
                .getMethod("asInterface", IBinder.class).invoke(null, binder);
        AppFunctionManager manager = null;
        for (Constructor<?> k : AppFunctionManager.class.getDeclaredConstructors()) {
            Class<?>[] p = k.getParameterTypes();
            if (p.length != 2) continue;
            k.setAccessible(true);
            manager = (AppFunctionManager) k.newInstance(
                    p[0] == Context.class ? new Object[]{context, service} : new Object[]{service, context});
        }
        if (manager == null) throw new IllegalStateException("no manager");
        final AppFunctionManager am = manager;
        return (pkg, function, params) -> {
            BlockingQueue<Object> q = new ArrayBlockingQueue<>(1);
            am.executeAppFunction(new ExecuteAppFunctionRequest.Builder(pkg, function).setParameters(params).build(),
                    Runnable::run, new CancellationSignal(),
                    new OutcomeReceiver<ExecuteAppFunctionResponse, AppFunctionException>() {
                        public void onResult(ExecuteAppFunctionResponse r) { q.add(r.getResultDocument()); }
                        public void onError(AppFunctionException e) { q.add(e); }
                    });
            Object r = q.poll(ANSWER_MS, TimeUnit.MILLISECONDS);
            if (r == null) throw new TimeoutException();
            if (r instanceof Exception) throw (Exception) r;
            return (GenericDocument) r;
        };
    }
}
