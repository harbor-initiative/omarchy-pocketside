# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What update and uninstall share: the service's unit, the phone when it is in reach, the list of names that are
ours in the phone's folder, the walk over the record that can keep some items, and the wait for a file, a picture
or a call that is running. Nothing here decides what goes; update.py and uninstall.py do."""
import os
import time

import common
import own
import pair
import phone
import placed
from placed import Refused

UNIT = "pocketside.service"
LINK_LIMIT = 30                             # s the link must be up after a restart
BUSY_LIMIT = 300                            # s an update waits for a file, a picture or a call to end
PHONE_NAMES = ("bridge.dex", "scrcpy-server.jar", "server-run.jar", "computer.crt", "bridge.key", "bridge.crt",
               "config", "pid", "started", "lock", "ids", "bridge.log", "bridge.log.old", "tries")
PHONE_GLOBS = ("option-*.dex", "*.new", "*.old")  # option parts, and what a copy or an update left beside them
INTERNET_NAMES = ("svc.sh", "h.sh", "hs.sh", "key", "log", "svc.pid", "keep", "stop", "stopping", "log.n",
                  "version")
ADB_FILES = (".android/adbkey", ".android/adbkey.pub", ".android/adb_usb.ini",
             ".android/adb_known_hosts.pb", ".android/adb.5041")
LOOK_LEFT = "Your phone may still have the dark mode or text size you set from here: Settings, Display."
KIT_CLEAR = """if [ -d kit ] && [ ! -L kit ]; then
  for f in kit/*; do
    [ -e "$f" ] || [ -L "$f" ] || continue
    [ -L "$f" ] && continue
    [ -f "$f" ] || continue
    b=${f#kit/}
    ok=no
    case "$b" in
      look.json|*.part) ok=yes ;;
      logcat.*) r=${b#logcat.}; case "$r" in ''|*[!0-9]*) ;; *) ok=yes ;; esac ;;
      ????????????????.apk) r=${b%.apk}; case "$r" in *[!0-9a-f]*) ;; *) ok=yes ;; esac ;;
    esac
    [ "$ok" = yes ] && rm -f -- "$f"
  done
  rmdir kit 2>/dev/null || true
fi"""
BUSY = {"transfer": ("a file is moving between your phone and this computer",
                     "Waiting until a file is moving between your phone and this computer is done. "
                     "Nothing is changed meanwhile."),
        "picture": ("the phone's picture is on this computer's screen",
                    "Waiting until the phone's picture on this computer's screen is closed. "
                    "Nothing is changed meanwhile.")}


def step(label):
    """A point where a test may stop the run (through placed.STEP, the one hook of the record's steps)."""
    placed._step(label)


def systemctl(*args, t=20):
    return common.out("systemctl", "--user", *args, t=t)[0]


def stop_service():
    """Stop the service; True when systemd says so. Its own stop step ends the adb server it started."""
    return systemctl("stop", UNIT)


def start_service():
    """Start the service through systemd; True when it started."""
    systemctl("reset-failed", UNIT)
    return systemctl("start", UNIT)


def service_running():
    return systemctl("is-active", "--quiet", UNIT, t=8)


def link_up(version, limit=None, phone=True):
    """True when the service runs `version` within `limit` s (LINK_LIMIT when not given), and with `phone` its phone
    link is up too."""
    end = time.monotonic() + (LINK_LIMIT if limit is None else limit)
    while True:
        st = common.read_state() or {}
        if st.get("version") == version and (not phone or (st.get("phone") or {}).get("connected")):
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.5)


def busy():
    """The kind of what runs now that an update must wait for (a key of BUSY): "" when nothing does."""
    st = common.read_state() or {}
    if st.get("transfer"):
        return "transfer"
    if (st.get("screen") or {}).get("state") in ("opening", "open"):
        return "picture"
    return ""


def wait_idle(say, limit=None):
    """Wait until nothing that an update must not cut across is running. Says once what it waits for. Returns ""
    when all is idle, else the reason it still waits for."""
    kind = busy()
    if not kind:
        return ""
    say(BUSY[kind][1])
    end = time.monotonic() + (BUSY_LIMIT if limit is None else limit)
    while kind and time.monotonic() < end:
        time.sleep(2)
        kind = busy()
    return BUSY[kind][0] if kind else ""


def reach_phone():
    """(Phone, "") when this computer's paired phone answers now, (None, "") when no phone is paired, and (None,
    sentence) when it is paired but out of reach. The caller closes the phone it gets."""
    serial = pair.paired_serial()
    if serial is None:
        return None, ""
    p = phone.Phone(serial)
    p.__enter__()
    try:
        p.connect()
    except Refused as e:
        p.close()
        return None, e.text
    return p, ""


def phone_folder_clear(p, had, say=print):
    """Take the names that are ours out of the phone's folder, and the folder when it was made here and is empty.
    Before the names go, a look the testing kit held is put back without the bridge. Returns ("gone", "") or
    ("left", sentence naming what the folder still holds)."""
    names = " ".join(PHONE_NAMES)
    globs = " ".join(PHONE_GLOBS)
    folder = phone.PDIR
    look = f"{folder}/kit/look.json"
    code, text = p.sh([f"if [ -f {phone.sh_quote(look)} ] && [ ! -L {phone.sh_quote(look)} ]; then echo look; fi"])
    if code is None:
        raise Refused(phone.PHONE_GONE, "phone_gone")
    if text.strip().splitlines()[-1:] == ["look"]:
        p.stop_bridge()
        cls = phone.sh_assign("CLASSPATH", f"{folder}/bridge.dex:{folder}/option-kit.dex")
        code, answer = p.sh([f"{cls} app_process / KitTool look-back"])
        if code is None:
            raise Refused(phone.PHONE_GONE, "phone_gone")
        if '"ok":true' not in (answer or ""):
            say(LOOK_LEFT)
    internet = " ".join(INTERNET_NAMES)
    lines = [f"if [ -d {phone.sh_quote(folder)} ] && cd {phone.sh_quote(folder)}; then",
             f"for f in {names} {globs}; do [ -f \"$f\" ] && [ ! -L \"$f\" ] && rm -f -- \"$f\"; done",
             *KIT_CLEAR.splitlines(),
             *phone.model_clear_lines(),
             "if [ -d internet ] && [ ! -L internet ]; then",
             "  ( if cd internet 2>/dev/null; then",
             f"    for f in {internet}; do if [ -f \"$f\" ] && [ ! -L \"$f\" ]; then rm -f -- \"$f\"; fi; done",
             "  fi )",
             "  rmdir internet 2>/dev/null || true",
             "fi",
             "ls -A",
             "for d in model internet; do",
             "  if [ -d \"$d\" ] && [ ! -L \"$d\" ]; then",
             "    ls -A \"$d\" | sed \"s|^|$d/|\"",
             "    if [ -d \"$d/run\" ] && [ ! -L \"$d/run\" ]; then "
             "ls -A \"$d/run\" | sed \"s|^|$d/run/|\"; fi",
             "  fi",
             "done",
             "else",
             "echo gone",
             "fi"]
    code, text = p.sh(lines)
    if code is None:
        raise Refused(phone.PHONE_GONE, "phone_gone")
    if text.strip() == "gone":
        return "gone", ""
    left = [x.strip() for x in text.splitlines() if x.strip()]     # one name a line: a name may hold spaces
    left = phone.leaf_paths(left)
    if left:
        return "left", (f"Your phone's Pocketside folder still holds {', '.join(left)}, which Pocketside did not "
                        "make. Remove them on the phone yourself if you do not want them.")
    if not had:
        code, _ = p.sh([f"rmdir {phone.sh_quote(folder)}"])
        if code != 0:
            return "left", "Your phone's Pocketside folder could not be removed. Remove it on the phone yourself."
    return "gone", ""


def phone_locked(p):
    """True when the phone shows its lock screen. An answer that cannot be read counts as not locked."""
    code, text = p.sh(["dumpsys window 2>/dev/null | grep -c 'mShowingLockscreen=true'"])
    if code is None:
        raise Refused(phone.PHONE_GONE, "phone_gone")
    return text.strip() not in ("", "0")


def remove_adb_home():
    """This computer's own adb key and its folders, once the phone has forgotten the key: the key files, then the
    folders when they are empty. Returns the sentences for what stays."""
    home = own.adb_home()
    stays = []
    for rel in ADB_FILES:
        path = home / rel
        if os.path.lexists(path) and not os.path.isdir(path) and not os.path.islink(path):
            os.unlink(path)
    for folder in (home / ".android", home):
        try:
            os.rmdir(folder)
        except FileNotFoundError:
            pass
        except OSError:
            stays.append(f"{placed.display(folder)} holds files Pocketside did not make, so it was kept.")
            break
    return stays
