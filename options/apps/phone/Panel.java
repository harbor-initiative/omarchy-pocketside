// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
/** The phone's own screen, dark while the phone stays awake underneath. Only app windows use it: the phone's
 *  window leaves this to its screen server. */
final class Panel {
    static boolean off() { return Bridge.call("cmd", "display", "power-off", "0"); }
    static boolean on() { return Bridge.call("cmd", "display", "power-reset", "0"); }
}
