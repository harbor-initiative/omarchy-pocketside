// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ActivityThread;
import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Handler;
import android.os.Looper;
import android.system.Os;

/**
 * Which way up the phone stands, as a program of its own (tested on Android 17). Started by app_process
 * with the option's dex as class path, with
 * the camera's server, and killed with it. It prints the sensor's number, one a line, at each change:
 * 0 upright, 1 a quarter to the left, 2 on its head, 3 a quarter to the right, -1 flat. It ends when nobody reads, and
 * within 2 s of the bridge's end (a phone that lies still prints nothing, so it would not notice otherwise).
 */
public class CameraTilt {
    static final int ORIENTATION = 27;                  // the device orientation sensor: not a constant of android.jar

    static final int PARENT_MS = 2000;

    public static void main(String[] a) throws Exception {
        final int parent = Os.getppid();
        if (parent <= 1) return;                        // the bridge had gone before this one ran
        Looper.prepareMainLooper();
        Context c = ((ActivityThread) ActivityThread.class.getMethod("systemMain").invoke(null)).getSystemContext();
        SensorManager m = (SensorManager) c.getSystemService(Context.SENSOR_SERVICE);
        Sensor s = m.getDefaultSensor(ORIENTATION);
        if (s == null) return;                          // no such sensor: the camera goes on, unturned
        final int[] last = {Integer.MIN_VALUE};
        boolean ok = m.registerListener(new SensorEventListener() {
            public void onSensorChanged(SensorEvent e) {
                int v = Math.round(e.values[0]);
                if (v == last[0] || v < -1 || v > 3) return;
                last[0] = v;
                System.out.println(v);
                if (System.out.checkError()) System.exit(0);       // nobody reads any more
            }
            public void onAccuracyChanged(Sensor x, int i) { }
        }, s, 200_000);
        if (!ok) return;
        final Handler h = new Handler(Looper.getMainLooper());
        h.postDelayed(new Runnable() {
            public void run() {
                if (Os.getppid() != parent) System.exit(0);
                h.postDelayed(this, PARENT_MS);
            }
        }, PARENT_MS);
        Looper.loop();
    }
}
