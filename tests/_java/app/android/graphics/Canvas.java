package android.graphics;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Canvas {
    private final java.awt.Graphics2D graphics;

    public Canvas(Bitmap bitmap) { graphics = bitmap.image.createGraphics(); }

    public void fill(int width, int height, int colour) {
        graphics.setColor(new java.awt.Color(colour));
        graphics.fillRect(0, 0, width, height);
    }
}
