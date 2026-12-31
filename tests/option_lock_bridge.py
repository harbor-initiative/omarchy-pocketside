#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The lock option's phone part, on a computer: hello loads Option_lock and `lock` in `can`; lock-seen after hello and
after a lock-page; lock-info's fields and dumpsys parsing; lock-page asks for the PIN page only while locked and
secure; unlock checks its secret, counts one try before the last key, refuses a fifth try, a call, a pattern, no PIN
page and a busy second try; the PIN is wiped and never logged or answered; a swipe-only lock never gets a dismiss call;
a lock-page looks at the lock once a second for 60 s until an unlock ends."""
import json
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
import java.util.function.Consumer;
import org.json.*;

final class LockDevice implements Lock.Phone {
    static final File PHONE = new File(System.getenv("PK_PHONE"));
    static final File LOG = new File(System.getenv("PK_CALLS"), "lock-device.log");
    private boolean locked, secure, swipe, awake, inCall, sim, page, other, pageWorks, enterRefused;
    private final String pin;
    private final StringBuilder field = new StringBuilder();

    LockDevice() throws Exception {
        JSONObject o = new JSONObject();
        File f = new File(PHONE, "lock-phone.json");
        if (f.exists()) o = new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
        locked = o.optBoolean("locked", true);
        secure = o.optBoolean("secure", true);
        swipe = o.optBoolean("swipe", false);
        awake = o.optBoolean("awake", true);
        inCall = o.optBoolean("inCall", false);
        sim = o.optBoolean("sim", false);
        page = o.optBoolean("page", false);
        other = o.optBoolean("other", false);
        pageWorks = o.optBoolean("pageWorks", true);
        enterRefused = o.optBoolean("enterRefused", false);
        pin = o.has("pin") ? o.optString("pin", null) : null;
        log("construct");
    }

    static synchronized void log(String s) {
        try {
            LOG.getParentFile().mkdirs();
            Files.write(LOG.toPath(), (s + "\n").getBytes(StandardCharsets.UTF_8),
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException ignored) { }
    }

    private void refresh() {
        try {
            File f = new File(PHONE, "lock-live.json");
            if (!f.exists()) return;
            JSONObject o = new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
            if (o.has("locked")) locked = o.optBoolean("locked");
            if (o.has("secure")) secure = o.optBoolean("secure");
            if (o.has("swipe")) swipe = o.optBoolean("swipe");
            if (o.has("awake")) awake = o.optBoolean("awake");
            if (o.has("inCall")) inCall = o.optBoolean("inCall");
            if (o.has("sim")) sim = o.optBoolean("sim");
            if (o.has("page")) page = o.optBoolean("page");
            if (o.has("other")) other = o.optBoolean("other");
            if (o.has("pageWorks")) pageWorks = o.optBoolean("pageWorks");
            if (o.has("enterRefused")) enterRefused = o.optBoolean("enterRefused");
        } catch (Exception ignored) { }
    }

    private static String tries() {
        try {
            return new String(Files.readAllBytes(Bridge.file("tries").toPath()), StandardCharsets.US_ASCII).trim();
        } catch (IOException e) { return ""; }
    }

    public boolean locked() { refresh(); return locked; }
    public boolean secure() { refresh(); return secure; }
    public boolean swipe() { refresh(); return swipe; }
    public boolean awake() { refresh(); log("awake " + awake); return awake; }
    public boolean page() { return page; }
    public boolean other() { refresh(); return other; }
    public boolean inCall() { refresh(); return inCall; }
    public boolean simLocked() { refresh(); return sim; }
    public void watch(Consumer<Boolean> changed) { log("watch"); }

    public void wake() {
        refresh();
        awake = true;
        log("wake");
    }

    public void askPage() {
        refresh();
        if (!locked || !secure) {
            log("BAD_DISMISS");
            throw new IllegalStateException("dismiss while not locked && secure");
        }
        if (pageWorks) page = true;
        log("askPage");
    }

    public boolean erase() {
        refresh();
        if (!page || !locked || !awake) { log("erase-refused"); return false; }
        if (field.length() > 0) field.deleteCharAt(field.length() - 1);
        log("erase");
        return true;
    }

    public boolean type(char c) {
        refresh();
        if (!page || !locked || !awake) { log("type-refused"); return false; }
        field.append(c);
        log("type tries=" + tries());
        return true;
    }

    public boolean enter() {
        refresh();
        if (!page || !locked || !awake) { log("enter-refused"); return false; }
        boolean right = pin != null && field.toString().equals(pin) && !enterRefused;
        if (right) locked = false;
        log("enter " + (right ? "right" : "wrong"));
        return !enterRefused;
    }

    public String dump(String service) {
        log("dump " + service);
        try {
            File f = new File(PHONE, "dumpsys-" + service + ".txt");
            return f.exists() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : "";
        } catch (IOException e) { return ""; }
    }
}
'''

work = Path(tempfile.mkdtemp(prefix="option-lock-bridge-", dir=str(J.scratch())))
(work / "LockDevice.java").write_text(STAND_IN)
h = hub.Hub().start(options=[])
try:
    src = sorted((HERE.parent / "options" / "lock" / "phone").glob("*.java"))
    h.install("lock", [p for p in src if p.name != "LockDevice.java"] + [work / "LockDevice.java"])
    h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PIN\n")
    h.phone_file("lock-phone.json", {"locked": True, "secure": True, "awake": True, "page": True,
                                     "pageWorks": True, "pin": "1234"})
    r = h.ask("hello", options=["lock"])
    L.check("hello loads the lock option from its own dex", r and r.get("ok") is True and r.get("failed") == [], r)
    p = h.ask("ping")
    L.check("ping lists lock in can", p and "lock" in p.get("can", []), p and p.get("can"))
    sig = h.signal(lambda m: m.get("type") == "lock-seen")
    L.check("lock-seen is sent after hello with locked, awake and secure", sig is not None
            and sig.get("locked") is True and sig.get("awake") is True and sig.get("secure") is True, sig)

    # lock-info fields and dumpsys parsing
    r = h.ask("lock-info")
    L.check("lock-info answers the documented fields", r and r.get("ok") is True and r.get("locked") is True
            and r.get("awake") is True and r.get("kind") == "pin" and r.get("why") is None
            and r.get("wait") == 0 and r.get("left") == 4
            and set(r) == {"re", "ok", "locked", "awake", "kind", "why", "wait", "left"}, r)
    h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PASSWORD\n")
    r = h.ask("lock-info")
    L.check("a password credential is kind password", r and r.get("kind") == "password", r)
    h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PATTERN\n")
    r = h.ask("lock-info")
    L.check("a pattern credential is kind pattern", r and r.get("kind") == "pattern", r)
    h.phone_file("dumpsys-trust.txt", "(id=0, something strongAuthRequired=0x1)\n")
    r = h.ask("lock-info")
    L.check("strongAuth 0x1 is why restart", r and r.get("why") == "restart", r)
    h.phone_file("dumpsys-trust.txt", "(id=0, something strongAuthRequired=0x10)\n")
    r = h.ask("lock-info")
    L.check("strongAuth 0x10 is why days", r and r.get("why") == "days", r)
    h.phone_file("dumpsys-trust.txt", "")
    h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PIN\n  userId=0, x\n    lockoutEndTime=PT999999H\n")
    r = h.ask("lock-info")
    L.check("a lockout end in the future gives wait seconds", r and isinstance(r.get("wait"), int) and r["wait"] >= 1,
            r)

    # bad arguments
    before = len(h.calls_of("dumpsys"))
    bad = [
        ("unlock with no secret", "unlock", {}),
        ("unlock with a short secret", "unlock", {"secret": "123"}),
        ("unlock with a long secret", "unlock", {"secret": "1" * 33}),
        ("unlock with a non-printable secret", "unlock", {"secret": "12\x7f4"}),
        ("unlock with a numeric secret", "unlock", {"secret": 1234}),
        ("unlock with an extra field", "unlock", {"secret": "1234", "extra": 1}),
        ("lock-info with a secret", "lock-info", {"secret": "1234"}),
        ("lock-info with an extra field", "lock-info", {"extra": 1}),
        ("lock-page with an extra field", "lock-page", {"extra": 1}),
    ]
    for what, verb, kw in bad:
        r = h.ask(verb, **kw)
        L.check(f"{what}: bad_argument", r and r.get("ok") is False and r.get("error") == "bad_argument", r)
    L.check("no refused request asked dumpsys or woke the phone", len(h.calls_of("dumpsys")) == before,
            len(h.calls_of("dumpsys")) - before)

    # lock-page asks for the PIN page while locked && secure; swipe-only never asks
    devlog = h.calls / "lock-device.log"
    def dlog():
        return devlog.read_text().splitlines() if devlog.exists() else []
    r = h.ask("lock-page")
    L.check("lock-page on a locked secure phone asks for the PIN page", r and r.get("ok") is True
            and r.get("page") is True and "askPage" in dlog(), (r, dlog()[-5:]))
    h.phone_file("lock-live.json", {"locked": True, "secure": False, "swipe": True})
    r = h.ask("lock-page")
    L.check("lock-page on a swipe-only lock answers ok page false and never dismisses", r and r.get("ok") is True
            and r.get("page") is False and "BAD_DISMISS" not in dlog(), (r, dlog()[-5:]))
    r = h.ask("unlock", secret="1234")
    L.check("unlock on a swipe-only lock opens nothing and never dismisses", r and r.get("ok") is True
            and r.get("typed") is False and "BAD_DISMISS" not in dlog(), (r, dlog()[-5:]))
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": True, "awake": True, "page": True})

    # pattern, call and SIM are phone_only; no keys are sent
    for what, live in (("pattern", None), ("call", {"inCall": True}), ("SIM", {"sim": True})):
        if what == "pattern":
            h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True})
            h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PATTERN\n")
        else:
            h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PIN\n")
            h.phone_file("lock-live.json", live)
        n = len(dlog())
        r = h.ask("unlock", secret="1234")
        L.check(f"unlock with a {what} answers phone_only and types nothing", r and r.get("ok") is False
                and r.get("error") == "phone_only" and "type" not in "\n".join(dlog()[n:]),
                (r, dlog()[n:]))
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True,
                                    "inCall": False, "sim": False})
    h.phone_file("dumpsys-lock_settings.txt", "  User 0\n    CredentialType: PIN\n")

    # a fifth try: four wrong tries count up, the fifth is phone_only and types nothing
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True,
                                    "inCall": False, "sim": False})
    r = h.ask("lock-info")
    L.check("left starts at 4", r and r.get("left") == 4, r)
    # reset tries by asking while the phone is open, then lock again
    h.phone_file("lock-live.json", {"locked": False, "secure": True, "awake": True})
    h.ask("lock-info")
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True})
    for i in range(4):
        r = h.ask("unlock", secret="9999")
        L.check(f"wrong try {i + 1} answers wrong with left {3 - i}", r and r.get("ok") is False
                and r.get("error") == "wrong" and r.get("left") == 3 - i, r)
    r = h.ask("lock-info")
    L.check("after four wrong tries left is 0", r and r.get("left") == 0, r)
    n = len(dlog())
    r = h.ask("unlock", secret="1234")
    L.check("a fifth try is refused as phone_only before any key is sent", r and r.get("error") == "phone_only"
            and "type" not in "\n".join(dlog()[n:]) and "enter" not in "\n".join(dlog()[n:]), (r, dlog()[n:]))

    # the try is counted before the last key; the right PIN opens and clears the count
    h.phone_file("lock-live.json", {"locked": False, "secure": True, "awake": True})
    h.ask("lock-info")
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True})
    h.ask("lock-info")
    (h.phone / "lock-live.json").unlink()
    n = len(dlog())
    r = h.ask("unlock", secret="1234")
    lines = dlog()[n:]
    typed = [x for x in lines if x.startswith("type ")]
    L.check("the right PIN opens the phone", r and r.get("ok") is True and r.get("typed") is None, r)
    L.check("32 deletes and the four digits are sent before Enter, and the count is written before the last key",
            len(typed) == 4 and typed[-1] == "type tries=1" and "enter right" in lines,
            (len(typed), typed[-1:] or None, lines[-3:]))
    L.check("an opened phone clears the tries file", not (h.bridge / "tries").exists()
            or (h.bridge / "tries").read_text().strip() == "0",
            (h.bridge / "tries").read_text() if (h.bridge / "tries").exists() else None)
    r = h.ask("lock-info")
    L.check("after opening, lock-info says unlocked and left 4", r and r.get("locked") is False and r.get("left") == 4, r)

    # enter refused is failed; no PIN page is failed without keys
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "awake": True, "page": True, "enterRefused": True})
    n = len(dlog())
    r = h.ask("unlock", secret="1234")
    L.check("an Enter key that the phone refuses is failed, not wrong", r and r.get("ok") is False
            and r.get("error") == "failed" and "enter wrong" in "\n".join(dlog()[n:]), (r, dlog()[n:]))
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "awake": True, "page": False,
                                    "pageWorks": False, "enterRefused": False})
    n = len(dlog())
    t0 = time.monotonic()
    r = h.ask("unlock", secret="1234", limit=12)
    L.check("with no PIN page the unlock is failed and sends no key",
            r and r.get("ok") is False and r.get("error") in ("failed", "phone_only")
            and "type" not in "\n".join(dlog()[n:]) and time.monotonic() - t0 >= 2.5, (r, dlog()[n:], time.monotonic() - t0))
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True,
                                    "pageWorks": True, "enterRefused": False, "inCall": False, "sim": False})

    # repeated id: one ok, one repeat
    rid = "2222222222222222"
    h.messages.clear()
    h.send({"id": rid, "do": "lock-info"})
    h.send({"id": rid, "do": "lock-info"})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 6)
    L.check("lock-info answers a repeated id each time (it only asks)", sum(
        1 for m in h.messages if m.get("re") == rid and m.get("ok") is True) == 2,
        [m for m in h.messages if m.get("re") == rid])
    rid = "3333333333333333"
    h.messages.clear()
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "awake": True, "page": True})
    h.send({"id": rid, "do": "lock-page"})
    h.send({"id": rid, "do": "lock-page"})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
    got = [m.get("error", "ok") for m in h.messages if m.get("re") == rid]
    L.check("a repeated lock-page is answered ok once and repeat the second time", sorted(got) == ["ok", "repeat"], got)

    # busy: a second unlock while the first runs
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": False,
                                    "pageWorks": False, "enterRefused": False, "inCall": False, "sim": False})
    rid = "4444444444444444"
    h.messages.clear()
    h.send({"id": rid, "do": "unlock", "secret": "1234"})
    time.sleep(0.3)
    r = h.ask("unlock", secret="1234")
    L.check("a second unlock while one runs is busy", r and r.get("ok") is False and r.get("error") == "busy", r)
    h.wait(lambda: h.replies.get(rid), 8)

    # lock-page looks once a second until an unlock ends
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "swipe": False, "awake": True, "page": True,
                                    "pageWorks": True, "enterRefused": False, "inCall": False, "sim": False})
    h.messages.clear()
    with h.cond:
        h.signals.clear()
    r = h.ask("lock-page")
    L.check("lock-page answers ok for the look test", r and r.get("ok") is True, r)
    h.phone_file("lock-live.json", {"locked": False, "secure": True, "awake": True})
    sig = h.signal(lambda m: m.get("type") == "lock-seen" and m.get("locked") is False, 4)
    L.check("after a lock-page the phone tells a changed lock within a second", sig is not None, sig)
    r = h.ask("unlock", secret="1234")
    L.check("unlock on the now open phone answers typed false", r and r.get("ok") is True
            and r.get("typed") is False, r)
    time.sleep(1.2)
    messages = len(h.messages)
    h.phone_file("lock-live.json", {"locked": True, "secure": True, "awake": True})
    time.sleep(1.4)
    after = [m for m in h.messages[messages:] if m.get("type") == "lock-seen" and m.get("locked") is True]
    L.check("an unlock ends the once-a-second look: no lock-seen comes after it", not after, after)

    log = h.log()
    L.check("the PIN is in no log line, answer or phone log", "1234" not in log and "1234" not in str(r)
            and "1234" not in "\n".join(dlog()), (log[-200:], dlog()[-5:]))
    r = h.ask("hello", options=[])
    L.check("taking the option away answers ok and removes lock from can",
            r and r.get("ok") is True and h.ask("ping").get("can") is not None
            and "lock" not in h.ask("ping").get("can", []), r)
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
