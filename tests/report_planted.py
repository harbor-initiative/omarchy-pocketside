# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The bug report (quick): every log form the code writes is kept; planted names, numbers of a person, addresses,
serials, login codes, an alert's title, text and package, and the phone's name do not come out of the report or
of the log lines it keeps."""
import getpass
import os
import pwd
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib as L  # noqa: E402

os.environ["HOME"] = tempfile.mkdtemp(prefix="report-test-")
sys.path.insert(0, str(L.SERVICE))
import _trace  # noqa: E402
_trace.install()
import common  # noqa: E402
import report  # noqa: E402

ARGS = {
    "started": (), "stopped": (), "stopped_working": ("listening", "ended"), "internal": ("ValueError", 12),
    "state_unwritten": ("ENOSPC",), "woke": (), "dropping": ("stopping",), "option": ("lock", "on"),
    "restarting": ("lock",), "option_note": ("lock", "try", "opened"),
    "part_off": ("screen", "missing"), "option_broken": ("lock", "needs"), "impossible": ("lock",),
    "part_fault": ("screen", "start", "ValueError"), "name_taken": ("alert", "files"), "listening": (),
    "not_listening": (), "not_tailnet": (), "listening_lan": (), "not_listening_lan": (),
    "listen_failed": ("EADDRNOTAVAIL",), "connected": (),
    "pairing_issued": (), "pairing_expired": (), "pairing_used": (), "pairing_replaced": (),
    "pairing_refused": ("token",),
    "disconnected": ("closed_by_phone",), "missed": (3,), "refused": ("wrong_certificate",),
    "refused_more": ("wrong_certificate", 4), "no_answer": ("hello", 3), "proto_other": (99, 1),
    "recover": ("bridge_down",), "recover_skipped": ("locked_or_unknown",),
    "settings_unreadable": (), "popup_off": ("no_session_bus",), "state_over": (2,),
    "window_open": (2,), "window_ended": ("asked",), "window_refused": ("resize",), "scrcpy_other": (), "phone_refused": ("screen-start", "failed"),
    "touch_raw": (), "touch_fault": ("ValueError",), "sound_ended": ("failed",), "state_bad": ("TypeError",),
    "plugin_check": ("RuntimeError",), "plugin_gone": (), "restart_failed": (), "run_gone": ("state_file",), "settings_held": (),
    "sent": (68000, 12), "got": (10, 3), "transfer_failed": ("from_phone", "checksum"),
    "share_done": (1, 1, "files", 50), "share_refused": ("limit",), "share_item": ("cut",), "share_gone": (),
    "share_missed": (), "launch_failed": ("OSError",), "page_failed": ("moved",),
    "photos_failed": ("list_failed",), "clip_failed": ("watch", "EOFError"), "clip_refused": ("other",),
    "clip_stopped": (), "clip_copy_failed": (), "held_unwritten": ("no_space_here",),
    "app_connected": (), "app_gone": ("closed_by_phone",), "app_second": (), "app_pings": (3,),
    "app_asked": ("share-go", 5), "popup_failed": (), "told_unwritten": (), "alerts_unsaved": (),
    "code_failed": (), "alerts_counts": (60, 3, 2, 2, 0, 1, 0), "alerts_why": (2, 1, 0, 0),
    "dbus_unread": (), "dbus_handler": ("KeyError",), "dbus_call": ("StopIteration",),
}
L.check("every form has sample values", set(ARGS) == set(common.FORMS), set(common.FORMS) ^ set(ARGS))
for key, args in ARGS.items():
    sentence = common.FORMS[key].format(*map(common.word, args))
    kept = report.keep_log([f"2026-12-29 10:00:00 {sentence}"])
    if not kept:
        L.check(f"the form {key} is kept by the report", False, sentence)
        break
else:
    L.check("every form the code writes is kept by the report", True)
for why in ("restore", "selection_long"):
    L.check(f"a page failure '{why}' is kept by the report",
            report.keep_log([f"2026-12-29 10:00:00 page failed: {why}"]) ==
            [f"2026-12-29 10:00:00 page failed: {why}"], why)
for name, events in report.NOTES.items():
    for event, codes in events.items():
        good = [f"option {name}: {event} {code}" for code in (*codes.split("|"), "none")]
        L.check(f"option_note {name}/{event}: every listed word is kept",
                all(report.keep_log([f"2026-12-29 10:00:00 {line}"]) == [f"2026-12-29 10:00:00 {line}"] for line in good),
                good)
        for line in (f"option {name}: {event} sample", f"option {name}: sample {codes.split('|')[0]}"):
            L.check(f"option_note {name}/{event}: a planted word is not kept",
                    report.keep_log([f"2026-12-29 10:00:00 {line}"]) == [], line)
for line in ("option ring: try none", "option lock: closed used", "option kit: apk low"):
    L.check(f"option_note refuses a word of another option or event: {line}",
            report.keep_log([f"2026-12-29 10:00:00 {line}"]) == [], line)

# the running user's name and home folder, read here at run time and never written into this file
RUNNING = [getpass.getuser(), pwd.getpwuid(os.getuid()).pw_dir]
PLANTED_LINES = [
    "phone disconnected: Test Sender",                 # a name with a space: not a form
    "phone disconnected: sample",                     # a planted word: not one of the closed reasons
    "no answer to sample within 5 s",                 # a planted word in a verb's place
    "option lock is EXAMPLE0001",                         # a serial in a switch's place
    "refused a connection: 100.64.0.7",               # a tailnet address
    "listening on the local network address 192.168.20.5",   # an address in a LAN line
    "no local network address, waiting at 10.0.0.2",  # an address in the LAN-off line
    "pop-ups are off: someone@example.org",                # an address in a closed word's place
    "alert text: your login code is 482913",            # an alert's text and a login code
    "com.example.bank alert shown",                     # an alert's package
    "phone missed 3 pings, dropping the link",          # a count: allowed
]
PLANTED_LINES += [f"no answer to {v} within 5 s" for v in RUNNING]
lines = [f"2026-12-29 10:00:00 {x}" for x in PLANTED_LINES]
kept = report.keep_log(lines)
L.check("planted names, serials, addresses, codes and packages are not kept",
        kept == ["2026-12-29 10:00:00 phone missed 3 pings, dropping the link"], kept)
for line in ("listening on the local network address", "no local network address, waiting"):
    L.check(f"the LAN listener form is kept: {line}",
            report.keep_log([f"2026-12-29 10:00:00 {line}"]) == [f"2026-12-29 10:00:00 {line}"], line)

state = {"phone": {"name": "Test Sender's phone", "model": "Example 1", "connected": True, "sdk": 35},
         "alerts": [{"id": "a1", "pkg": "com.example.bank", "app": "Bank", "title": "Test Sender",
                     "text": "Your login code is 482913 for 100.64.0.7"}],
         "ready": ["screen", "sound"], "needs": None, "broken": [], "unread": 1}
text = report.text(state, lines)
for secret in ("Test Sender", "sample", "EXAMPLE0001", "100.64.0.7", "482913", "com.example.bank", "Bank",
               "someone@example", "Test Sender's phone"):
    L.check(f"the report does not contain {secret!r}", secret not in text)
L.check("the report does not contain the running user's name or home folder",
        not any(v in text for v in RUNNING))
L.check("the report names the model, and the number of alerts", "phone model: Example 1" in text
        and "alerts: 1" in text)
L.check("the report keeps the form lines and nothing else of the log",
        "phone missed 3 pings" in text and "sample" not in text)
L.finish()
