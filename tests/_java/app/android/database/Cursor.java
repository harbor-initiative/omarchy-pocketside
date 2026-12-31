// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.database;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public interface Cursor extends java.io.Closeable {
    int getColumnCount();
    boolean moveToFirst();
    boolean isNull(int columnIndex);
    long getLong(int columnIndex);
    String getString(int columnIndex);
    @Override void close();
}
