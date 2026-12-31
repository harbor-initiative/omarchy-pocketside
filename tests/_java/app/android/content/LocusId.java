package android.content;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public final class LocusId {
    private final String id;

    public LocusId(String id) { this.id = id; }

    public String getId() { return id; }
}
