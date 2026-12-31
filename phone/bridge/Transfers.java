// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
import java.io.*;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import org.json.*;

/**
 * The verbs put, get, photos and clip. Nothing here is Android: what needs the phone goes through Device, so
 * this file runs as it is in the tests on a computer.
 *
 * Bytes travel on a data stream of their own, opened with the one-time ticket in the request:
 *   put        computer: size bytes, then the SHA-256 (32 bytes). Answer on the control stream.
 *   get        phone: one line {name,size,mime}, size bytes, SHA-256.
 *   photos     phone: per item one line {id,kind,name,when,size,thumb} and thumb bytes, then {"end":true}.
 *   clip read  phone: one line {size}, then the text. clip set: computer sends size bytes.
 * Where the phone sends, it waits for the computer to close.
 *
 * No path, file name or pattern from the computer chooses a folder: "to" picks the downloads or the folder of a loaded
 * option, which must be inside the program's own folder; an item is a number that must be a picture or a PDF, and a
 * name is reduced to a name.
 */
final class Transfers {

    /** A picture or PDF the phone has listed. */
    static final class Item {
        String id, name, mime, path;
        long when, size;
        boolean pdf() { return "application/pdf".equals(mime); }
    }

    static final class Source {
        final InputStream in;
        final long size;
        Source(InputStream in, long size) { this.in = in; this.size = size; }
    }

    static final class Clip {
        final String text;             // null when what was copied is not text
        final boolean sensitive;
        final long stamp;              // when it was copied, 0 when the phone does not say
        Clip(String text, boolean sensitive, long stamp) { this.text = text; this.sensitive = sensitive; this.stamp = stamp; }
    }

    /** What only the phone can do. */
    interface Device {
        File downloads();
        boolean index(File f);                                   // tell the phone, and see that it lists the file
        List<Item> newest(int max) throws Exception;
        Item item(String id) throws Exception;                   // null unless it is a picture or a PDF
        Source open(Item it) throws Exception;
        byte[] preview(Item it);                                 // small JPEG, or null
        void toJpeg(Item it, File out) throws Exception;
        Clip clip() throws Exception;                            // null when the clipboard is empty
        void setClip(String text) throws Exception;
        void watchClip(Runnable changed) throws Exception;
    }

    static final Set<String> VERBS = new HashSet<>(Arrays.asList("put", "get", "photos", "clip"));
    static final long MAX_PUT = 4L << 30, MAX_GET = 2L << 30, SPARE = 64L << 20;
    static final int MAX_ITEMS = 40, MAX_PREVIEW = 200_000, CLIP_MAX = 102_400, NAME_BYTES = 200;
    static final int STALL = 60_000;
    static final Pattern TICKET = Pattern.compile("[0-9a-f]{32}");
    static final Pattern ITEM = Pattern.compile("(img|doc):[0-9]{1,18}");
    static final Pattern PART = Pattern.compile("\\.pocketside-[0-9a-f]{8,32}\\.part");
    static final Pattern CONVERTED = Pattern.compile("conv-[0-9a-f]{8,32}\\.jpg");

    private final Device dev;
    private final File scratch;                                   // our own folder, for converted pictures and installs
    private final ThreadPoolExecutor heavy = pool(8), quick = pool(16);
    private final Object naming = new Object(), clipLock = new Object();
    private Socket watcher;                                       // the control connection that asked for changes
    private boolean listening;
    private long lastStamp;
    private String lastSet;                                       // what we put there ourselves: not to be echoed

    Transfers(Device dev, File scratch) { this.dev = dev; this.scratch = scratch; }

    private static ThreadPoolExecutor pool(int waiting) {
        ThreadPoolExecutor p = new ThreadPoolExecutor(2, 2, 30, TimeUnit.SECONDS, new ArrayBlockingQueue<>(waiting));
        p.allowCoreThreadTimeOut(true);
        return p;
    }

    /** Remove what broken transfers left behind. Only names that we make ourselves. */
    void cleanup() {
        sweep(dev.downloads(), PART);
        sweep(scratch, CONVERTED);
        sweepTree(scratch, PART);                      // option folders too, at the program's start
    }

    private static void sweepTree(File dir, Pattern ours) {
        sweep(dir, ours);
        String[] all = dir.list();
        if (all == null) return;
        for (String name : all) {
            File f = new File(dir, name);
            if (!Files.isSymbolicLink(f.toPath()) && f.isDirectory()) sweepTree(f, ours);
        }
    }

    private static void sweep(File dir, Pattern ours) {
        String[] all = dir.list();
        if (all == null) return;
        int n = 0;
        for (String name : all)
            if (ours.matcher(name).matches() && new File(dir, name).delete()) n++;
        if (n > 0) Bridge.log("removed " + n + " leftover(s) of broken transfers");
    }

    /** Removes the partly written files of broken transfers from a folder. */
    static void sweepParts(File dir) { sweep(dir, PART); }

    // ---------- the requests

    /** Called in turn on the control thread. Everything slow goes to a pool. */
    void handle(String verb, String id, JSONObject m) {
        try {
            switch (verb) {
                case "put": {
                    if (!only(m, "name", "size", "ticket", "to")) break;
                    String name = text(m, "name", 2000), to = text(m, "to", 20), ticket = ticket(m);
                    long size = number(m, "size", MAX_PUT);
                    if (name == null || ticket == null || size < 0 || !("downloads".equals(to) || Options.folder(to) != null)) break;
                    if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
                    run(heavy, id, () -> put(id, name, size, ticket, to));
                    return;
                }
                case "get": {
                    if (!only(m, "item", "ticket")) break;
                    String item = text(m, "item", 40), ticket = ticket(m);
                    if (item == null || !ITEM.matcher(item).matches() || ticket == null) break;
                    run(heavy, id, () -> get(id, item, ticket));
                    return;
                }
                case "photos": {
                    if (!only(m, "max", "ticket")) break;
                    String ticket = ticket(m);
                    long max = number(m, "max", MAX_ITEMS);
                    if (ticket == null || max < 1) break;
                    run(quick, id, () -> photos(id, (int) max, ticket));
                    return;
                }
                case "clip": {
                    String op = text(m, "op", 10);
                    if ("watch".equals(op) && only(m, "op", "on") && m.opt("on") instanceof Boolean) {
                        boolean on = m.optBoolean("on");
                        Socket now = Bridge.control;
                        run(quick, id, () -> watch(id, on, now));
                        return;
                    }
                    if ("read".equals(op) && only(m, "op", "ticket")) {
                        String ticket = ticket(m);
                        if (ticket == null) break;
                        run(quick, id, () -> readClip(id, ticket));
                        return;
                    }
                    if ("set".equals(op) && only(m, "op", "ticket", "size")) {
                        String ticket = ticket(m);
                        long size = number(m, "size", CLIP_MAX);
                        if (ticket == null || size < 1) break;
                        if (!Bridge.firstTime(id)) { Bridge.no(id, "repeat"); return; }
                        run(quick, id, () -> setClip(id, (int) size, ticket));
                        return;
                    }
                    break;
                }
            }
            Bridge.no(id, "bad_argument");
        } catch (Exception e) {
            Bridge.log("request failed: " + e.getClass().getSimpleName());
            Bridge.no(id, "failed");
        }
    }

    private interface Job { void run() throws Exception; }

    private void run(ThreadPoolExecutor on, String id, Job job) {
        try {
            on.execute(() -> {
                try { job.run(); }
                catch (Throwable e) {                          // also out of memory: the computer must hear
                    Bridge.log("transfer failed: " + e.getClass().getSimpleName());
                    Bridge.no(id, "failed");
                }
            });
        } catch (RejectedExecutionException e) {
            Bridge.no(id, "busy");
        }
    }

    /** A verb takes its own fields and no others. */
    static boolean only(JSONObject m, String... fields) {
        Set<String> ok = new HashSet<>(Arrays.asList(fields));
        ok.add("id");
        ok.add("do");
        for (Iterator<String> k = m.keys(); k.hasNext(); ) if (!ok.contains(k.next())) return false;
        return true;
    }

    private static String text(JSONObject m, String key, int max) {
        Object o = m.opt(key);
        return o instanceof String && !((String) o).isEmpty() && ((String) o).length() <= max ? (String) o : null;
    }

    private static String ticket(JSONObject m) {
        String t = text(m, "ticket", 32);
        return t != null && TICKET.matcher(t).matches() ? t : null;
    }

    private static long number(JSONObject m, String key, long max) {
        Object o = m.opt(key);
        if (!(o instanceof Integer || o instanceof Long)) return -1;
        long v = ((Number) o).longValue();
        return v >= 0 && v <= max ? v : -1;
    }


    // ---------- data streams

    /** A data stream that is closed when nothing moves on it for STALL. */
    private static final class Stream extends TimerTask implements Closeable {
        final Socket s;
        final InputStream in;
        final OutputStream out;
        private final Timer timer;                    // only once the link is up: a failed dial leaves no thread
        private volatile long moved = System.nanoTime();

        Stream(String ticket) throws IOException {
            s = Bridge.dial(Bridge.obj("v", 1, "who", "bridge", "stream", "data", "ticket", ticket));
            try {
                s.setSoTimeout(STALL);
                in = s.getInputStream();
                out = s.getOutputStream();
            } catch (IOException | RuntimeException e) {
                s.close();
                throw e;
            }
            timer = new Timer(true);
            timer.schedule(this, 5000, 5000);
        }

        void moved() { moved = System.nanoTime(); }

        @Override public void run() {
            if (System.nanoTime() - moved > STALL * 1_000_000L) try { s.close(); } catch (IOException ignored) { }
        }

        void line(JSONObject o) throws IOException {
            out.write((o + "\n").getBytes(StandardCharsets.UTF_8));
        }

        /** Everything is written: wait until the computer has it all and closes. */
        void finish() throws IOException {
            out.flush();
            try {
                byte[] rest = new byte[64];
                while (in.read(rest) >= 0) moved();
            } catch (IOException ignored) { }              // an abrupt close: the computer checks the sum
        }

        @Override public void close() {
            timer.cancel();
            try { s.close(); } catch (IOException ignored) { }
        }
    }

    private static final class Cut extends IOException { Cut() { super("cut"); } }

    private static byte[] exactly(InputStream in, int n) throws IOException {
        byte[] b = new byte[n];
        for (int at = 0, got; at < n; at += got) {
            got = in.read(b, at, n - at);
            if (got < 0) throw new Cut();
        }
        return b;
    }

    // ---------- put: to the phone

    private void put(String id, String raw, long size, String ticket, String to) throws Exception {
        boolean ours = !"downloads".equals(to);            // an option's folder: the name is made here, not given
        File dir = ours ? Options.folder(to) : dev.downloads();
        if (dir == null) { Bridge.no(id, "failed"); return; }     // the option went since the request was checked
        dir.mkdirs();
        if (ours) privately(dir);
        if (!dir.isDirectory()) { Bridge.no(id, "failed"); return; }
        if (dir.getUsableSpace() < size + SPARE) { Bridge.no(id, "no_space"); return; }
        final Path expected;
        try { expected = dir.toPath().toRealPath(); }
        catch (IOException e) { Bridge.no(id, "failed"); return; }
        File part = new File(dir, ".pocketside-" + id + ".part");
        String name = safeName(raw);
        OutputStream file = null;
        try {
            try {
                file = Files.newOutputStream(part.toPath(), StandardOpenOption.CREATE_NEW,
                        StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS);
            } catch (IOException e) {
                Bridge.no(id, writeFault(dir, e));
                return;
            }
            if (!sameFolder(dir, expected)) { part.delete(); Bridge.no(id, "failed"); return; }
            try (OutputStream out = file; Stream s = new Stream(ticket)) {
                file = null;
                MessageDigest sum = MessageDigest.getInstance("SHA-256");
                byte[] b = new byte[65536];
                for (long left = size; left > 0; ) {
                    int n = s.in.read(b, 0, (int) Math.min(b.length, left));
                    if (n < 0) throw new Cut();
                    s.moved();
                    try { out.write(b, 0, n); }
                    catch (IOException e) {
                        String why = writeFault(dir, e);
                        part.delete();
                        Bridge.no(id, why);
                        return;
                    }
                    sum.update(b, 0, n);
                    left -= n;
                }
                byte[] want = exactly(s.in, 32);
                if (!MessageDigest.isEqual(want, sum.digest())) {
                    part.delete();                          // gone before the computer is told
                    Bridge.no(id, "checksum");
                    return;
                }
                if (!sameFolder(dir, expected)) { part.delete(); Bridge.no(id, "failed"); return; }
                if (ours) {
                    String named = UUID.randomUUID().toString().replace("-", "").substring(0, 16);
                    Files.move(part.toPath(), new File(dir, named + ".apk").toPath());
                    Bridge.ok(id, "file", named);
                    return;
                }
                File target = named(part, dir, name);
                Bridge.ok(id, "name", target.getName(), "listed", dev.index(target));
            }
        } catch (IOException e) {
            Bridge.log("file from the computer broke off: " + e.getClass().getSimpleName());
            part.delete();
            Bridge.no(id, "cut");
        } finally {
            if (file != null) try { file.close(); } catch (IOException ignored) { }
            part.delete();                                 // gone already when it was renamed
        }
    }

    /** True while the folder is still the real folder it was when the part was opened. */
    private static boolean sameFolder(File dir, Path expected) {
        try { return dir.toPath().toRealPath().equals(expected); }
        catch (IOException e) { return false; }
    }

    private File named(File part, File dir, String name) throws IOException {
        synchronized (naming) {                            // two transfers must not pick the same free name
            File target = free(dir, name);
            Files.move(part.toPath(), target.toPath());    // refuses to replace a file
            return target;
        }
    }

    /** A file out of our own folder goes to Downloads after all, as a file that was sent: whether it is listed there. */
    boolean keep(File from, String raw) throws Exception {
        File dir = dev.downloads(), part = new File(dir, ".pocketside-" + UUID.randomUUID().toString().substring(0, 8) + ".part");
        try {
            Files.copy(from.toPath(), part.toPath());      // another part of the disk: this takes a moment
            File target = named(part, dir, safeName(raw));
            from.delete();
            return dev.index(target);
        } finally {
            part.delete();
        }
    }

    /** Only this program's user may look into it. */
    static void privately(File dir) throws IOException {
        Files.setPosixFilePermissions(dir.toPath(), PosixFilePermissions.fromString("rwx------"));
    }

    private static String writeFault(File dir, IOException e) {
        String m = String.valueOf(e.getMessage());
        return m.contains("ENOSPC") || m.contains("No space") || m.contains("Quota") || m.contains("too large")
                || dir.getUsableSpace() < (1 << 20) ? "no_space" : "failed";
    }

    /** A name, never a path, that the phone's storage accepts and that is not hidden. */
    static String safeName(String raw) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < raw.length(); ) {
            int c = raw.codePointAt(i);
            i += Character.charCount(c);
            if (c == 0x200E || c == 0x200F || (c >= 0x202A && c <= 0x202E) || (c >= 0x2066 && c <= 0x2069)) continue;
            if (Character.isISOControl(c) || (c >= 0xD800 && c <= 0xDFFF) || c == 0x2028 || c == 0x2029
                    || "\"*/:<>?\\|".indexOf(c) >= 0) c = '_';
            b.appendCodePoint(c);
        }
        String s = b.toString().trim();
        while (s.endsWith(".") || s.endsWith(" ")) s = s.substring(0, s.length() - 1);
        if (s.startsWith(".")) s = "_" + s.substring(1);    // also keeps clear of our own temporary names
        return s.isEmpty() ? "file" : fit(s, "");
    }

    /** stem + mark + ending, cut so that it stays within NAME_BYTES. */
    private static String fit(String name, String mark) {
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 && name.length() - dot <= 16 ? name.substring(0, dot) : name;
        String end = name.substring(stem.length());
        while (!stem.isEmpty() && (stem + mark + end).getBytes(StandardCharsets.UTF_8).length > NAME_BYTES)
            stem = stem.substring(0, stem.offsetByCodePoints(stem.length(), -1));
        return stem + mark + end;
    }

    static File free(File dir, String name) throws IOException {
        File f = new File(dir, name);
        for (int n = 2; Files.exists(f.toPath(), LinkOption.NOFOLLOW_LINKS); n++) {
            if (n > 9999) throw new IOException("too many files of that name");
            f = new File(dir, fit(name, " (" + n + ")"));
        }
        return f;
    }

    // ---------- get: from the phone

    private void get(String id, String item, String ticket) throws Exception {
        Item it = dev.item(item);
        if (it == null) { Bridge.no(id, "not_found"); return; }
        String name = safeName(it.name == null ? "" : it.name), mime = it.mime;
        File converted = null;
        try {
            Source src;
            if ("image/heic".equals(mime) || "image/heif".equals(mime)) {
                converted = new File(scratch, "conv-" + id + ".jpg");
                try { dev.toJpeg(it, converted); }
                catch (Exception | OutOfMemoryError e) {
                    Bridge.log("could not convert a picture: " + e.getClass().getSimpleName());
                    Bridge.no(id, "convert_failed");
                    return;
                }
                src = new Source(new FileInputStream(converted), converted.length());
                int dot = name.lastIndexOf('.');
                name = fit((dot > 0 ? name.substring(0, dot) : name) + ".jpg", "");
                mime = "image/jpeg";
            } else {
                src = dev.open(it);
            }
            try (InputStream in = src.in) {
                if (src.size < 0 || src.size > MAX_GET) { Bridge.no(id, "too_big"); return; }
                try (Stream s = new Stream(ticket)) {
                    s.line(Bridge.obj("name", name, "size", src.size, "mime", mime));
                    MessageDigest sum = MessageDigest.getInstance("SHA-256");
                    byte[] b = new byte[65536];
                    for (long left = src.size; left > 0; ) {
                        int n = in.read(b, 0, (int) Math.min(b.length, left));
                        if (n < 0) { Bridge.no(id, "changed"); return; }
                        s.out.write(b, 0, n);
                        s.moved();
                        sum.update(b, 0, n);
                        left -= n;
                    }
                    s.out.write(sum.digest());
                    s.finish();
                    Bridge.ok(id);
                } catch (IOException e) {
                    Bridge.log("file to the computer broke off: " + e.getClass().getSimpleName());
                    Bridge.no(id, "cut");
                }
            }
        } finally {
            if (converted != null) converted.delete();
        }
    }

    // ---------- photos: the newest pictures and PDFs

    private void photos(String id, int max, String ticket) throws Exception {
        List<Item> items = dev.newest(max);
        try (Stream s = new Stream(ticket)) {
            int n = pictures(s, items, max);
            s.line(Bridge.obj("end", true));
            s.finish();
            Bridge.ok(id, "count", n);
        } catch (IOException e) {
            Bridge.no(id, "cut");
        }
    }

    /** One line and its preview for each of the first max items. */
    private int pictures(Stream s, List<Item> items, int max) throws IOException {
        int n = 0;
        for (Item it : items) {
            if (n >= max) break;
            byte[] small = null;
            if (!it.pdf()) try { small = dev.preview(it); } catch (Exception | OutOfMemoryError ignored) { }
            if (small == null || small.length > MAX_PREVIEW) small = new byte[0];
            String name = it.name == null ? "" : it.name;
            if (name.length() > 200) name = name.substring(0, 200);
            s.line(Bridge.obj("id", it.id, "kind", it.pdf() ? "pdf" : "image", "name", name,
                    "when", it.when, "size", it.size, "thumb", small.length));
            s.out.write(small);
            s.out.flush();
            s.moved();
            n++;
        }
        return n;
    }

    // ---------- clipboard: text only, never while locked, never what is marked sensitive, no echo

    private static byte[] small(String text) {
        if (text == null || text.isEmpty() || text.length() > CLIP_MAX) return null;
        byte[] b = text.getBytes(StandardCharsets.UTF_8);
        return b.length <= CLIP_MAX ? b : null;
    }

    private void watch(String id, boolean on, Socket asked) throws Exception {
        synchronized (clipLock) {
            watcher = null;
            lastSet = null;
            if (on) {
                if (!listening) { dev.watchClip(this::changed); listening = true; }
                Clip c = LockState.locked() ? null : dev.clip();   // what is there already is not a change
                lastStamp = c == null ? 0 : c.stamp;
                watcher = asked;
            }
        }
        Bridge.ok(id);
    }

    /** The phone's clipboard changed. Only the fact crosses; the computer then asks for the text. */
    private void changed() {
        try {
            quick.execute(() -> {
                try {
                    synchronized (clipLock) {
                        if (watcher == null || watcher != Bridge.control || LockState.locked()) return;
                        Clip c = dev.clip();
                        if (c == null) { lastSet = null; return; }
                        if (c.stamp != 0 && c.stamp == lastStamp) return;       // told twice of one copy
                        lastStamp = c.stamp;
                        boolean ours = c.text != null && c.text.equals(lastSet);
                        lastSet = null;
                        if (ours || c.sensitive || small(c.text) == null) return;
                    }
                    Bridge.send(Bridge.obj("type", "clip"));
                } catch (Exception e) {
                    Bridge.log("clipboard change not read: " + e.getClass().getSimpleName());
                }
            });
        } catch (RejectedExecutionException ignored) { }    // a flood of changes: the next one counts
    }

    private void readClip(String id, String ticket) throws Exception {
        if (LockState.locked()) { Bridge.no(id, "locked"); return; }
        Clip c = dev.clip();
        if (c != null && c.sensitive) { Bridge.no(id, "sensitive"); return; }
        if (c == null || c.text == null || c.text.isEmpty()) { Bridge.no(id, "empty"); return; }
        byte[] b = small(c.text);
        if (b == null) { Bridge.no(id, "too_big"); return; }
        try (Stream s = new Stream(ticket)) {
            s.line(Bridge.obj("size", b.length));
            s.out.write(b);
            s.finish();
            Bridge.ok(id);
        } catch (IOException e) {
            Bridge.no(id, "cut");
        }
    }

    private void setClip(String id, int size, String ticket) throws Exception {
        if (LockState.locked()) { Bridge.no(id, "locked"); return; }
        try (Stream s = new Stream(ticket)) {
            String text;
            try {
                text = StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                        .decode(ByteBuffer.wrap(exactly(s.in, size))).toString();
            } catch (java.nio.charset.CharacterCodingException e) { Bridge.no(id, "bad_argument"); return; }
            if (LockState.locked()) { Bridge.no(id, "locked"); return; }
            synchronized (clipLock) {
                lastSet = text;
                dev.setClip(text);
            }
            Bridge.ok(id);
        } catch (IOException e) {
            Bridge.no(id, "cut");
        }
    }
}
