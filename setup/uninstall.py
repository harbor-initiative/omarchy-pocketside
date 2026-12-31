# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Uninstall: takes away what Pocketside put on this computer and on the phone, and nothing of the person's. It says
first what goes and what stays, asks once, stops the service, and walks placed.json last item first: each item is
checked, taken away and checked again. A thing that fails stays on the list and is named at the end; a second run
goes on from there. When the phone is not in reach, what a second run needs stays: the command with the code it runs,
the adb key, the phone's serial and the list itself.
"""
import contextlib
import importlib
import json
import os
import re
import sys
from pathlib import Path

import common
import files
import lifecycle
import own
import pair
import phone
import placed
import settings
from placed import Refused

PLUGIN_ID = "harbor-initiative.pocketside"
WHAT_GOES = ("Uninstall takes away what Pocketside put on this computer and on your phone: its programs, settings and "
             "keys; its alerts app on the phone, with the rights that app was given; this computer's pairing on the "
             "phone; Pocketside's folder on the phone; its dock icon and window rule here.")
STAYS = ("It leaves the files that came from your phone, in their From phone folders; Tailscale, developer options and "
         "wireless debugging on the phone, which you turn off yourself; and the phone's logs.")
ASK = "Type yes to remove Pocketside from this computer and your phone:"
HELD_ASK = ("These files from your phone are in held/ and wait for an answer: {names}. Type save to keep them in your "
            "From phone folder, or drop to delete them (Enter keeps them):")
NOTHING = "Pocketside is not set up on this computer or on your phone, so there was nothing to remove."
CANCELLED = "Nothing was removed."
NO_PHONE_RECORD = ("This computer has no record of which phone is paired with it, so nothing on the phone was changed. "
                   "Remove Pocketside on the phone by hand, as below.")
UNREACHED = ("Your phone is not in reach, so nothing on it was changed. Connect it to the same Wi-Fi as this computer, "
             "then run uninstall again.")
BY_HAND = ("On your phone, by hand: Settings > Apps > Pocketside > Uninstall; then Developer options > Wireless debugging "
           "> Paired devices, and remove this computer.")
HELPER_STILL = ("Pocketside's helper on your phone did not stop. It runs until the phone restarts: turn the phone off and "
                 "on, then run uninstall again if anything is left.")
NO_KEY_FOR_PAIRING = ("This computer's adb key is missing, so Pocketside cannot take it off your phone's list of paired "
                      "devices. Remove this computer there by hand.")
RIGHT_LEFT = "Pocketside's right on your phone is still on. {}"
DOCK_LEFT = "The dock still shows Pocketside. Run: omarchy dock unpin pocketside"
RULES_STILL = ("Hyprland did not reload after its window rules were taken away, so the rules stay on until you log in "
               "again. Run: hyprctl reload")
ROOT_FIRST = ("Pocketside put files into the system, and this command does not take them out: {paths}. Nothing was "
              "removed. Take them out first with: {commands}, then run uninstall again.")
MODEL_COPY = "Removing the local model copy ({size})."
MODEL_LEFT = ("Your local model folder still holds {names}, which Pocketside did not make. Remove them yourself if "
              "you do not want them.")
ALL_DONE = "Pocketside is removed from this computer and from your phone."
PLUGIN_LINE = "To remove the plugin itself, run: omarchy plugin remove " + PLUGIN_ID
PLUGIN_GONE = ("The plugin's folder is already gone, but Omarchy's list still has the plugin. To remove that entry, run: "
               "omarchy plugin remove " + PLUGIN_ID)
HELD_FILE = re.compile(r"[0-9a-f]{32}\.held")
LEFTOVER = re.compile(r"\.pocketside-[0-9a-f]{32}\.part")
FROM_PHONE = "From phone"
ADB_KEY_FILES = (".android/adbkey", ".android/adbkey.pub", ".android/adb_usb.ini",
                 ".android/adb_known_hosts.pb", ".android/adb.5041")


def run(yes=False, say=print):
    """Remove Pocketside. Returns 0 when everything went, else 1 with the sentences that say what is left."""
    try:
        with placed.setup_lock():
            code = _run(yes, say)
    except Refused as e:
        say(e.text)
        return 1
    with contextlib.suppress(OSError):
        os.rmdir(common.RUN)            # the run folder goes when nothing else is in it
    return code


def _run(yes, say):
    if not _anything_here():
        # looked at before the record is touched: opening the record makes its folder and lock
        placed.remove_run_lock()
        say(NOTHING)
        say(_plugin_line())
        return 0
    rec = placed.Record()
    roots = [it["what"] for it in rec.items() if it["kind"] == "root"]
    if roots:
        say(ROOT_FIRST.format(paths=", ".join(roots), commands=root_commands(roots)))
        return 1
    say(WHAT_GOES)
    say(STAYS)
    if not yes and ask(ASK) != "yes":
        say(CANCELLED)
        return 1
    held = held_entries()
    drop = False
    if held and not yes:
        names = ", ".join(name for _, name, _ in held)
        drop = (ask(HELD_ASK.format(names=names)) or "") == "drop"
    lifecycle.step("stop")
    lifecycle.stop_service()
    common.out("systemctl", "--user", "disable", lifecycle.UNIT, t=15)
    kept = settle_held(held, drop)
    if held:
        if kept:
            say(f"{files_word(len(kept))} from your phone could not be saved and stay in held/.")
        else:
            say(held_said(len(held), drop))
    paired = pair.paired_serial() is not None
    p, reason = lifecycle.reach_phone()
    unreached = "" if p is not None else (reason or (UNREACHED if paired else NO_PHONE_RECORD))
    if p is not None and not p.stop_bridge():
        say(HELPER_STILL)
    rules = rules_path()
    rules_there = os.path.lexists(rules)
    size = model_copy_size()
    if size is not None:
        say(MODEL_COPY.format(size=size_word(size)))
    try:
        results = rec.take_back(handlers=handlers(p, unreached, say), keep=keep_for_later(p),
                                keep_paths=protected_paths(p, kept), first=("phone-pairing",))
    finally:
        if p is not None:
            p.close()           # ends this computer's own adb server first: it may make its key again while it runs
    if p is not None and all(r["status"] == "gone" for r in results if r["kind"] == "phone-pairing"):
        with contextlib.suppress(OSError):
            (common.CONFIG / "phone.json").unlink()
        lifecycle.step("adb")
        for sentence in lifecycle.remove_adb_home():
            say(sentence)
    leftovers = model_leftovers()
    if leftovers:
        results.append({"n": 0, "kind": "model", "what": placed.display(common.DATA / "model"), "status": "left",
                        "text": MODEL_LEFT.format(names=", ".join(leftovers))})
    common.out("systemctl", "--user", "daemon-reload", t=20)
    if rules_there and not os.path.lexists(rules):
        hypr_reload(say)
    last = _plugin_line(rec)
    if not rec.items():
        rec.drop_record()
    report(say, results, unreached, kept, last)
    placed.remove_run_lock()
    return 0 if not any(r["status"] in ("left", "failed") for r in results) else 1


def rules_path():
    """The window rules file that the desktop part keeps in Omarchy's toggles folder."""
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return Path(state) / "omarchy" / "toggles" / "hypr" / "pocketside.lua"


def hypr_reload(say):
    """Has the running Hyprland reload once, after the rules file was taken away, so that its rules and shortcuts go
    too. With no Hyprland running there is nothing to do."""
    root = Path(__file__).resolve().parents[1]
    if not (root / "desktop" / "__init__.py").is_file():
        return
    if str(root) not in sys.path:
        sys.path.append(str(root))             # appended: a folder of the copy must not shadow a module of ours
    name = importlib.import_module("desktop.keys").instance()
    if name is None:
        return
    lifecycle.step("hypr")
    ok, _ = common.out("hyprctl", "-i", name, "reload", t=20)
    if not ok:
        say(RULES_STILL)


def files_word(n):
    return "1 file" if n == 1 else f"{n} files"


def size_word(n):
    for unit, step in (("GB", 2 ** 30), ("MB", 2 ** 20), ("KB", 2 ** 10)):
        if n >= step:
            return f"{n / step:.1f} {unit}"
    return "1 byte" if n == 1 else f"{n} bytes"


def root_commands(roots):
    """The undo commands of the system parts whose closed destination lists hold the recorded root paths."""
    try:
        import system
        parts = list(system.PARTS)
    except ImportError:
        system, parts = None, ["calls", "internet"]
    owners, incomplete = [], system is None
    for part in parts:
        try:
            places = system.destinations(part)
        except Refused:
            incomplete = True
            continue
        if any(what in places for what in roots):
            owners.append(part)
    if incomplete:
        owners += [part for part in parts if part not in owners]
    if not owners:
        owners = parts
    cmd = _home() / ".local/bin/pocketside"
    return " and ".join(f"sudo {cmd} system {part} --undo" for part in owners)


def model_copy_size():
    """Bytes of the pinned local model files present in DATA/model, or None when none is there."""
    folder = common.DATA / "model"
    total, found = 0, False
    for name in (*own._model_names(), "NOTICE.txt", "model.sums"):
        path = folder / name
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
                found = True
        except OSError:
            pass
    return total if found else None


def model_leftovers():
    """Names the sweep left in DATA/model because Pocketside did not make them."""
    folder = common.DATA / "model"
    if not os.path.lexists(folder):
        return []
    if os.path.islink(folder) or not os.path.isdir(folder):
        return [placed.display(folder)]
    return sorted(os.listdir(folder))


def held_said(n, drop):
    """What became of the held files, in one sentence."""
    what = "deleted." if drop else "saved in your From phone folder."
    return f"The file from your phone was {what}" if n == 1 else f"{n} files from your phone were {what}"


def ask(question):
    """The typed answer in lower case, or None when no one can type one (then nothing is answered yes)."""
    if not sys.stdin.isatty():
        return None
    print(question, flush=True)
    text = sys.stdin.readline()
    return text.strip().lower() if text else None


def _home():
    return Path(own._home())


def _anything_here():
    """Whether any of Pocketside's folders, its unit or its command is still on this computer."""
    home = _home()
    paths = [common.CONFIG, common.DATA, common.STATE, common.CACHE,
             home / ".config/systemd/user/pocketside.service", home / ".local/bin/pocketside"]
    return any(os.path.lexists(p) for p in paths)


def _plugin_line(rec=None):
    """The last line: the command that removes the plugin; the sentence before it says when the folder is gone. The
    folder is the one the record names, or the usual one when there is no record."""
    folder = os.path.expanduser(str(rec.plugin() if rec is not None and rec.plugin() else
                                    _home() / ".config/omarchy/plugins" / PLUGIN_ID))
    return PLUGIN_LINE if os.path.lexists(folder) else PLUGIN_GONE


def protected_paths(p, kept):
    """Paths the sweep must leave alone: the adb key (removed on its own, once the phone has forgotten it), the
    held files that could not be saved, and, with the phone out of reach, the phone's serial record."""
    adb = own.adb_home()
    paths = [adb / ".android", *(adb / rel for rel in ADB_KEY_FILES), *kept, common.CONFIG / "phone.json"]
    return [own._joined(x) for x in paths]


def keep_for_later(p):
    """With the phone out of reach, the command, the code it runs, and the key that checks the app stay for a second
    run; so does the phone's own record of the app, the rights, the folder and the pairing, which are kept as listed."""
    if p is not None:
        return lambda item: False
    prefix = placed.display(common.DATA / "versions")
    sign = placed.display(common.CONFIG / "sign")
    command = placed.display(_home() / ".local/bin/pocketside")
    current = placed.display(common.DATA / "current")
    needed = [command, current, prefix, sign, placed.display(common.CONFIG / "phone.json")]

    def keep(item):
        if item["kind"] in ("phone-folder", "phone-app", "phone-right", "phone-pairing"):
            return False
        what = item["what"]
        if item["kind"] == "folder" and any(x.startswith(what + "/") for x in needed):
            return True                             # a folder above a thing that stays: it stays too, silently
        return what in needed or what.startswith(prefix + "/") or what.startswith(sign + "/")
    return keep


def handlers(p, unreached, say=print):
    """What each kind of item does: ("gone", "") when it is taken away, else ("left" or "failed", sentence)."""
    def app(item):
        if p is None:
            return "failed", unreached
        lifecycle.step("phone-app")
        status, text = p.uninstall_app()
        return ("gone", "") if status in ("absent", "removed") else ("left", text)

    def right(item):
        if p is None:
            return "failed", unreached
        lifecycle.step("phone-right")
        if p.take(item["what"]) is False:
            return "failed", RIGHT_LEFT.format(phone.TAPS.get(item["what"], ""))
        return "gone", ""

    def folder(item):
        if p is None:
            return "failed", unreached
        lifecycle.step("phone-folder")
        status, text = lifecycle.phone_folder_clear(p, bool(item.get("had")), say)
        return ("gone", "") if status == "gone" else ("left", text)

    def pairing(item):
        if p is None:
            return "failed", unreached
        pub = adb_public_line()
        if pub is None:
            return "failed", NO_KEY_FOR_PAIRING
        lifecycle.step("phone-pairing")
        p.unpair_this_computer(pub)
        return "gone", ""

    def pin(item):
        lifecycle.step("pin")
        if common.out("omarchy", "dock", "unpin", item["what"], t=15)[0]:
            return "gone", ""
        return "failed", DOCK_LEFT

    return {"phone-app": app, "phone-right": right, "phone-folder": folder, "phone-pairing": pairing, "pin": pin}


def adb_public_line():
    """This computer's adb public key as its line, or None when it is missing."""
    try:
        return (own.adb_home() / ".android" / "adbkey.pub").read_text().strip() or None
    except OSError:
        return None


def held_entries():
    """The files that wait in held/, each as (path, name, mime). Every file there with a held name counts, whether
    the index names it or not, or the index is broken or missing; the index gives its name and type when it has them."""
    held = common.CACHE / "held"
    named = {}
    try:
        index = json.loads((held / "index.json").read_text()).get("files")
    except (OSError, ValueError, AttributeError):
        index = None
    for e in index if isinstance(index, list) else []:
        if isinstance(e, dict) and isinstance(e.get("file"), str) and HELD_FILE.fullmatch(e["file"]):
            named[e["file"]] = (plain_name(e.get("name")), str(e.get("mime") or ""))
    try:
        found = sorted(os.listdir(held))
    except OSError:
        return []
    out = []
    for fname in found:
        path = held / fname
        if HELD_FILE.fullmatch(fname) and path.is_file() and not path.is_symlink():
            name, mime = named.get(fname, (f"from-phone-{fname[:8]}", ""))
            out.append((path, name, mime))
    return out


def plain_name(name):
    """A name from the phone as a file name here: the last part only, with no control characters."""
    base = os.path.basename(str(name or "")).replace("\x00", "")
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    return base[:200] if base and not base.startswith(".") else "file"


def from_phone_folders():
    """The From phone folders for pictures and for other files, as (pictures, files): from the settings, or the user's
    own folders named by xdg-user-dir."""
    chosen = settings.load().get("folders") or {}
    folders = []
    for key, xdg, fallback in (("photos", "PICTURES", "Pictures"), ("files", "DOWNLOAD", "Downloads")):
        base = chosen.get(key)
        if not base:
            said = common.out("xdg-user-dir", xdg, t=2)[1].strip()
            base = said if os.path.isabs(said) else str(_home() / fallback)
        folders.append(Path(base) / FROM_PHONE)
    return folders


def settle_held(entries, drop):
    """Save each waiting file into its From phone folder, or delete it when `drop`, and take away the partial transfers
    of Pocketside in those folders. The service's own placing takes the name, never another file's: a file that cannot
    be placed stays where it is. Returns the paths that could not be saved."""
    folders = from_phone_folders()
    kept = []
    for path, name, mime in entries:
        if drop:
            path.unlink(missing_ok=True)
            continue
        folder = folders[0 if mime.startswith("image/") else 1]
        try:
            folder.mkdir(parents=True, exist_ok=True)
            files.place(path, folder, name)
            path.unlink(missing_ok=True)
        except (OSError, files.Fail):
            kept.append(str(path))
    for folder in folders:
        clear_partials(folder)
    if not kept:
        (common.CACHE / "held" / "index.json").unlink(missing_ok=True)
    return kept


def clear_partials(folder):
    """Partial transfers of Pocketside in a From phone folder: plain files with exactly its name, and nothing else."""
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return
    for entry in entries:
        if LEFTOVER.fullmatch(entry.name) and entry.is_file(follow_symlinks=False):
            os.unlink(entry.path)


def report(say, results, unreached, kept, last):
    """Say what is left and why, what to do about it, and last the one command that removes the plugin itself. What
    waits for the phone is named once, with the one sentence about the phone."""
    left = [r for r in results if r["status"] in ("left", "failed")]
    if not left:
        say(ALL_DONE)
    waiting = [r["what"] for r in left if unreached and r["text"] == unreached]
    for r in left:
        if r["kind"] == "pin":
            say(r["text"])
        elif not (unreached and r["text"] == unreached):
            say(f"Still here: {r['what']}. {r['text']}")
    if waiting:
        say("Still here, because the phone is not in reach: " + ", ".join(waiting) + ".")
    if unreached:
        say(unreached)
        if waiting:
            say(BY_HAND)
    if kept:
        say("Could not be saved, so they stay in held/: " + ", ".join(os.path.basename(k) for k in kept))
    say(last)
