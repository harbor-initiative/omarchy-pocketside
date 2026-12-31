package android.app;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class KeyguardManager {
    /** Whether the test's phone is locked now. */
    public static volatile boolean locked;

    public boolean isKeyguardLocked() { return locked; }
}
