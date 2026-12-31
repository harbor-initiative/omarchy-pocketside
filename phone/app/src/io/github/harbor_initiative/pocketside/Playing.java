// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import java.util.ArrayList;
import java.util.List;

/** The rules of "the phone's music" that need nothing from Android. */
final class Playing {
    static final int TEXT = 200;
    static final long EVERY_MS = 1000;      // at most one message in this time

    /** "playing", "paused", or null for a session that is no player now. The numbers are PlaybackState's. */
    static String state(int s) {
        if (s == 2) return "paused";
        return s == 3 || s == 4 || s == 5 || s == 6 || s >= 8 && s <= 11 ? "playing" : null;
    }

    /** Of several players the first that plays, else the first listed. -1: none. */
    static int choose(List<String> states) {
        int first = -1;
        for (int i = 0; i < states.size(); i++) {
            if ("playing".equals(states.get(i))) return i;
            if (first < 0 && states.get(i) != null) first = i;
        }
        return first;
    }

    /** What the player says it can do, from PlaybackState's action bits (512 is play-or-pause). */
    static List<String> can(long actions) {
        List<String> out = new ArrayList<>();
        if ((actions & (4 | 512)) != 0) out.add("play");
        if ((actions & (2 | 512)) != 0) out.add("pause");
        if ((actions & 32) != 0) out.add("next");
        if ((actions & 16) != 0) out.add("previous");
        return out;
    }
}
