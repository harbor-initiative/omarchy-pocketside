// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import android.app.AppOpsManager;
import android.app.KeyguardManager;
import android.app.NotificationManager;
import android.telecom.TelecomManager;

/**
 * The app's context for the alerts tests: the preferences, the connection's services and the version of FakeContext,
 * plus the services the alerts ask for, and the words of res/values (Texts.java).
 */
final class AlertsContext extends FakeContext {
    AlertsContext() { super(AlertsCheck.VERSION); }

    @Override public <T> T getSystemService(Class<T> serviceClass) {
        if (serviceClass == KeyguardManager.class) return serviceClass.cast(new KeyguardManager());
        if (serviceClass == AppOpsManager.class) return serviceClass.cast(new AppOpsManager());
        if (serviceClass == NotificationManager.class) return serviceClass.cast(new NotificationManager());
        if (serviceClass == TelecomManager.class) return serviceClass.cast(new TelecomManager());
        return super.getSystemService(serviceClass);
    }

    @Override public String getString(int resId, Object... formatArgs) {
        return String.format(Texts.of(resId), formatArgs);
    }
}
