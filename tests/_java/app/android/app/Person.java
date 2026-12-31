package android.app;

import android.os.Parcelable;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Person implements Parcelable {
    private final CharSequence name;
    private final String key, uri;

    public Person(CharSequence name, String key, String uri) {
        this.name = name;
        this.key = key;
        this.uri = uri;
    }

    public CharSequence getName() { return name; }

    public String getKey() { return key; }

    public String getUri() { return uri; }
}
