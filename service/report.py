# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""`pocketside report`: what a bug report may say, and nothing else. It is printed, never sent.

It holds only: the version and protocol, Omarchy, Hyprland and the kernel release, Python and the tools' versions,
the phone's model and Android's API level, which switches are on, which names are ready and which `needs` code
stands, counts, and the log lines that match one of LOG_FORMS. No name, text, title or package of an alert, no
number, address, serial, certificate, path or port. A test plants all of these and checks that none comes out."""
import os
import re
import sys

import common
import settings
import version

# The forms of common.FORMS, written out in full. A word is taken from a closed list wherever the code takes it from
# one, so that a planted name in a log line matches none of them. A test keeps these equal to common.FORMS.
N = r"\d{1,12}"
EXC = r"[A-Z][A-Za-z]{2,60}(?:Error|Exception|Warning)"          # an exception's class name
ERRNO = r"E[A-Z]{2,20}|unknown"
SWITCH = ("clipboard|codes|replies|photos|save|links|keys|dock|lock|apps|camera|kit|paper|music|quiet|ring|dial|"
          "battery|folio|add|search|judge|calls|internet")
PART = rf"screen|alerts|alerting|files|share|page|listening|clock|reconnecting|{SWITCH}"
HOOK = ("start|stop|names|phone|state|need|command|connected|disconnected|message|power|locked_changed|"
        "option_changed|network_changed|woke|dropped|busy|hold|gate")
COMMAND = ("status|check|report|log|help|serve|say|setup|update|uninstall|system|option|set|screen|sound|"
           "reconnect|start|send|cancel|page|photos|photo|alert|alerts|silence|ask|share|locked")  # the command line
VERB = ("hello|ping|wake|sleep|stop|forget|screen-start|screen-stop|put|get|photos|newest|clip|open-link|nudge|"
        "open-window|close-window")                              # the documented verbs
REFUSED = ("no_certificate|wrong_certificate|handshake_failed|bad_first_line|app_not_served|"
           "app_certificate_unreadable|other_ticket|unknown_ticket|screen_port")
RECOVER = "started|failed|bridge_down|phone_copy|setup|phone_unreachable"
ERR = rf"OSError|{EXC}"                                     # the exception's class: OSError is the one that EXC misses
# The reasons of the file, share, page and clipboard forms: this copy's own codes, and "other" for a phone's words.
REASON = ("busy|changed|checksum|chooser|command|convert_failed|copy_failed|cut|failed|folder|folder_failed|gone|limit|"
          "list_failed|local|locked|missing|no_photo|no_route|no_space|no_space_here|not_a_file|not_found|not_listed|"
          "open_failed|photos_off|saved_here|stopped|too_big|too_many|unknown_verb|unreadable|space|no_id|other|"
          "copy_first|full|keeps|long|moved|no_primary|no_window|not_web|old|user|restore|selection_long")
# The words of option_note: each option's events and their closed code words.
NOTES = {
    "lock": {"try": "opened|wrong|wait|phone_only|failed|busy|no_answer"},
    "apps": {"closed": "used|slept|call|empty|server|locked|elsewhere|profile|failed|late"},
    "camera": {event: "locked|reach|old|data|program|chip|sign|notice|didnt|stop|nobody|gone|taken|policy|hot|low|two|"
                      "broke|lock"
               for event in ("on", "off", "refused", "end", "break")},
    "kit": {"apk": "asked|installed|kept|refused", "door": "open|closed|refused", "look": "set|back|failed"},
    "paper": {"end": "saved|slow|failed|refused"},
    "music": {"key": "refused"},
    "quiet": {"phone": "refused"},
    "battery": {"told": "low|full|left"},
    "add": {"order": "ok|exists|locked|missing|failed|no_answer",
            "undo": "ok|gone|locked|failed|no_answer"},
    "search": {"find": "ok|none|locked|missing|failed|busy|bad_word"},
    "judge": {"look": "ok|none|busy|missing|call|warm|low|saver|stopped|timeout|failed|link|memory|unknown"},
    "calls": {"call": "ring|end|answer|decline|hangup|locked|failed",
              "guard": "block|unblock|lease|sleep|ok|failed"},
    "internet": {"switch": "ok|failed|cancel|auto|no_signal|phone_away|hotspot_off|hotspot_unseen|hotspot_failed|"
                           "computer_wifi|phone_failed|internet_busy|wifi_failed",
                 "arm": "ok|failed",
                 "month": "ok|failed"},
}
OPTION_NOTE = "|".join(
    rf"(?:{name}): (?:{'|'.join(events)}) (?:{codes}|none)"
    for name, events in NOTES.items()
    for event, codes in events.items()
)
LOG_FORMS = [
    r"service started", r"service stopped",
    rf"(?:{PART}) stopped working \((?:{EXC}|ended)\), leaving to be started again",
    rf"internal error (?:{EXC}) at line {N}",
    rf"cannot write the state file \((?:{ERRNO})\)",
    r"woke from sleep",
    r"dropping the link: (?:asked_to_reconnect|stopping)",
    rf"option (?:{SWITCH}) is (?:on|off)",
    rf"restarting itself after a change of (?:{SWITCH})",
    rf"option (?:{OPTION_NOTE})",
    rf"(?:{PART}) is off: (?:missing|{EXC})",
    rf"option (?:{SWITCH}) is broken: (?:needs|{EXC})",
    rf"option (?:{SWITCH}) is not possible on this phone",
    rf"(?:{PART}) failed in (?:{HOOK}) \((?:{EXC})\)",
    rf"two parts take (?:{COMMAND}), (?:{PART}) keeps it",
    r"listening on the Tailscale address",
    r"Tailscale is off here, waiting",
    r"not listening: the address is not on the tailnet",
    r"listening on the local network address",
    r"no local network address, waiting",
    rf"cannot listen yet \((?:{ERRNO})\), will retry",
    r"phone connected",
    r"pairing token issued",
    r"pairing token expired",
    r"pairing token used, phone paired",
    r"pairing token used, phone replaced",
    r"pairing refused: (?:protocol|token|expired|pair|no_host_id|handshake_failed|write)",
    rf"phone disconnected: (?:closed_by_phone|line_too_long|replaced|{EXC})",
    rf"phone missed {N} pings, dropping the link",
    rf"refused a connection: (?:{REFUSED})",
    rf"refused a connection: (?:{REFUSED}) \({N} more since the last such line\)",
    rf"no answer to (?:{VERB}) within {N} s",
    rf"the phone speaks protocol {N}, this copy speaks {N}",
    rf"trying to start the phone's helper \((?:{RECOVER})\)",
    rf"not trying to start the helper now: (?:locked_or_unknown|setup_open|plugin_gone)",
    rf"state over its size, {N} keys left out",
    r"settings\.json cannot be read, the defaults are used",
    r"pop-ups are off: (?:no_bus_module|no_session_bus|bus_slow)",
    rf"window open in {N} s",
    r"window ended \((?:asked|closed|lost|again|gate|stopping|no_picture|not_started|not_shown|died|no_size|no_scrcpy)\)",
    r"Hyprland refused the window's (?:float|resize|move|rounding)",
    r"scrcpy is not the tested version \(5\.0\.1\), the window may not work",
    rf"phone refused (?:{VERB}): (?:bad_argument|repeat|failed|unknown_verb|no_answer|\?)",
    r"touch gestures are off in this window, input passes unchanged",
    rf"touch gestures failed \((?:{EXC})\), input passes unchanged",
    r"sound ended \(failed\)",
    rf"state could not be written \((?:{EXC})\)",
    rf"plugin check failed \((?:{EXC})\)",
    r"the plugin folder is gone, the link is cut; nothing is deleted",
    r"restart failed",
    r"(?:state_file|command_socket) is gone, leaving to be started again",
    rf"a file went to the phone: {N} bytes in {N} ms", rf"a file came from the phone: {N} bytes in {N} ms",
    rf"a transfer (?:to_phone|from_phone) failed: (?:{REASON}|{ERR})",
    rf"share: {N} of {N} (?:text|files) item\(s\) in {N} ms",
    rf"share: refused, (?:{REASON})", rf"share: an item was not taken: (?:{REASON})",
    r"share: the app went in the middle", r"share: the phone did not send",
    rf"a program did not start: (?:{ERR})",
    rf"page failed: (?:{REASON}|{ERR})",
    rf"listing photos failed: (?:{REASON}|{ERR})",
    rf"the clipboard failed \((?:watch|to_phone|from_phone), (?:{REASON}|{ERR})\)",
    rf"the phone did not take the clipboard: (?:{REASON})",
    r"watching the clipboard stopped", r"could not put it on the clipboard",
    r"held files could not be listed: (?:no_space_here|failed)",
    r"a line of the log had no form that fits its values",
    r"a setting could not be saved; it holds until Pocketside restarts",
    r"the alerts app connected", rf"the alerts app is gone: (?:closed_by_phone|line_too_long|{EXC}|OSError)",
    r"a second alerts app connected, the first is closed", rf"the alerts app missed {N} pings, dropping it",
    r"no answer from the alerts app to (?:share-go|share-no) within {N} s".replace("{N}", N),
    r"a pop-up could not be shown", r"what was shown could not be noted for a restart",
    r"the alerts' settings could not be saved", r"a login code could not be copied",
    rf"alerts in {N} s: {N} received, {N} pop-ups, {N} closed, {N} gone, {N} replies, {N} failed",
    rf"pop-ups for: {N} new, {N} back, {N} changed, {N} other",
    r"a D-Bus message could not be read", rf"a D-Bus handler failed \((?:{ERR}|error|StopIteration)\)",
    rf"a D-Bus call could not be answered \((?:{ERR}|error|StopIteration)\)",
]
_LINE = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d (.+)")
_VERSION = re.compile(r"\d+(\.\d+)+[\w.+-]{0,20}")


def keep_log(lines):
    """The lines of the events log that may be reported: their time, and a sentence of LOG_FORMS."""
    kept = []
    for line in lines:
        m = _LINE.fullmatch(line.rstrip("\n"))
        if m and any(re.fullmatch(p, m[1]) for p in LOG_FORMS):
            kept.append(line.rstrip("\n"))
    return kept


def version_of(cmd, pattern=_VERSION, env=None):
    """The first version number that a tool prints, or "unknown". Only the number is kept, never the rest."""
    ok, text = common.out(*cmd, t=5, env=env)
    m = pattern.search(text) if ok else None
    return m.group(0) if m else "unknown"


def text(state, lines):
    """The report: `key: value` lines. `state` is the service's state file, or None when it is not running."""
    st = state or {}
    phone = st.get("phone") or {}
    model = phone.get("model")
    rows = [
        ("pocketside", version.VERSION),
        ("protocol", str(version.PROTO)),
        ("omarchy", version_of(["omarchy-version"])),
        ("hyprland", version_of(["hyprctl", "version"])),
        ("kernel", os.uname().release if hasattr(os, "uname") else "unknown"),
        ("python", sys.version.split()[0]),
        ("adb", version_of(["adb", "version"], env=dict(os.environ, ADB_VENDOR_KEYS=str(common.CONFIG / "adb")))),
        ("scrcpy", version_of(["scrcpy", "--version"])),
        ("service", "running" if state else "not running"),
        ("phone model", model if isinstance(model, str) and re.fullmatch(r"[\w .+-]{1,40}", model) else "unknown"),
        ("android api", str(phone["sdk"]) if type(phone.get("sdk")) is int else "unknown"),
        ("phone connected", "yes" if phone.get("connected") else "no"),
        ("switches on", ", ".join(k for k in settings.SWITCHES if (settings.load()["on"].get(k))) or "none"),
        ("ready", ", ".join(x for x in st.get("ready", []) if isinstance(x, str)) or "none"),
        ("needs", (st.get("needs") or {}).get("code") or "none"),
        ("alerts", str(len(st.get("alerts") or []))),
        ("unread", str(st.get("unread") if type(st.get("unread")) is int else 0)),
        ("broken", ", ".join(x for x in st.get("broken", []) if isinstance(x, str)) or "none"),
    ]
    out = [f"{k}: {v}" for k, v in rows]
    out.append("log:")
    out += ["  " + x for x in keep_log(lines)] or ["  nothing matching the report's forms"]
    return "\n".join(out) + "\n"
