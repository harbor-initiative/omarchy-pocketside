// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.content;

import android.net.Uri;

import java.util.ArrayList;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class ClipData {
    private final ClipDescription description;
    private final List<Item> items = new ArrayList<>();

    public ClipData(ClipDescription description, Item item) {
        this.description = description;
        items.add(item);
    }

    public void addItem(Item item) { items.add(item); }
    public int getItemCount() { return items.size(); }
    public Item getItemAt(int index) { return items.get(index); }
    public ClipDescription getDescription() { return description; }

    public static class Item {
        private final Uri uri;
        private final CharSequence text;
        public Item(Uri uri) { this.uri = uri; this.text = null; }
        public Item(CharSequence text) { this.uri = null; this.text = text; }
        public Uri getUri() { return uri; }
        public CharSequence getText() { return text; }
    }
}
