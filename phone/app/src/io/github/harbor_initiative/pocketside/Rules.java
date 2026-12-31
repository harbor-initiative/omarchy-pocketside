// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package io.github.harbor_initiative.pocketside;

import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.regex.Pattern;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Decisions that need nothing from Android, so the tests can check them on the computer. */
final class Rules {
    /** The key of the marks: random at each start of the app, so that a mark cannot be checked against a text by anyone
     *  who does not hold it, and that a mark means nothing after a restart (the boot id goes with it). */
    private static final byte[] SECRET = new byte[32];
    static { new SecureRandom().nextBytes(SECRET); }

    /** The first question about any notification. Asked before its content is touched. */
    static boolean allowed(String pkg, String own) {
        return pkg != null && !pkg.equals(own);
    }

    /** Media controls, and group summaries that have children, are never sent. */
    static boolean skipped(boolean media, boolean summary, boolean hasChildren) {
        return media || (summary && hasChildren);
    }

    /** An update is not sent when nothing the user sees changed, or the alert is ongoing and was sent once. */
    static boolean repeat(boolean ongoing, String lastSent, String now) {
        return lastSent != null && (ongoing || lastSent.equals(now));
    }

    /** "Family (3)", "Family (3 new messages)": a count of messages, not part of the chat's name. */
    private static final Pattern COUNT = Pattern.compile("\\s*\\(\\d{1,5}(?:\\s+(?:new\\s+)?messages?)?\\)\\s*$",
            Pattern.CASE_INSENSITIVE);
    /** A title that names no chat. */
    private static final Pattern NOBODY = Pattern.compile("(?:\\d+\\s+)?(?:new\\s+)?(?:messages?|notifications?|chats?)",
            Pattern.CASE_INSENSITIVE);

    /** The same with the word: without an id of the app's own, "Flat (12)" and "Flat (14)" are two chats. */
    private static final Pattern MESSAGES = Pattern.compile("\\s*\\(\\d{1,5}\\s+(?:new\\s+)?messages?\\)\\s*$",
            Pattern.CASE_INSENSITIVE);

    private static String name(String conversation, String person, String title) {
        String name = conversation != null ? conversation : person != null ? person : title;
        return name == null ? "" : name;
    }

    /** A title that names no chat, and nobody who wrote. */
    private static boolean nobody(String conversation, String person, String title, String appName) {
        if (person != null) return false;
        String name = COUNT.matcher(name(conversation, null, title)).replaceFirst("").trim();
        return name.isEmpty() || name.equalsIgnoreCase(appName) || NOBODY.matcher(name).matches();
    }

    /**
     * A short mark of the chat a notification shows, keyed (HMAC-SHA256, 8 bytes). It is how an "open" finds out that
     * the chat is still the one the user was shown. When in doubt two marks differ.
     *
     * profile: "" for the user's own, else which other one (work, a cloned app). id: the app's own conversation
     * or shortcut id, or null. conversation: the chat's title in messaging style, or null. person, personKey:
     * who last wrote to the user, in messaging style, or null.
     */
    static String chat(String pkg, String profile, String id, boolean group, String conversation, String person,
            String personKey, String title, String appName, String text) {
        boolean ids = named(id);
        String name = (ids ? COUNT : MESSAGES).matcher(name(conversation, person, title)).replaceFirst("").trim();
        String who = !group && personKey != null ? personKey : "";      // two people may have one name
        String is = ids                         // the id, and the name beside it: an app may give two chats one id
                ? "id\0" + id + '\0' + (conversation == null && group ? "" : name) + '\0' + who
                : "name\0" + name + '\0' + who;
        if (group) is += "\0group";             // a group and one person of the same name are two chats
        // nothing says which chat this is: then only these very words are this one
        if (nobody(conversation, person, title, appName)) is += '\0' + text;
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(SECRET, "HmacSHA256"));
            return Json.hex(Arrays.copyOf(mac.doFinal((pkg + '\0' + profile + '\0' + is).getBytes(StandardCharsets.UTF_8)), 8));
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    /**
     * "call" gets through Do Not Disturb, full screen and Pause, and any app may claim it. It is passed on only
     * from a notification in Android's call style or from a dialer; otherwise the alert is an ordinary one.
     */
    static String category(String claimed, boolean callStyle, String pkg, String dialer) {
        if (claimed == null) return null;
        if (claimed.equals("call") && !callStyle && !pkg.equals(dialer) && !DIALERS.contains(" " + pkg + " ")) return null;
        return Json.cut(claimed, 40);
    }

    private static final String DIALERS = " com.samsung.android.dialer com.samsung.android.incallui com.google.android.dialer"
            + " com.android.dialer com.android.incallui com.android.server.telecom ";

    private static boolean named(String s) { return s != null && !s.trim().isEmpty(); }

}
