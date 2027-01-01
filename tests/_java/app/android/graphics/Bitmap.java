// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.graphics;

import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.OutputStream;

import javax.imageio.ImageIO;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Bitmap {
    public enum Config { ARGB_8888 }

    public enum CompressFormat { PNG }

    final BufferedImage image;

    private Bitmap(int width, int height) { image = new BufferedImage(width, height, BufferedImage.TYPE_INT_ARGB); }

    public static Bitmap createBitmap(int width, int height, Config config) { return new Bitmap(width, height); }

    public boolean compress(CompressFormat format, int quality, OutputStream out) {
        try {
            return ImageIO.write(image, "png", out);
        } catch (IOException e) {
            return false;
        }
    }

    public void recycle() { }
}
