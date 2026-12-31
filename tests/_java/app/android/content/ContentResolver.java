// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.database.Cursor;
import android.net.Uri;

import java.io.FileNotFoundException;
import java.io.InputStream;

/** Stand-in: a provider that is not there refuses, so every call refuses until a test's subclass answers it. */
public class ContentResolver {
    public String getType(Uri uri) { throw new UnsupportedOperationException("getType"); }
    public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs, String sortOrder) {
        throw new UnsupportedOperationException("query");
    }
    public InputStream openInputStream(Uri uri) throws FileNotFoundException {
        throw new FileNotFoundException("no provider for " + uri);
    }
}
