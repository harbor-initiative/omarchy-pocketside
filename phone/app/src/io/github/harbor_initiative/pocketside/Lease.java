// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

/**
 * Quiet as a lease, never a switch: on until a time, which only the computer moves. Times are the phone's time
 * since it started, so no clock change stretches them, and `boot` says which start they are from.
 */
final class Lease {
    static final int MAX_S = 3600;
    /** Android takes a moment to say that our mode is on: until then "nothing is on" means nothing. */
    static final long SETTLE_MS = 5000;

    boolean on;             // we asked for our mode and have not yet ended it
    boolean declined;       // switched off on the phone: off stays until quiet begins anew on the computer
    long until;
    int boot;
    long applied;           // when we last asked for the mode, in this process

    /** What the computer sent as "for": whole seconds, 1 to 3,600. Anything else: 0. */
    static int seconds(Object o) {
        if (!(o instanceof Integer) && !(o instanceof Long)) return 0;
        long s = ((Number) o).longValue();
        return s >= 1 && s <= MAX_S ? (int) s : 0;
    }

    boolean running(long now, int bootNow) {
        return on && boot == bootNow && until > now && until - now <= MAX_S * 1000L;
    }

    /** "Nothing is on at all" while our lease runs: the user has switched ours off. */
    void heard(boolean nothingOn, long now, int bootNow) {
        if (nothingOn && running(now, bootNow) && now - applied >= SETTLE_MS) declined = true;
    }

    /** A new lease or a renewal. True: ask Android for the mode. A lease that ran out forgets nothing: only the
     *  computer's "off" (anew) says that quiet there is over, and the next one is a new one. */
    boolean take(int seconds, boolean nothingOn, long now, int bootNow) {
        heard(nothingOn, now, bootNow);
        on = true;
        until = now + seconds * 1000L;
        boot = bootNow;
        if (declined) return false;
        applied = now;
        return true;
    }

    void anew() { declined = false; }

    /** Over. `ended`: Android was told; if not, on stays true and it is ended as soon as that can be done. */
    void end(boolean ended) {
        until = 0;
        if (ended) on = false;
    }
}
