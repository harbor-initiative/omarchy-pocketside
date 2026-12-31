// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import android.app.ContentProviderHolder;
import android.app.IActivityManager;
import android.app.trust.ITrustManager;
import android.content.*;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.graphics.Point;
import android.net.Uri;
import android.os.*;
import android.view.IWindowManager;
import java.io.*;
import java.util.*;

/**
 * What Option_search asks of the phone: the lock, the picture list for the numbers the Gallery named, and the
 * media store's small picture for each. It talks to the system's services over binder; nothing is started as a
 * program. Pictures only, never hidden, in the bin or pending; newest added first.
 */
final class SearchDevice implements Search.Device {
    private static final String PKG = "com.android.shell";
    private static final Uri FILES = Uri.parse("content://media/external/file");
    private static final Uri IMAGES = Uri.parse("content://media/external/images/media");
    private static final String[] COLUMNS =
            {"_id", "_display_name", "mime_type", "date_added", "_size", "_data"};
    private static final String WANTED = "(media_type=1 OR mime_type='application/pdf')";
    private static final int MAX_PREVIEW = 200_000;

    private AttributionSource me;
    private IContentProvider media;

    public boolean locked() {
        try {
            return ITrustManager.Stub.asInterface(ServiceManager.getService("trust")).isDeviceLocked(0, 0);
        } catch (Throwable e) {
            try {
                return IWindowManager.Stub.asInterface(ServiceManager.getService("window")).isKeyguardLocked();
            } catch (Throwable f) {
                return true;
            }
        }
    }

    private synchronized IContentProvider media() throws Exception {
        if (me == null) me = new AttributionSource.Builder(android.os.Process.myUid()).setPackageName(PKG).build();
        if (media == null || !media.asBinder().isBinderAlive()) {
            IActivityManager am = IActivityManager.Stub.asInterface(ServiceManager.getService("activity"));
            ContentProviderHolder h = am.getContentProviderExternal("media", 0, new Binder(), "pocketside");
            media = h.provider;
        }
        return media;
    }

    private List<Search.Item> query(String where, String[] args, int max) throws Exception {
        Bundle q = new Bundle();
        q.putString(ContentResolver.QUERY_ARG_SQL_SELECTION, where);
        q.putStringArray(ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS, args);
        q.putString(ContentResolver.QUERY_ARG_SQL_SORT_ORDER, "date_added DESC, _id DESC");
        q.putInt(ContentResolver.QUERY_ARG_LIMIT, max);
        List<Search.Item> out = new ArrayList<>();
        try (Cursor c = media().query(me, FILES, COLUMNS, q, null)) {
            while (c != null && out.size() < max && c.moveToNext()) {
                long number = c.getLong(0);
                out.add(new Search.Item("img:" + number, c.getString(1), c.getLong(3)));
            }
        }
        return out;
    }

    /**
     * The pictures among these ids that the rules let through, newest first. The numbers are bound as arguments,
     * one "?" each: never written into the text of the query.
     */
    public List<Search.Item> found(List<Long> ids) throws Exception {
        if (ids.isEmpty()) return new ArrayList<>();
        StringBuilder marks = new StringBuilder();
        List<String> args = new ArrayList<>();
        for (Long id : ids) {
            marks.append(args.isEmpty() ? "?" : ",?");
            args.add(String.valueOf(id));
        }
        String where = WANTED + " AND media_type=1 AND is_trashed=0 AND is_pending=0 AND _id IN (" + marks + ")";
        return query(where, args.toArray(new String[0]), ids.size());
    }

    private static Uri uri(Uri base, Search.Item it) {
        return ContentUris.withAppendedId(base, Long.parseLong(it.id.substring(4)));
    }

    /** The media store makes and keeps the small picture; we only copy its bytes. */
    public byte[] preview(Search.Item it) {
        try {
            Bundle o = new Bundle();
            o.putParcelable(ContentResolver.EXTRA_SIZE, new Point(320, 320));
            try (AssetFileDescriptor a = media().openTypedAssetFile(me, uri(IMAGES, it), "image/*", o, null);
                 InputStream in = a.createInputStream()) {
                ByteArrayOutputStream b = new ByteArrayOutputStream();
                byte[] piece = new byte[16384];
                for (int n; (n = in.read(piece)) >= 0; ) {
                    b.write(piece, 0, n);
                    if (b.size() > MAX_PREVIEW) return null;
                }
                return b.toByteArray();
            }
        } catch (Exception e) {
            return null;
        }
    }
}
