# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Update: a newer copy of Pocketside takes over from the running one, on this computer and on the phone. Afterwards
either the old version runs whole on both devices or the new one does. Everything is listed in placed.json before it
is placed. The new copy is made beside the old one; the phone's files keep a checked copy of their old selves beside
them until the new part runs; the new app is installed last, because Android refuses an older app over a newer one.

A failure, or a stop signal (Ctrl + C, a closed terminal, SIGTERM), puts the old version back on both sides, looks at
what runs, and says what it saw. A run that is killed cannot put anything back: the next `update` goes on from wherever
the files and the processes stand, since each step looks at what is there first.
"""
import importlib
import os
import re
import signal
import sys
from pathlib import Path

import common
import lifecycle
import own
import phone
import placed
import settings
import setup
import version
from placed import Refused

SRC = Path(__file__).resolve().parent.parent     # the copy this runs from
OPTION_DEX = re.compile(r"option-[a-z]{2,12}\.dex")
STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
BEFORE = ("Updating Pocketside from {old} to {new}: this computer's copy and your phone's helper are replaced, and the "
          "bar restarts at the end.")
BEFORE_APP = ("Updating Pocketside from {old} to {new}: this computer's copy, your phone's helper and app are replaced, "
              "and the bar restarts at the end.")
BEFORE_COMPUTER = ("Updating Pocketside from {old} to {new}: this computer's copy is replaced, and the bar restarts at the "
                   "end.")
SAME = "Pocketside {v} is already on this computer and on your phone. Nothing to update."
SAME_NO_PHONE = ("Pocketside {v} is already on this computer. Your phone is not in reach, so its part was not checked: "
                 "connect it to the same Wi-Fi, then run update again.")
NOT_SET_UP = "Pocketside is not set up on this computer. Run pocketside setup first."
NOT_FINISHED = "Pocketside's setup did not finish. Run pocketside setup, then update."
OLDER = ("This copy is version {new}, older than the {old} that is running, so nothing was changed. Run update "
         "from the newer plugin folder.")
PHONE_NEEDED = ("Your phone is not in reach, and this update changes how this computer and the phone talk to each other. "
                "Nothing was changed. Connect your phone to the same Wi-Fi as this computer, then run update again.")
PHONE_LOCKED = ("Your phone is locked, so its helper and app cannot be replaced. Nothing was changed. Unlock your phone, "
                "then run update again.")
NOT_PAIRED = "Your phone is not paired with Pocketside, so only this computer is updated now."
PHONE_NOT_CHECKED = ("Pocketside {new} is running on this computer. Your phone was not in reach, so its helper and app were "
                     "not checked: connect it to the same Wi-Fi as this computer, then run update again.")
PHONE_LATER = ("Pocketside {new} is running on this computer. Your phone still runs {old}, which works with it: "
               "connect it to the same Wi-Fi as this computer, then run update again.")
DOWNLOAD = ("The update to {new} could not get its phone part: {why}. Nothing was changed, and the old version {old} "
            "goes on.")
PLACE_FAILED = "The new version could not be put on this computer."
PLACE_KEPT = " Nothing was switched: the old version {old} runs as before."
DONE = "Pocketside {new} is running on this computer and on your phone."
FAILED = ("The update to {new} failed: {why}. The old version {old} is running again on this computer and on your "
          "phone. Run update again when the cause is fixed.")
FAILED_NO_PHONE = ("The update to {new} failed: {why}. The old version {old} is running again on this computer. Run "
                   "update again when the cause is fixed.")
PART_BACK = ("The update to {new} failed: {why}. Not all of the old version {old} could be put back: see the sentences "
             "above, then run update again.")
PUT_BACK = "The old version could not be put back on the {side}: {why}."
NOT_RUNNING = "The old version {old} is not running on the {side}: {why}."
NO_BACKUP = "the copy of the old file is not on the phone"
SERVICE_DOWN = "Pocketside's service did not start with the new version"
SERVICE_STOP = "Pocketside's service did not stop"
HELPER_STOP = "Pocketside's helper on your phone did not stop"
KEEP_FAILED = ("your phone could not keep a copy of its old {name} before replacing it, so nothing on it was replaced; "
               "check that the phone has room")
NO_LINK = "your phone's helper did not connect to the new service within {limit} seconds"
STOPPED = "the update was stopped by {name}"
STOPPED_BEFORE = ("The update was stopped by {name} before anything was switched. The old version runs as before: run "
                  "update again when you are ready.")
RETIRE = "The old copy could not be removed: {}. Run update again to take it away."
RELOAD = "Couldn't reload this computer's user services"
BAR_LATER = "The bar could not be restarted now. Run: omarchy restart shell"
COULDNT = "a file could not be written on this computer"
DESKTOP_FAILED = ("Pocketside {new} runs, but its desktop part (window rules, icon and entry) could not be renewed: {why}. "
                  "Run update again when the cause is fixed.")

_phase = "idle"    # idle: nothing switched yet; apply: a stop puts back; undo and done: a stop is not taken


class Stopped(Exception):
    """A stop signal came in while the update was in a step where it has to put back what it changed."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


def on_signal(signum, frame):
    if _phase in ("idle", "apply"):
        raise Stopped(signal.Signals(signum).name)


def copy_info(folder):
    """(version, proto) of a copy of Pocketside, read from its service/version.py; None when it cannot be read."""
    try:
        text = (Path(folder) / "service" / "version.py").read_text()
    except OSError:
        return None
    v = re.search(r'^VERSION = "([0-9.]+)"', text, re.M)
    p = re.search(r"^PROTO = (\d+)", text, re.M)
    if not (v and p):
        return None
    return v.group(1), int(p.group(1))


def running_copy():
    """(version, proto, folder) of the copy that the current link names; None when there is none."""
    folder = os.path.realpath(common.DATA / "current")
    info = copy_info(folder)
    return None if info is None else (*info, folder)


def run(say=print):
    """Update Pocketside to the copy this runs from. Returns 0 when done or nothing is to do, else 1 after one
    sentence that says why."""
    global _phase
    _phase = "idle"
    saved = {sig: signal.signal(sig, on_signal) for sig in STOP_SIGNALS}
    try:
        with placed.setup_lock():
            return _run(say)
    except Refused as e:
        say(e.text)
        return 1
    except Stopped as e:
        say(STOPPED_BEFORE.format(name=e.name))
        return 1
    finally:
        for sig, handler in saved.items():
            signal.signal(sig, handler)


def _run(say):
    rec = placed.Record()
    if not rec.done():
        raise Refused(NOT_FINISHED if rec.items() else NOT_SET_UP)
    running = running_copy()
    if running is None:
        raise Refused(NOT_SET_UP)
    old_v, old_proto, old_folder = running
    new_v, new_proto = version.VERSION, version.PROTO
    if common.version_tuple(new_v) < common.version_tuple(old_v):
        raise Refused(OLDER.format(new=new_v, old=old_v))
    changes = new_v != old_v
    why = lifecycle.wait_idle(say)
    if why:
        raise Refused(f"Still waiting: {why}. Nothing was changed. Run update again when it is done.")
    p, reason = lifecycle.reach_phone()
    try:
        if p is None:
            if not changes and computer_whole(new_v):
                say(SAME_NO_PHONE.format(v=new_v))
                return 0
            if changes and new_proto != old_proto:
                raise Refused(PHONE_NEEDED.format(new=new_v))
        if p is not None and changes and lifecycle.phone_locked(p):
            raise Refused(PHONE_LOCKED)
        if changes:
            if p is None:
                say(BEFORE_COMPUTER.format(old=old_v, new=new_v))
            else:
                say((BEFORE_APP if app_wanted(p, new_v) else BEFORE).format(old=old_v, new=new_v))
        if p is None:
            say(reason or NOT_PAIRED)
        target = get_phone_part(rec, say, old_v, new_v) if (changes or p is not None) else None
        phone_changes = p is not None and (changes or not phone_whole(p, target, new_v))
        computer = changes or not computer_whole(new_v)
        if not computer and not phone_changes:
            say(SAME.format(v=new_v))
            return 0
        if phone_changes and not changes and lifecycle.phone_locked(p):
            raise Refused(PHONE_LOCKED)
        if changes:
            try:
                place_version(rec, new_v)
            except OSError as e:
                raise Refused(own._os_text(e, PLACE_FAILED) + PLACE_KEPT.format(old=old_v))
            except Refused as e:
                raise Refused(e.text + PLACE_KEPT.format(old=old_v))
        desk = apply(rec, say, p, target, (new_v, old_v, old_folder), computer, phone_changes)
        if p is None:
            say(PHONE_LATER.format(new=new_v, old=old_v) if changes else PHONE_NOT_CHECKED.format(new=new_v))
        return 0 if desk else 1
    finally:
        if p is not None:
            p.close()


def get_phone_part(rec, say, old_v, new_v):
    """The phone's part of the new version, as a folder. A failure here changes nothing, and the sentence says so."""
    ctx = setup.Ctx(False, say, False)
    ctx.rec = rec
    try:
        return setup.phone_part(ctx)
    except (Refused, OSError) as e:
        why = e.text if isinstance(e, Refused) else own._os_text(e, COULDNT)
        raise Refused(DOWNLOAD.format(new=new_v, old=old_v, why=why.rstrip(".")))


def place_version(rec, new_v):
    """The new copy under the data folder, with its command, each listed before it is placed. `current` is not moved."""
    folder = common.DATA / "versions" / new_v
    rec.place_tree(folder, setup.copied_files())
    command = (SRC / "service" / "pocketside").read_bytes()
    rec.place_file(folder / "service" / "pocketside", command, mode=0o755, kind="file")


def computer_whole(new_v):
    """True when this computer's current link names the copy of `new_v` and its service runs it."""
    return os.path.basename(os.path.realpath(common.DATA / "current")) == new_v and \
        lifecycle.link_up(new_v, limit=0, phone=False)


def app_wanted(p, new_v):
    """True when the app on the phone is to be replaced by this version. Setup's rule decides (setup.app_plan: an app of
    ours older than this version is replaced, a same or newer one is kept), and only while the alerts switch is on: an
    update never puts the app on the phone with the switch off, nor puts one on that is not there."""
    if not settings.load()["alerts"] or not p.installed_path():
        return False
    return setup.app_plan(setup.installed_code(p), setup.app_code(new_v)) == "replace"


def phone_whole(p, target, new_v):
    """True when the phone has the new version whole: its helper is the new one, nothing of an update is left beside it,
    its app is not one this version replaces, and its helper is connected to the service."""
    _, text = sh(p, [f"ls -A {phone.sh_quote(phone.PDIR)} 2>/dev/null"])
    if any(n.endswith((".old", ".new")) for n in text.split()):
        return False
    if phone_part_differs(p, target):
        return False
    if app_wanted(p, new_v):
        return False
    return lifecycle.link_up(new_v, limit=0, phone=True)


def phone_part_differs(p, target):
    """True when the phone's helper is not the one in `target`."""
    want = setup.sha(Path(target / "bridge.dex").read_bytes())
    return phone_sha(p, phone.PDIR + "/bridge.dex") != want


def phone_names(target):
    """The phone's files of one part: the helper and the option parts. The app is installed, not copied."""
    return sorted(n for n in os.listdir(target) if n == "bridge.dex" or OPTION_DEX.fullmatch(n))


def sh(p, lines):
    """The phone's shell: (exit code, text). A cut answer means the phone is gone."""
    code, text = p.sh(lines)
    if code is None:
        raise Refused(phone.PHONE_GONE, "phone_gone")
    return code, text


def phone_sha(p, path):
    """The sha256 of a file on the phone, or None when it is not there."""
    _, text = sh(p, [f"sha256sum {phone.sh_quote(path)} 2>/dev/null"])
    got = text.split()[:1]
    return got[0] if got else None


class Track:
    """What an update has changed so far, so that a failure can put it back."""

    def __init__(self):
        self.names = []                # (phone file name, its hash before this update or None), each with NAME.old
        self.service_stopped = False   # the old service was running, and was stopped
        self.bridge_stopped = False    # the old helper was stopped
        self.switched = False          # `current` and the unit point at the new copy
        self.bridge_started = False    # the new helper was started


def apply(rec, say, p, target, copies, computer, phone_changes):
    """The steps of an update, in order. `computer` says the computer's side is switched and its service restarted (an
    update, or a repair of a run that stopped midway); `phone_changes` says the phone's helper and app are put in. Any
    failure or stop before the app's install is put back by undo, and the sentence says what was seen afterwards; the
    install is the last step, after which the new version is kept. Returns whether the desktop part was renewed."""
    global _phase
    new_v, old_v, old_folder = copies
    track = Track()
    _phase = "apply"
    try:
        if phone_changes:
            phone_files(p, target, track)
        if computer:
            lifecycle.step("stop-service")
            track.service_stopped = lifecycle.service_running()
            if not lifecycle.stop_service():
                raise Refused(SERVICE_STOP)
        if phone_changes:
            lifecycle.step("phone-stop")
            if not p.stop_bridge():
                raise Refused(HELPER_STOP)
            track.bridge_stopped = True
        if computer:
            lifecycle.step("switch")
            switch(rec, common.DATA / "versions" / new_v)
            track.switched = True
        if computer or not lifecycle.service_running():
            lifecycle.step("start-service")
            if not lifecycle.start_service():
                raise Refused(SERVICE_DOWN)
        if phone_changes:
            lifecycle.step("phone-start")
            p.start_bridge()
            track.bridge_started = True
        lifecycle.step("link")
        if not lifecycle.link_up(new_v, limit=lifecycle.LINK_LIMIT, phone=p is not None):
            raise Refused(NO_LINK.format(limit=lifecycle.LINK_LIMIT))
        if phone_changes and app_wanted(p, new_v):
            lifecycle.step("phone-app")
            p.install(target / "app.apk")
    except (Refused, OSError, Stopped) as e:
        why = failure_text(e)
        _phase = "undo"
        problems = undo(rec, track, p, old_folder, old_v)
        for text in problems:
            say(text)
        raise Refused((PART_BACK if problems else FAILED if p is not None else FAILED_NO_PHONE)
                      .format(new=new_v, old=old_v, why=why.rstrip(".")))
    _phase = "done"
    retire(rec, new_v, say)
    desk = desktop_part(rec, new_v, say)
    if p is not None:
        lifecycle.step("phone-clean")
        clean_backups(p, target)
        say(DONE.format(new=new_v))
    restart_bar(say)
    return desk


def desktop_part(rec, new_v, say):
    """Renews the new copy's desktop part (rules, icon and entry) once it runs. It is left out while the copy has no
    desktop package, as setup leaves it out. A failure is one sentence: the new version stays, nothing goes back.
    Returns False when the part failed."""
    if not (SRC / "desktop" / "__init__.py").is_file():
        return True
    lifecycle.step("desktop")
    if str(SRC) not in sys.path:
        sys.path.append(str(SRC))              # appended: a folder of the copy must not shadow a module of ours
    try:
        importlib.import_module("desktop").place(rec, say)
        return True
    except Refused as e:
        say(DESKTOP_FAILED.format(new=new_v, why=e.text.rstrip(".")))
    except OSError as e:
        say(DESKTOP_FAILED.format(new=new_v, why=own._os_text(e, COULDNT).rstrip(".")))
    return False


def failure_text(e):
    """Why an update stopped, as a phrase for the sentence that follows it."""
    if isinstance(e, Refused):
        return e.text
    if isinstance(e, Stopped):
        return STOPPED.format(name=e.name)
    return own._os_text(e, COULDNT)


def phone_files(p, target, track):
    """Put the new helper's files on the phone. Each file's old self is kept beside it as NAME.old, checked by its
    hash, before the new file replaces it: a copy that fails leaves the old file as it was."""
    for name in phone_names(target):
        here = phone.PDIR + "/" + name
        want = setup.sha((target / name).read_bytes())
        have = phone_sha(p, here)
        if have == want:
            continue
        track.names.append((name, have))
        lifecycle.step("phone-keep")
        if have is not None:
            keep_copy(p, here, have, name)
        lifecycle.step("phone-files")
        p.send(target / name, name, mode="400" if name != "bridge.dex" else "600")


def keep_copy(p, here, have, name):
    """The phone's file `here` kept as NAME.old beside it: copied, the copy checked by hash, then moved into place."""
    old, tmp = here + ".old", here + ".old.new"
    code, _ = sh(p, [f"cp -p {phone.sh_quote(here)} {phone.sh_quote(tmp)}"])
    if code != 0 or phone_sha(p, tmp) != have:
        sh(p, [f"rm -f -- {phone.sh_quote(tmp)}"])
        raise Refused(KEEP_FAILED.format(name=name))
    code, _ = sh(p, [f"mv -f {phone.sh_quote(tmp)} {phone.sh_quote(old)}"])
    if code != 0 or phone_sha(p, old) != have:
        raise Refused(KEEP_FAILED.format(name=name))


def switch(rec, folder):
    """Point `current` at `folder` and write the unit that runs it: the unit's text is the same for every copy."""
    rec.place_link(common.DATA / "current", str(folder))
    unit = (folder / "service" / "pocketside.service.in").read_text().replace("@DATA@", str(common.DATA))
    rec.place_file(setup.UNIT, unit.encode(), mode=0o644, kind="unit")
    if not common.out("systemctl", "--user", "daemon-reload", t=15)[0]:
        raise Refused(RELOAD, "reload")


def undo(rec, track, p, old_folder, old_v):
    """Put the old version back where the track says something changed, each part on its own, then look at what runs.
    Returns one sentence for each part that is not the old version."""
    problems = []
    if track.bridge_started and p is not None:
        try:
            if not p.stop_bridge():
                problems.append(PUT_BACK.format(side="phone", why=HELPER_STOP))
        except Refused as e:
            problems.append(PUT_BACK.format(side="phone", why=e.text))
    if track.switched:
        try:
            switch(rec, Path(old_folder))
        except (Refused, OSError) as e:
            problems.append(PUT_BACK.format(side="computer", why=getattr(e, "text", RELOAD)))
    if p is not None and track.names:
        problems.extend(PUT_BACK.format(side="phone", why=text) for text in restore_phone(p, track))
    if track.switched or track.service_stopped:
        lifecycle.stop_service()
        if not lifecycle.start_service():
            problems.append(PUT_BACK.format(side="computer", why=SERVICE_DOWN))
    if track.bridge_stopped and p is not None:
        try:
            p.start_bridge()
        except Refused as e:
            problems.append(PUT_BACK.format(side="phone", why=e.text))
    problems.extend(look(old_v, p, track))
    return problems


def restore_phone(p, track):
    """Each phone file back as it was before this update: the old one from its NAME.old copy, checked by hash, and
    the copy removed. Returns the reason for each file that is not back."""
    problems = []
    for name, have in reversed(track.names):
        here = phone.PDIR + "/" + name
        old = here + ".old"
        try:
            sh(p, [f"rm -f -- {phone.sh_quote(here + '.new')} {phone.sh_quote(old + '.new')}"])   # what a copy left half made
            if phone_sha(p, here) != have:
                if have is None:
                    sh(p, [f"rm -f -- {phone.sh_quote(here)}"])
                elif phone_sha(p, old) == have:
                    sh(p, [f"mv -f {phone.sh_quote(old)} {phone.sh_quote(here)}"])
                else:
                    raise Refused(NO_BACKUP)
                if phone_sha(p, here) != have:
                    raise Refused(f"{name} is not the old one")
            sh(p, [f"rm -f -- {phone.sh_quote(old)}"])
        except Refused as e:
            problems.append(e.text)
    return problems


def look(old_v, p, track):
    """What runs after the put-back: this computer's service on the old version, and with the phone in reach its files
    and its helper connected to that service. Returns one sentence for each part that is not the old version."""
    problems = []
    if not lifecycle.link_up(old_v, phone=False):
        problems.append(NOT_RUNNING.format(old=old_v, side="computer", why="the service does not run it"))
    if p is None:
        return problems
    try:
        if any(phone_sha(p, phone.PDIR + "/" + name) != have for name, have in track.names):
            problems.append(NOT_RUNNING.format(old=old_v, side="phone", why="its files are not all back"))
        elif not lifecycle.link_up(old_v, phone=True):
            problems.append(NOT_RUNNING.format(old=old_v, side="phone", why="its helper is not connected to the service"))
    except Refused as e:
        problems.append(NOT_RUNNING.format(old=old_v, side="phone", why=e.text))
    return problems


def retire(rec, new_v, say):
    """Take back the older copies and their phone parts, with what is in them. The new copy stays as it is."""
    old_prefixes = [placed.display(common.DATA / base) + "/" for base in ("versions", "phone")]
    new_prefixes = [placed.display(common.DATA / base / new_v) for base in ("versions", "phone")]

    def older(item):
        what = item["what"]
        if not any(what.startswith(x) for x in old_prefixes):
            return True
        return any(what == x or what.startswith(x + "/") for x in new_prefixes)

    lifecycle.step("retire")
    left = [r for r in rec.take_back(keep=older, sweep=False) if r["status"] in ("left", "failed")]
    for r in left:
        say(RETIRE.format(r["text"].rstrip(".")))


def clean_backups(p, target):
    """Remove the copies the phone kept beside its new files, and a push that was cut short, once the new part runs."""
    sh(p, [f"rm -f -- {phone.sh_quote(phone.PDIR + '/' + n + x)}" for n in phone_names(target)
           for x in (".old", ".old.new", ".new")])


def restart_bar(say):
    """Restart the bar, so that it runs the new plugin code. Refused while the session is locked; then said."""
    say("The bar restarts now, so it shows the new version.")
    if not common.out("omarchy", "restart", "shell", t=60)[0]:
        say(BAR_LATER)
