// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
package android.app;

import android.content.LocusId;
import android.os.Bundle;
import android.os.Parcelable;

import java.util.ArrayList;
import java.util.List;

/** Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build. */
public class Notification {
    public static final int FLAG_ONGOING_EVENT = 0x00000002, FLAG_ONLY_ALERT_ONCE = 0x00000008,
            FLAG_FOREGROUND_SERVICE = 0x00000040, FLAG_GROUP_SUMMARY = 0x00000200;
    public static final String CATEGORY_TRANSPORT = "transport", CATEGORY_MESSAGE = "msg";
    public static final String EXTRA_TITLE = "android.title", EXTRA_TEXT = "android.text",
            EXTRA_BIG_TEXT = "android.bigText", EXTRA_TEXT_LINES = "android.textLines",
            EXTRA_CONVERSATION_TITLE = "android.conversationTitle", EXTRA_MESSAGES = "android.messages",
            EXTRA_MESSAGING_PERSON = "android.messagingUser", EXTRA_IS_GROUP_CONVERSATION = "android.isGroupConversation",
            EXTRA_TEMPLATE = "android.template", EXTRA_MEDIA_SESSION = "android.mediaSession";

    public int flags;
    public String category;
    public long when;
    public final Bundle extras = new Bundle();
    public PendingIntent contentIntent;
    public String shortcutId;
    public LocusId locusId;
    /** What a Notification.Builder was given: the small icon, the words, the channel and the progress. */
    public int icon, progressMax, progress;
    public String title, text, channel;
    public boolean indeterminate;
    /** The long text of a notice given a BigTextStyle. */
    public String bigText;

    public String getShortcutId() { return shortcutId; }

    public LocusId getLocusId() { return locusId; }

    /** Stand-in: this records what it is given; build() gives the notice with those fields. */
    public static class Builder {
        private final Notification n = new Notification();
        public Builder(android.content.Context context, String channelId) { n.channel = channelId; }
        public Builder setSmallIcon(int icon) { n.icon = icon; return this; }
        public Builder setContentTitle(CharSequence title) { n.title = title == null ? null : title.toString(); return this; }
        public Builder setContentText(CharSequence text) { n.text = text == null ? null : text.toString(); return this; }
        public Builder setContentIntent(PendingIntent intent) { n.contentIntent = intent; return this; }
        public Builder setOngoing(boolean on) { n.flags = on ? n.flags | 2 : n.flags & ~2; return this; }
        public Builder setOnlyAlertOnce(boolean on) { n.flags = on ? n.flags | 8 : n.flags & ~8; return this; }
        public Builder setAutoCancel(boolean on) { n.flags = on ? n.flags | 16 : n.flags & ~16; return this; }
        public Builder setProgress(int max, int progress, boolean indeterminate) {
            n.progressMax = max;
            n.progress = progress;
            n.indeterminate = indeterminate;
            return this;
        }
        public Builder setCategory(String category) { n.category = category; return this; }
        public Builder setWhen(long when) { n.when = when; return this; }
        public Builder setShowWhen(boolean show) { return this; }
        public Builder setStyle(Style style) { n.bigText = style == null ? null : style.bigText; return this; }
        public Notification build() { return n; }
    }

    /** Stand-in: a style the notice is given; the big text is what the tests read. */
    public abstract static class Style {
        protected String bigText;
    }

    public static class BigTextStyle extends Style {
        public BigTextStyle bigText(CharSequence text) {
            this.bigText = text == null ? null : text.toString();
            return this;
        }
    }

    public static class MessagingStyle {
        public static class Message implements Parcelable {
            private final CharSequence text;
            private final long timestamp;
            private final Person sender;

            public Message(CharSequence text, long timestamp, Person sender) {
                this.text = text;
                this.timestamp = timestamp;
                this.sender = sender;
            }

            public CharSequence getText() { return text; }

            public long getTimestamp() { return timestamp; }

            public Person getSenderPerson() { return sender; }

            public static List<Message> getMessagesFromBundleArray(Parcelable[] bundles) {
                List<Message> out = new ArrayList<>();
                for (Parcelable p : bundles) if (p instanceof Message) out.add((Message) p);
                return out;
            }
        }
    }
}
