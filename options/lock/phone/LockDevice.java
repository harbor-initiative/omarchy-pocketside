// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.trust.ITrustManager;
import android.hardware.input.InputManagerGlobal;
import android.media.IAudioService;
import android.os.*;
import android.util.Pair;
import android.view.*;
import android.window.WindowInfosListener;
import com.android.internal.policy.*;
import com.android.internal.telecom.ITelecomService;
import java.io.*;
import java.lang.reflect.Method;
import java.util.function.Consumer;

/**
 * Lock.Phone on the phone, for a program run as the shell user. Finding the PIN page and typing into it are done
 * as in the proof with the user; the one call that asks Android for the PIN page checks locked && secure itself and
 * does nothing on a swipe-only lock.
 */
final class LockDevice implements Lock.Phone {
    private static final String PKG = "com.android.shell";
    private static final int WAKE_REASON_APPLICATION = 2;     // PowerManager.WAKE_REASON_APPLICATION, hidden from the SDK

    private final ITrustManager trust = ITrustManager.Stub.asInterface(ServiceManager.getService("trust"));
    private final IWindowManager wm = IWindowManager.Stub.asInterface(ServiceManager.getService("window"));
    private final IPowerManager power = IPowerManager.Stub.asInterface(ServiceManager.getService("power"));
    private final ITelecomService telecom = ITelecomService.Stub.asInterface(ServiceManager.getService("telecom"));
    private final IAudioService audio = IAudioService.Stub.asInterface(ServiceManager.getService("audio"));
    private final KeyCharacterMap map = KeyCharacterMap.load(KeyCharacterMap.VIRTUAL_KEYBOARD);
    private final int system;                       // the uid of the system's screens
    private volatile boolean page, other;
    private boolean heard;                          // the windows have told of a change since we registered
    private WindowInfosListener windows;            // held, so that it lives

    LockDevice() throws Exception {
        system = android.app.ActivityThread.getPackageManager().getPackageUid("com.android.systemui", 0, 0);
        // what is used only later must be there now, or the phone says it cannot do this at all
        InputManagerGlobal.class.getMethod("injectInputEvent", InputEvent.class, int.class, int.class);
        IPowerManager.class.getMethod("wakeUp", long.class, int.class, String.class, String.class);
        IWindowManager.class.getMethod("dismissKeyguard", IKeyguardDismissCallback.class, CharSequence.class);
    }

    private static Method powerCall(String name, Class<?>... types) throws NoSuchMethodException {
        return IPowerManager.class.getMethod(name, types);
    }

    public boolean locked() throws Exception { return trust.isDeviceLocked(0, 0); }
    public boolean secure() throws Exception { return trust.isDeviceSecure(0, 0); }
    public boolean swipe() throws Exception { return wm.isKeyguardLocked(); }
    public boolean awake() throws Exception { return (Boolean) powerCall("isInteractive").invoke(power); }
    public boolean page() { return page; }
    public boolean other() { return other; }

    public boolean inCall() throws Exception {
        // the sound's mode also knows of the calls of apps that do not tell the phone's own call service
        return audio.getMode() != 0 || telecom.isInCall(PKG, null) || telecom.isRinging(PKG);
    }

    public boolean simLocked() {
        // the SIM's PIN page passes for the phone's, and a few wrong tries there lock the SIM: nothing is typed then
        String s = SystemProperties.get("gsm.sim.state", "");
        return s.contains("PIN_REQUIRED") || s.contains("PUK_REQUIRED") || s.contains("NETWORK_LOCKED");
    }

    public void watch(Consumer<Boolean> changed) throws Exception {
        wm.addKeyguardLockedStateListener(new IKeyguardLockedStateListener.Stub() {
            public void onKeyguardLockedStateChanged(boolean up) { changed.accept(false); }
        });
        ITrustManager.class.getMethod("registerDeviceLockedStateListener", IDeviceLockedStateListener.class, int.class)
                .invoke(trust, new IDeviceLockedStateListener.Stub() {
                    public void onDeviceLockedStateChanged(boolean locked) { changed.accept(!locked); }
                }, 0);
        windows = new WindowInfosListener() {
            public void onWindowInfosChanged(InputWindowHandle[] all, WindowInfosListener.DisplayInfo[] displays) {
                look(all, true);
                changed.accept(false);              // waking and falling asleep move windows too
            }
        };
        Pair<InputWindowHandle[], WindowInfosListener.DisplayInfo[]> now = windows.register();
        if (now != null && now.first != null) look(now.first, false);
    }

    /** The first visible window that takes keys: is it the PIN page, or not of the system's screens? */
    private synchronized void look(InputWindowHandle[] all, boolean news) {
        if (!news && heard) return;
        heard |= news;
        boolean is = false, else_ = false;
        for (InputWindowHandle h : all) {
            if (h == null || h.displayId != 0
                    || (h.inputConfig & (InputConfig.NOT_VISIBLE | InputConfig.NOT_FOCUSABLE)) != 0) continue;
            is = h.ownerUid == system && h.layoutParamsType == 2009
                    && (h.inputConfig & InputConfig.SENSITIVE_FOR_PRIVACY) != 0;
            else_ = h.ownerUid != system;
            break;
        }
        page = is;
        other = else_;
    }

    public void wake() throws Exception {
        powerCall("wakeUp", long.class, int.class, String.class, String.class)
                .invoke(power, SystemClock.uptimeMillis(), WAKE_REASON_APPLICATION, "pocketside", PKG);
    }

    /** The only call that asks Android for the lock page: only while the phone is locked and has a secure lock.
     *  On such a phone it dismisses nothing, it shows the PIN page; a swipe-only lock is never touched. */
    public void askPage() throws Exception {
        if (!locked() || !secure()) return;
        IWindowManager.class.getMethod("dismissKeyguard", IKeyguardDismissCallback.class, CharSequence.class)
                .invoke(wm, new IKeyguardDismissCallback.Stub() {
                    public void onDismissError() { }
                    public void onDismissSucceeded() { }
                    public void onDismissCancelled() { }
                }, null);
    }

    /** Aimed at the system's screens: Android itself refuses the key when a window of anybody else would get it.
     *  So a digit cannot land in an app even if the page goes between our look and the key. */
    private boolean key(int code, int meta) {
        long now = SystemClock.uptimeMillis();
        boolean ok = true;
        for (int action = 0; action < 2; action++) {
            KeyEvent e = new KeyEvent(now, SystemClock.uptimeMillis(), action, code, 0, meta,
                    KeyCharacterMap.VIRTUAL_KEYBOARD, 0, 0, InputDevice.SOURCE_KEYBOARD);
            try { ok &= InputManagerGlobal.getInstance().injectInputEvent(e, 2, system); }    // 2: until it is dealt with
            catch (IllegalArgumentException wrongWindow) { return false; }
        }
        return ok;
    }

    public boolean erase() { return key(KeyEvent.KEYCODE_DEL, 0); }
    public boolean enter() { return key(KeyEvent.KEYCODE_ENTER, 0); }

    public boolean type(char c) {
        char[] one = {c};
        KeyEvent[] events = map.getEvents(one);
        one[0] = 0;
        if (events != null) for (KeyEvent e : events)       // one key, with shift as part of it where it needs it
            if (e.getAction() == KeyEvent.ACTION_DOWN && !KeyEvent.isModifierKey(e.getKeyCode()))
                return key(e.getKeyCode(), e.getMetaState());
        return false;
    }

    public String dump(String service) {
        try {
            java.lang.Process p = new ProcessBuilder("dumpsys", "-t", "4", service).redirectErrorStream(true).start();
            try (InputStream in = p.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] b = new byte[8192];
                for (int n; (n = in.read(b)) >= 0; ) if (out.size() < 1 << 20) out.write(b, 0, n);
                return out.toString("UTF-8");
            } finally { p.destroy(); }
        } catch (IOException e) { return ""; }
    }
}
