package android.content.res;

import android.graphics.drawable.Drawable;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Resources {
    public Drawable getDrawable(int id, Theme theme) { return new Drawable(id); }

    public static class Theme { }
}
