# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The box of paper: its exact arguments; every program runs through bwrap with the box's flags; and with the real
bwrap the page program reaches nothing outside its one writable folder."""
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
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402

spec = importlib.util.spec_from_file_location("option_paper_box", HERE.parent / "options" / "paper" / "__init__.py")
paper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paper)


class Svc:
    pass


o = paper.Option(Svc())
JPEG_BYTES = (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 8
              + b"\xff\xc0\x00\x0b\x08\x00\x64\x00\x64\x01\x01\x11\x00\xff\xd9")


def args_of(argv):
    return list(argv)


work = Path(tempfile.mkdtemp(prefix="pk-paper-box-"))
try:
    rw, ro = work / "rw", work / "ro"
    rw.mkdir()
    ro.mkdir()
    hello = work / "hello.txt"
    hello.write_text("hello\n")
    # the arguments: nice, ionice, prlimit, bwrap with /usr read only, tmpfs /tmp of 16 MB, no host home or /etc
    o.tools = {"bwrap": "/usr/bin/bwrap", "tesseract": "/usr/bin/tesseract", "magick": "/usr/bin/magick",
               "pdfunite": "/usr/bin/pdfunite"}
    argv = o.box_argv(["magick", str(hello)], rw, ro)
    pre = ["nice", "-n", "19", "ionice", "-c", "3", "prlimit", "--fsize=600000000", "/usr/bin/bwrap",
           "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/usr", "/usr",
           "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
           "--symlink", "usr/sbin", "/sbin", "--proc", "/proc", "--dev", "/dev", "--size", str(16 << 20),
           "--tmpfs", "/tmp"]
    L.check("the box begins with nice, ionice, prlimit and bwrap with its isolation flags", argv[:len(pre)] == pre,
            argv[:len(pre)])
    after = argv[len(pre):]
    L.check("the box binds read_page.py read only and the job folder for others read only",
            ["--ro-bind", str(paper.PAGE), str(paper.PAGE)] == after[:3]
            and ["--ro-bind", str(ro), str(ro)] == after[3:6], after[:6])
    rest = after[6:]
    L.check("only the page's own folder is writable; its environment is cleared and fixed",
            rest[:5] == ["--bind", str(rw), str(rw), "--chdir", str(rw)] and rest[5] == "--clearenv", rest[:10])
    # exact bind list: /usr, read_page.py and ro read; only rw writable
    binds = [(argv[i], argv[i + 1], argv[i + 2]) for i in range(len(argv) - 2) if argv[i] in ("--bind", "--ro-bind")]
    L.check("three read-only binds and exactly one writable bind",
            binds == [("--ro-bind", "/usr", "/usr"),
                      ("--ro-bind", str(paper.PAGE), str(paper.PAGE)),
                      ("--ro-bind", str(ro), str(ro)),
                      ("--bind", str(rw), str(rw))], binds)
    L.check("no host home, /etc, network or root is in the box",
            not any(x in argv for x in ("/etc", "/home", "/root", os.path.expanduser("~")))
            and "--unshare-all" in argv and "--die-with-parent" in argv and "--new-session" in argv, argv)
    setenvs = {argv[i + 1]: argv[i + 2] for i in range(len(argv) - 2) if argv[i] == "--setenv"}
    L.check("the box sets PATH, HOME and TMPDIR to the page's folder",
            setenvs.get("PATH") == "/usr/bin:/bin" and setenvs.get("HOME") == str(rw)
            and setenvs.get("TMPDIR") == str(rw) and setenvs.get("LANG") == "C.UTF-8"
            and setenvs.get("OMP_THREAD_LIMIT") == "1" and setenvs.get("MAGICK_TIME_LIMIT") == "140", setenvs)
    L.check("the program and its arguments come last", argv[-2:] == ["magick", str(hello)], argv[-4:])

    # fake bwrap that records itself, marks whether a tool ran inside, and runs the tool in the writable folder
    bin_dir = work / "bin"
    bin_dir.mkdir()
    bwrap = bin_dir / "bwrap"
    bwrap.write_text('''#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
pairs = {"--ro-bind": 2, "--bind": 2, "--symlink": 2, "--size": 1, "--proc": 1, "--dev": 1, "--tmpfs": 1,
         "--chdir": 1, "--setenv": 2}
i, rw, chdir, env_add = 0, None, None, {}
while i < len(args):
    a = args[i]
    if a in pairs:
        v = args[i + 1:i + 1 + pairs[a]]
        if a == "--bind" and v[0] == v[1]:
            rw = v[0]
        if a == "--chdir":
            chdir = v[0]
        if a == "--setenv":
            env_add[v[0]] = v[1]
        i += 1 + pairs[a]
    elif a.startswith("--"):
        i += 1
    else:
        break
cmd = args[i:]
with open(os.environ["PK_PAPER_LOG"], "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "cmd": cmd}) + "\\n")
env = dict(os.environ)
env.update(env_add)
env["PK_INBOX"] = "1"
env["PATH"] = os.path.dirname(os.path.abspath(__file__)) + ":" + env.get("PATH", "/usr/bin:/bin")
p = subprocess.run(cmd, cwd=chdir or rw, env=env, stdin=subprocess.DEVNULL)
sys.exit(p.returncode)
''')
    bwrap.chmod(0o755)
    magick = bin_dir / "magick"
    magick.write_text('''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["PK_PAPER_TOOL_LOG"], "a") as f:
    f.write(json.dumps({"tool": "magick", "args": sys.argv[1:], "inside": os.environ.get("PK_INBOX")}) + "\\n")
if os.environ.get("PK_INBOX") != "1":
    sys.exit(1)
out = sys.argv[-1]
if out.startswith("jpeg:") and out.endswith(".part"):
    open(out[5:], "wb").write(bytes.fromhex(%r))
    sys.exit(0)
if out == "pgm:-":
    sys.stdout.buffer.write(b"P5 1 1 255\\n\\x00")
sys.exit(0)
''' % JPEG_BYTES.hex())
    magick.chmod(0o755)
    tesseract = bin_dir / "tesseract"
    tesseract.write_text('''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["PK_PAPER_TOOL_LOG"], "a") as f:
    f.write(json.dumps({"tool": "tesseract", "args": sys.argv[1:], "inside": os.environ.get("PK_INBOX")}) + "\\n")
if os.environ.get("PK_INBOX") != "1":
    sys.exit(1)
jpg = sys.argv[1]
base = sys.argv[2]
with open(base + ".pdf", "wb") as f:
    f.write(b"%PDF-1.4\\n%%EOF\\n")
with open(base + ".tsv", "w") as f:
    for n in range(5):
        f.write("5\\t1\\t1\\t0\\t0\\t0\\t0\\t10\\t10\\t50\\t90\\tword%d\\n" % n)
''')
    tesseract.chmod(0o755)
    pdfunite = bin_dir / "pdfunite"
    pdfunite.write_text('''#!/usr/bin/env python3
import json, os, shutil, sys
with open(os.environ["PK_PAPER_TOOL_LOG"], "a") as f:
    f.write(json.dumps({"tool": "pdfunite", "args": sys.argv[1:], "inside": os.environ.get("PK_INBOX")}) + "\\n")
if os.environ.get("PK_INBOX") != "1":
    sys.exit(1)
shutil.copyfile(sys.argv[1], sys.argv[-1])
''')
    pdfunite.chmod(0o755)
    log = work / "box.log"
    tool_log = work / "tool.log"
    os.environ["PK_PAPER_LOG"] = str(log)
    os.environ["PK_PAPER_TOOL_LOG"] = str(tool_log)
    (rw / "whole.jpg").write_bytes(b"not really a jpeg")
    o.tools = {"bwrap": str(bwrap), "tesseract": str(tesseract), "magick": str(bin_dir / "magick"),
               "pdfunite": str(pdfunite)}
    got = asyncio.run(o.ocr(rw, "whole"))
    calls = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    tools = [json.loads(x) for x in tool_log.read_text().splitlines()] if tool_log.exists() else []
    L.check("tesseract runs through the box and is read", got is not None and got[1] == 5 and len(calls) == 1,
            (got, calls))
    L.check("tesseract ran inside bwrap, not by itself",
            any(t["tool"] == "tesseract" and t["inside"] == "1" for t in tools)
            and "tesseract" in " ".join(calls[0]["cmd"]), (tools, calls))
    # pdfunite joins through the box with the job folder read-only
    a, b = rw / "a.pdf", rw / "b.pdf"
    a.write_bytes(b"%PDF-1.4\\n%%EOF\\n")
    b.write_bytes(b"%PDF-1.4\\n%%EOF\\n")
    joined = asyncio.run(o.join(rw, [a, b]))
    out_folder = rw / "join"
    calls = [json.loads(x) for x in log.read_text().splitlines()]
    tools = [json.loads(x) for x in tool_log.read_text().splitlines()]
    L.check("pdfunite runs through the box and its output is accepted",
            joined.name == "all.pdf" and paper.is_pdf(joined) and calls[-1]["cmd"][0] == str(pdfunite), calls[-1])
    cargs = calls[-1]["args"]
    triples = [(cargs[i], cargs[i + 1], cargs[i + 2]) for i in range(len(cargs) - 2)
               if cargs[i] in ("--bind", "--ro-bind")]
    L.check("pdfunite ran inside bwrap with the job folder read only",
            any(t["tool"] == "pdfunite" and t["inside"] == "1" for t in tools)
            and ("--ro-bind", str(rw), str(rw)) in triples
            and ("--bind", str(out_folder), str(out_folder)) in triples, (triples, tools))
    # the real read_page.py runs inside the box and its magick and tesseract are inside it too
    pf = work / "page"
    pf.mkdir()
    (pf / "in").write_bytes(bytes.fromhex(JPEG_BYTES.hex()))
    o.tools["magick"] = str(magick)
    got = asyncio.run(o.read(pf, "jpeg"))
    calls = [json.loads(x) for x in log.read_text().splitlines()]
    tools = [json.loads(x) for x in tool_log.read_text().splitlines()]
    L.check("read_page.py, magick and tesseract all run inside the box",
            got[1] == 5 and any("read_page.py" in " ".join(c["cmd"]) for c in calls)
            and any(t["tool"] == "magick" and t["inside"] == "1" for t in tools)
            and any(t["tool"] == "tesseract" and t["inside"] == "1" for t in tools), (got, tools[-3:]))

    # with the real bwrap, a program inside cannot read or write outside its one writable folder
    real = shutil.which("bwrap")
    py = shutil.which("python3")
    if real and py:
        outside = str(L.SRC / "manifest.json")
        before = Path(outside).read_bytes()
        code = (
            "import json, os\n"
            "res = {}\n"
            "try:\n"
            "    open(%r, 'rb').read(1); res['read_outside'] = True\n"
            "except OSError:\n"
            "    res['read_outside'] = False\n"
            "try:\n"
            "    open('/etc/pocketside-probe', 'ab').write(b'x'); res['write_outside'] = True\n"
            "except OSError:\n"
            "    res['write_outside'] = False\n"
            "try:\n"
            "    os.listdir('/etc'); res['etc'] = True\n"
            "except OSError:\n"
            "    res['etc'] = False\n"
            "open('inside.txt', 'w').write('ok')\n"
            "json.dump(res, open('probe.json', 'w'))\n"
        ) % (outside,)
        o.tools["bwrap"] = real
        rc = asyncio.run(o.box(rw, [py, "-I", "-c", code], limit=30))
        probe = json.loads((rw / "probe.json").read_text()) if (rw / "probe.json").exists() else None
        L.check("with the real bwrap a program reaches nothing outside its writable folder",
                rc == 0 and probe == {"read_outside": False, "write_outside": False, "etc": False}
                and Path(outside).read_bytes() == before and (rw / "inside.txt").read_text() == "ok",
                (rc, probe))
    else:
        print("not run: the real bwrap or python3 is not present")
finally:
    shutil.rmtree(work, ignore_errors=True)
L.finish()
