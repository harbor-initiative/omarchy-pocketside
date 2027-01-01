# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The box of the setup tests: tests/_stand.py's box, with the setup stand-ins first on the PATH, a copy of the
repository to run setup from (the phone part's release file is written into the copy only), a local HTTPS server
that holds the phone part, and a child runner that can be killed at a chosen change on disk."""
import hashlib
import io
import json
import os
import pty
import shutil
import signal
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402
import _stand_setup as SS  # noqa: E402

REPO = Path(os.environ.get("PK_SETUP_SRC") or HERE.parent)   # a copy to test instead, when set
CHILD = HERE / "_setup_child.py"
VERSION = "0.2.0"
ARCHIVE = f"pocketside-phone-{VERSION}.zip"
READY_PHONE = {"tailscale_on": True, "tailscale_app": True, "app_code": 200}
# desktop/ is left out: its window module calls the installed window manager and launcher, which no test runs; the
# desktop test puts its own stand-in in place of it
COPY_SKIP = {"tests", ".git", "__pycache__", "phone/release.json", "desktop"}
TOOL_NAMES = ("adb", "avahi-browse", "tailscale", "systemctl", "scrcpy", "wl-copy")


def _app_unsigned():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("AndroidManifest.xml", b"<manifest/>")
        zf.writestr("classes.dex", b"dex\n035\x00" + b"\x00" * 64)
    return buf.getvalue()


class SetupBox(S.Box):
    def __init__(self):
        super().__init__()
        os.chdir(self.root)                     # children write where they run: the box, not the repository
        SS.base.STATE = self.stand              # the stand's state is this box's, whatever path imports it
        SS.base.PHONE = self.phone
        (self.root / SS.MARK).write_text("a test box\n")
        self.src = self.root / "src"
        self.share = self.root / "share" / "scrcpy"
        self.fresh()
        self.server = None

    def fresh(self):
        """An empty home and an empty phone and computer, with the copy in place."""
        self.reset()
        if self.stand.exists():
            shutil.rmtree(self.stand)
        self.stand.mkdir(parents=True)
        for name in TOOL_NAMES:
            link = self.bin / name
            if link.is_symlink() or link.exists():
                link.unlink()
            os.symlink(SS.HERE / "_stand_setup.py", link)
        for name in SS.PHONE_NAMES:
            link = self.phonebin / name
            if link.is_symlink() or link.exists():
                link.unlink()
            os.symlink(SS.HERE / "_stand_setup.py", link)
        if not self.src.exists():
            self._copy_repo()
            self._write_release()
        self.share.mkdir(parents=True, exist_ok=True)
        if not (self.share / "scrcpy-server").exists():
            (self.share / "scrcpy-server").write_bytes(b"scrcpy server stand\n")
        self.stand_phone()
        self.computer(tailscale="Running", ip="100.64.0.7", service=False, scrcpy="5.0.1")
        self.check_stands()

    def cleanup(self):
        """Stop the helper this box's stand started, then remove the box. Only a process whose command is the stand's
        own helper is stopped, and only the one whose pid the stand wrote in this box."""
        pidfile = self.stand / "files" / "pid"
        if pidfile.exists():
            try:
                pid = int(pidfile.read_text())
                if b"pocketside-bridge" in Path(f"/proc/{pid}/cmdline").read_bytes():
                    os.kill(pid, signal.SIGTERM)
            except (OSError, ValueError):
                pass
        super().cleanup()

    def snapshot(self, name):
        """Keep the home folder and the stand's state as they are now, under `name`."""
        d = self.root / "snapshots" / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        shutil.copytree(self.home, d / "home", symlinks=True)
        shutil.copytree(self.stand, d / "stand", symlinks=True)

    def restore(self, name):
        """Put back the home folder and the stand's state kept under `name`."""
        d = self.root / "snapshots" / name
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.copytree(d / "home", self.home, symlinks=True)
        shutil.rmtree(self.stand, ignore_errors=True)
        shutil.copytree(d / "stand", self.stand, symlinks=True)

    def check_stands(self):
        """A test must never reach a real tool: the stand-ins are the first on the PATH, or the test ends here."""
        for name in TOOL_NAMES:
            if shutil.which(name) != str(self.bin / name):
                sys.exit(f"stand-in {name} is not the one that runs on the PATH")

    def _copy_repo(self):
        for p in sorted(REPO.rglob("*")):
            rel = p.relative_to(REPO)
            if any(part in COPY_SKIP for part in rel.parts) or rel.as_posix() in COPY_SKIP:
                continue
            target = self.src / rel
            if p.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif p.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, target)
        (self.src / "setup").mkdir(exist_ok=True)

    def _write_release(self):
        """The phone part, served over HTTPS on loopback and checked by its sha256 like the real one."""
        files = {"bridge.dex": b"dex stand\n" * 20, "LICENSE": b"licence stand\n", "app-unsigned.apk": _app_unsigned()}
        archive = S.make_archive(self.root / ARCHIVE, files)
        data = archive.read_bytes()
        cert, key = S.make_cert(self.root)
        os.environ["SSL_CERT_FILE"] = str(cert)
        self.server = S.Server({f"/{ARCHIVE}": lambda h: h.send_answer(200, {"Content-Length": str(len(data))}, data)},
                               cert, key)
        release = {"version": VERSION, "file": ARCHIVE, "url": f"{self.server.base}/{ARCHIVE}",
                   "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        (self.src / "phone" / "release.json").write_text(json.dumps(release, indent=1) + "\n")

    # ---------- the phone and the computer, as the stand keeps them

    def phone_now(self):
        return self.phone_state()

    def computer(self, **fields):
        """The computer's side as the stand keeps it: Tailscale, the user's service and scrcpy's version."""
        path = self.stand / "computer.json"
        c = json.loads(path.read_text()) if path.exists() else {}
        c.update(fields)
        path.write_text(json.dumps(c))
        return c

    def phone_set(self, **fields):
        return self.stand_phone(**fields)

    def stand_phone(self, **fields):
        """The stand's phone, ready as setup expects it (Tailscale on and installed, the app at this version's code)
        unless the test names another state. A field already on the phone is kept."""
        have = self.phone_state() if self.phone.exists() else {}
        for name, value in READY_PHONE.items():
            if name not in have:
                fields.setdefault(name, value)
        return super().stand_phone(**fields)


def child(src, step=None, kill_at=0, auto=False, stdin="", path=None, killstep=None,
          intstep=None, intat=0, preset=None, tty=False):
    """Run setup in a child process from the copy at `src`: (exit code, its output). With kill_at, the child is killed
    with SIGKILL at that change on disk; intstep and intat interrupt it with Ctrl+C instead. With path, the child searches
    only that PATH. With tty, the child's standard input is a terminal, as the opening question needs."""
    cmd = [sys.executable, "-I", str(CHILD), str(src), step or "", str(kill_at), "auto" if auto else ""]
    for name, value in (("killstep", killstep), ("intstep", intstep), ("intat", intat), ("preset", preset)):
        if value:
            cmd.append(f"{name}={value}")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.setdefault("PK_TEST_PAGE_WAIT", "3")
    env.setdefault("PK_TEST_PAGE_LOOK", "0.3")
    if path is not None:
        env["PATH"] = path
    if tty:
        master, slave = pty.openpty()
        proc = subprocess.Popen(cmd, stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        os.close(slave)
        os.write(master, stdin.encode())
        out, err = proc.communicate(timeout=240)
        os.close(master)
        return proc.returncode, out.decode() + err.decode()
    done = subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=240, env=env)
    return done.returncode, done.stdout + done.stderr


def tree_digests(folder):
    """{relative path: sha256} of every file under `folder`, for the check that a second run changes nothing."""
    out = {}
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file() and not p.is_symlink():
            out[str(p.relative_to(folder))] = hashlib.sha256(p.read_bytes()).hexdigest()
        elif p.is_symlink():
            out[str(p.relative_to(folder))] = "link:" + os.readlink(p)
    return out
