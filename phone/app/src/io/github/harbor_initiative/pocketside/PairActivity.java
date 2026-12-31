// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * Pairs this phone to the user's computer from a pairing link, opened by the link (VIEW pocketside://pair) or pasted
 * into the screen. A link only fills the screen and asks the person to tap Pair before any socket is opened. Shows the
 * local-network permission state and one fixed status sentence at a time.
 */
public class PairActivity extends Activity {
    private static final int REQUEST_LOCAL = 1;

    private TextView permissionView;
    private TextView statusView;
    private EditText pasteView;
    private Button pairButton;
    private Button allowButton;
    private Button settingsButton;

    private PairingUri pending;
    private String pendingRaw;
    private boolean pendingReplace;
    private boolean busy;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(48, 48, 48, 48);

        TextView title = new TextView(this);
        title.setText(R.string.pair_title);
        title.setTextSize(20);
        root.addView(title);

        permissionView = new TextView(this);
        root.addView(permissionView);

        pasteView = new EditText(this);
        pasteView.setSingleLine(false);
        pasteView.setHint(R.string.pair_paste_hint);
        root.addView(pasteView);

        pairButton = new Button(this);
        pairButton.setText(R.string.pair_button);
        pairButton.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                String raw = pasteView.getText().toString().trim();
                confirm(raw);
            }
        });
        root.addView(pairButton);

        allowButton = new Button(this);
        allowButton.setText(R.string.pair_allow);
        allowButton.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { onAllowClicked(); }
        });
        root.addView(allowButton);

        settingsButton = new Button(this);
        settingsButton.setText(R.string.pair_settings);
        settingsButton.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName())));
            }
        });
        root.addView(settingsButton);

        statusView = new TextView(this);
        root.addView(statusView);

        ScrollView scroll = new ScrollView(this);
        scroll.addView(root);
        setContentView(scroll);

        refreshPermission();
        handleIntent(getIntent());
        if (getIntent() == null || getIntent().getData() == null) setStatus(R.string.pair_status_ready);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIntent(intent);
    }

    @Override protected void onResume() {
        super.onResume();
        refreshPermission();
    }

    private void handleIntent(Intent intent) {
        if (intent == null) return;
        Uri data = intent.getData();
        if (data == null) return;
        String raw = data.toString();
        pasteView.setText(raw);
        preview(raw);
    }

    private boolean permissionGranted() {
        return Build.VERSION.SDK_INT < 37
                || checkSelfPermission(Link.LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED;
    }

    private void refreshPermission() {
        permissionView.setText(permissionGranted()
                ? R.string.pair_permission_granted : R.string.pair_permission_needed);
    }

    private void setStatus(int text) {
        statusView.setText(text);
    }

    /** Shows a deep-linked link without pairing: the person must tap Pair to confirm. */
    private void preview(String raw) {
        if (busy) return;
        pending = null;
        pendingRaw = null;
        pendingReplace = false;
        refreshPermission();
        if (raw == null || raw.isEmpty()) {
            setStatus(R.string.pair_status_ready);
            return;
        }
        PairingUri uri = parse(raw);
        if (uri != null) setStatus(R.string.pair_status_confirm);
    }

    /** The Pair action: parses the screen's link and starts pairing only after this explicit tap. */
    private void confirm(String raw) {
        if (busy) return;
        pending = null;
        pendingRaw = null;
        pendingReplace = false;
        refreshPermission();
        if (raw == null || raw.isEmpty()) {
            setStatus(R.string.pair_status_ready);
            return;
        }
        PairingUri uri = parse(raw);
        if (uri == null) return;
        if (Pairing.needsReplace(this, uri)) {
            askReplace(uri, raw);
            return;
        }
        proceed(uri, raw, false);
    }

    private PairingUri parse(String raw) {
        try {
            return PairingUri.parse(raw);
        } catch (IllegalArgumentException e) {
            String word = e.getMessage();
            if ("version".equals(word)) setStatus(R.string.pair_status_version);
            else if ("expired".equals(word)) setStatus(R.string.pair_status_expired);
            else setStatus(R.string.pair_status_invalid);
            return null;
        }
    }

    private void askReplace(final PairingUri uri, final String raw) {
        new AlertDialog.Builder(this)
                .setTitle(R.string.pair_replace_title)
                .setMessage(R.string.pair_replace_message)
                .setPositiveButton(R.string.pair_replace_yes, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface dialog, int which) {
                        proceed(uri, raw, true);
                    }
                })
                .setNegativeButton(R.string.pair_replace_no, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface dialog, int which) {
                        setStatus(R.string.pair_status_cancelled);
                    }
                })
                .show();
    }

    private void proceed(PairingUri uri, String raw, boolean replace) {
        if (!Pairing.allowed(this, uri)) {
            pending = uri;
            pendingRaw = raw;
            pendingReplace = replace;
            setStatus(R.string.pair_permission);
            refreshPermission();
            requestPermissions(new String[]{Link.LOCAL_NETWORK}, REQUEST_LOCAL);
            return;
        }
        runPair(uri, replace);
    }

    private void runPair(final PairingUri uri, final boolean replace) {
        if (busy) return;
        busy = true;
        setStatus(R.string.pair_status_connecting);
        final Context app = getApplicationContext();
        new Thread(new Runnable() {
            @Override public void run() {
                String result;
                try {
                    result = Pairing.pair(app, uri, replace);
                } catch (Throwable t) {
                    result = Pairing.FAILED;
                }
                finishPair(result);
            }
        }, "pairing").start();
    }

    private void finishPair(final String result) {
        Runnable done = new Runnable() {
            @Override public void run() {
                busy = false;
                refreshPermission();
                if (Pairing.OK.equals(result)) {
                    Log.i(Link.TAG, "pairing done");
                    pending = null;
                    pendingRaw = null;
                    pendingReplace = false;
                    pasteView.setText("");
                    setStatus(R.string.pair_status_paired);
                    finish();
                    return;
                }
                Log.i(Link.TAG, "pairing failed");
                if (Pairing.PERMISSION.equals(result)) setStatus(R.string.pair_permission_denied);
                else if (Pairing.EXPIRED.equals(result)) setStatus(R.string.pair_status_expired);
                else if (Pairing.TOKEN.equals(result)) setStatus(R.string.pair_status_token);
                else if (Pairing.PAIR.equals(result)) setStatus(R.string.pair_status_pair);
                else if (Pairing.PROTOCOL.equals(result)) setStatus(R.string.pair_status_protocol);
                else if (Pairing.TLS.equals(result)) setStatus(R.string.pair_status_tls);
                else if (Pairing.UNREACHABLE.equals(result)) setStatus(R.string.pair_status_unreachable);
                else setStatus(R.string.pair_status_failed);
            }
        };
        runOnUiThread(done);
    }

    private void onAllowClicked() {
        refreshPermission();
        if (permissionGranted()) {
            PairingUri uri = pending;
            boolean replace = pendingReplace;
            if (uri != null) {
                pending = null;
                pendingRaw = null;
                pendingReplace = false;
                runPair(uri, replace);
            } else {
                setStatus(R.string.pair_status_ready);
            }
            return;
        }
        if (pending != null) requestPermissions(new String[]{Link.LOCAL_NETWORK}, REQUEST_LOCAL);
        else setStatus(R.string.pair_permission);
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        refreshPermission();
        if (requestCode != REQUEST_LOCAL) return;
        PairingUri uri = pending;
        boolean replace = pendingReplace;
        if (uri != null && Pairing.allowed(this, uri)) {
            pending = null;
            pendingRaw = null;
            pendingReplace = false;
            runPair(uri, replace);
        } else if (uri != null) {
            setStatus(R.string.pair_permission_denied);
        }
    }
}
