# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The links of the phone program, on a computer: open-link (an address is opened in the browser, the screen is woken
first, a refused start is failed, an address that is not plain http or https is refused) and newest (the latest
picture under the picture folder, and nothing else)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
VIEW = ["activity", "start-activity", "--user", "0", "-a", "android.intent.action.VIEW",
        "-c", "android.intent.category.BROWSABLE", "-f", "0x10000000", "-d"]


def starts(h):
    return [c[1:] for c in h.calls_of("cmd") if c[1:4] == ["activity", "start-activity", "--user"]]


def wakes(h):
    return [c for c in h.calls_of("cmd") if c[1:3] == ["input", "keyevent"]]


def main():
    h = hub.Hub().start()
    try:
        h.phone_file("lock.json", {"locked": False, "secure": True})
        pics = [
            {"rowid": 10, "name": "a.jpg", "mime": "image/jpeg", "file": "DCIM/a.jpg", "taken": 1000, "added": 1},
            {"rowid": 11, "name": "b.jpg", "mime": "image/jpeg", "file": "DCIM/b.jpg", "taken": 2000, "added": 1},
            {"rowid": 12, "name": "c.jpg", "mime": "image/jpeg", "file": "Download/c.jpg", "taken": 3000, "added": 1},
            {"rowid": 13, "name": "d.jpg", "mime": "image/jpeg", "file": "DCIM/.hidden/d.jpg", "taken": 4000, "added": 1},
            {"rowid": 14, "name": "e.jpg", "mime": "image/jpeg", "file": "DCIM/e.jpg", "taken": 5000, "added": 1,
             "trashed": True},
            {"rowid": 15, "name": "f.mp4", "mime": "video/mp4", "file": "DCIM/f.mp4", "taken": 6000, "added": 1},
        ]
        h.phone_file("media.json", pics)

        r = h.ask("open-link", url="https://example.com/a?b=c", wake=True)
        L.check("open-link answers ok and says whether the phone was locked", r and r.get("ok") is True
                and r.get("locked") is False, r)
        L.check("open-link starts the browser with the address as one argument",
                starts(h) == [VIEW + ["https://example.com/a?b=c"]], starts(h))
        L.check("open-link wakes the screen first when asked", len(wakes(h)) == 1, wakes(h))

        n = len(wakes(h))
        r = h.ask("open-link", url="https://example.com/", wake=False)
        L.check("open-link without wake does not wake the screen", r and r.get("ok") is True and len(wakes(h)) == n, r)

        h.phone_file("lock.json", {"locked": True, "secure": True})
        r = h.ask("open-link", url="https://example.com/locked", wake=False)
        L.check("open-link while the phone is locked says so", r and r.get("ok") is True and r.get("locked") is True, r)
        h.phone_file("lock.json", {"locked": False, "secure": True})

        before = len(starts(h))
        bad = [
            ("a space in the address", {"url": "https://example.com/a b", "wake": False}),
            ("a quote in the address", {"url": 'https://example.com/"x', "wake": False}),
            ("a backslash in the address", {"url": "https://example.com/\\x", "wake": False}),
            ("an intent address", {"url": "intent://example.com/#Intent;end", "wake": False}),
            ("a file address", {"url": "file:///etc/passwd", "wake": False}),
            ("an address of more than 4000 characters", {"url": "https://example.com/" + "a" * 4000, "wake": False}),
            ("no wake field", {"url": "https://example.com/"}),
            ("wake that is not true or false", {"url": "https://example.com/", "wake": "yes"}),
            ("a field it does not take", {"url": "https://example.com/", "wake": False, "extra": 1}),
        ]
        for what, kw in bad:
            r = h.ask("open-link", **kw)
            L.check(f"open-link refuses {what}: bad_argument", r and r.get("error") == "bad_argument", r)
        L.check("none of the refused addresses reached the browser", len(starts(h)) == before, starts(h)[before:])

        h.phone_file("start-refused.txt", "")
        r = h.ask("open-link", url="https://example.com/refused", wake=False)
        L.check("a start that the phone refuses is failed", r and r.get("error") == "failed", r)
        (h.phone / "start-refused.txt").unlink()

        rid = "3333333333333333"
        h.messages.clear()
        h.send({"id": rid, "do": "open-link", "url": "https://example.com/twice", "wake": False})
        h.send({"id": rid, "do": "open-link", "url": "https://example.com/twice", "wake": False})
        h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
        got = [m for m in h.messages if m.get("re") == rid]
        L.check("a repeated open-link is answered repeat, and the first one is ok",
                len(got) == 2 and got[0].get("ok") is True and got[1].get("error") == "repeat", got)

        r = h.ask("newest")
        L.check("newest answers the latest picture under the picture folder",
                r and r.get("ok") is True and r.get("item") == "img:11" and r.get("name") == "b.jpg"
                and r.get("mime") == "image/jpeg" and r.get("kind") == "image" and r.get("when") == 2, r)
        r = h.ask("newest", scope="all")
        L.check("newest with a scope is bad_argument: the field is gone", r and r.get("error") == "bad_argument", r)
        r = h.ask("newest", extra=1)
        L.check("newest with a field it does not take is bad_argument", r and r.get("error") == "bad_argument", r)
        h.phone_file("media.json", pics + [{"rowid": 16, "name": "x\u202eg.jpg", "mime": "image/jpeg",
                                            "file": "DCIM/x.jpg", "taken": 9000, "added": 1}])
        r = h.ask("newest")
        L.check("a right-to-left override in the name of the newest picture is shown as _",
                r and r.get("item") == "img:16" and r.get("name") == "x_g.jpg", r)
        h.phone_file("media.json", [])
        r = h.ask("newest")
        L.check("newest with no pictures is empty", r and r.get("error") == "empty", r)
        rid = "4444444444444444"
        h.messages.clear()
        h.send({"id": rid, "do": "newest"})
        h.send({"id": rid, "do": "newest"})
        h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
        got = [m for m in h.messages if m.get("re") == rid]
        L.check("a repeated newest is answered repeat the second time",
                len(got) == 2 and got[1].get("error") == "repeat", got)
    finally:
        h.close()


main()
L.finish()
