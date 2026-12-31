#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The hands-free link over a stand-in session D-Bus server: snapshot and signals, only this phone's gateway, the
card content and buttons through the alerts part, RejectSCO true always, no Answer/HoldAndAnswer/Activate, no
speaker or microphone child, decline re-reading the call before Hangup, a refused link sentence, no Hangup on a link
loss, bypass carried through quiet and paused alerts, and no address or caller in the log."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib as L  # noqa: E402
import option_calls_bus as FB  # noqa: E402
import bus as B  # noqa: E402
import common  # noqa: E402
import parts  # noqa: E402
import alerting  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
OTHER = "AA:BB:CC:DD:EE:02"
NAME = "Example Caller"
NUMBER = "555-0101"
TELEPHONY = "org.pipewire.Telephony"
ROOT = "/org/pipewire/Telephony"
AG = "org.pipewire.Telephony.AudioGateway1"
TRANSPORT = "org.pipewire.Telephony.AudioGatewayTransport1"
CALL = "org.pipewire.Telephony.Call1"
AG_PATH = "/org/pipewire/Telephony/ag/1"
AG_OTHER = "/org/pipewire/Telephony/ag/2"
CALL1 = AG_PATH + "/call/1"
CALL2 = AG_PATH + "/call/2"
CALL3 = AG_PATH + "/call/3"
CALL_OTHER = AG_OTHER + "/call/1"


class Telephony:
    """The stand-in's session-bus state and every method it was asked for."""

    def __init__(self):
        self.reject_initial = True
        self.objects = {}
        self.methods = []          # (path, member, args)
        self.reject_sets = []
        self.hangups = []
        self.answers = []
        self.forbidden = []
        self.state_override = {}   # call path -> State returned by Properties.Get
        self.refuse_hangup = set()
        self.reset()

    def reset(self):
        self.objects = {
            AG_PATH: {AG: {"Address": B.Variant("s", ADDR)},
                      TRANSPORT: {"State": B.Variant("s", "idle"),
                                  "RejectSCO": B.Variant("b", self.reject_initial)}},
            AG_OTHER: {AG: {"Address": B.Variant("s", OTHER)},
                       TRANSPORT: {"State": B.Variant("s", "idle"), "RejectSCO": B.Variant("b", True)}},
        }
        self.methods.clear()
        self.reject_sets.clear()
        self.hangups.clear()
        self.answers.clear()
        self.forbidden.clear()
        self.state_override.clear()
        self.refuse_hangup.clear()

    def add_call(self, path, state, name, number):
        self.objects[path] = {CALL: {"State": B.Variant("s", state), "Name": B.Variant("s", name),
                                     "LineIdentification": B.Variant("s", number)}}

    def change_call(self, path, **props):
        for k, v in props.items():
            self.objects[path][CALL][k] = B.Variant("s", v)

    def handler(self, server, path, iface, member, sig, args):
        self.methods.append((path, member, args))
        if member == "GetManagedObjects":
            return ("a{oa{sa{sv}}}", [dict(self.objects)])
        if path in self.objects and member == "Get":
            prop = args[1]
            if path in self.state_override and prop == "State":
                return ("v", [B.Variant("s", self.state_override[path])])
            for ifaces in self.objects[path].values():
                if prop in ifaces:
                    return ("v", [ifaces[prop]])
            raise B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", prop)
        if member == "GetAll":
            return ("a{sv}", [self.objects[path][args[0]] if path in self.objects and args[0] in self.objects[path]
                              else {}])
        if member == "Set":
            iface, prop, value = args
            if prop == "RejectSCO":
                self.reject_sets.append(value)
                self.objects[path][TRANSPORT][prop] = B.Variant("b", value)
                return ("", [])
            raise B.DBusError("org.freedesktop.DBus.Error.UnknownProperty", prop)
        if member == "Hangup":
            if path in self.refuse_hangup:
                self.refuse_hangup.discard(path)
                raise B.DBusError("org.bluez.Error.Failed", "refused")
            self.hangups.append(path)
            self.change_call(path, State="disconnected")
            return ("", [])
        if member in ("Answer", "HoldAndAnswer", "Activate"):
            self.answers.append((path, member))
            return ("", [])
        if member == "ConnectProfile" or member == "Disconnect":
            return ("", [])
        if member == "Inhibit":
            return ("h", [1000000])
        if member == "Notify":
            return ("u", [1])
        if member == "CloseNotification":
            return ("", [])
        raise B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


class FakeAlerts:
    def __init__(self):
        self.popups = []
        self.closed = []
        self.panels = 0

    def popup(self, key, body, buttons, app_name=None, headline=None, bypass=False, timeout_ms=None, replace=None,
              click=True):
        self.popups.append({"key": key, "body": body, "buttons": buttons, "app_name": app_name,
                            "headline": headline, "bypass": bypass, "timeout_ms": timeout_ms, "replace": replace,
                            "click": click})

    def close(self, key):
        self.closed.append(key)

    def show_panel(self):
        self.panels += 1
        return True


class Svc:
    def __init__(self):
        self.locked_value = False
        self.alerts = FakeAlerts()
        self.published = 0
        self.said = []
        self.tasks = set()

    def locked(self):
        return self.locked_value

    def publish(self):
        self.published += 1

    def part(self, name):
        return self.alerts if name == "alerts" else None

    def tell(self, text, pressed=False):
        self.said.append((text, pressed))

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t


work = Path(tempfile.mkdtemp(prefix="option-calls-link-"))
state_dir = work / "state"
root = FB.root_tree(work / "root", ADDR)
FB.write_calls_json(state_dir, ADDR)
common.STATE = state_dir
common.EVENTS = work / "events.log"
common.RUN = work / "run"
os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent"
os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = "unix:path=/nonexistent"
tele = Telephony()
server = FB.FakeBus(tele.handler, name="session")
os.environ["DBUS_SESSION_BUS_ADDRESS"] = server.address

folder = L.SRC / "options" / "calls"
cls = parts.load_file("option_calls_link_check", folder / "__init__.py", "Option", folder)
mod = sys.modules["option_calls_link_check"]
mod.ROOT = root
calls_mod = mod.calls_mod


async def wait(fn, limit=5.0):
    end = asyncio.get_running_loop().time() + limit
    while asyncio.get_running_loop().time() < end:
        v = fn()
        if v:
            return v
        await asyncio.sleep(0.02)
    return fn()


async def main():
    # no speaker or microphone child in any path
    children = []
    orig_exec = asyncio.create_subprocess_exec

    async def exec_catch(*a, **k):
        children.append(a)
        raise AssertionError("a child was started: " + repr(a))

    asyncio.create_subprocess_exec = exec_catch
    svc = Svc()
    opt = mod.Option(svc)
    L.check("the option is installed with its stand-in root files", opt.installed() is True, opt.installed())
    opt.calls.set_locked(False)
    await opt.calls.start()
    await wait(lambda: bool(tele.reject_sets))
    L.check("the snapshot sets RejectSCO true on this phone's gateway",
            tele.reject_sets and all(v is True for v in tele.reject_sets), tele.reject_sets)
    L.check("the snapshot ignores another Bluetooth address's gateway",
            opt.calls.ag == AG_PATH and opt.calls.state() is None and not svc.alerts.popups, (opt.calls.ag, opt.calls.state()))

    # a call arrives by signal
    tele.add_call(CALL1, "incoming", NAME, NUMBER)
    server.signal(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded", "oa{sa{sv}}", CALL1,
                  {CALL: {k: v for k, v in tele.objects[CALL1][CALL].items()}})
    await wait(lambda: svc.alerts.popups)
    p = svc.alerts.popups[-1] if svc.alerts.popups else None
    L.check("a new call's card carries the caller, Incoming call, number and three buttons",
            p and p["headline"] == NAME and p["body"].startswith("Incoming call") and NUMBER in p["body"]
            and [b["label"] for b in p["buttons"]] == ["Open", "Answer on phone", "Decline"]
            and p["bypass"] is True and p["timeout_ms"] == 30000 and p["replace"] is False
            and p["app_name"] is None and p["key"].startswith("call:") and p["click"] is False, p)
    st = opt.calls.state()
    L.check("the state shows the ringing call on the phone", st and st["name"] == NAME
            and st["state"] == "ringing" and st["where"] == "phone" and st["can_answer_here"] is False, st)
    cid1 = st["id"] if st else None
    L.check("RejectSCO was set true again after the call arrived",
            tele.reject_sets and all(v is True for v in tele.reject_sets), tele.reject_sets)

    # the first call goes away before the pairing case
    server.signal(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesRemoved", "oas", CALL1, [CALL])
    await wait(lambda: opt.calls.state() is None and CALL1 not in opt.calls.props)
    L.check("a removed call takes its card and state away", opt.calls.state() is None, opt.calls.state())

    # an app call alert and the link's call within 10 s pair into one card
    svc.alerts.popups.clear()
    svc.alerts.closed.clear()
    opt.message("app", {"type": "alert", "category": "call", "n": 77, "pkg": "com.android.dialer",
                        "app": "Phone", "title": "Example Paired"})
    await asyncio.sleep(0.1)
    L.check("an app call alert with the link up waits as pending", not svc.alerts.popups, svc.alerts.popups)
    tele.add_call(CALL2, "incoming", "Example Paired", "555-0102")
    server.signal(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded", "oa{sa{sv}}", CALL2,
                  {CALL: dict(tele.objects[CALL2][CALL])})
    await wait(lambda: any(c.title == "Example Paired" for c in opt.calls.rules.calls.values()))
    cid2 = next((k for k, c in opt.calls.rules.calls.items() if c.title == "Example Paired"), None)
    await wait(lambda: any(x["key"] == "call:" + str(cid2) for x in svc.alerts.popups))
    paired = [x for x in svc.alerts.popups if x["key"] == "call:" + str(cid2)]
    L.check("the alert and the link's call are one call with one card", len(paired) == 1 and cid2 is not None,
            svc.alerts.popups)

    # PropertiesChanged: active closes the pop-up and changes the state
    tele.change_call(CALL2, State="active")
    server.signal(CALL2, "org.freedesktop.DBus.Properties", "PropertiesChanged", "sa{sv}", CALL,
                  {"State": B.Variant("s", "active")})
    await wait(lambda: opt.calls.state() and opt.calls.state().get("state") == "active")
    st = opt.calls.state()
    L.check("when the link sees the call active the state says active and its pop-up is taken down",
            st and st["state"] == "active" and any(k == "call:" + str(cid2) for k in svc.alerts.closed),
            (st, svc.alerts.closed))

    # working commands return at once
    ok, text = opt.command(["call", cid2, "hangup"], None)
    await wait(lambda: CALL2 in tele.hangups)
    L.check("hangup is accepted at once and sends Call1.Hangup to the link",
            ok and text == "" and tele.hangups == [CALL2], (ok, text, tele.hangups))
    ok, text = opt.command(["call", cid2, "answer-phone"], None)
    L.check("answer-phone is accepted with no sentence and tells the link nothing",
            ok and text == "" and not tele.answers and tele.hangups == [CALL2], (ok, text, tele.answers, tele.hangups))
    ok, text = opt.command(["call", cid2, "answer-here"], None)
    L.check("break: answer-here acting: refused with its sentence and no Answer call",
            not ok and text == "Couldn't answer from here. Answer on the phone." and not tele.answers, (ok, text))
    ok, text = opt.command(["call", cid2, "mute"], None)
    L.check("mute says the sound is on your phone and sends nothing",
            not ok and text == "The sound is on your phone." and not tele.answers, (ok, text))
    ok, text = opt.command(["call", cid2, "show"], None)
    L.check("show opens the panel through the alerts part", ok and text == "" and svc.alerts.panels == 1,
            (ok, text, svc.alerts.panels))

    # a ringing call for decline: answered meanwhile first, then still ringing
    tele.add_call(CALL3, "incoming", "Example Ringing", "555-0103")
    server.signal(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded", "oa{sa{sv}}", CALL3,
                  {CALL: dict(tele.objects[CALL3][CALL])})
    await wait(lambda: opt.calls.rules.calls and any(c.number == "555-0103" for c in opt.calls.rules.calls.values()))
    cid3 = next((k for k, c in opt.calls.rules.calls.items() if c.number == "555-0103"), None)
    ok, text = opt.command(["call", cid3, "answer-phone"], None)
    L.check("answer-phone from a pop-up sets answered_on_phone in the state for the panel card",
            ok and text == "" and opt.calls.state()["answered_on_phone"] is True, (ok, text, opt.calls.state()))
    before = len(tele.hangups)
    tele.state_override[CALL3] = "active"
    ok, text = opt.command(["call", cid3, "decline"], None)
    await asyncio.sleep(0.2)
    L.check("break: decline hanging up a call answered meanwhile: no Hangup when the re-read is active",
            ok and text == "" and len(tele.hangups) == before, (ok, text, tele.hangups))
    tele.state_override.pop(CALL3, None)
    ok, text = opt.command(["call", cid3, "decline"], None)
    await wait(lambda: CALL3 in tele.hangups)
    L.check("decline while still ringing sends Hangup", ok and text == "" and CALL3 in tele.hangups,
            (ok, text, tele.hangups))

    # a refused link gives the sentence
    tele.add_call(CALL1, "incoming", "Example Refused", "555-0104")
    server.signal(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded", "oa{sa{sv}}", CALL1,
                  {CALL: dict(tele.objects[CALL1][CALL])})
    await wait(lambda: opt.calls.rules.calls and any(c.number == "555-0104" for c in opt.calls.rules.calls.values()))
    cid4 = next((k for k, c in opt.calls.rules.calls.items() if c.number == "555-0104"), None)
    tele.refuse_hangup.add(CALL1)
    svc.said.clear()
    opt.command(["call", cid4, "decline"], None)
    await wait(lambda: svc.said)
    L.check("a refused Hangup says Couldn't decline from here. Use the phone.",
            any(t == "Couldn't decline from here. Use the phone." for t, _ in svc.said), svc.said)

    # link loss: state clears, cards close, nothing is hung up
    before = len(tele.hangups)
    server.signal("/org/freedesktop/DBus", "org.freedesktop.DBus", "NameOwnerChanged", "sss", TELEPHONY, ":1.1", "")
    await wait(lambda: opt.calls.state() is None)
    L.check("break: a call ended on a link drop: the state clears and no Hangup is sent",
            opt.calls.state() is None and len(tele.hangups) == before, (opt.calls.state(), tele.hangups))

    # locked: no call key, no popup, no caller in the state or log
    lock_call = AG_PATH + "/call/9"
    tele.add_call(lock_call, "incoming", NAME, NUMBER)
    server.signal("/org/freedesktop/DBus", "org.freedesktop.DBus", "NameOwnerChanged", "sss", TELEPHONY, "", ":1.2")
    await wait(lambda: opt.calls.state() is not None and opt.calls.state().get("name") == NAME)
    L.check("after the link returns its still ringing call is seen again", opt.calls.state() is not None,
            opt.calls.state())
    svc.alerts.popups.clear()
    opt.calls.set_locked(True)
    await asyncio.sleep(0.1)
    L.check("while locked the state has no calls key and no caller name in it",
            opt.state() == {"calls": None} and NAME not in json.dumps(opt.state()), opt.state())

    # RejectSCO stays true always and no forbidden call was ever made
    L.check("break: a call's sound allowed: every RejectSCO set is true",
            tele.reject_sets and all(v is True for v in tele.reject_sets), tele.reject_sets)
    L.check("break: Answer on the link: no Answer, HoldAndAnswer or Activate call in any path",
            not tele.answers and not any(m in ("Answer", "HoldAndAnswer", "Activate")
                                         for _, m, _ in tele.methods),
            [m for _, m, _ in tele.methods])
    L.check("no speaker or microphone child is started",
            not children and not hasattr(calls_mod, "Sound") and not hasattr(calls_mod, "output"), children)
    L.check("no address or caller is in the log",
            ADDR not in (common.EVENTS.read_text() if common.EVENTS.exists() else "")
            and NAME not in (common.EVENTS.read_text() if common.EVENTS.exists() else "")
            and NUMBER not in (common.EVENTS.read_text() if common.EVENTS.exists() else ""),
            common.EVENTS.read_text() if common.EVENTS.exists() else "")

    # bypass goes through core alerting: omarchy-action only while the shell is quiet; a pause does not hide it
    d = {"do": "popup", "key": "call:abcd1234", "headline": "Example Caller", "body": "Incoming call",
         "buttons": [], "timeout_ms": 30000, "replace": False, "bypass": True, "app_name": None}
    shown = []
    calls_quiet = []

    class Quiet:
        def __init__(self, on):
            self.on = on

        def now(self):
            return self.on

        def read_dnd(self):
            return self.on

        def card(self, ms):
            calls_quiet.append(ms)

    class Popups:
        def show(self, card):
            shown.append(card)

        def close(self, key):
            pass

    stub = SimpleNamespace(model=SimpleNamespace(note=lambda *a: None, paused_until="always"),
                           note_told=lambda: None, quiet=Quiet(True), popups=Popups(),
                           svc=SimpleNamespace(parts=SimpleNamespace(each=lambda hook: [True] if hook == "takes_call" else [])))
    alerting.Part.carry_out(stub, dict(d))
    L.check("under Do Not Disturb a bypass call card carries omarchy-action and paused alerts do not hide it",
            shown and shown[-1]["app_name"] == "omarchy-action" and calls_quiet == [30000], (shown, calls_quiet))
    stub.quiet = Quiet(False)
    shown.clear()
    alerting.Part.carry_out(stub, dict(d))
    L.check("outside Do Not Disturb the call card keeps no special sender name",
            shown and shown[-1]["app_name"] is None, shown)

    # an absent RejectSCO property counts as the rule not applied; only an exact true clears it
    tele3 = Telephony()
    tele3.reset()
    del tele3.objects[AG_PATH][TRANSPORT]["RejectSCO"]
    server3 = FB.FakeBus(tele3.handler, name="session3")
    got3 = []
    calls3 = calls_mod.Calls(deliver=got3.extend, address=ADDR, session=server3.address)
    await calls3.start()
    await wait(lambda: calls3.rule_missing is True and bool(tele3.reject_sets))
    L.check("break: calls absent RejectSCO treated as ready: a missing property sets rule_missing and need",
            calls3.rule_missing is True
            and calls3.needs() == {"code": "sound_rule_missing",
                                   "text": "Calls aren't set up on this computer: the sound rule is missing.",
                                   "action": "setup", "label": "Set up"}
            and tele3.reject_sets and all(v is True for v in tele3.reject_sets),
            (calls3.rule_missing, calls3.needs(), tele3.reject_sets))
    server3.signal(AG_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged", "sa{sv}", TRANSPORT,
                   {"RejectSCO": B.Variant("b", True)})
    await wait(lambda: calls3.rule_missing is False)
    L.check("an exact RejectSCO true from the link clears rule_missing",
            calls3.rule_missing is False, calls3.rule_missing)
    await calls3.stop()
    server3.close()

    asyncio.create_subprocess_exec = orig_exec
    await opt.calls.stop()


class ServiceBlueZ:
    """Just enough BlueZ and logind for the real service's guard in the rule_missing check."""

    def __init__(self):
        self.dev = {"Address": B.Variant("s", ADDR), "Paired": B.Variant("b", True),
                    "Blocked": B.Variant("b", False), "Connected": B.Variant("b", False)}
        self.adapter = {"Powered": B.Variant("b", True)}

    def handler(self, srv, path, iface, member, sig, args):
        dev = "/org/bluez/hci0/dev_" + ADDR.replace(":", "_")
        if member == "GetManagedObjects":
            return ("a{oa{sa{sv}}}", [{"/org/bluez": {}, "/org/bluez/hci0": {
                "org.bluez.Adapter1": dict(self.adapter)}, dev: {"org.bluez.Device1": dict(self.dev)}}])
        if path == "/org/freedesktop/login1" and member == "Inhibit":
            return ("h", [1000000])
        if path == dev and member == "GetAll":
            return ("a{sv}", [dict(self.dev)])
        if path == dev and member == "Get":
            return ("v", [self.dev[args[1]]])
        if path == dev and member == "Set":
            self.dev[args[1]] = B.Variant("b", args[2])
            return ("", [])
        if path == "/org/bluez/hci0" and member == "Get":
            return ("v", [self.adapter[args[1]]])
        if path == dev and member in ("ConnectProfile", "Disconnect"):
            return ("", [])
        raise B.DBusError("org.freedesktop.DBus.Error.UnknownMethod", member)


try:
    asyncio.run(main())

    # rule_missing through the link: with the root files present but the transport not rejecting SCO, ready is
    # empty, the need says the sound rule is missing, the switch is refused and only RejectSCO true was set
    work2 = Path(tempfile.mkdtemp(prefix="option-calls-link-rule-"))
    root2 = FB.root_tree(work2 / "root", ADDR)
    tele2 = Telephony()
    tele2.reject_initial = False
    tele2.reset()
    session2 = FB.FakeBus(tele2.handler, name="session2")
    blue2 = ServiceBlueZ()
    system2 = FB.FakeBus(blue2.handler, name="system2")
    options_top = FB.options_with_root(work2, root2)
    box = L.Box(settings={"on": {"calls": True}}, stand_ins={"screen": str(L.FAKE / "stand_in.py")},
                patch={"parts.OPTIONS_DIR": str(options_top)})
    box.env["DBUS_SESSION_BUS_ADDRESS"] = session2.address
    box.env["DBUS_SYSTEM_BUS_ADDRESS"] = system2.address
    FB.write_calls_json(box.state_dir, ADDR)
    box.start()
    try:
        s = box.wait_state(lambda s: (s.get("needs") or {}).get("code") == "sound_rule_missing", 10)
        L.check("break: ready with rule_missing even with root files present: calls is not in ready, need is sound_rule_missing",
                bool(s) and "calls" not in s.get("ready", []) and "calls" not in s.get("broken", [])
                and (s.get("needs") or {}).get("text") == "Calls aren't set up on this computer: the sound rule is missing.",
                s and (s.get("ready"), s.get("needs")))
        L.check("RejectSCO was set true on the refusing transport and never false",
                tele2.reject_sets and all(v is True for v in tele2.reject_sets), tele2.reject_sets)
        before = (box.config / "settings.json").read_text()
        r = box.cli("option", "calls", "on")
        L.check("a switch on while rule_missing is refused with the title sentence and writes nothing",
                r.returncode == 1
                and r.stdout.strip() == "Calls on the phone needs its system files. Run: sudo pocketside system calls"
                and (box.config / "settings.json").read_text() == before,
                (r.returncode, r.stdout))
    finally:
        box.close()
        session2.close()
        system2.close()
finally:
    server.close()
L.finish()
