// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import org.json.JSONObject;

/**
 * The connection to this phone's computer, as a share needs it. The connection implements it; a share only uses
 * it. The calls come from a share's own threads.
 */
interface Wire {
    /** Whether the computer is connected now. */
    boolean up();

    /** Starts a connection when the link is down. The result comes later, as up(). */
    void dial();

    /** The link says it is up but nothing comes back: drop it and start again. */
    void redial();

    /** One line to the computer, now. */
    void say(JSONObject line);

    /** One line to the computer, now, unless the pairing has changed since `under` was read: then nothing is written and
     *  false comes back. */
    boolean say(JSONObject line, long under);

    /** One line that the computer must get: kept until it is acknowledged. Returns the line's number, or -1 when the
     *  pairing has changed since `under` was read: then the line is never queued. */
    long keep(JSONObject line, long under);

    /** The pairing's number now: it goes up with each forget. */
    long generation();

    /** How many lines have come from the computer since the phone started. */
    long heardCount();

    /** A second connection to the computer, for the bytes of one item: never for a pairing that has changed since
     *  `under` was read. */
    Outbox.Conn open(long under) throws Exception;
}
