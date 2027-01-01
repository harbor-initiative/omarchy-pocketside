# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Graphical onboarding backend: a small launcher and a newline-delimited JSON session.

`pocketside onboard` opens the wizard in the running shell overlay, or in the standalone window when that is not
available, and otherwise says how to run setup in a terminal. `pocketside onboard session` is the line protocol the
wizard UI talks to: one JSON object per line on standard input and output, driving the existing setup steps under
the shared setup lock. No terminal or sudo is started here, no pairing token or password is put on a command line or
in a progress sentence, and nothing is written beside the code.
"""
import collections
import json
import os
import shutil
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True

import common  # noqa: E402
import pair as pairing  # noqa: E402
import placed  # noqa: E402
import settings  # noqa: E402
import setup  # noqa: E402

PLUGIN_ID = "harbor-initiative.pocketside"
CANCELLED = "Setup stopped. What is done stays."
TERMINAL_FALLBACK = "Run setup in a terminal: pocketside setup"
# the step ids the wizard UI shows; setup's own step ids are mapped onto these
STATE_STEPS = ("welcome", "transport", "computer", "pair", "tailscale", "keys", "bridge", "app", "rights",
               "connect", "choices", "desktop", "check")
PAIR_FILES = ("pair.json", "pair-phone.crt")


class _RenewQr(Exception):
    """The QR wait was asked for a fresh code: stop that attempt and run its step again."""


def _file_ident(path):
    try:
        st = os.lstat(path)
    except OSError:
        return None
    return (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)


def _remedy(code):
    """How the wizard may recover from a refusal: fallback, retry or terminal."""
    code = str(code or "")
    if code in ("not_announced", "not_showing", "two_phones", "code", "code_needed", "pair", "unpaired"):
        return "fallback"
    if code in ("missing", "systemd", "locked", "tailscale_off_here", "lan_no_address", "sign", "old_android"):
        return "terminal"
    return "retry"


def _steps_state():
    """Each wizard step as "done" or "todo", derived from the files setup already keeps."""
    try:
        rec = placed.Record()
        items = rec.items() if rec.path.exists() else []
        done = rec.done() if rec.path.exists() else False
    except Exception:
        items, done = [], False
    saved_link = setup._saved_link()
    phone_json = pairing.paired_serial() is not None
    st = common.read_state() or {}
    ph = st.get("phone") or {}
    now = settings.load()
    item_kinds = {it.get("kind") for it in items}
    states = {
        "welcome": done or saved_link is not None,
        "transport": saved_link is not None,
        "computer": done or (saved_link is not None and (setup.keys_ok() or "tree" in item_kinds)),
        "pair": phone_json,
        "tailscale": done or (phone_json and setup.link_mode() == "lan"),
        "keys": setup.keys_ok(),
        "bridge": bool(ph.get("bridge")),
        "app": done or now.get("alerts") is False or bool(ph.get("app")) or "phone-app" in item_kinds,
        "rights": done or (bool(ph.get("app")) and not (st.get("needs") or {}).get("code")),
        "connect": done or bool(ph.get("connected")) or bool(ph.get("app")),
        "choices": setup._choices_made(),
        "desktop": done,
        "check": done,
    }
    return [{"id": step, "state": "done" if states.get(step) else "todo"} for step in STATE_STEPS]


def _ask_specs():
    """Every question setup or pair can ask, as the structured ask event fields (without "event")."""
    transport = [
        {"value": "", "label": "Tailscale",
         "detail": "Tailscale on this computer and your phone, signed in with the same account."},
        {"value": "lan", "label": "This local network",
         "detail": "Both on the same Wi-Fi or local network, without Tailscale."},
    ]
    switches = [{"value": str(n), "label": name, "detail": says}
                for n, (name, says) in enumerate(settings.CORE_SAYS.items(), 1)]
    return {
        setup.LINK_ASK: {"id": "transport", "kind": "choice", "text": setup.LINK_ASK,
                         "options": transport, "default": ""},
        setup.WAIT_ENTER: {"id": "wait", "kind": "wait", "text": setup.WAIT_ENTER, "button": "Check again"},
        setup.TAKE_OVER: {"id": "replace", "kind": "confirm", "text": setup.TAKE_OVER,
                          "confirm": "Replace", "cancel": "Keep"},
        setup.TS_NOT_INSTALLED: {"id": "tailscale_phone", "kind": "wait", "text": setup.TS_NOT_INSTALLED,
                                 "button": "Check again"},
        setup.CHOICE_ASK: {"id": "choices", "kind": "multi", "text": setup.CHOICE_ASK,
                           "options": switches, "default": []},
        setup.APP_ASK: {"id": "app", "kind": "confirm", "text": setup.APP_ASK,
                        "confirm": "Install", "cancel": "Leave it out"},
        setup.HOTSPOT_NAME: {"id": "hotspot_name", "kind": "text", "text": setup.HOTSPOT_NAME},
        setup.HOTSPOT_KEY: {"id": "hotspot_key", "kind": "password", "text": setup.HOTSPOT_KEY},
        setup.OPEN_ASK: {"id": "begin", "kind": "confirm", "text": setup.OPEN_ASK,
                         "confirm": "Begin", "cancel": "Leave"},
        pairing.ASK: {"id": "pair_code", "kind": "code", "text": pairing.ASK, "digits": 6},
    }


def _answer(question, value):
    """The terminal answer string setup expects, from the answer token the wizard sends."""
    if value is None:
        value = ""
    if isinstance(value, list):
        value = " ".join(str(x) for x in value)
    elif isinstance(value, bool):
        value = "y" if value else ""
    elif not isinstance(value, str):
        value = str(value)
    if question is setup.CHOICE_ASK:
        names = list(settings.CORE_SAYS)
        picked = []
        for token in value.split():
            if token.isdigit():
                picked.append(token)
            elif token in names:
                picked.append(str(names.index(token) + 1))
        return " ".join(picked)
    if question is setup.APP_ASK and value.strip() == "":
        return "n"                     # a wizard confirm's cancel token means "leave it out" here
    if question is setup.APP_ASK and value.strip().lower() in ("y", "yes", "true", "1"):
        return "y"
    if question is setup.TAKE_OVER and value.strip().lower() in ("y", "yes", "true", "1"):
        return "y"
    return value


class OnboardFrontend:
    """A setup frontend that turns questions, progress and refusals into protocol events."""

    def __init__(self, session):
        self.session = session
        self.step = ""
        self.stopping = False

    def say(self, text):
        if self.stopping:
            return
        self.session.qr_kind = None
        self.session.send({"event": "step", "id": self.step, "state": "running", "text": str(text)})

    def emit(self, event, **fields):
        if event == "qr":
            kind = fields.get("kind")
            self.session.qr_kind = kind if kind in ("pair", "adb") else None
            if self.session.qr_kind is not None:
                self.session.own_qr_run = True
                self.session.note_pair_owned()
        else:
            self.session.qr_kind = None
        self.session.send({"event": event, **fields})

    def ask(self, question):
        spec = _ask_specs().get(question)
        if spec is None:
            spec = {"id": "question", "kind": "text", "text": question}
        self.session.qr_kind = None
        self.session.send({"event": "ask", **spec})
        while True:
            req = self.session.read_request()
            if req is None:
                self.session.quit_requested = True
                self.stopping = True
                raise setup._Stopped()
            cmd = req.get("cmd")
            if cmd == "cancel":
                self.stopping = True
                raise setup._Stopped()
            if cmd == "quit":
                self.stopping = True
                self.session.quit_requested = True
                raise setup._Stopped()
            if cmd == "new_qr":
                continue
            if cmd == "answer" and req.get("id", spec["id"]) == spec["id"]:
                return _answer(question, req.get("value"))

    def refused(self, code, text):
        self.session.qr_kind = None
        self.session.send({"event": "refused", "step": self.step, "code": str(code), "text": str(text),
                           "remedy": _remedy(code)})

    def interrupted(self):
        if not self.session.quit_requested:
            self.session.send({"event": "cancelled", "text": CANCELLED})
        self.session.quit_requested = True


class OnboardSession:
    """One newline-delimited JSON onboarding session on standard input and output."""

    def __init__(self):
        self.frontend = OnboardFrontend(self)
        self.quit_requested = False
        self.qr_kind = None
        self.last_step = ""
        self.own_qr_run = False
        self.pair_baseline = {}
        self.pair_owned = {}
        self.cv = threading.Condition()
        self.queue = collections.deque()
        self.reader = None

    def send(self, event):
        try:
            sys.stdout.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()
        except (BrokenPipeError, OSError):
            self.quit_requested = True

    def _read_loop(self):
        try:
            while True:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    req = {}
                else:
                    try:
                        req = json.loads(line)
                    except ValueError:
                        req = {}
                    if not isinstance(req, dict):
                        req = {}
                with self.cv:
                    self.queue.append(req)
                    self.cv.notify_all()
        except (OSError, KeyboardInterrupt, ValueError):
            pass
        finally:
            with self.cv:
                self.queue.append(None)
                self.cv.notify_all()

    def read_request(self):
        with self.cv:
            while not self.queue:
                self.cv.wait()
            return self.queue.popleft()

    def _pump_wait(self):
        """Handle control commands that arrive while setup waits (QR wait, connection wait)."""
        with self.cv:
            while self.queue:
                req = self.queue[0]
                if req is None:
                    self.queue.popleft()
                    self.quit_requested = True
                    raise setup._Stopped()
                cmd = req.get("cmd") if isinstance(req, dict) else None
                if cmd in ("cancel", "quit"):
                    self.queue.popleft()
                    if cmd == "quit":
                        self.quit_requested = True
                    raise setup._Stopped()
                if cmd == "new_qr" and self.qr_kind in ("pair", "adb"):
                    self.queue.popleft()
                    raise _RenewQr()
                return

    def _wait_for(self, check, limit, pause=0.5):
        """setup.wait_for while the session is running: wakes for new_qr/cancel/quit and notes owned pair files."""
        end = time.monotonic() + limit
        while not check():
            self.note_pair_owned()
            self._pump_wait()
            if check():
                return True
            left = end - time.monotonic()
            if left <= 0:
                return False
            with self.cv:
                self.cv.wait(min(pause, left))
        self.note_pair_owned()
        return True

    def _pair_snapshot(self):
        out = {}
        for name in PAIR_FILES:
            ident = _file_ident(common.LINK / name)
            if ident is not None:
                out[name] = ident
        return out

    def note_pair_owned(self):
        if not self.own_qr_run:
            return
        current = self._pair_snapshot()
        for name, ident in current.items():
            if self.pair_baseline.get(name) != ident:
                self.pair_owned[name] = ident

    def _clear_owned_pair_files(self):
        for name, ident in list(self.pair_owned.items()):
            path = common.LINK / name
            if _file_ident(path) != ident:
                continue
            try:
                path.unlink()
            except OSError:
                pass
        self.pair_owned = {}

    def inspect(self):
        self.send({
            "event": "state",
            "steps": _steps_state(),
            "link": setup._saved_link(),
            "phone": {"paired": pairing.paired_serial() is not None},
            "done": self._done(),
        })

    def _done(self):
        try:
            rec = placed.Record()
            return rec.done() if rec.path.exists() else False
        except Exception:
            return False

    def _run_transport(self, step):
        self.frontend.step = step
        self.frontend.stopping = False
        self.send({"event": "step", "id": step, "state": "running"})
        try:
            with setup._lock(False):
                c = setup.Ctx(False, self.frontend.say, False, self.frontend)
                c.label = "This computer"
                setup.choose_link(c)
        except placed.Busy as e:
            self.frontend.refused("busy", e.text)
            return
        except setup.Refused as e:
            self.frontend.refused(e.code or "failed", e.text)
            return
        except (OSError, ValueError):
            self.frontend.refused("failed", setup.STEP_BROKE)
            return
        except (KeyboardInterrupt, setup._Stopped):
            self.frontend.interrupted()
            return
        if self.frontend.stopping:
            return
        self.send({"event": "step", "id": step, "state": "done"})

    def run(self, req):
        step = req.get("step")
        if isinstance(step, str) and step:
            self.last_step = step
        names = [name for name, _, _ in setup.STEPS]
        self.own_qr_run = False
        self.qr_kind = None
        if step in ("welcome", "transport"):
            self._run_transport(step)
            return
        requested = step
        run_step = "connected" if step == "connect" else step
        if not isinstance(run_step, str) or run_step not in names:
            self.frontend.step = requested if isinstance(requested, str) else ""
            self.send({"event": "refused", "step": self.frontend.step, "code": "usage",
                       "text": setup.STEPS_TEXT.format(", ".join(names)), "remedy": "retry"})
            return
        self.frontend.step = requested
        self.frontend.stopping = False
        self.send({"event": "step", "id": requested, "state": "running"})
        while True:
            self.own_qr_run = False
            self.qr_kind = None
            self.pair_baseline = self._pair_snapshot()
            try:
                code = setup.run(step=run_step, say=self.frontend.say, frontend=self.frontend)
                break
            except _RenewQr:
                self.frontend.stopping = False
                self.note_pair_owned()
                continue
        self.qr_kind = None
        if code:
            return                      # refused/cancelled already sent by the frontend hooks
        self.send({"event": "step", "id": requested, "state": "done"})
        if run_step == "check":
            self.send({"event": "done", "text": setup.finish_text(setup.Ctx(False, lambda text: None, False))})

    def retry(self, req):
        step = req.get("step")
        if not isinstance(step, str) or not step:
            step = self.last_step
        if isinstance(step, str) and step:
            self.run({"step": step})
        else:
            self.inspect()

    def main(self):
        orig_wait_for = setup.wait_for
        setup.wait_for = self._wait_for
        self.reader = threading.Thread(target=self._read_loop, daemon=True)
        self.reader.start()
        try:
            while True:
                req = self.read_request()
                if req is None or req.get("cmd") == "quit":
                    break
                cmd = req.get("cmd")
                try:
                    if cmd == "inspect":
                        self.inspect()
                    elif cmd == "run":
                        self.run(req)
                    elif cmd == "retry":
                        self.retry(req)
                    elif cmd == "new_qr":
                        pass            # handled during the QR wait; nothing to renew otherwise
                    elif cmd == "cancel":
                        self.send({"event": "cancelled", "text": CANCELLED})
                        self.quit_requested = True
                except setup._Stopped:
                    pass
                except Exception:
                    step = self.frontend.step if isinstance(self.frontend.step, str) else ""
                    self.send({"event": "refused", "step": step, "code": "failed",
                               "text": setup.STEP_BROKE, "remedy": "retry"})
                if self.quit_requested:
                    break
        finally:
            setup.wait_for = orig_wait_for
            self.qr_kind = None
            self._clear_owned_pair_files()
        return 0


def launch(standalone=False):
    """Open the wizard in the shell overlay, else the standalone window, else say how to use terminal setup."""
    if not standalone and shutil.which("omarchy-shell"):
        try:
            done = subprocess.run(["omarchy-shell", "shell", "summon", PLUGIN_ID, "{}"],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=5, check=False)
            if done.returncode == 0:
                return 0
        except (OSError, subprocess.SubprocessError):
            pass
    plugin_qml = setup.SRC / "desktop" / "OnboardWindow.qml"
    data_qml = setup.DATA / "current" / "desktop" / "OnboardWindow.qml"
    qml = plugin_qml if plugin_qml.is_file() else (data_qml if data_qml.is_file() else None)
    shell = shutil.which("quickshell")
    if qml is not None and shell:
        env = dict(os.environ, POCKETSIDE_STANDALONE="1")
        if qml == data_qml:
            plugin = setup.PLUGIN if (setup.PLUGIN / "bar").is_dir() else setup.SRC
            env.update(POCKETSIDE_PLUGIN=str(plugin),
                       POCKETSIDE_SERVICE=str(setup.DATA / "current" / "service" / "pocketside"))
        try:
            subprocess.Popen([shell, "--path", str(qml)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True, env=env)
            return 0
        except (OSError, subprocess.SubprocessError):
            pass
    print(TERMINAL_FALLBACK)
    return 1


def main(argv):
    args = list(argv)
    if args[:1] == ["session"]:
        session = OnboardSession()
        try:
            return session.main()
        except Exception:
            return 1
    if args[:1] == ["standalone"]:
        return launch(standalone=True)
    if not args:
        return launch(standalone=False)
    return 2
