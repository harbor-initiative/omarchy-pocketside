#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The calls and internet setup steps: only their option's user-side files, safe to repeat and never root.
One paired HFP phone matching phone.json's model (and the name in the state when present) writes calls.json;
none or several say so without printing a device name. Internet takes the address from calls.json or the same
BlueZ lookup, keeps month, bytes and key in internet.json while updating only bt, reads the hotspot details from
the phone when connected or asks once, writes the 600 internet-install.conf and names the sudo command."""
import json
import os
import stat
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402
import _stand_root as R  # noqa: E402

box = S.Box()
import common  # noqa: E402
import setup as SU  # noqa: E402

ADDR = "AA:BB:CC:DD:EE:01"
ADDR2 = "AA:BB:CC:DD:EE:02"
OTHER = "AA:BB:CC:DD:EE:99"
MODEL = "Example-One"
HFP = "0000111f-0000-1000-8000-00805f9b34fb"
HOT = "ExampleHotspot"
KEY = "example-password-1"


class Ctx:
    """The few things a setup step uses of Ctx."""

    def __init__(self, answers=(), auto=False):
        self.out, self.questions = [], []
        self.answers, self.auto = list(answers), auto

    def say(self, text):
        self.out.append(text)

    def line(self, text):
        self.out.append(text)

    def ask(self, question):
        self.questions.append(question)
        return self.answers.pop(0) if self.answers else None


def reset(calls=False, internet=False, model=MODEL, state_name=None, connected=False):
    box.reset()
    common.CONFIG.mkdir(parents=True, exist_ok=True)
    (common.CONFIG / "settings.json").write_text(json.dumps(
        {"v": 1, "on": {"calls": calls, "internet": internet}}))
    (common.CONFIG / "phone.json").write_text(json.dumps(
        {"v": 1, "serial": "PKTEST0001", "model": model, "sdk": 37, "android": "17"}))
    if state_name is not None or connected:
        common.RUN.mkdir(parents=True, exist_ok=True)
        phone = {"name": state_name or model, "model": model, "connected": connected, "bridge": connected,
                 "app": False, "locked": False}
        (common.RUN / "state.json").write_text(json.dumps({"v": 1, "time": int(time.time()), "phone": phone}))


def device(address, alias=MODEL, name=MODEL, paired=True, uuids=(HFP,)):
    return {"address": address, "paired": paired, "uuids": list(uuids), "alias": alias, "name": name}


def settings_on():
    (common.CONFIG / "settings.json").write_text(json.dumps(
        {"v": 1, "on": {"calls": True, "internet": True}}))


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def conf_path():
    return common.RUN / "internet-install.conf"


def put_calls(address):
    (common.STATE).mkdir(parents=True, exist_ok=True)
    p = common.STATE / "calls.json"
    p.write_text(json.dumps({"address": address}) + "\n")
    os.chmod(p, 0o600)
    return p


with R.world() as W:
    # 1. steps are in the options' place, after rights and before desktop; option off changes nothing
    names = [n for n, _, _ in SU.STEPS]
    S.check("setup places calls and internet under the options' things, before desktop",
            names.index("rights") < names.index("calls") < names.index("internet") < names.index("desktop"), names)
    reset()
    c = Ctx()
    SU.calls_step(c)
    SU.internet_step(c)
    S.check("a step whose option is off says and changes nothing",
            not c.out and not (common.STATE / "calls.json").exists()
            and not (common.STATE / "internet.json").exists() and not conf_path().exists(), c.out)

    # 2. calls: no phone, a wrong device without HFP, then two phones: nothing written, no device name printed
    reset(calls=True)
    W.set_bluez([])
    c = Ctx()
    SU.calls_step(c)
    S.check("calls with no paired phone says so and writes nothing",
            c.out == [SU.CALLS_NONE] and not (common.STATE / "calls.json").exists(), c.out)
    W.set_bluez([device(ADDR, alias="Wrong-Device", name="Wrong-Device", uuids=("00001800-0000-1000-8000-00805f9b34fb",))])
    c = Ctx()
    SU.calls_step(c)
    S.check("a paired device without the HFP UUID does not match and its name is not printed",
            c.out == [SU.CALLS_NONE] and "Wrong-Device" not in "\n".join(c.out)
            and not (common.STATE / "calls.json").exists(), c.out)
    W.set_bluez([device(ADDR), device(ADDR2)])
    c = Ctx()
    SU.calls_step(c)
    S.check("two matching phones say so, print neither address nor name, and write nothing",
            c.out == [SU.CALLS_MANY] and ADDR not in "\n".join(c.out) and ADDR2 not in "\n".join(c.out)
            and MODEL not in "\n".join(c.out) and not (common.STATE / "calls.json").exists(), c.out)

    # 3. calls: state phone name when present must match too
    reset(calls=True, state_name="Other-Name")
    W.set_bluez([device(ADDR)])
    c = Ctx()
    SU.calls_step(c)
    S.check("a device whose name does not match state.phone.name is not the one phone",
            c.out == [SU.CALLS_NONE] and not (common.STATE / "calls.json").exists(), c.out)
    reset(calls=True, state_name=MODEL)
    W.set_bluez([device(ADDR)])
    c = Ctx()
    SU.calls_step(c)
    p = common.STATE / "calls.json"
    S.check("exactly one matching phone writes calls.json 600 with its address and prints no address",
            c.out == [SU.CALLS_SAVED] and p.is_file() and mode(p) == 0o600
            and json.loads(p.read_text()) == {"address": ADDR} and ADDR not in "\n".join(c.out), c.out)
    before_mtime = p.stat().st_mtime_ns
    c = Ctx()
    SU.calls_step(c)
    S.check("repeating the calls step is safe and keeps the same memory",
            c.out == [SU.CALLS_SAVED] and json.loads(p.read_text()) == {"address": ADDR}
            and p.stat().st_mtime_ns == before_mtime, c.out)

    # 4. internet: calls off still uses calls.json; creates internet.json 600 and asks once for the hotspot
    reset(calls=False, internet=True)
    put_calls(ADDR)
    W.set_bluez([device(ADDR2)])
    c = Ctx(answers=(HOT, KEY))
    SU.internet_step(c)
    ipath = common.STATE / "internet.json"
    conf = conf_path()
    data = json.loads(ipath.read_text()) if ipath.exists() else None
    S.check("internet with calls off takes the address from calls.json and creates internet.json 600",
            data is not None and mode(ipath) == 0o600
            and data.get("bt") == ADDR and data.get("month") == time.strftime("%Y-%m")
            and data.get("bytes") == 0 and data.get("key") is None, data)
    S.check("internet asks once, writes internet-install.conf 600 regular owned by this user, and prints the command",
            len(c.questions) == 2 and conf.is_file() and not conf.is_symlink() and mode(conf) == 0o600
            and os.stat(conf).st_uid == os.getuid()
            and json.loads(conf.read_text()) == {"ssid": HOT, "key": KEY}
            and any("sudo pocketside system internet" in x for x in c.out), (c.questions, c.out))
    S.check("internet.json and the output hold no hotspot name or password",
            HOT not in ipath.read_text() and KEY not in ipath.read_text()
            and HOT not in "\n".join(c.out) and KEY not in "\n".join(c.out), c.out)

    # 5. repeat keeps month, bytes and key, updates only bt, and does not ask when the conf is valid
    ipath.write_text(json.dumps({"month": "2025-01", "bytes": 4242, "key": "ab" * 32, "bt": OTHER}) + "\n")
    os.chmod(ipath, 0o600)
    put_calls(ADDR2)
    c = Ctx(answers=("ShouldNotAsk", "ShouldNotAsk"))
    SU.internet_step(c)
    S.check("a repeat updates only bt and keeps an existing month, bytes and key",
            json.loads(ipath.read_text()) == {"month": "2025-01", "bytes": 4242, "key": "ab" * 32, "bt": ADDR2}
            and mode(ipath) == 0o600 and not c.questions
            and json.loads(conf.read_text()) == {"ssid": HOT, "key": KEY}, c.out)

    # 6. no address or two addresses for internet refuse and change nothing, without printing a name
    reset(calls=False, internet=True)
    W.set_bluez([])
    c = Ctx(answers=(HOT, KEY))
    try:
        SU.internet_step(c)
        refused = None
    except Exception as e:
        refused = getattr(e, "text", str(e))
    S.check("internet with no address refuses, writes neither file, and prints no device name",
            refused == SU.INTERNET_NONE and not (common.STATE / "internet.json").exists()
            and not conf_path().exists(), refused)
    W.set_bluez([device(ADDR), device(ADDR2)])
    c = Ctx(answers=(HOT, KEY))
    c.out = []
    try:
        SU.internet_step(c)
        refused = None
    except Exception as e:
        refused = getattr(e, "text", str(e))
    S.check("internet with two addresses refuses, writes neither file, and prints no name or address",
            refused == SU.INTERNET_MANY and not (common.STATE / "internet.json").exists()
            and not conf_path().exists() and ADDR not in (refused or "") and MODEL not in (refused or ""), refused)

    # 7. internet without calls.json uses the same BlueZ HFP lookup in this step
    reset(calls=False, internet=True)
    W.set_bluez([device(ADDR)])
    c = Ctx(answers=(HOT, KEY))
    SU.internet_step(c)
    S.check("internet with no calls.json finds the one BlueZ HFP phone and writes its bt",
            (common.STATE / "internet.json").exists()
            and json.loads((common.STATE / "internet.json").read_text())["bt"] == ADDR
            and any("sudo pocketside system internet" in x for x in c.out), c.out)

    # 8. hotspot details come from the phone when connected, without asking
    reset(calls=False, internet=True, connected=True)
    put_calls(ADDR)
    saved = SU.phone.hotspot_credentials, SU.connect, SU.close_phone
    calls = []

    def fake_connect(c):
        calls.append(True)
        return object()

    SU.phone.hotspot_credentials = lambda p: (HOT, KEY)
    SU.connect = fake_connect
    SU.close_phone = lambda c: None
    try:
        c = Ctx(answers=("ShouldNotAsk", "ShouldNotAsk"))
        SU.internet_step(c)
    finally:
        SU.phone.hotspot_credentials, SU.connect, SU.close_phone = saved
    S.check("a connected phone's hotspot details are used without asking",
            calls == [True] and not c.questions and json.loads(conf_path().read_text()) == {"ssid": HOT, "key": KEY}
            and any("sudo pocketside system internet" in x for x in c.out), (c.questions, c.out))

    # 9. a symlink where the conf goes is refused and never followed
    reset(calls=False, internet=True)
    put_calls(ADDR)
    target = box.run / "pocketside" / "target.conf"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{}\n")
    os.symlink(target, conf_path())
    c = Ctx(answers=(HOT, KEY))
    try:
        SU.internet_step(c)
        refused = None
    except Exception as e:
        refused = getattr(e, "text", str(e))
    S.check("a symlink at internet-install.conf is refused and not written through",
            refused == SU.HOTSPOT_BAD and target.read_text() == "{}\n" and conf_path().is_symlink(), refused)

S.finish()
