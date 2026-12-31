# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The screen of the phone program, on a computer: the arguments the screen server is started with. Only the listed
arguments pass, the sound is only the phone's own output and comes with its own stream, and the tickets must match
the sound. The server itself is a stand-in that logs its call (tests/_java/bin/app_process)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402
import hub  # noqa: E402

J.skip_without_jdk()
VERSION = "3.3.4"
TICKET = "0123456789abcdef0123456789abcdef"
SOUND_ON = [VERSION, "scid=0123abcd", "tunnel_forward=true", "audio_bit_rate=128000", "max_size=1024", "max_fps=30",
            "log_level=info", "video_bit_rate=8000000"]
SOUND_OFF = [VERSION, "scid=0123abcd", "tunnel_forward=true", "audio=false", "max_size=1024"]
SERVER = ["app_process", "/", "com.genymobile.scrcpy.Server"]


def servers(h):
    return h.calls_of("app_process")


def main():
    h = hub.Hub().start()
    try:
        (h.bridge / "scrcpy-server.jar").write_bytes(b"not a real server")
        before = len(servers(h))

        r = h.ask("screen-start", args=SOUND_ON, tickets=[TICKET] * 3)
        L.check("screen-start with sound answers ok", r and r.get("ok") is True, r)
        h.wait(lambda: len(servers(h)) >= before + 1, 5)           # the stand-in writes its line as it starts
        L.check("the server is started with the listed arguments and audio_source=output last",
                servers(h) == [SERVER + SOUND_ON + ["audio_source=output"]], servers(h))
        env = h.calls_of("app_process-env")
        L.check("the server's class path is the copy in the program's folder",
                env and env[-1][1].endswith("/server-run.jar") and (h.bridge / "server-run.jar").exists(), env)
        L.check("the program's own copy of the server is made from scrcpy-server.jar",
                (h.bridge / "server-run.jar").read_bytes() == b"not a real server")

        r = h.ask("screen-stop")
        L.check("screen-stop is answered ok", r and r.get("ok") is True, r)
        L.check("a screen that ends with the phone awake puts the phone to sleep: keyevent 223",
                h.wait(lambda: any(c[1:] == ["input", "keyevent", "223"] for c in h.calls_of("cmd")), 12) is not None,
                h.calls_of("cmd")[-3:])

        r = h.ask("screen-start", args=SOUND_OFF, tickets=[TICKET] * 2)
        L.check("screen-start without sound answers ok", r and r.get("ok") is True, r)
        h.wait(lambda: len(servers(h)) >= before + 2, 5)
        last = servers(h)[-1]
        L.check("without sound the server gets no audio_source at all",
                last == SERVER + SOUND_OFF and not any(a.startswith("audio_source") for a in last), last)
        r = h.ask("open-link", url="https://example.com/while-the-screen-runs", wake=True)
        L.check("open-link with wake while the screen runs is answered ok, and the phone is not woken again",
                r and r.get("ok") is True and not any(c[1:] == ["input", "keyevent", "224"] for c in h.calls_of("cmd")),
                h.calls_of("cmd")[-3:])
        h.ask("screen-stop")

        L.check("sound on with two tickets is bad_argument",
                (h.ask("screen-start", args=SOUND_ON, tickets=[TICKET] * 2) or {}).get("error") == "bad_argument")
        L.check("sound off with three tickets is bad_argument",
                (h.ask("screen-start", args=SOUND_OFF, tickets=[TICKET] * 3) or {}).get("error") == "bad_argument")
        L.check("no server was started by the refused requests", len(servers(h)) == before + 2, servers(h)[before:])

        bad = {
            "an argument that is not listed": SOUND_OFF + ["audio_source=mic"],
            "audio on the way the screen server is told": [VERSION, "scid=0123abcd", "audio=true", "tunnel_forward=true"],
            "a server without tunnel_forward=true": [VERSION, "scid=0123abcd", "audio=false", "max_size=1024"],
            "a scid that is not 8 hex": [VERSION, "scid=XYZ", "audio=false", "tunnel_forward=true"],
            "a size of five digits": [VERSION, "scid=0123abcd", "audio=false", "tunnel_forward=true", "max_size=99999"],
            "an argument twice": SOUND_OFF + ["max_size=800"],
            "a log level that is not listed": [VERSION, "scid=0123abcd", "audio=false", "tunnel_forward=true",
                                               "log_level=trace"],
            "a version that is not a number": ["three", "scid=0123abcd", "audio=false", "tunnel_forward=true"],
            "a first entry that is not the version": ["scid=0123abcd", VERSION, "audio=false", "tunnel_forward=true"],
            "fewer than two entries": [VERSION],
            "an argument of more than 64 characters": SOUND_OFF + ["max_size=" + "1" * 60],
        }
        for what, args in bad.items():
            r = h.ask("screen-start", args=args, tickets=[TICKET] * 2)
            L.check(f"{what} is bad_argument", r and r.get("error") == "bad_argument", r)
        L.check("none of the refused arguments started a server", len(servers(h)) == before + 2, servers(h)[before:])

        for what, tickets in {"a ticket that is not 32 hex": ["XYZ", TICKET],
                              "one ticket": [TICKET], "four tickets": [TICKET] * 4}.items():
            r = h.ask("screen-start", args=SOUND_OFF, tickets=tickets)
            L.check(f"{what} is bad_argument", r and r.get("error") == "bad_argument", r)

        r = h.ask("screen-start", args=SOUND_OFF, tickets=[TICKET] * 2, extra=1)
        L.check("screen-start with a field it does not take is bad_argument", r and r.get("error") == "bad_argument", r)

        rid = "5555555555555555"
        h.messages.clear()
        h.send({"id": rid, "do": "screen-start", "args": SOUND_OFF, "tickets": [TICKET] * 2})
        h.send({"id": rid, "do": "screen-start", "args": SOUND_OFF, "tickets": [TICKET] * 2})
        h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
        got = [m for m in h.messages if m.get("re") == rid]
        L.check("a repeated screen-start is answered repeat once, and the first is ok",
                len(got) == 2 and sorted([m.get("ok") is True for m in got]) == [False, True]
                and any(m.get("error") == "repeat" for m in got), got)
        h.ask("screen-stop")
    finally:
        h.close()


main()
L.finish()
