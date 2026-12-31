#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The camera decoder's box: the exact bwrap command line, no run without bwrap, a box that refuses unknown
flags and fails leaves nothing running outside it, --check reports chip ok or chip no from inside the box, and the
program started by the service is the boxed one with /app/pocketside-camera, never the bare program."""
import asyncio
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="option-camera-box-"))
try:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run"),
                     ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        os.environ[var] = str(work / sub)
    (work / "run").mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(L.SERVICE))
    import common  # noqa: E402
    spec = importlib.util.spec_from_file_location("option_camera_box_unit",
                                                  L.SRC / "options" / "camera" / "__init__.py")
    cam = importlib.util.module_from_spec(spec)
    sys.modules["option_camera_box_unit"] = cam
    spec.loader.exec_module(cam)

    data_dir = work / "data" / "camera"
    runtime = work / "run"
    argv = cam.box_command(["--check"], data_dir=data_dir, runtime=runtime)
    L.check("with bwrap there is a command", argv is not None, argv)
    data = str(data_dir)
    rt = str(runtime)
    expected_prefix = [
        cam.BWRAP, "--unshare-all", "--new-session", "--clearenv",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
        "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
        "--proc", "/proc", "--dev", "/dev", "--dev-bind", "/dev/dri", "/dev/dri",
        "--ro-bind", "/sys", "/sys", "--tmpfs", "/tmp",
        "--ro-bind", data, "/app",
        "--bind", rt + "/pipewire-0", rt + "/pipewire-0",
        "--setenv", "XDG_RUNTIME_DIR", rt,
        "/app/pocketside-camera", "--check",
    ]
    L.check("the box command line is exactly the documented binds and setenv", argv == expected_prefix, argv)
    L.check("no --die-with-parent, no host home or root path in the box",
            "--die-with-parent" not in argv and str(work / "home") not in argv
            and not any(a.startswith("/home") or a.startswith("/root") for a in argv), argv)
    binds = [(argv[i], argv[i + 1], argv[i + 2]) for i in range(len(argv) - 2) if argv[i] in ("--bind", "--ro-bind")]
    L.check("the bind list has only /usr, ld.so.cache, /sys, data/camera and the PipeWire socket",
            binds == [("--ro-bind", "/usr", "/usr"),
                      ("--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache"),
                      ("--ro-bind", "/sys", "/sys"),
                      ("--ro-bind", data, "/app"),
                      ("--bind", rt + "/pipewire-0", rt + "/pipewire-0")], binds)

    L.check("--check's answer is read as chip ok, chip no or unknown",
            cam.chip_verdict("chip ok\n") == "ok" and cam.chip_verdict("chip no\n") == "no"
            and cam.chip_verdict("something else") is None and cam.chip_verdict("") is None)

    bin_dir = work / "bin"
    bin_dir.mkdir()
    bwrap = bin_dir / "bwrap"
    bwrap.write_text('''#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
pairs = {"--ro-bind": 2, "--bind": 2, "--symlink": 2, "--proc": 1, "--dev": 1, "--dev-bind": 2, "--tmpfs": 1,
         "--setenv": 2}
flags = {"--unshare-all", "--new-session", "--clearenv"}
i = 0
while i < len(args):
    a = args[i]
    if a in flags: i += 1
    elif a in pairs: i += 1 + pairs[a]
    elif a.startswith("--"): sys.exit(9)
    else: break
cmd = args[i:]
with open(os.environ["PK_CAM_BOX_LOG"], "a") as f:
    f.write(json.dumps({"args": args, "cmd": cmd}) + "\\n")
if os.environ.get("PK_CAM_BOX_FAIL") == "1": sys.exit(1)
if cmd and cmd[-1] == "--check":
    print("chip " + open(os.environ["PK_CAM_CHIP"]).read().strip(), flush=True)
    sys.exit(0)
if cmd != ["/app/pocketside-camera"]: sys.exit(8)
sys.exit(subprocess.run([os.environ["PK_CAM_DECODER"]], stdin=sys.stdin, stdout=sys.stdout,
                        stderr=sys.stderr).returncode)
''')
    decoder = work / "decoder"
    decoder.write_text('''#!/usr/bin/env python3
import os, sys, time
open(os.environ["PK_CAM_DECODER_MARK"], "w").write("ran")
print("looked 0", flush=True)
print("dark", flush=True)
sys.stdin.read()
''')
    decoder.chmod(0o755)
    bwrap.chmod(0o755)
    box_log = work / "box.log"
    mark = work / "decoder.mark"
    chip = work / "chip"
    chip.write_text("ok")
    os.environ.update({"PK_CAM_BOX_LOG": str(box_log), "PK_CAM_DECODER": str(decoder),
                       "PK_CAM_DECODER_MARK": str(mark), "PK_CAM_CHIP": str(chip)})

    cam.PROGRAM = data_dir / "pocketside-camera"
    cam.HASH = data_dir / "source.sha256"
    data_dir.mkdir(parents=True, exist_ok=True)
    cam.PROGRAM.write_text("#!/bin/sh\n")
    cam.HASH.write_text(cam.source_hash())
    cam.BWRAP = str(bwrap)

    class Svc:
        def __init__(self):
            self.tasks = set()
            self.errors = []

        def publish(self):
            pass

        def spawn(self, coro):
            t = asyncio.get_running_loop().create_task(coro)
            self.tasks.add(t)

            def done(task):
                self.tasks.discard(task)
                if not task.cancelled() and task.exception():
                    self.errors.append(task.exception())
            t.add_done_callback(done)
            return t

    async def main():
        svc = Svc()
        o = cam.Option(svc)
        L.check("--check runs in the box and answers chip ok", await o.chip_check() == "ok")
        chip.write_text("no")
        L.check("--check in the box answers chip no", await o.chip_check() == "no")
        chip.write_text("ok")
        got = await o.program()
        L.check("the program is started in the box and stays alive",
                got is True and o.proc is not None and o.proc.returncode is None
                and await asyncio.sleep(0.1, result=True), (got, o.proc))
        await asyncio.sleep(0.1)
        L.check("the boxed decoder was the one started, at /app/pocketside-camera",
                mark.exists() and mark.read_text() == "ran", mark)
        calls = [json.loads(x) for x in box_log.read_text().splitlines()]
        L.check("every run went through bwrap: --check ones and the decoder one",
                len(calls) >= 3 and all(c["args"][:3] == ["--unshare-all", "--new-session", "--clearenv"]
                                        for c in calls)
                and any(c["cmd"] == ["/app/pocketside-camera"] for c in calls), calls[-3:])
        if o.proc is not None and o.proc.stdin:
            o.proc.stdin.close()
        await asyncio.sleep(0.2)
        for t in list(svc.tasks):
            t.cancel()
        await asyncio.gather(*list(svc.tasks), return_exceptions=True)

        # without bwrap nothing runs, not even direct
        mark.unlink(missing_ok=True)
        before = len(box_log.read_text().splitlines())
        cam.BWRAP = None
        o = cam.Option(svc)
        L.check("without bwrap --check returns None", await o.chip_check() is None)
        L.check("without bwrap the program refuses to start", await o.program() == "program")
        L.check("without bwrap nothing was executed outside a box", not mark.exists()
                and len(box_log.read_text().splitlines()) == before, len(box_log.read_text().splitlines()))

        # a box that fails refuses the program and does not run it outside
        cam.BWRAP = str(bwrap)
        os.environ["PK_CAM_BOX_FAIL"] = "1"
        o = cam.Option(svc)
        L.check("a failing box makes --check None", await o.chip_check() is None)
        L.check("a failing box makes the program refuse to start", await o.program() == "program")
        L.check("a failing box ran no decoder", not mark.exists(), mark)
        os.environ.pop("PK_CAM_BOX_FAIL")
        L.check("no task raised", not svc.errors, svc.errors)

    asyncio.run(main())
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
