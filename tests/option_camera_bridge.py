#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera option's phone part on a computer: hello loads Option_camera and camera is in can; camera-start's
server arguments are fixed (no audio, no control, camera source, 1280x720, 30 fps, 4 Mbit, no cleanup, tunnel forward,
no device meta, no dummy byte) and CameraTilt runs from option-camera.dex; the start fields, repeat and extra-field
limits; notice/hot/low refusals; beat and stop; busy leftovers; a second start replaces the first; camera-ended for a
taken camera and a policy stop."""
import json
import re
import shutil
import subprocess
import sys
import time
import tempfile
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

final class CameraDevice implements Option_camera.Device {
    static final File PHONE = new File(System.getenv("PK_PHONE"));
    static final File LOG = new File(System.getenv("PK_CALLS"), "camera-device.log");

    static synchronized void log(JSONObject o) {
        try {
            LOG.getParentFile().mkdirs();
            Files.write(LOG.toPath(), (o + "\n").getBytes(StandardCharsets.UTF_8),
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException ignored) { }
    }
    static JSONObject cfg() {
        try {
            File f = new File(PHONE, "camera.json");
            if (f.exists()) return new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
        } catch (Exception ignored) { }
        return new JSONObject();
    }
    public boolean noticeStands() { return cfg().optBoolean("notice", true); }
    public Integer thermal() {
        JSONObject o = cfg();
        if (!o.has("thermal") || o.isNull("thermal")) return null;
        return o.optInt("thermal");
    }
    public int[] battery() {
        JSONArray a = cfg().optJSONArray("battery");
        if (a == null || a.length() < 2) return new int[]{50, 0};
        return new int[]{a.optInt(0), a.optInt(1)};
    }
    public Process program(String classpath, String... argv) throws IOException {
        try {
            JSONObject o = new JSONObject();
            o.put("classpath", classpath);
            JSONArray a = new JSONArray();
            for (String s : argv) a.put(s);
            o.put("argv", a);
            log(o);
        } catch (JSONException e) { throw new IOException(e); }
        if (classpath.endsWith("scrcpy-server.jar")) {
            File line = new File(PHONE, "server-line.txt");
            if (line.exists()) {
                String text = new String(Files.readAllBytes(line.toPath()), StandardCharsets.UTF_8).trim();
                return new ProcessBuilder("sh", "-c", "printf '%s\\n' \"" + text.replace("\"", "") + "\"; sleep 30").start();
            }
        }
        return new ProcessBuilder("sleep", "30").start();
    }
    public void kill(int pid) {
        try { log(new JSONObject().put("kill", pid)); } catch (JSONException ignored) { }
    }
    public List<Integer> leftovers() {
        List<Integer> out = new ArrayList<>();
        JSONArray a = cfg().optJSONArray("leftovers");
        if (a != null) for (int i = 0; i < a.length(); i++) out.add(a.optInt(i));
        return out;
    }
}
'''

work = Path(tempfile.mkdtemp(prefix="option-camera-bridge-", dir=str(J.scratch())))
(work / "CameraDevice.java").write_text(STAND_IN)
h = hub.Hub().start(options=[])
try:
    src = sorted((HERE.parent / "options" / "camera" / "phone").glob("*.java"))
    h.install("camera", [p for p in src if p.name not in ("CameraDevice.java", "CameraTilt.java")]
              + [work / "CameraDevice.java"])
    (h.bridge / "scrcpy-server.jar").write_bytes(b"not a real server")
    r = h.ask("hello", options=["camera"])
    L.check("hello loads Option_camera from its own dex", r and r.get("ok") is True and r.get("failed") == [], r)
    p = h.ask("ping")
    L.check("ping lists camera in can", p and "camera" in p.get("can", []), p and p.get("can"))

    def devlog():
        p = h.calls / "camera-device.log"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def programs():
        return [x for x in devlog() if "argv" in x]

    TICKET = "0123456789abcdef0123456789abcdef"

    # fixed server arguments, sensor program from option-camera.dex, answer ok and beat open
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
    L.check("camera-start answers ok", r and r.get("ok") is True, r)
    h.wait(lambda: len([x for x in programs() if x["argv"][-1] == "CameraTilt"]) >= 1, 3)
    progs = programs()
    server = [x for x in progs if x["argv"][2] == "com.genymobile.scrcpy.Server"]
    tilt = [x for x in progs if x["argv"][2] == "CameraTilt"]
    L.check("a server and a tilt program were started", len(server) == 1 and len(tilt) == 1, progs)
    argv = server[0]["argv"]
    L.check("the server args are fixed: no audio/control, camera source, size, fps, rate and flags",
            argv[:4] == ["app_process", "/", "com.genymobile.scrcpy.Server", "5.0.1"]
            and re.fullmatch(r"scid=[0-9a-f]{8}", argv[4]) is not None
            and argv[5:] == ["log_level=info", "audio=false", "control=false", "video_source=camera",
                             "camera_facing=back", "camera_size=1280x720", "camera_fps=30",
                             "video_bit_rate=4000000", "cleanup=false", "tunnel_forward=true",
                             "send_device_meta=false", "send_dummy_byte=false"], argv)
    L.check("the server's class path is scrcpy-server.jar in the program folder",
            server[0]["classpath"].endswith("/scrcpy-server.jar"), server[0]["classpath"])
    L.check("CameraTilt starts from option-camera.dex with the sensor program",
            tilt[0]["classpath"].endswith("/option-camera.dex")
            and tilt[0]["argv"] == ["app_process", "/", "CameraTilt"], tilt[0])
    L.check("CameraTilt.java is the phone's own class with the orientation sensor",
            (HERE.parent / "options" / "camera" / "phone" / "CameraTilt.java").exists()
            and "ORIENTATION = 27" in (HERE.parent / "options" / "camera" / "phone" / "CameraTilt.java").read_text())
    r = h.ask("camera-beat")
    L.check("camera-beat answers ok open true",
            r and r.get("ok") is True and r.get("open") is True
            and set(r) == {"re", "ok", "open"}, r)
    r = h.ask("camera-beat", extra=1)
    L.check("camera-beat with an extra field is bad_argument",
            r and r.get("ok") is False and r.get("error") == "bad_argument", r)

    # bad fields and versions
    before = len(programs())
    bad = [
        ("no facing", "camera-start", {"ticket": TICKET, "version": "5.0.1"}),
        ("facing side", "camera-start", {"facing": "side", "ticket": TICKET, "version": "5.0.1"}),
        ("short ticket", "camera-start", {"facing": "back", "ticket": "abc", "version": "5.0.1"}),
        ("nonhex ticket", "camera-start", {"facing": "back", "ticket": "z" * 32, "version": "5.0.1"}),
        ("version word", "camera-start", {"facing": "back", "ticket": TICKET, "version": "five"}),
        ("extra field", "camera-start", {"facing": "back", "ticket": TICKET, "version": "5.0.1", "extra": 1}),
        ("camera-stop with a field", "camera-stop", {"extra": 1}),
    ]
    for what, verb, kw in bad:
        r = h.ask(verb, **kw)
        L.check(f"{what}: bad_argument", r and r.get("ok") is False and r.get("error") == "bad_argument", r)
    L.check("refused requests started no program", len(programs()) == before, programs()[before:])

    # repeated id: one ok and one repeat, only one server from that id
    rid = "1111111111111111"
    h.messages.clear()
    h.ask("camera-stop")
    before = len(programs())
    h.send({"id": rid, "do": "camera-start", "facing": "front", "ticket": TICKET, "version": "5.0.1"})
    h.send({"id": rid, "do": "camera-start", "facing": "front", "ticket": TICKET, "version": "5.0.1"})
    h.wait(lambda: sum(1 for m in h.messages if m.get("re") == rid) >= 2, 8)
    got = [m.get("error", "ok") for m in h.messages if m.get("re") == rid]
    L.check("a repeated camera-start is answered ok once and repeat once", sorted(got) == ["ok", "repeat"], got)
    L.check("the repeated start started one server only",
            len([x for x in programs()[before:] if x["argv"][2] == "com.genymobile.scrcpy.Server"]) == 1,
            programs()[before:])
    r = h.ask("camera-stop")
    L.check("camera-stop answers ok", r and r.get("ok") is True and set(r) == {"re", "ok"}, r)

    # a second start replaces the first server without an end message
    h.phone_file("camera.json", {"notice": True, "thermal": None, "battery": [50, 0], "leftovers": []})
    with h.cond:
        h.signals.clear()
    before = len(programs())
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
    L.check("first start ok for the second server check", r and r.get("ok") is True, r)
    r = h.ask("camera-start", facing="front", ticket=TICKET, version="5.0.1", limit=8)
    L.check("a second start answers ok", r and r.get("ok") is True, r)
    h.wait(lambda: len([x for x in programs()[before:] if x["argv"][2] == "com.genymobile.scrcpy.Server"]) == 2, 3)
    servers = [x for x in programs()[before:] if x["argv"][2] == "com.genymobile.scrcpy.Server"]
    L.check("two servers were started, the second facing front",
            len(servers) == 2 and "camera_facing=back" in servers[0]["argv"]
            and "camera_facing=front" in servers[1]["argv"], servers)
    h.ask("camera-stop")

    # refusals at start: no_notice, hot, low
    h.phone_file("camera.json", {"notice": False, "thermal": None, "battery": [50, 0], "leftovers": []})
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
    L.check("no notice: no_notice", r and r.get("ok") is False and r.get("error") == "no_notice", r)
    h.phone_file("camera.json", {"notice": True, "thermal": 3, "battery": [50, 0], "leftovers": []})
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
    L.check("too warm: hot", r and r.get("ok") is False and r.get("error") == "hot", r)
    h.phone_file("camera.json", {"notice": True, "thermal": 1, "battery": [10, 0], "leftovers": []})
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
    L.check("battery low and not charging: low", r and r.get("ok") is False and r.get("error") == "low", r)
    h.phone_file("camera.json", {"notice": True, "thermal": 1, "battery": [10, 1], "leftovers": []})
    before = len(programs())
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
    L.check("battery low but charging starts", r and r.get("ok") is True, r)
    h.ask("camera-stop")

    # busy when leftovers will not end
    h.phone_file("camera.json", {"notice": True, "thermal": None, "battery": [50, 0], "leftovers": [4242]})
    r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=10)
    L.check("leftovers that will not end make the start busy",
            r and r.get("ok") is False and r.get("error") == "busy", r)
    h.phone_file("camera.json", {"notice": True, "thermal": None, "battery": [50, 0], "leftovers": []})

    # camera-ended from the server's words: taken and off
    for text, why in (("Camera disconnected", "taken"),
                      ("CameraAccessException: disabled by policy", "off")):
        h.phone_file("server-line.txt", text)
        with h.cond:
            h.signals.clear()
        r = h.ask("camera-start", facing="back", ticket=TICKET, version="5.0.1", limit=8)
        L.check(f"{why}: start ok before the server says its word", r and r.get("ok") is True, r)
        sig = h.signal(lambda m: m.get("type") == "camera-ended" and m.get("why") == why, 4)
        L.check(f"camera-ended {why} is sent from the server's words", sig is not None
                and set(sig) == {"type", "why"}, sig)
        h.ask("camera-stop")
    (h.phone / "server-line.txt").unlink(missing_ok=True)

    r = h.ask("hello", options=[])
    L.check("taking the option away answers ok and removes camera from can",
            r and r.get("ok") is True and "camera" not in (h.ask("ping").get("can", [])), r)
finally:
    h.close()
    shutil.rmtree(work, ignore_errors=True)
L.finish()
