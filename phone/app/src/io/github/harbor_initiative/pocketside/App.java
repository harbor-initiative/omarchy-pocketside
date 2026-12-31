// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.Application;

/** Runs when the process starts, before anything else of ours, whatever started it. The connection starts with it. */
public class App extends Application {
    @Override public void onCreate() {
        super.onCreate();
        Link.hooks.add(new Alerts());
        Link.hooks.add(new Door.Offer());
        Link.hooks.add(new Filming());
        Link.hooks.add(new Players());
        Link.hooks.add(new Quiet.Riding());
        Link.hooks.add(new Ring.Ringing());
        Link.hooks.add(new Switches());
        Quiet.start(this);
        Filming.clearLeftover(this);
        Ring.restore(this);
        Link.start(this);
    }
}
