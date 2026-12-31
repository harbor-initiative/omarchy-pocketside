package android.os;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class Process {
    public static int myUid() { return 10123; }

    /** The phone's own user: a notification of another user is another profile's. */
    public static UserHandle myUserHandle() { return UserHandle.OWNER; }
}
