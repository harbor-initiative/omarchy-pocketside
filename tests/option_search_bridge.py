#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The search option's phone part: hello loads Option_search and offers search only when the find program's check
answered, and greet asks again; find takes exactly word/max/ticket, refuses bad words, a missing scope and a
repeated id; one search at a time gives busy; the word is only on the program's standard input and in no argument,
log, error or file name; the phone lock is asked before the program, after it and before the first preview line, and a
locked phone gives no picture; found ids are numbers 1..60 used once, pictures only, and a preview over 200 KB is sent
as none; the program is killed at 7 s and its output is capped; the Gallery answer walk keeps only whole picture
links once in order, counts videos for most, limits depth/values/length and maps its errors without its text."""
import json
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()

STAND_IN = r'''import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import org.json.*;

final class SearchDevice implements Search.Device {
    private static final File PHONE = new File(System.getenv("PK_PHONE"));

    private static JSONObject read(String name) {
        try { return new JSONObject(new String(Files.readAllBytes(new File(PHONE, name).toPath()), StandardCharsets.UTF_8)); }
        catch (Exception e) { return new JSONObject(); }
    }
    private static void write(String name, JSONObject o) throws IOException {
        Files.write(new File(PHONE, name).toPath(), o.toString().getBytes(StandardCharsets.UTF_8));
    }
    public boolean locked() { return read("search-lock.json").optBoolean("locked", false); }
    public List<Search.Item> found(List<Long> ids) throws Exception {
        JSONObject cfg = read("search-found.json");
        write("search-found-ids.json", new JSONObject().put("ids", new JSONArray(ids)));
        if (cfg.optBoolean("lock_after_found", false)) write("search-lock.json", new JSONObject().put("locked", true));
        List<Search.Item> out = new ArrayList<>();
        JSONArray a = cfg.optJSONArray("items");
        if (a != null) for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            long n = o == null ? -1 : o.optLong("n", -1);
            if (ids.contains(n)) out.add(new Search.Item("img:" + n, o.optString("name", ""), o.optLong("when", 0)));
        }
        return out;
    }
    public byte[] preview(Search.Item it) {
        JSONObject cfg = read("search-preview.json");
        int size = cfg.has("size") ? cfg.optInt("size") : 4;
        if (size < 0) return null;
        byte[] b = new byte[size];
        if (size >= 4) { b[0] = (byte) 0xff; b[1] = (byte) 0xd8; b[2] = (byte) 0xff; b[3] = (byte) 0xd9; }
        return b;
    }
}
'''

APP = r'''#!%(py)s
import json, os, sys, time
from pathlib import Path
phone = Path(os.environ.get("PK_PHONE", "."))
calls = Path(os.environ.get("PK_CALLS", "."))
calls.mkdir(parents=True, exist_ok=True)
with open(calls / "app.log", "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "cls": os.environ.get("CLASSPATH", "")}) + "\n")
raw = sys.stdin.readline()
with open(calls / "stdin.log", "a") as f:
    f.write(raw)
try:
    m = json.loads(raw)
except Exception:
    print('{"ok":false,"error":"failed"}')
    sys.exit(0)
if m.get("do") == "check":
    if (phone / "check-ok").exists() and (phone / "check-ok").read_text().strip() == "0":
        print('{"ok":false,"error":"failed"}')
    else:
        print('{"ok":true}')
elif m.get("do") == "find":
    if (phone / "find-sleep").exists():
        time.sleep(float((phone / "find-sleep").read_text().strip()))
    if (phone / "find-lock-after").exists():
        (phone / "search-lock.json").write_text('{"locked":true}')
    if (phone / "find-rubbish").exists():
        sys.stdout.write("x" * 70000 + "\n")
        sys.stdout.flush()
        sys.exit(0)
    ans = (phone / "find-answer.json").read_text() if (phone / "find-answer.json").exists() else '{"ok":true,"ids":[]}'
    print(ans)
else:
    print('{"ok":false,"error":"failed"}')
'''

work = Path(tempfile.mkdtemp(prefix="option-search-bridge-", dir=str(J.scratch())))
(work / "SearchDevice.java").write_text(STAND_IN)
h = hub.Hub().start(options=[])
py = sys.executable
ap = h.root / "bin" / "app_process"
ap.write_text(APP.replace("%(py)s", py))
ap.chmod(0o755)
h.install("search", [HERE.parent / "options" / "search" / "phone" / "Search.java", work / "SearchDevice.java"])


def app_log():
    p = h.calls / "app.log"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def stdin_log():
    p = h.calls / "stdin.log"
    return p.read_text().splitlines() if p.exists() else []


def found_ids():
    p = h.phone / "search-found-ids.json"
    return json.loads(p.read_text())["ids"] if p.exists() else None


def send_find(word="receipt", max_n=24, rid=None, ticket=None, extra=None):
    rid = rid or secrets.token_hex(16)
    ticket = ticket or secrets.token_hex(16)
    m = {"id": rid, "do": "find", "word": word, "max": max_n, "ticket": ticket}
    if extra:
        m.update(extra)
    h.send(m)
    return rid, ticket


def read_stream(sock, timeout=6):
    sock.settimeout(timeout)
    buf = b""
    items = []
    end = None

    def need(n):
        nonlocal buf
        while len(buf) < n:
            piece = sock.recv(65536)
            if not piece:
                raise IOError("stream ended")
            buf += piece

    while end is None:
        while b"\n" not in buf:
            piece = sock.recv(65536)
            if not piece:
                raise IOError("stream ended before a line")
            buf += piece
        line, buf = buf.split(b"\n", 1)
        d = json.loads(line)
        if d.get("end") is True:
            end = d
            break
        n = d.get("thumb")
        if type(n) is not int or n < 0:
            raise IOError("bad thumb length")
        need(n)
        thumb, buf = buf[:n], buf[n:]
        items.append((d, thumb))
    return items, end


def take_stream(h, rid, ticket, timeout=8):
    h.wait(lambda: ticket in h.tickets or rid in h.replies, timeout)
    with h.cond:
        sock = h.tickets.pop(ticket, None)
    return sock


def one_find(h, word="receipt", max_n=24, answer=None, found=None, lock=False):
    if answer is not None:
        h.phone_file("find-answer.json", answer)
    if found is not None:
        h.phone_file("search-found.json", found)
    h.phone_file("search-lock.json", {"locked": lock})
    rid, ticket = send_find(word, max_n)
    sock = take_stream(h, rid, ticket)
    items, end = ([], None)
    if sock is not None:
        items, end = read_stream(sock)
        sock.close()
    ans = h.answer(rid, 6)
    return ans, items, end, sock


try:
    # 1. can only when the check answered; greet asks again
    h.phone_file("check-ok", "0")
    r = h.ask("hello", options=["search"], limit=10)
    L.check("hello loads Option_search; a failed check offers no search and no failed entry",
            r and r.get("ok") is True and r.get("failed") == [] and "search" not in (r.get("can") or []), r)
    h.phone_file("check-ok", "1")
    r = h.ask("hello", options=["search"], limit=10)
    L.check("a second hello's greet checks again and adds search to can",
            r and "search" in (r.get("can") or []) and r.get("failed") == [], r)
    p = h.ask("ping")
    L.check("ping lists search in can", p and "search" in (p.get("can") or []), p)

    word = "zqmadeup"
    before = len(app_log())

    # 2. fields: only word, max, ticket; bad words and values refused before the program
    bads = [
        ("61-char word", dict(word="x" * 61)),
        ("control char", dict(word="a\x07b")),
        ("direction char", dict(word="a\u202eb")),
        ("only spaces", dict(word="   ")),
        ("leading space", dict(word=" receipt")),
        ("trailing space", dict(word="receipt ")),
        ("not a string", dict(word=5)),
        ("missing word", dict(word=None)),
        ("max 0", dict(max_n=0)),
        ("max 25", dict(max_n=25)),
        ("max string", dict(max_n="24")),
        ("short ticket", dict(ticket="abc")),
        ("extra scope", dict(extra={"scope": "all"})),
        ("extra field", dict(extra={"x": 1})),
    ]
    for label, kw in bads:
        rid = secrets.token_hex(16)
        ticket = kw.pop("ticket", secrets.token_hex(16))
        extra = kw.pop("extra", None)
        word_arg = kw.pop("word", "receipt")
        max_arg = kw.pop("max_n", 24)
        if word_arg is None:
            m = {"id": rid, "do": "find", "max": max_arg, "ticket": ticket}
        else:
            m = {"id": rid, "do": "find", "word": word_arg, "max": max_arg, "ticket": ticket}
        if extra:
            m.update(extra)
        h.send(m)
        ans = h.answer(rid)
        L.check(f"find refuses {label}: bad_argument", ans and ans.get("ok") is False
                and ans.get("error") == "bad_argument", ans)
    L.check("none of the refused finds ran the program", len(app_log()) == before, len(app_log()) - before)
    L.check("the phone has not recorded a found lookup", found_ids() is None)

    # 3. a good search: stream lines, previews, answer, word only on the stdin, classpath the dexes
    h.phone_file("find-answer.json", {"ok": True, "ids": [11, 12], "most": False})
    h.phone_file("search-found.json", {"items": [{"n": 11, "name": "One.jpg", "when": 1700000000},
                                                 {"n": 12, "name": "Two.jpg", "when": 1700000001}]})
    h.phone_file("search-preview.json", {"size": 4})
    h.phone_file("search-lock.json", {"locked": False})
    stdin_before = len(stdin_log())
    ans, items, end, sock = one_find(h, word, 24)
    L.check("find answers ok with count and total",
            ans and ans.get("ok") is True and ans.get("count") == 2 and ans.get("total") == 2, ans)
    L.check("the data stream has one image line and its preview each, then the end line",
            len(items) == 2 and items[0][0]["id"] == "img:11" and items[0][0]["kind"] == "image"
            and items[0][0]["name"] == "One.jpg" and items[0][0]["when"] == 1700000000
            and items[0][1] == b"\xff\xd8\xff\xd9" and items[1][0]["id"] == "img:12"
            and end == {"end": True, "total": 2, "more": False}, (items, end))
    L.check("the picture lookup got exactly the Gallery's numbers",
            found_ids() == [11, 12], found_ids())
    al = app_log()[-1]
    L.check("the word is on standard input only, never in the program arguments",
            stdin_log()[-1].strip().count(word) == 1
            and all(word not in a for a in al["args"])
            and "option-search.dex" in al["cls"] and "bridge.dex" in al["cls"], (al, stdin_log()[-1]))
    L.check("the bridge log has only fixed words and the count line, never the word",
            "find: 2 of 2 in " in h.log() and word not in h.log(), h.log()[-300:])

    # 4. bad ids from the program: 19 digits, duplicates, too many, not numbers -> failed
    for label, ids in (("19-digit number", [1000000000000000000]),
                       ("duplicate ids", [5, 5]),
                       ("more than 60 ids", list(range(1, 62))),
                       ("string id", ["5"])):
        h.phone_file("find-answer.json", {"ok": True, "ids": ids})
        h.phone_file("search-found.json", {"items": []})
        h.phone_file("search-lock.json", {"locked": False})
        rid, ticket = send_find("receipt")
        ans = h.answer(rid, 6)
        L.check(f"break: {label} in the Gallery's ids is failed, no picture",
                ans and ans.get("ok") is False and ans.get("error") == "failed" and ticket not in h.tickets, ans)

    # 5. the program's errors are mapped, its unknown text dropped
    for label, errbody, want, logword in (
            ("locked", {"ok": False, "error": "locked"}, "locked", "find: locked"),
            ("missing", {"ok": False, "error": "missing"}, "missing", "find: missing"),
            ("failed", {"ok": False, "error": "failed"}, "failed", "find: failed"),
            ("unknown error with word", {"ok": False, "error": "receipt zqmadeup"}, "failed", "find: failed")):
        h.phone_file("find-answer.json", errbody)
        h.phone_file("search-lock.json", {"locked": False})
        rid, ticket = send_find("receipt")
        ans = h.answer(rid, 6)
        L.check(f"break: a {label} answer from the program gives {want} and no word",
                ans and ans.get("ok") is False and ans.get("error") == want
                and "zqmadeup" not in json.dumps(ans) and logword in h.log()
                and "zqmadeup" not in h.log(), ans)
    L.check("break: the Gallery's error text with the word never reaches the computer or the log",
            "zqmadeup" not in json.dumps(ans) and "zqmadeup" not in h.log(), ans)

    # 6. lock before the program: no picture and the program is not run
    h.phone_file("search-lock.json", {"locked": True})
    h.phone_file("find-answer.json", {"ok": True, "ids": [11]})
    before = len(app_log())
    rid, ticket = send_find("receipt")
    ans = h.answer(rid, 6)
    L.check("break: a locked phone before the program gives locked and no picture",
            ans and ans.get("ok") is False and ans.get("error") == "locked"
            and len(app_log()) == before and ticket not in h.tickets and "find: locked" in h.log(), ans)

    # 7. lock after the program
    h.phone_file("search-lock.json", {"locked": False})
    h.phone_file("find-lock-after", "1")
    h.phone_file("find-answer.json", {"ok": True, "ids": [11]})
    rid, ticket = send_find("receipt")
    ans = h.answer(rid, 6)
    L.check("break: a phone locked after the program gives locked and no picture",
            ans and ans.get("ok") is False and ans.get("error") == "locked"
            and ticket not in h.tickets, ans)
    (h.phone / "find-lock-after").unlink()

    # 8. lock before the first preview line (during the picture lookup)
    h.phone_file("search-lock.json", {"locked": False})
    h.phone_file("find-answer.json", {"ok": True, "ids": [11]})
    h.phone_file("search-found.json", {"lock_after_found": True,
                                       "items": [{"n": 11, "name": "One.jpg", "when": 1}]})
    rid, ticket = send_find("receipt")
    ans = h.answer(rid, 6)
    L.check("break: a phone locked while the pictures are looked up gives locked and no preview line",
            ans and ans.get("ok") is False and ans.get("error") == "locked"
            and ticket not in h.tickets and found_ids() == [11], ans)
    h.phone_file("search-found.json", {"items": [{"n": 11, "name": "One.jpg", "when": 1}]})

    # 9. preview over 200 KB is sent as none; id not found by rules is not sent
    h.phone_file("search-lock.json", {"locked": False})
    h.phone_file("find-answer.json", {"ok": True, "ids": [11, 12]})
    h.phone_file("search-found.json", {"items": [{"n": 11, "name": "One.jpg", "when": 1},
                                                 {"n": 12, "name": "Two.jpg", "when": 2}]})
    h.phone_file("search-preview.json", {"size": 200001})
    ans, items, end, sock = one_find(h, "receipt", 24)
    L.check("break: a preview over 200 KB is kept empty and the line says thumb 0",
            ans and ans.get("ok") is True and len(items) == 2
            and all(d["thumb"] == 0 and t == b"" for d, t in items), (ans, items))
    h.phone_file("search-preview.json", {"size": 4})

    # 10. one search at a time: busy while the first runs, then the same request id is repeat
    h.phone_file("find-sleep", "2")
    h.phone_file("find-answer.json", {"ok": True, "ids": [11], "most": False})
    h.phone_file("search-lock.json", {"locked": False})
    h.phone_file("search-found.json", {"items": [{"n": 11, "name": "One.jpg", "when": 1}]})
    rid1, ticket1 = send_find("receipt")
    time.sleep(0.25)
    rid2 = secrets.token_hex(16)
    h.send({"id": rid2, "do": "find", "word": "other", "max": 24, "ticket": secrets.token_hex(16)})
    ans2 = h.answer(rid2, 3)
    L.check("break: a second search while one runs is busy", ans2 and ans2.get("ok") is False
            and ans2.get("error") == "busy", ans2)
    sock1 = take_stream(h, rid1, ticket1, 8)
    if sock1 is not None:
        read_stream(sock1)
        sock1.close()
    ans1 = h.answer(rid1, 6)
    L.check("the first search finishes ok after the busy one", ans1 and ans1.get("ok") is True, ans1)
    (h.phone / "find-sleep").unlink()
    with h.cond:
        h.replies.pop(rid1, None)
    h.send({"id": rid1, "do": "find", "word": "receipt", "max": 24, "ticket": secrets.token_hex(16)})
    ansr = h.answer(rid1, 3)
    L.check("break: the same request id again is repeat", ansr and ansr.get("ok") is False
            and ansr.get("error") == "repeat", ansr)

    # 11. rubbish output is failed; the program killed at 7 s is failed
    h.phone_file("find-rubbish", "1")
    rid, ticket = send_find("receipt")
    ans = h.answer(rid, 6)
    L.check("break: rubbish over the output cap is failed and no picture",
            ans and ans.get("ok") is False and ans.get("error") == "failed" and ticket not in h.tickets, ans)
    (h.phone / "find-rubbish").unlink()
    h.phone_file("find-sleep", "30")
    t0 = time.monotonic()
    rid, ticket = send_find("receipt")
    ans = h.answer(rid, 10)
    elapsed = time.monotonic() - t0
    L.check("break: a program that never answers is killed at 7 s and the search is failed",
            ans and ans.get("ok") is False and ans.get("error") == "failed"
            and 6.0 <= elapsed <= 9.8, (ans, round(elapsed, 2)))
    (h.phone / "find-sleep").unlink()

    # 12. the program is not given the word in its arguments or the bridge log
    all_args = [a["args"] for a in app_log()]
    L.check("break: no program invocation anywhere has the word as an argument",
            all(word not in a for invocation in all_args for a in invocation), all_args[:3])
    L.check("break: the phone's log has no word and only fixed find lines",
            word not in h.log() and "receipt" not in h.log(), h.log()[-500:])

    # 13. SearchApp's walk over the Gallery's hostile answer, in a small JVM harness with test stubs
    stubs = work / "stubs"
    android = stubs / "android"
    for sub in ("app/appfunctions", "app/appsearch", "content", "os"):
        (android / sub).mkdir(parents=True, exist_ok=True)
    (android / "app/ActivityThread.java").write_text('''package android.app;
import android.content.Context;
public class ActivityThread { public Context getSystemContext() { throw new UnsupportedOperationException(); } }
''')
    (android / "app/appfunctions/AppFunctionException.java").write_text('''package android.app.appfunctions;
public final class AppFunctionException extends Exception {
    private final int code; private final String message;
    public AppFunctionException(int c, String m) { super(m); code = c; message = m; }
    public int getErrorCode() { return code; }
    public String getErrorMessage() { return message; }
}
''')
    (android / "app/appfunctions/AppFunctionManager.java").write_text('''package android.app.appfunctions;
import android.os.*;
import java.util.concurrent.Executor;
public final class AppFunctionManager {
    public void executeAppFunction(ExecuteAppFunctionRequest r, Executor e, CancellationSignal c,
            OutcomeReceiver<ExecuteAppFunctionResponse, AppFunctionException> o) { }
}
''')
    (android / "app/appfunctions/ExecuteAppFunctionRequest.java").write_text('''package android.app.appfunctions;
import android.app.appsearch.GenericDocument;
public final class ExecuteAppFunctionRequest {
    public static final class Builder {
        public Builder(String pkg, String function) { }
        public Builder setParameters(GenericDocument d) { return this; }
        public ExecuteAppFunctionRequest build() { return new ExecuteAppFunctionRequest(); }
    }
}
''')
    (android / "app/appfunctions/ExecuteAppFunctionResponse.java").write_text('''package android.app.appfunctions;
import android.app.appsearch.GenericDocument;
public final class ExecuteAppFunctionResponse {
    public GenericDocument getResultDocument() { return null; }
}
''')
    (android / "app/appsearch/GenericDocument.java").write_text('''package android.app.appsearch;
import java.util.*;
public class GenericDocument {
    private final Map<String, Object> props;
    public GenericDocument(Map<String, Object> p) { props = p; }
    public Set<String> getPropertyNames() { return props.keySet(); }
    public Object getProperty(String n) { return props.get(n); }
    public static class Builder<T extends Builder<T>> {
        private final Map<String, Object> props = new LinkedHashMap<>();
        public Builder(String ns, String id, String schema) { }
        @SuppressWarnings("unchecked") public T self() { return (T) this; }
        public T setPropertyString(String k, String v) { props.put(k, v); return self(); }
        public T setPropertyLong(String k, long v) { props.put(k, v); return self(); }
        public T setPropertyBoolean(String k, boolean v) { props.put(k, v); return self(); }
        public T setPropertyDocument(String k, GenericDocument d) { props.put(k, d); return self(); }
        public T setPropertyStringArray(String k, String[] v) { props.put(k, v); return self(); }
        public T setPropertyDocumentArray(String k, GenericDocument[] v) { props.put(k, v); return self(); }
        public GenericDocument build() { return new GenericDocument(props); }
    }
}
''')
    (android / "content/Context.java").write_text('package android.content;\npublic class Context { }\n')
    (android / "content/ContextWrapper.java").write_text('''package android.content;
public class ContextWrapper extends Context {
    public ContextWrapper(Context base) { }
}
''')
    (android / "content/AttributionSource.java").write_text('''package android.content;
public final class AttributionSource {
    public static final class Builder {
        public Builder(int uid) { }
        public Builder setPackageName(String p) { return this; }
        public AttributionSource build() { return new AttributionSource(); }
    }
}
''')
    (android / "os/IBinder.java").write_text('package android.os;\npublic interface IBinder { }\n')
    (android / "os/SystemClock.java").write_text('package android.os;\npublic final class SystemClock { public static void sleep(long ms) { } }\n')
    (android / "os/Looper.java").write_text('package android.os;\npublic final class Looper { public static void prepareMainLooper() { } public static void loop() { } }\n')
    (android / "os/CancellationSignal.java").write_text('package android.os;\npublic final class CancellationSignal { }\n')
    (android / "os/OutcomeReceiver.java").write_text('''package android.os;
public interface OutcomeReceiver<T, E extends Throwable> {
    void onResult(T result);
    void onError(E error);
}
''')
    (stubs / "TestFind.java").write_text(r'''import android.app.appfunctions.AppFunctionException;
import android.app.appsearch.GenericDocument;
import java.util.*;
import java.util.concurrent.TimeoutException;
import org.json.*;

public class TestFind {
    static void out(String name, boolean ok, String note) throws Exception {
        System.out.println("RESULT " + new JSONObject().put("name", name).put("ok", ok).put("note", note));
    }
    static GenericDocument doc(Object... kv) {
        GenericDocument.Builder<?> b = new GenericDocument.Builder<>("", "id", "s");
        for (int i = 0; i + 1 < kv.length; i += 2) {
            String k = (String) kv[i];
            Object v = kv[i + 1];
            if (v instanceof String) b.setPropertyString(k, (String) v);
            else if (v instanceof String[]) b.setPropertyStringArray(k, (String[]) v);
            else if (v instanceof GenericDocument) b.setPropertyDocument(k, (GenericDocument) v);
            else if (v instanceof GenericDocument[]) b.setPropertyDocumentArray(k, (GenericDocument[]) v);
            else if (v instanceof Long) b.setPropertyLong(k, ((Long) v).longValue());
            else if (v instanceof Boolean) b.setPropertyBoolean(k, ((Boolean) v).booleanValue());
        }
        return b.build();
    }
    static String ids(JSONObject o) {
        JSONArray a = o.optJSONArray("ids");
        if (a == null) return o.toString();
        return a.toString();
    }
    static JSONObject withLink(SearchApp.Link link, String word) {
        SearchApp.apps = link;
        return SearchApp.find(word);
    }
    public static void main(String[] a) throws Exception {
        final String[] seen = new String[3];
        JSONObject r = withLink((pkg, fn, p) -> {
            seen[0] = pkg; seen[1] = fn;
            seen[2] = p.getProperty("queryString") + "|" + p.getProperty("keyword") + "|" + p.getPropertyNames().size();
            return doc("v", new String[]{});
        }, "receipt");
        out("word set as queryString and keyword only",
            r.optBoolean("ok") && "com.sec.android.gallery3d".equals(seen[0])
            && "com.samsung.android.gallery.crossapp.function.SearchFunctions#findPhotos".equals(seen[1])
            && "receipt|receipt|2".equals(seen[2]), r.toString());

        r = withLink((pkg, fn, p) -> doc("a", new String[]{
                "content://media/external/images/media/5",
                "content://media/external/video/media/9",
                "content://media/external/images/media/5",
                "content://media/external/images/media/007",
                "content://media/external/images/media/1234567890123456789",
                "content://media/external/images/media/6/extra",
                "xcontent://media/external/images/media/7",
                "https://example/x"},
                "b", new String[]{"content://media/external/images/media/8", "content://media/external/images/media/10"},
                "c", "content://media/external/images/media/11" + "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"),
                "receipt");
        out("hostile links: whole picture links once, in order, video counted only, 19 digits/leading zero/wrong/long refused",
            r.optBoolean("ok") && "[5,8,10]".equals(ids(r)) && r.opt("most") != Boolean.TRUE, r.toString());

        String[] links = new String[50];
        for (int i = 0; i < 49; i++) links[i] = "content://media/external/video/media/" + (i + 1);
        links[49] = "content://media/external/images/media/100";
        r = withLink((pkg, fn, p) -> doc("a", links), "receipt");
        out("50 named links including videos makes most true, pictures only kept",
            r.optBoolean("ok") && "[100]".equals(ids(r)) && r.opt("most") == Boolean.TRUE, r.toString());

        String[] links48 = new String[49];
        for (int i = 0; i < 48; i++) links48[i] = "content://media/external/video/media/" + (i + 1);
        links48[48] = "content://media/external/images/media/100";
        r = withLink((pkg, fn, p) -> doc("a", links48), "receipt");
        out("49 named links has no most", r.optBoolean("ok") && r.opt("most") != Boolean.TRUE, r.toString());

        String[] many = new String[70];
        for (int i = 0; i < 70; i++) many[i] = "content://media/external/images/media/" + (i + 1);
        r = withLink((pkg, fn, p) -> doc("a", many), "receipt");
        JSONArray got = r.optJSONArray("ids");
        boolean ok = got != null && got.length() == 60 && got.optInt(0) == 1 && got.optInt(59) == 60
                && r.opt("most") == Boolean.TRUE;
        out("70 picture links keep 60 in order and set most", ok, r.toString());

        GenericDocument d9 = doc("v", new String[]{"content://media/external/images/media/99"});
        GenericDocument d8 = doc("v", new String[]{"content://media/external/images/media/88"},
                "n", new GenericDocument[]{d9});
        GenericDocument d7 = doc("n", new GenericDocument[]{d8});
        GenericDocument d6 = doc("n", new GenericDocument[]{d7});
        GenericDocument d5 = doc("n", new GenericDocument[]{d6});
        GenericDocument d4 = doc("n", new GenericDocument[]{d5});
        GenericDocument d3 = doc("n", new GenericDocument[]{d4});
        GenericDocument d2 = doc("n", new GenericDocument[]{d3});
        GenericDocument d1 = doc("n", new GenericDocument[]{d2});
        GenericDocument root = doc("n", new GenericDocument[]{d1});
        r = withLink((pkg, fn, p) -> root, "receipt");
        out("walk stops past depth 8", r.optBoolean("ok") && "[88]".equals(ids(r)), r.toString());

        String[] huge = new String[6000];
        for (int i = 0; i < 6000; i++) huge[i] = "content://media/external/images/media/" + (i + 1);
        r = withLink((pkg, fn, p) -> doc("a", huge), "receipt");
        got = r.optJSONArray("ids");
        out("5000-value walk limit holds on an enormous answer",
            r.optBoolean("ok") && got != null && got.length() == 60 && r.opt("most") == Boolean.TRUE, r.toString());

        GenericDocument[] manyDocs = new GenericDocument[3000];
        for (int i = 0; i < manyDocs.length; i++)
            manyDocs[i] = doc("v", new String[]{"content://media/external/images/media/" + (i + 1)});
        r = withLink((pkg, fn, p) -> doc("a", manyDocs), "receipt");
        got = r.optJSONArray("ids");
        out("many nested documents stop and keep at most 60",
            r.optBoolean("ok") && got != null && got.length() <= 60 && got.length() > 0, r.toString());

        r = withLink((pkg, fn, p) -> { throw new AppFunctionException(1002, "x"); }, "receipt");
        String e1 = r.optString("error");
        r = withLink((pkg, fn, p) -> { throw new AppFunctionException(1003, "x"); }, "receipt");
        String e2 = r.optString("error");
        r = withLink((pkg, fn, p) -> { throw new AppFunctionException(10, "write while the device is locked"); }, "receipt");
        String e3 = r.optString("error");
        JSONObject e4r = withLink((pkg, fn, p) -> { throw new AppFunctionException(10, "word receipt leaked"); }, "receipt");
        r = withLink((pkg, fn, p) -> { throw new TimeoutException(); }, "receipt");
        String e5 = r.optString("error");
        JSONObject e6r = withLink((pkg, fn, p) -> { throw new RuntimeException("word receipt"); }, "receipt");
        out("Gallery errors map locked/missing/failed and never pass its text on",
            "missing".equals(e1) && "missing".equals(e2) && "locked".equals(e3)
            && "failed".equals(e4r.optString("error")) && !e4r.toString().contains("receipt")
            && "failed".equals(e5) && "failed".equals(e6r.optString("error")) && !e6r.toString().contains("receipt"),
            e1 + "," + e2 + "," + e3 + "," + e4r + "," + e5 + "," + e6r);
    }
}
''')
    classes = work / "classes"
    classes.mkdir()
    srcs = sorted(str(p) for p in stubs.rglob("*.java")) + [str(HERE.parent / "options" / "search" / "phone" / "SearchApp.java")]
    J.run([J.jdk_bin() / "javac", "--release", "8", "-nowarn", "-Xlint:-options", "-proc:none",
           "-d", classes, "-cp", h.core, *srcs])
    out = J.run([J.jdk_bin() / "java", "-Xmx128m", "-Xshare:off", "-cp", f"{classes}:{h.core}", "TestFind"])
    results = []
    for line in out.splitlines():
        if line.startswith("RESULT "):
            results.append(json.loads(line[7:]))
    L.check("SearchApp results were printed", len(results) >= 9, len(results))
    for res in results:
        L.check("SearchApp: " + res["name"], res["ok"] is True, res["note"])
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
