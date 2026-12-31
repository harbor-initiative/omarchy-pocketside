// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Activity;
import android.app.NotificationManager;
import android.content.ClipData;
import android.content.ClipDescription;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/**
 * The Pocketside entry in the phone's Share menu. It shows nothing: it hands what was shared, with the right to read it, to
 * Send, and is gone. Any app can start it, so all that arrives here is taken as made up.
 */
public class Share extends Activity {
    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        // with the notices off, a failed share cannot show later: this page, which is in front now, says so once
        if (!getSystemService(NotificationManager.class).areNotificationsEnabled())
            Toast.makeText(this, R.string.notices_off, Toast.LENGTH_LONG).show();
        try {
            startForegroundService(job(getIntent()));
        } catch (RuntimeException e) {          // an address we may not pass on, or extras that are not what they say
            Log.w(Send.TAG, "share " + e.getClass().getSimpleName());
            try {
                startForegroundService(failed(Outbox.Result.NOT_ARRIVED));
            } catch (RuntimeException again) {  // no service at all: the link's process must not go down with it
                Log.w(Send.TAG, "share " + again.getClass().getSimpleName());
            }
        }
        finish();
    }

    private Intent failed(Outbox.Result why) {
        return new Intent(this, Send.class).putExtra("why", why.name());
    }

    private Intent job(Intent in) {
        boolean many = Intent.ACTION_SEND_MULTIPLE.equals(in.getAction());
        if (!many && !Intent.ACTION_SEND.equals(in.getAction())) return failed(Outbox.Result.NOT_ARRIVED);
        List<Uri> what = new ArrayList<>();
        if (many) {
            ArrayList<Uri> all = in.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri.class);
            if (all != null) what.addAll(all);
        } else {
            Uri one = in.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class);
            if (one != null) what.add(one);
        }
        if (what.isEmpty()) {
            CharSequence text = many ? null : in.getCharSequenceExtra(Intent.EXTRA_TEXT);
            if (text != null) {                 // of a text only this goes: no subject, no preview picture
                if (text.length() == 0) return failed(Outbox.Result.NOT_ARRIVED);
                if (!Outbox.fitsText(text)) return failed(Outbox.Result.TOO_LONG);
                return new Intent(this, Send.class).putExtra("text", text.toString());
            }
            ClipData clip = in.getClipData();
            for (int i = 0; clip != null && i < clip.getItemCount(); i++)
                if (clip.getItemAt(i).getUri() != null) what.add(clip.getItemAt(i).getUri());
        }
        if (what.isEmpty()) return failed(Outbox.Result.NOT_ARRIVED);
        ClipData clip = null;
        for (Uri u : what) {
            if (u == null || !Outbox.mayRead(u.getScheme(), u.getAuthority(), getPackageName()))
                return failed(Outbox.Result.NOT_ARRIVED);
            ClipData.Item item = new ClipData.Item(u);
            if (clip == null) clip = new ClipData(new ClipDescription("shared", new String[]{"*/*"}), item);
            else clip.addItem(item);
        }
        Intent out = new Intent(this, Send.class);
        out.setClipData(clip);                  // the right to read goes with it, for as long as the service runs
        out.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return out;
    }
}
