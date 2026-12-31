// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ActivityManager;
import android.app.ActivityOptions;
import android.app.ContentProviderHolder;
import android.app.IActivityManager;
import android.app.IActivityTaskManager;
import android.app.PendingIntent;
import android.app.trust.ITrustManager;
import android.content.AttributionSource;
import android.content.ComponentName;
import android.content.IContentProvider;
import android.media.IAudioService;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.AudioPlaybackConfiguration;
import android.os.*;
import com.android.internal.telecom.ITelecomService;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.*;

/**
 * Apps.Phone on the phone, for a program run as the shell user. The link is another app's: it is fetched through
 * the alerts app's door and sent without reading it but whether it opens a screen.
 */
final class AppsDevice implements Apps.Phone {
    private static final String PKG = "com.android.shell", DOOR = "io.github.harbor_initiative.pocketside.door";

    private final ITrustManager trust = ITrustManager.Stub.asInterface(ServiceManager.getService("trust"));
    private final IPowerManager power = IPowerManager.Stub.asInterface(ServiceManager.getService("power"));
    private final ITelecomService telecom = ITelecomService.Stub.asInterface(ServiceManager.getService("telecom"));
    private final IAudioService audio = IAudioService.Stub.asInterface(ServiceManager.getService("audio"));
    private final IActivityManager am = IActivityManager.Stub.asInterface(ServiceManager.getService("activity"));
    private final IActivityTaskManager atm =
            IActivityTaskManager.Stub.asInterface(ServiceManager.getService("activity_task"));

    /** Throws on a phone where something is missing: then there is no `apps` in `can`. */
    AppsDevice() throws Exception {
        // what is used only later must be there now
        IPowerManager.class.getMethod("wakeUp", long.class, int.class, String.class, String.class);
        IActivityManager.class.getMethod("getContentProviderExternal", String.class, int.class, IBinder.class, String.class);
        IContentProvider.class.getMethod("call", AttributionSource.class, String.class, String.class, String.class,
                Bundle.class);
        method(IActivityManager.class, "sendIntentSender", 9);
        method(IActivityManager.class, "removeContentProviderExternal", 2);
        PendingIntent.class.getMethod("getTarget");
        PendingIntent.class.getMethod("getWhitelistToken");
        ActivityOptions.class.getMethod("setLaunchDisplayId", int.class);
        ActivityOptions.class.getMethod("setPendingIntentBackgroundActivityStartMode", int.class);
        field(PowerManager.class, null, "GO_TO_SLEEP_REASON_POWER_BUTTON");
        field(PowerManager.class, null, "WAKE_REASON_APPLICATION");
        awake(); locked(); ringing(); buttonSlept(); tasks();
    }

    /** A hidden public method with no arguments. */
    private static Object call(Class<?> owner, Object target, String name) {
        try { return owner.getMethod(name).invoke(target); }
        catch (ReflectiveOperationException e) {
            throw new IllegalStateException(owner.getName() + "." + name + " could not be used", e);
        }
    }

    /** A hidden public field. */
    private static Object field(Class<?> owner, Object target, String name) {
        try { return owner.getField(name).get(target); }
        catch (ReflectiveOperationException e) {
            throw new IllegalStateException(owner.getName() + "." + name + " could not be used", e);
        }
    }

    /** A public method of this name with this many parameters, for the calls the public SDK does not publish. */
    private static Method method(Class<?> owner, String name, int count) throws NoSuchMethodException {
        for (Method m : owner.getMethods())
            if (m.getName().equals(name) && m.getParameterCount() == count) return m;
        throw new NoSuchMethodException(owner.getName() + "." + name);
    }

    public boolean awake() throws RemoteException { return (Boolean) call(IPowerManager.class, power, "isInteractive"); }
    public boolean locked() throws RemoteException { return trust.isDeviceLocked(0, 0); }
    /** Whatever wants its user now, who must see the phone's screen. Calls of apps that do not tell the phone's own call
     *  service show in the sound's mode or by their ringtone, alarms by the kind of sound that plays. */
    public boolean ringing() throws RemoteException {
        if (telecom.isRinging(PKG) || audio.getMode() == AudioManager.MODE_RINGTONE) return true;
        for (AudioPlaybackConfiguration c : audio.getActivePlaybackConfigurations()) {
            int what = c.getAudioAttributes().getUsage();
            boolean active = (Boolean) call(AudioPlaybackConfiguration.class, c, "isActive");
            if (active && (what == AudioAttributes.USAGE_ALARM || what == AudioAttributes.USAGE_NOTIFICATION_RINGTONE))
                return true;
        }
        return false;
    }

    public boolean buttonSlept() throws RemoteException {
        int button = (Integer) field(PowerManager.class, null, "GO_TO_SLEEP_REASON_POWER_BUTTON");
        int last = (Integer) call(IPowerManager.class, power, "getLastSleepReason");
        return last == button;
    }

    public void wake() throws RemoteException {
        int reason = (Integer) field(PowerManager.class, null, "WAKE_REASON_APPLICATION");
        try {
            method(IPowerManager.class, "wakeUp", 4).invoke(power,
                    SystemClock.uptimeMillis(), reason, "pocketside", PKG);
        } catch (InvocationTargetException e) {
            Throwable c = e.getCause();
            if (c instanceof RemoteException) throw (RemoteException) c;
            throw new IllegalStateException(c);
        } catch (IllegalAccessException | NoSuchMethodException e) {
            throw new IllegalStateException(e);
        }
    }

    public List<Apps.Task> tasks() throws RemoteException {
        List<Apps.Task> out = new ArrayList<>();
        // -1: every display. No extras: they are the apps' own.
        for (ActivityManager.RunningTaskInfo t : atm.getTasks(100, false, false, -1)) {
            int display = (Integer) field(ActivityManager.RunningTaskInfo.class, t, "displayId");
            out.add(new Apps.Task(t.taskId, display, name(t.baseActivity), name(t.topActivity)));
        }
        return out;
    }

    private static String name(ComponentName c) { return c == null ? "" : c.getPackageName(); }

    public Apps.Door door(String alert, String seen, String request) throws Exception {
        Binder token = new Binder();
        ContentProviderHolder h = am.getContentProviderExternal(DOOR, 0, token, "pocketside");
        if (h == null || h.provider == null) return new Apps.Door("failed", null);
        try {
            Bundle ask = new Bundle();
            ask.putString("alert", alert);
            ask.putString("seen", seen);
            ask.putString("request", request);
            AttributionSource me = new AttributionSource.Builder(android.os.Process.myUid()).setPackageName(PKG).build();
            Bundle answer = h.provider.call(me, DOOR, "link", null, ask);
            if (answer == null) return new Apps.Door("failed", null);
            String error = answer.getString("error");
            if (error != null) return new Apps.Door(error, null);
            PendingIntent link = answer.getParcelable("link", PendingIntent.class);
            // a broadcast or a service would get our right to start things, and no display would hold it
            return link != null && link.isActivity() ? new Apps.Door(null, link) : new Apps.Door("failed", null);
        } finally {
            try { method(IActivityManager.class, "removeContentProviderExternal", 2).invoke(am, DOOR, token); }
            catch (Exception ignored) { }
        }
    }

    public void send(Object link, int display) throws Exception {
        ActivityOptions o = ActivityOptions.makeBasic();
        o.setLaunchDisplayId(display);
        // the one mode that lets a program without a screen of its own start this
        o.setPendingIntentBackgroundActivityStartMode(ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOW_ALWAYS);
        // What PendingIntent.send does. Its own way asks for the caller's app thread, and a plain program has none.
        PendingIntent p = (PendingIntent) link;
        Object said;
        try {
            said = method(IActivityManager.class, "sendIntentSender", 9).invoke(am, null,
                    call(PendingIntent.class, p, "getTarget"), call(PendingIntent.class, p, "getWhitelistToken"),
                    0, null, null, null, null, o.toBundle());
        } catch (InvocationTargetException e) {
            Throwable c = e.getCause();
            if (c instanceof Exception) throw (Exception) c;
            throw new IllegalStateException(c);
        }
        if ((Integer) said < 0) throw new IllegalStateException();      // withdrawn meanwhile, or not to be started
    }
}
