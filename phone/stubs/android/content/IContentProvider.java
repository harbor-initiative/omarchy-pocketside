// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.ICancellationSignal;
import android.os.IInterface;
import android.os.ParcelFileDescriptor;
import android.content.res.AssetFileDescriptor;

/** Compile-only: the hidden content provider interface, the calls the core makes. */
public interface IContentProvider extends IInterface {
    Cursor query(AttributionSource source, Uri uri, String[] projection, Bundle queryArgs, ICancellationSignal signal);
    ParcelFileDescriptor openFile(AttributionSource source, Uri uri, String mode, ICancellationSignal signal);
    AssetFileDescriptor openTypedAssetFile(AttributionSource source, Uri uri, String mimeType, Bundle opts,
            ICancellationSignal signal);
    Bundle call(AttributionSource source, String authority, String method, String arg, Bundle extras);
}
