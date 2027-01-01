// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.graphics.drawable;

import android.graphics.Canvas;

/**
 * Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
 * A picture is a block of one colour, which the id of the drawable chooses.
 */
public class Drawable {
    private final int id;
    private int width, height;

    public Drawable(int id) { this.id = id; }

    public void setBounds(int left, int top, int right, int bottom) {
        width = right - left;
        height = bottom - top;
    }

    public void draw(Canvas canvas) { canvas.fill(width, height, 0xff000000 | id * 2654435 & 0xffffff); }
}
