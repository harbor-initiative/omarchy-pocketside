# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The options of the phone program, on a computer: hello loads the wanted names, answers the ones that failed, and
may come again on the same link with another list: the names that stay are left alone, a new one loads, a gone one
is closed and stopped, and one that failed before is tried again. A start that throws is stopped and named as failed;
a take that fails is answered once; a slow take is named in the log; a stop during a hello stops what it loaded; a
folder outside the program's folder is refused, and its leftovers are cleared on load; a link in the folder and a
name that is not valid are not loaded; the link events reach an option; a broken up() does not stop the watchdog,
and a newer instance still ends the program."""
import secrets
import socket
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()


def run_options():
    h = hub.Hub().start(options=["alpha", "bravo", "charlie"])
    try:
        h.phone_file("bravo-broken.txt", "")          # bravo cannot load while this marker is in the phone
        log = h.options_log

        def count(line):
            return sum(1 for x in log() if x == line)

        r = h.ask("hello", options=["alpha", "bravo"])
        L.check("hello answers ok and names bravo as failed", r and r.get("ok") is True and r.get("failed") == ["bravo"], r)
        L.check("alpha starts once", count("alpha start") == 1, log())
        L.check("a start that throws is stopped before it is named as failed: bravo stop once",
                count("bravo stop") == 1, log())
        ping = h.ask("ping")
        L.check("ping lists alpha and not bravo", ping and "alpha" in ping["can"] and "bravo" not in ping["can"], ping and ping.get("can"))
        r = h.ask("alpha", word="hi")
        L.check("the option answers its own verb", r and r.get("ok") is True and r.get("word") == "hi", r)
        r = h.ask("charlie", word="hi")
        L.check("a verb of a name that is not loaded is unknown_verb", r and r.get("error") == "unknown_verb", r)

        r = h.ask("hello", options=["alpha", "bravo"])
        L.check("the same list again answers failed afresh", r and r.get("failed") == ["bravo"], r)
        L.check("the same list again leaves alpha alone: no second start, no stop, no close",
                count("alpha start") == 1 and count("alpha stop") == 0 and count("alpha close") == 0, log())
        L.check("the same list again stops the failed bravo start once more: bravo stop twice",
                count("bravo stop") == 2, log())
        ping = h.ask("ping")
        L.check("the same list again still answers ping", ping and ping.get("ok") is True)

        (h.phone / "bravo-broken.txt").unlink()
        r = h.ask("hello", options=["alpha", "bravo", "charlie"])
        L.check("a name that failed before loads when it can, and a new one loads", r and r.get("failed") == [], r)
        L.check("bravo and charlie start once each; alpha is not started again",
                count("bravo start") == 1 and count("charlie start") == 1 and count("alpha start") == 1, log())
        L.check("a start that works is not stopped", count("bravo stop") == 2 and count("charlie stop") == 0, log())
        ping = h.ask("ping")
        L.check("can lists every loaded name", ping and {"alpha", "bravo", "charlie"} <= set(ping["can"]),
                ping and ping.get("can"))
        r = h.ask("charlie", word="hi")
        L.check("the new option answers its verb", r and r.get("ok") is True and r.get("word") == "hi", r)

        r = h.ask("hello", options=["bravo", "charlie"])
        L.check("one less: hello answers ok with no failures", r and r.get("ok") is True and r.get("failed") == [], r)
        L.check("alpha is gone: its close and its stop run once each",
                count("alpha close") == 1 and count("alpha stop") == 1, log())
        L.check("the names that stay are not stopped or closed",
                count("bravo stop") == 2 and count("charlie stop") == 0 and count("bravo close") == 0, log())
        ping = h.ask("ping")
        L.check("can no longer lists the gone name", ping and "alpha" not in ping["can"] and "bravo" in ping["can"],
                ping and ping.get("can"))
        r = h.ask("alpha", word="hi")
        L.check("a verb of a gone option is unknown_verb", r and r.get("error") == "unknown_verb", r)

        r = h.ask("hello", options=["bravo", 5, "Bad!", "charlie"])
        L.check("a number and a bad name are answered as failed; the rest is left as it is",
                r and r.get("failed") == ["5", "Bad!"], r)
        L.check("the bad names are not loaded", count("bravo start") == 1 and count("charlie start") == 1, log())

        r = h.ask("hello", options="alpha")
        L.check("options that is not a list is bad_argument", r and r.get("error") == "bad_argument", r)
        r = h.ask("hello", options=[f"o{i}" for i in range(21)])
        L.check("more than 20 options is bad_argument", r and r.get("error") == "bad_argument", r)
        r = h.ask("hello", options=[])
        L.check("an empty list closes every option that is loaded",
                r and r.get("ok") is True and count("bravo stop") == 3 and count("charlie stop") == 1
                and count("bravo close") == 1 and count("charlie close") == 1, log())
        r = h.ask("hello", options=["bravo", "charlie"])
        L.check("hello after an empty list loads them again", r and r.get("failed") == [] and count("bravo start") == 2, log())

        r = h.ask("stop")
        L.check("stop is answered ok", r and r.get("ok") is True, r)
        try:
            code = h.proc.wait(10)
        except Exception:
            code = None
        L.check("stop ends the program with code 0", code == 0, code)
        L.check("stop closes and then stops the loaded options: bravo and charlie once more each",
                count("bravo close") == 2 and count("bravo stop") == 4 and count("charlie stop") == 2
                and count("charlie close") == 2, log())
    finally:
        h.close()


def run_failures():
    """A start that changes the phone and fails, a take that answers and fails, a take that fails silently, a slow
    take, a stop during a hello, a name that is not valid, a link in the folder, and the leftovers of a folder."""
    h = hub.Hub().start(options=["yankee", "zulu", "sierra", "delta", "ABC", "linkx", "kitx", "outx"])
    try:
        r = h.ask("hello", options=["yankee"])
        L.check("a start that fails is named as failed", r and r.get("failed") == ["yankee"], r)
        L.check("the failed start that changed the phone is stopped: yankee stop",
                "yankee stop" in h.options_log(), h.options_log())

        r = h.ask("hello", options=["zulu", "sierra"])
        L.check("zulu and sierra load", r and r.get("failed") == [], r)
        rid = secrets.token_hex(16)
        r = h.ask("zulu", rid=rid)
        time.sleep(0.7)
        answers = [m for m in h.messages if m.get("re") == rid]
        L.check("a take that answers and then fails sends one answer, the first", len(answers) == 1
                and answers[0].get("ok") is True, answers)
        r = h.ask("zero")
        L.check("a take that fails before any answer is answered failed",
                r and r.get("ok") is False and r.get("error") == "failed", r)
        r = h.ask("sierra", limit=8)
        L.check("a slow take is answered", r and r.get("word") == "late", r)
        # the answer goes out before the take returns, so the line is written a moment after the answer
        took = h.wait(lambda: any("sierra" in x and "took" in x for x in h.log().splitlines()), 5)
        L.check("a take that needs more than a second is named in the log: option sierra took ... ms",
                took is not None, h.log()[-300:])

        (h.phone / "delta-slow.txt").write_text("")
        h.send({"id": secrets.token_hex(16), "do": "hello", "options": ["delta"]})
        time.sleep(0.5)
        r = h.ask("stop", limit=10)
        L.check("stop during a hello is answered ok", r and r.get("ok") is True, r)
        try:
            code = h.proc.wait(10)
        except Exception:
            code = None
        L.check("the program ends with code 0 after the stop", code == 0, code)
        L.check("a stop that arrives during a hello stops the option it loaded: delta stop",
                "delta start" in h.options_log() and "delta stop" in h.options_log(), h.options_log())
        (h.phone / "delta-slow.txt").unlink()
    finally:
        h.close()

    h = hub.Hub().start(options=["ABC", "linkx", "kitx", "outx"])
    try:
        r = h.ask("hello", options=["ABC"])
        L.check("a name with capitals is not valid: failed, and not loaded", r and r.get("failed") == ["ABC"], r)
        bridge_dex = h.bridge / "option-linkx.dex"
        hidden = h.phone / "elsewhere"
        hidden.mkdir()
        bridge_dex.rename(hidden / "option-linkx.dex")
        bridge_dex.symlink_to(hidden / "option-linkx.dex")
        r = h.ask("hello", options=["linkx"])
        L.check("a dex that is a link in the program's folder is not loaded", r and r.get("failed") == ["linkx"], r)

        pre = h.bridge / "kitx"
        pre.mkdir(exist_ok=True)
        left = pre / ".pocketside-0123456789abcdef0123456789abcdef.part"
        left.write_bytes(b"cut")
        r = h.ask("hello", options=["kitx"])
        L.check("hello with kitx loads it", r and r.get("failed") == [], r)
        L.check("the leftover .part of the option's folder is cleared when the option loads", not left.exists())
        r = h.ask("hello", options=["outx"])
        L.check("an option whose folder is outside the program's folder loads too", r and r.get("failed") == [], r)
    finally:
        h.close()


def run_links():
    """The link events reach an option: linked when a link comes up, lost when it goes."""
    h = hub.Hub().start(options=["tango"])
    try:
        r = h.ask("hello", options=["tango"])
        L.check("tango loads", r and r.get("failed") == [], r)
        h.control.shutdown(socket.SHUT_RDWR)          # a real end of the link, so the bridge sees it
        L.check("a link that goes tells the option: tango lost",
                h.wait(lambda: "tango lost" in h.options_log(), 10) is not None, h.options_log())
        L.check("a new link tells it again: tango linked",
                h.wait(lambda: "tango linked" in h.options_log(), 10) is not None, h.options_log())
    finally:
        h.close()


def run_watch():
    """A newer instance ends the program, also while an option's up() fails."""
    for label, options in (("without an option", []), ("with an option whose up() fails", ["xray"])):
        h = hub.Hub().start(options=options)
        try:
            if options:
                r = h.ask("hello", options=options)
                L.check("xray loads", r and r.get("failed") == [], r)
            time.sleep(7)                              # the watchdog ticks at least once with the option loaded
            (h.bridge / "pid").write_text("999999\n")
            try:
                code = h.proc.wait(12)
            except Exception:
                code = None
            L.check(f"a newer instance ends the program, {label}: exit 0 and the log says so",
                    code == 0 and "leaving for a newer instance" in h.log(), (code, h.log()[-200:]))
        finally:
            h.close()


def run_template():
    """options/_template is compiled as an option of its own, as the product build does, and answers its verb."""
    template = HERE.parent / "options/_template/phone"
    h = hub.Hub()
    h.start(options=[])
    try:
        h.install("template", sorted(template.glob("*.java")))
        r = h.ask("hello", options=["template"])
        L.check("the template option loads from its own dex", r and r.get("ok") is True and r.get("failed") == [], r)
        r = h.ask("template", word="hello")
        L.check("the template verb answers the word it was sent", r and r.get("ok") is True and r.get("word") == "hello", r)
        r = h.ask("template", word="x" * 41)
        L.check("a word longer than 40 is bad_argument", r and r.get("error") == "bad_argument", r)
        r = h.ask("template", word="hi", extra="x")
        L.check("an extra field is bad_argument", r and r.get("error") == "bad_argument", r)
        r = h.ask("stop")
        h.proc.wait(10)
        L.check("stop writes the template's line to the program's log", "template stopped" in h.log(), h.log()[-200:])
    finally:
        h.close()


def run_close_fails():
    """A close that throws does not stop the option's stop: a hello that takes the option away still stops it."""
    h = hub.Hub().start(options=["closefail"])
    try:
        r = h.ask("hello", options=["closefail"])
        L.check("closefail loads", r and r.get("failed") == [], r)
        r = h.ask("hello", options=[])
        L.check("a hello without closefail is answered ok", r and r.get("ok") is True, r)
        L.check("the option's close runs first, then its stop: both are logged, in that order",
                h.wait(lambda: "closefail stop" in h.options_log(), 10) is not None
                and h.options_log().index("closefail close") < h.options_log().index("closefail stop"), h.options_log())
        L.check("the failed close is logged by the program", "option closefail close failed" in h.log(), h.log()[-200:])
    finally:
        h.close()


def run_lost_fails():
    """A lost that throws does not stop the option's stop when the program is told to stop."""
    h = hub.Hub().start(options=["lostfail"])
    try:
        r = h.ask("hello", options=["lostfail"])
        L.check("lostfail loads", r and r.get("failed") == [], r)
        r = h.ask("stop")
        L.check("stop is answered ok", r and r.get("ok") is True, r)
        h.proc.wait(10)
        L.check("the option's lost runs first, then its stop: both are logged, in that order",
                "lostfail stop" in h.options_log()
                and h.options_log().index("lostfail lost") < h.options_log().index("lostfail stop"), h.options_log())
        L.check("the failed lost is logged by the program", "option lostfail lost failed" in h.log(), h.log()[-200:])
    finally:
        h.close()


run_options()
run_failures()
run_links()
run_watch()
run_template()
run_close_fails()
run_lost_fails()
L.finish()
