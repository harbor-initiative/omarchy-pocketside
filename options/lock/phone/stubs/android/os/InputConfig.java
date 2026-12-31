// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.os;

/** Compile-only: the window input flags the lock option reads. */
public interface InputConfig {
    int NOT_VISIBLE = 1 << 1;
    int NOT_FOCUSABLE = 1 << 2;
    int SENSITIVE_FOR_PRIVACY = 1 << 18;
}
