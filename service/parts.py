# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The parts of the service: the core modules that always run, and the options that run when they are switched on.

- A core part is a file in service/ (screen.py, alerts.py, alerting.py, files.py, share.py, page.py) with a class
  `Part`. A missing or broken one is logged once and its names are missing from `ready`; nothing else changes.
- An option is a folder in options/ with option.json and a package __init__.py holding a class `Option`. Only
  options that are on are imported, and they load in the order of their `needs`. Every option is read for its
  level range and needs, so what this phone cannot run is known on or off. The package is loaded
  by its file path as `option_<name>`, so options/ is never on sys.path and the core never imports from it.
- Every part derives from Part and overrides only the hooks it needs; see the class below.
Parts are never unloaded while the service runs: a change of options restarts the service."""
import asyncio
import contextlib
import importlib
import importlib.util
import json
import shutil
import sys
import time

import common
import settings

CORE = ("screen", "alerts", "alerting", "files", "share", "page", "desk")
OPTIONS_DIR = common.APP.parent / "options"


class Part:
    """Every hook, doing nothing. `self.svc` is the service (service.py lists what a part may call on it).
    Hooks that are not `async` run on the loop and must not wait."""
    COMMANDS = ()                       # the first words of the commands this part takes

    def __init__(self, svc):
        self.svc = svc

    def start(self):                    # the loop runs; the listening socket is up
        pass

    async def stop(self):               # before the service ends; at most 5 s
        pass

    def names(self):                    # ready names now: the ones that work right now
        return []

    def phone(self):                    # keys merged into state["phone"]
        return {}

    def state(self):                    # top-level keys of the state file
        return {}

    def need(self):                     # None, or {"code", "text", "action", "label"}: what the user must do
        return None

    def command(self, cmd, said):       # (ok, sentence), at once; long work goes on with svc.spawn
        return False, "That command wasn't understood."

    def connected(self, side):          # "bridge" or "app": it has said what it can do
        pass

    def disconnected(self, side):
        pass

    def message(self, side, m):         # a line from the phone that answers nothing: {"type": ...}
        pass

    def power(self, level, charging):   # the phone's battery, each time it is heard
        pass

    def locked_changed(self):           # after `locked yes|no`; svc.locked() is True, False or None
        pass

    def option_changed(self, name):     # a setting or switch changed: its name
        pass

    def network_changed(self):
        pass

    def woke(self):                     # after sleep
        pass

    def dropped(self):                  # the service closes the link on purpose
        pass

    def busy(self):                     # False; True: the phone must hear from us every 25 s; "open": every 2 s
        return False

    def covering(self):                 # True: something of this part stands in the phone window's place
        return False

    def dnd_changed(self, on):          # Do Not Disturb here went on or off
        pass

    def open_command(self, alert, seen):    # the command a click on an alert runs instead of "open on phone", or None
        return None

    def photo(self, item):              # {"id", "kind", "name"} when the item is in this part's photo list, else None
        return None

    def photos_close(self):             # True: this part cancelled its own search and closed its photo list
        return False

    def takes_call(self):               # True: this part draws call cards itself
        return False

    def mark_alert(self, alert):        # True: this alert carries the mark of this part in the state
        return False

    def installed(self):                # a root option's fixed system files are there
        return True

    def stay_awake(self):               # an app window is about to give way to the phone's window
        pass

    def pictured(self):                 # its first frame is on the screen
        pass

    def unwanted(self):                 # the user closed it, or the phone has gone
        pass

    def hold(self):                     # None, or the sentence why the service must not restart now
        return None

    async def gate(self, why):          # may the phone's picture start now? False: this part shows something instead
        return True


class Parts:
    """All parts as one. A call goes to each part; a fault stays with the part that made it."""

    def __init__(self, svc):
        self.svc = svc
        self.all = {}                   # name -> part, for every part that loaded
        self.owner = {}                 # first word of a command -> (name, part)
        self.broken = []                # options that did not load
        self.ranges = {}                # option -> [first, last] Android API level, from option.json
        self.needs = {}                 # option -> the options it needs
        self.root = {}                  # option -> bool: its system files come from `pocketside system`
        self.impossible = set()         # options this phone cannot run: not started, and shown so
        self.sdk = saved_sdk()          # the phone's API level, as setup or the last greeting wrote it
        self.faults = {}
        for name in CORE:
            self.core(name)
        for name in option_names():     # every option of this copy, on or off
            self.note(name)
        for name in sorted(self.blocked()):
            self.set_impossible(name)
        on = svc.settings["on"]
        wanted = [n for n in settings.OPTIONS if on.get(n)]
        self.options(wanted)
        for name, part in self.all.items():
            self.own(name, part)

    def note(self, name):
        """The level range and the needs of an option, from its option.json. One that cannot be read has neither, and
        is neither impossible nor broken until it is switched on."""
        try:
            d = read_option(name)
        except (OSError, ValueError):
            return
        self.ranges[name] = d["android"]
        self.needs[name] = d["needs"]
        self.root[name] = d["root"]

    def core(self, name):
        try:
            module = importlib.import_module(name)
            self.all[name] = module.Part(self.svc)
        except ModuleNotFoundError as e:
            common.log("part_off", name, "missing" if e.name == name else type(e).__name__)
        except Exception as e:
            common.log("part_off", name, type(e).__name__)

    def own(self, name, part):
        """Each first word of a part's commands goes to the first part that claims it."""
        for word in part.COMMANDS:
            if word in self.owner:
                common.log("name_taken", word, self.owner[word][0])
            else:
                self.owner[word] = (name, part)

    def fits(self, name):
        """Whether the phone's Android API level is in the option's `android` range. Before a phone has said its
        level, every option fits."""
        span = self.ranges.get(name)
        return span is None or self.sdk is None or span[0] <= self.sdk <= span[1]

    def blocked(self):
        """The options this phone cannot run: those whose range leaves its level out, and every option that needs one
        of them."""
        out = {n for n in self.ranges if not self.fits(n)}
        grew = True
        while grew:
            grew = False
            for n in self.ranges:
                if n not in out and set(self.needs.get(n, [])) & out:
                    out.add(n)
                    grew = True
        return out

    def set_impossible(self, name):
        if name not in self.impossible:
            self.impossible.add(name)
            common.log("impossible", name)

    async def phone_sdk(self, sdk):
        """The phone's Android API level, from its greeting. What it cannot run is stopped and shown as impossible on
        this phone; what fits again and is on is loaded. The level is kept in phone.json. Returns whether what is
        loaded changed, so that the phone is told the new list."""
        if type(sdk) is not int or sdk == self.sdk:
            return False
        self.sdk = sdk
        with contextlib.suppress(OSError):
            write_sdk(sdk)
        now = self.blocked()
        back = sorted(self.impossible - now)
        changed = False
        for name in sorted(now):
            self.set_impossible(name)
            if name in self.all:
                await self.stop_one(name)
                changed = True
        self.impossible -= set(back)
        on = self.svc.settings["on"]
        wanted = [n for n in back if on.get(n)]
        if wanted:
            self.options(wanted)
        for name in wanted:
            if name in self.all:
                self.own(name, self.all[name])
                self.start_one(name)
                changed = True
        return changed

    async def stop_one(self, name):
        part = self.all.pop(name)
        for word in [w for w, (owner, _) in self.owner.items() if owner == name]:
            del self.owner[word]
        try:
            await asyncio.wait_for(part.stop(), 5)
        except Exception as e:
            self.fault(name, "stop", e)

    def start(self):
        for name, part in list(self.all.items()):
            if getattr(self, "root", {}).get(name) and not self.system_installed(name):
                continue
            try:
                part.start()
            except Exception as e:
                self.fault(name, "start", e)

    def start_one(self, name):
        if getattr(self, "root", {}).get(name) and not self.system_installed(name):
            return
        try:
            self.all[name].start()
        except Exception as e:
            self.fault(name, "start", e)

    def mark_broken(self, name):
        if name not in self.broken:
            self.broken.append(name)

    def options(self, names):
        """Read the options that are on, then load them in the order of their `needs`; the rest is broken. What the
        phone cannot run is named as impossible, not broken, and is not loaded."""
        read = {}
        for name in names:
            try:
                read[name] = read_option(name)
                self.ranges[name] = read[name]["android"]
                self.needs[name] = read[name]["needs"]
                self.root[name] = read[name]["root"]
            except Exception as e:
                self.mark_broken(name)
                common.log("option_broken", name, type(e).__name__)
        blocked = self.blocked()
        for name in read:
            if name in blocked:
                self.set_impossible(name)
        tried, works = set(), set(self.all)
        while True:
            ready = [n for n in read if n not in tried and set(read[n]["needs"]) <= works]
            if not ready:
                break
            for name in ready:
                tried.add(name)
                if name in blocked:
                    continue
                folder = OPTIONS_DIR / name
                try:
                    if [p for p in read[name]["programs"] if not shutil.which(p)]:
                        raise LookupError("program missing")
                    cls = load_file(f"option_{name}", folder / "__init__.py", "Option", folder)
                    self.all[name] = cls(self.svc)
                    works.add(name)
                except Exception as e:
                    self.mark_broken(name)
                    common.log("option_broken", name, type(e).__name__)
        for name in read:
            if name not in tried and name not in blocked:       # a need that is not on, or is broken, or a loop
                self.mark_broken(name)
                common.log("option_broken", name, "needs")

    def fault(self, name, hook, e):
        """Logged once a minute for each part and hook: a hook runs at every change of the state."""
        last = self.faults.get((name, hook), float("-inf"))
        if time.monotonic() - last >= 60:
            self.faults[name, hook] = time.monotonic()
            common.log("part_fault", name, hook, type(e).__name__)

    def each(self, hook, *args):
        out = []
        for name, part in list(self.all.items()):
            try:
                out.append(getattr(part, hook)(*args))
            except Exception as e:
                self.fault(name, hook, e)
        return out

    def ready(self):
        out = []
        for name, part in list(self.all.items()):
            try:
                names = part.names()
            except Exception as e:
                self.fault(name, "names", e)
                continue
            if getattr(self, "root", {}).get(name) and not self.system_installed(name):
                continue
            out.extend(names)
        return out

    def system_installed(self, name):
        """Whether an option's fixed system files are there: a non-root option always is, a root option asks its own
        installed(), and a fault counts as not installed."""
        try:
            root = getattr(self, "root", {}).get(name)
            if root is None:
                try:
                    root = read_option(name)["root"]
                except (OSError, ValueError):
                    return False
            if not root:
                return True
            part = self.all.get(name)
            loaded = False
            if part is None:
                folder = OPTIONS_DIR / name
                cls = load_file(f"option_{name}", folder / "__init__.py", "Option", folder)
                part = cls(self.svc)
                loaded = True
            try:
                return part.installed() is True
            finally:
                if loaded:
                    sys.modules.pop(f"option_{name}", None)
        except Exception as e:
            self.fault(name, "installed", e)
            return False

    def phone(self):
        """Every part's keys of the phone's block, when JSON can write them; a part that cannot is logged and left out."""
        out = {}
        for name, part in list(self.all.items()):
            try:
                d = part.phone()
                json.dumps(d)
                if not isinstance(d, dict):
                    raise TypeError("phone is not a dict")
            except Exception as e:
                self.fault(name, "phone", e)
                continue
            out.update(d)
        return out

    def state(self):
        """Every part's keys, when JSON can write them. A part whose state cannot be written is logged and left out,
        so that one part never stops the state file."""
        out = {}
        for name, part in list(self.all.items()):
            try:
                d = part.state()
                json.dumps(d)
                if not isinstance(d, dict):
                    raise TypeError("state is not a dict")
            except Exception as e:
                self.fault(name, "state", e)
                continue
            out.update(d)
        return out

    def need(self):
        return next((n for n in self.each("need") if n), None)

    def hold(self):
        return next((h for h in self.each("hold") if h), None)

    def covering(self):
        return any(v is True for v in self.each("covering"))

    def open_command(self, alert, seen):
        for value in self.each("open_command", alert, seen):
            if value is not None:
                return value
        return None

    def _part(self, name, hook, *args):
        part = self.all.get(name)
        if part is None:
            return None
        try:
            return getattr(part, hook)(*args)
        except Exception as e:
            self.fault(name, hook, e)
            return None

    async def may_app(self):
        """Directly before an app window starts. A missing part, a fault or a wait over 3 s means no."""
        part = self.all.get("apps")
        if part is None:
            self.fault("apps", "ok", LookupError("missing"))
            return False
        try:
            return await asyncio.wait_for(part.ok(), 3) == "open"
        except Exception as e:
            self.fault("apps", "ok", e)
            return False

    def app_newer(self, wish):
        return self._part("apps", "newer", wish)

    def app_refused(self, error):
        self._part("apps", "refused", error)
        screen = self.all.get("screen") or (self.svc.part("screen") if hasattr(self.svc, "part") else None)
        if screen is not None and getattr(screen, "app", None) is not None:
            with contextlib.suppress(Exception):
                screen.set_want(False, "click")

    def app_guard(self, writer):
        return self._part("apps", "guard", writer)

    def apk(self, path):
        return self._part("kit", "apk", path) is True

    async def applog(self, args, reader, writer):
        part = self.all.get("kit")
        if part is None:
            return False
        try:
            return bool(await part.applog(args, reader, writer))
        except Exception as e:
            self.fault("kit", "applog", e)
            return False

    async def door(self, port, reader, writer):
        part = self.all.get("kit")
        if part is None:
            return False
        try:
            return bool(await part.door(port, reader, writer))
        except Exception as e:
            self.fault("kit", "door", e)
            return False

    def send_local(self, text, front):
        return self._part("kit", "send_local", text, front)

    def busy(self):
        """"open" while a window of the phone is up (its silence shows within 10 s), True when a part needs the
        phone to hear from us every 25 s, else False."""
        modes = self.each("busy")
        return "open" if "open" in modes else any(b is True for b in modes)

    async def gate(self, why):
        """No protection, only what is shown: Android itself keeps a locked phone's picture black. So a fault in a
        part leaves the window working. Whatever Android does not guard has its own check, where a fault means no."""
        names = (["apps"] if "apps" in self.all else []) + [n for n in self.all if n != "apps"]
        for name in names:
            part = self.all.get(name)
            if part is None:
                continue
            try:
                if not await part.gate(why):
                    return False
            except Exception as e:
                self.fault(name, "gate", e)
        return True

    def command(self, cmd, said):
        """Hand a command to the part that takes its first word. A fault there answers with one sentence."""
        if cmd[0] not in self.owner:
            return False, "That command wasn't understood."
        name, part = self.owner[cmd[0]]
        try:
            return part.command(cmd, said)
        except Exception as e:
            self.fault(name, "command", e)
            return False, "That didn't work. Try again."

    async def stop(self):
        for name, part in list(self.all.items()):
            try:
                await asyncio.wait_for(part.stop(), 5)
            except Exception as e:
                self.fault(name, "stop", e)


def saved_sdk():
    """The phone's API level as setup or a greeting wrote it to phone.json, or None when none is kept."""
    level = (common.phone_json() or {}).get("sdk")
    return level if type(level) is int and 1 <= level <= 200 else None


def write_sdk(sdk):
    """The level into phone.json, with its other keys. Nothing is written while setup has not made that file."""
    d = common.phone_json()
    if d is None:
        return
    d["sdk"] = sdk
    common.write_file(common.CONFIG / "phone.json", json.dumps(d, indent=2) + "\n")


def missing_programs(name):
    """The programs an option needs that this computer does not have, and its packages as one text."""
    try:
        d = read_option(name)
    except (OSError, ValueError):
        return [], ""
    return [p for p in d["programs"] if not shutil.which(p)], ", ".join(d.get("packages") or []) or "its package"


def read_option(name):
    """option.json of one option, checked: the name is its folder's, and the lists are lists of words."""
    d = json.loads((OPTIONS_DIR / name / "option.json").read_text())
    if not isinstance(d, dict) or d.get("name") != name:
        raise ValueError("name")
    for key in ("needs", "programs", "packages"):
        if not isinstance(d.get(key, []), list) or not all(isinstance(x, str) for x in d.get(key, [])):
            raise ValueError(key)
    for key, default in (("phone", True), ("app", False), ("root", False)):
        if key in d and type(d[key]) is not bool:
            raise ValueError(key)
        d[key] = d.get(key, default)
    span = d.get("android")
    if "android" in d and not (isinstance(span, list) and len(span) == 2 and all(type(x) is int for x in span)
                               and span[0] <= span[1]):
        raise ValueError("android")                 # absent: no range; null is not a range
    d["android"] = span
    d.setdefault("needs", [])
    d.setdefault("programs", [])
    d.setdefault("phone", True)
    d.setdefault("app", False)
    d.setdefault("root", False)
    return d


def load_file(modname, path, attr, package):
    """The class `attr` of the file at `path`, loaded under `modname`. `package` is the folder that its
    relative imports (`from . import words`) come from."""
    spec = importlib.util.spec_from_file_location(modname, path, submodule_search_locations=[str(package)])
    if spec is None or spec.loader is None:
        raise ImportError(modname)
    module = importlib.util.module_from_spec(spec)
    sys.modules[modname] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(modname, None)
        raise
    return getattr(module, attr)


def option_names():
    """Every option that has a folder, sorted: for the listing of `pocketside option`."""
    with contextlib.suppress(OSError):
        return sorted(p.name for p in OPTIONS_DIR.iterdir() if (p / "option.json").exists())
    return []
