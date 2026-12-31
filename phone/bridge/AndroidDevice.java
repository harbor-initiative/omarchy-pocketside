// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ContentProviderHolder;
import android.app.IActivityManager;
import android.app.trust.ITrustManager;
import android.content.*;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.ImageDecoder;
import android.graphics.Point;
import android.net.Uri;
import android.os.*;
import android.view.IWindowManager;
import com.android.internal.policy.IKeyguardLockedStateListener;
import java.io.*;
import java.lang.reflect.Method;
import java.util.*;

/**
 * The phone's own calls: the media store, the clipboard, the lock, the wake lock and the phone's model. It talks
 * to the system's services over binder, as `content` and scrcpy do; nothing is started as a program here. The
 * hidden parts of Android are used only in this file, so the rest of the bridge compiles against plain Android.
 */
final class AndroidDevice implements Transfers.Device, Links.Phone {
    private static final String PKG = "com.android.shell";
    private static final File DOWNLOADS = new File("/storage/emulated/0/Download");
    private static final Uri FILES = Uri.parse("content://media/external/file");
    private static final Uri IMAGES = Uri.parse("content://media/external/images/media");
    private static final String[] COLUMNS =
            {"_id", "_display_name", "mime_type", "date_added", "_size", "_data"};
    private static final String WANTED = "(media_type=1 OR mime_type='application/pdf')";
    private static final String[] PICTURE_COLUMNS =
            {"_id", "_display_name", "mime_type", "date_added", "_data", "datetaken", "is_pending", "is_trashed"};

    private AttributionSource me;
    private IContentProvider media;

    // ---------- the lock, the wake lock, the phone itself

    /** The trust service's word: the device is locked (a secure lock is set and not yet opened). */
    static boolean deviceLocked() {
        return ITrustManager.Stub.asInterface(ServiceManager.getService("trust")).isDeviceLocked(0, 0);
    }

    static boolean deviceSecure() {
        return ITrustManager.Stub.asInterface(ServiceManager.getService("trust")).isDeviceSecure(0, 0);
    }

    static boolean keyguardLocked() {
        return IWindowManager.Stub.asInterface(ServiceManager.getService("window")).isKeyguardLocked();
    }

    /** Calls changed each time the keyguard shows or leaves. It runs on a binder thread. */
    static void listenKeyguard(Runnable changed) throws Exception {
        IWindowManager.Stub.asInterface(ServiceManager.getService("window")).addKeyguardLockedStateListener(
                new IKeyguardLockedStateListener.Stub() {
                    public void onKeyguardLockedStateChanged(boolean locked) { changed.run(); }
                });
    }

    /** The phone's partial wake lock, taken from the power service as this program's uid. The screen stays off. */
    static Object acquireWake(String tag) throws Exception {
        // The power service's acquire call has changed with the Android versions: the one with the most
        // arguments is used, the lock and the flag and the tag and the package named, the rest left empty.
        Method m = null;
        for (Method c : IPowerManager.class.getMethods())
            if (c.getName().equals("acquireWakeLock") && (m == null || c.getParameterCount() > m.getParameterCount())) m = c;
        if (m == null) throw new NoSuchMethodException("acquireWakeLock");
        IBinder t = new Binder();
        Object[] a = new Object[m.getParameterCount()];
        Class<?>[] types = m.getParameterTypes();
        int strings = 0;
        boolean flagged = false;
        for (int i = 0; i < types.length; i++) {
            if (types[i] == IBinder.class) a[i] = t;
            else if (types[i] == int.class) { a[i] = flagged ? -1 : PowerManager.PARTIAL_WAKE_LOCK; flagged = true; }
            else if (types[i] == String.class) { a[i] = strings == 0 ? tag : strings == 1 ? PKG : null; strings++; }
            else a[i] = null;
        }
        m.invoke(IPowerManager.Stub.asInterface(ServiceManager.getService("power")), a);
        return t;
    }

    static void releaseWake(Object token) throws Exception {
        IPowerManager.Stub.asInterface(ServiceManager.getService("power"))
                .releaseWakeLock((IBinder) token, PowerManager.PARTIAL_WAKE_LOCK);
    }

    static String model() { return Build.MODEL; }

    static int sdk() { return Build.VERSION.SDK_INT; }

    // ---------- the files

    public File downloads() { return DOWNLOADS; }

    public String root() { return Links.DCIM; }

    // ---------- the media store

    private synchronized IContentProvider media() throws Exception {
        if (me == null) me = new AttributionSource.Builder(android.os.Process.myUid()).setPackageName(PKG).build();
        if (media == null || !media.asBinder().isBinderAlive()) {
            IActivityManager am = IActivityManager.Stub.asInterface(ServiceManager.getService("activity"));
            ContentProviderHolder h = am.getContentProviderExternal("media", 0, new Binder(), "pocketside");
            media = h.provider;
        }
        return media;
    }

    private List<Transfers.Item> query(String where, String[] args, int max) throws Exception {
        Bundle q = new Bundle();
        q.putString(ContentResolver.QUERY_ARG_SQL_SELECTION, where);
        q.putStringArray(ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS, args);
        q.putString(ContentResolver.QUERY_ARG_SQL_SORT_ORDER, "date_added DESC, _id DESC");
        q.putInt(ContentResolver.QUERY_ARG_LIMIT, max);
        List<Transfers.Item> out = new ArrayList<>();
        try (Cursor c = media().query(me, FILES, COLUMNS, q, null)) {
            while (c != null && out.size() < max && c.moveToNext()) {
                Transfers.Item it = new Transfers.Item();
                it.mime = c.getString(2) == null ? "" : c.getString(2);
                it.id = (it.pdf() ? "doc:" : "img:") + c.getLong(0);
                it.name = c.getString(1);
                it.when = c.getLong(3);
                it.size = c.getLong(4);
                it.path = c.getString(5);
                out.add(it);
            }
        }
        return out;
    }

    public List<Transfers.Item> newest(int max) throws Exception {
        return query(WANTED, new String[0], max);
    }

    /** The store's pictures under the picture folder, newest added first. Links.pick makes the choice from these. */
    public List<Links.Row> pictures() throws Exception {
        Bundle q = new Bundle();
        q.putString(ContentResolver.QUERY_ARG_SQL_SELECTION, "media_type=1 AND is_pending=0 AND is_trashed=0 AND _data LIKE ?");
        q.putStringArray(ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS, new String[]{root() + "%"});
        q.putString(ContentResolver.QUERY_ARG_SQL_SORT_ORDER, "date_added DESC, _id DESC");
        q.putInt(ContentResolver.QUERY_ARG_LIMIT, 300);
        List<Links.Row> out = new ArrayList<>();
        try (Cursor c = media().query(me, FILES, PICTURE_COLUMNS, q, null)) {
            while (c != null && c.moveToNext()) {
                Links.Row r = new Links.Row();
                r.id = c.getLong(0);
                r.name = c.getString(1);
                r.mime = c.getString(2);
                r.dateAdded = c.getLong(3);
                r.path = c.getString(4);
                r.dateTaken = c.getLong(5);
                r.pending = c.getInt(6) != 0;
                r.trashed = c.getInt(7) != 0;
                out.add(r);
            }
        }
        return out;
    }

    public Transfers.Item item(String id) throws Exception {
        String number = id.substring(4);
        List<Transfers.Item> found = query(WANTED + " AND _id=?", new String[]{number}, 1);
        return found.isEmpty() || !found.get(0).id.equals(id) ? null : found.get(0);
    }

    private static Uri uri(Uri base, Transfers.Item it) {
        return ContentUris.withAppendedId(base, Long.parseLong(it.id.substring(4)));
    }

    public Transfers.Source open(Transfers.Item it) throws Exception {
        ParcelFileDescriptor fd = media().openFile(me, uri(FILES, it), "r", null);
        if (fd == null) throw new FileNotFoundException();
        return new Transfers.Source(new ParcelFileDescriptor.AutoCloseInputStream(fd), fd.getStatSize());
    }

    /** The media store makes and keeps the small picture; we only copy its bytes. */
    public byte[] preview(Transfers.Item it) {
        try {
            Bundle o = new Bundle();
            o.putParcelable(ContentResolver.EXTRA_SIZE, new Point(320, 320));
            try (AssetFileDescriptor a = media().openTypedAssetFile(me, uri(IMAGES, it), "image/*", o, null);
                 InputStream in = a.createInputStream()) {
                ByteArrayOutputStream b = new ByteArrayOutputStream();
                byte[] piece = new byte[16384];
                for (int n; (n = in.read(piece)) >= 0; ) {
                    b.write(piece, 0, n);
                    if (b.size() > Transfers.MAX_PREVIEW) return null;
                }
                return b.toByteArray();
            }
        } catch (Exception e) {
            return null;
        }
    }

    public void toJpeg(Transfers.Item it, File out) throws Exception {
        Bitmap picture = ImageDecoder.decodeBitmap(ImageDecoder.createSource(new File(it.path)), (d, info, src) -> {
            d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            long pixels = (long) info.getSize().getWidth() * info.getSize().getHeight();
            if (pixels > 40_000_000L) d.setTargetSampleSize(2);
        });
        try (OutputStream o = new FileOutputStream(out)) {
            if (!picture.compress(Bitmap.CompressFormat.JPEG, 92, o)) throw new IOException("not written");
        } finally {
            picture.recycle();
        }
    }

    /** Ask the media store to take the file in, then see that it lists it. */
    public boolean index(File f) {
        try {
            // the media store takes the path as the argument: with it in the extras it had none, and threw
            Bundle done = media().call(me, "media", "scan_file", f.getAbsolutePath(), null);
            if (done == null || done.getParcelable(Intent.EXTRA_STREAM) == null) Bridge.log("media scan took nothing in");
        } catch (Exception e) {
            Bridge.log("media scan failed: " + e.getClass().getSimpleName());
        }
        try {
            Bundle q = new Bundle();
            q.putString(ContentResolver.QUERY_ARG_SQL_SELECTION, "_data=?");
            q.putStringArray(ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS, new String[]{f.getPath()});
            try (Cursor c = media().query(me, FILES, new String[]{"_id"}, q, null)) {
                return c != null && c.getCount() > 0;
            }
        } catch (Exception e) {
            Bridge.log("media check failed: " + e.getClass().getSimpleName());
            return false;
        }
    }

    // ---------- the clipboard

    private static IClipboard clipboard() {
        return IClipboard.Stub.asInterface(ServiceManager.getService("clipboard"));
    }

    public Transfers.Clip clip() throws Exception {
        ClipData d = clipboard().getPrimaryClip(PKG, null, 0, 0);
        if (d == null || d.getItemCount() == 0) return null;
        ClipDescription about = d.getDescription();
        PersistableBundle extras = about.getExtras();
        boolean sensitive = extras != null && extras.getBoolean("android.content.extra.IS_SENSITIVE");
        CharSequence text = sensitive ? null : d.getItemAt(0).getText();
        return new Transfers.Clip(text == null ? null : text.toString(), sensitive, about.getTimestamp());
    }

    public void setClip(String text) throws Exception {
        clipboard().setPrimaryClip(ClipData.newPlainText("Pocketside", text), PKG, null, 0, 0);
    }

    public void watchClip(Runnable changed) throws Exception {
        clipboard().addPrimaryClipChangedListener(new IOnPrimaryClipChangedListener.Stub() {
            public void dispatchPrimaryClipChanged() { changed.run(); }
        }, PKG, null, 0, 0);
    }
}
