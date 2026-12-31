# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Popup headline/buttons/timeout/bypass/replace; omarchy-action under Do Not Disturb only; no card while locked;
close takes only its key down and does nothing locked or absent; show_panel summons once only unlocked and leaves
state.show unchanged; existing positional popup calls behave as before."""
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import alerts  # noqa: E402
import common  # noqa: E402
import files  # noqa: E402

# existing positional popup calls behave as before; the model keeps its fields
model = alerts.Alerts(None, locked=False)
card = model.popup("p", "<b>body</b>", [])
again = model.popup("p", "body", [])
L.check("a positional model popup keeps the phone's cleaned headline, 8000 ms, no bypass and click True",
        card["headline"] == alerts.no_shell_code(alerts.card_text(common.PHONE["name"]))
        and card["timeout_ms"] == 8000 and card["bypass"] is False and card["replace"] is False
        and card["click"] is True and again["replace"] is True and again["click"] is True,
        (card, again))
ext = model.popup("call:0123abcd", "Example caller", [{"label": "Decline", "cmd": ["call", "0123abcd", "decline"]}],
                  app_name="omarchy-action", headline="<i>Incoming</i> call", bypass=True, timeout_ms=30000,
                  replace=False)
L.check("a model popup takes its own headline, timeout, bypass and click",
        ext["headline"].startswith("\u2039i\u203aIncoming\u2039/i\u203a call") and ext["timeout_ms"] == 30000
        and ext["bypass"] is True and ext["replace"] is False and ext["app_name"] == "omarchy-action"
        and ext["click"] is True, ext)
noclick = model.popup("call:2", "No click body", [], click=False)
L.check("a model popup can set click False", noclick["click"] is False, noclick)

calls = []


class FakeAlerts:
    def popup(self, *a):
        calls.append(a)


svc = SimpleNamespace(locked=lambda: False, part=lambda name: FakeAlerts() if name == "alerts" else None,
                      loud=lambda: None, tell=lambda *a: None)
files.Part.popup(SimpleNamespace(svc=svc), "k", "b", [])
L.check("files.popup still calls the alerts part with its positional arguments", calls == [("k", "b", [], None)], calls)

ROOT = Path(tempfile.mkdtemp(prefix="corec-popup-call-"))
OPT = ROOT / "calls"
OPT.mkdir(mode=0o700)
(OPT / "option.json").write_text(json.dumps({
    "name": "calls", "title": "Calls", "says": "Calls on this computer.", "phone": False, "app": False,
    "needs": [], "programs": [], "packages": [], "android": [34, 37], "root": False, "tested": ""}))
(OPT / "__init__.py").write_text(
    "from parts import Part\n\n\n"
    "class Option(Part):\n"
    "    COMMANDS = ('callsdemo',)\n"
    "    def __init__(self, svc):\n"
    "        super().__init__(svc)\n"
    "        self.panel = None\n"
    "    def state(self):\n"
    "        return {'calls': {'panel': self.panel}}\n"
    "    def command(self, cmd, said):\n"
    "        a = self.svc.part('alerts')\n"
    "        if cmd == ['callsdemo', 'card']:\n"
    "            a.popup('call:0123abcd', 'Example caller',\n"
    "                    [{'label': 'Decline', 'cmd': ['call', '0123abcd', 'decline']}],\n"
    "                    headline='Incoming call', bypass=True, timeout_ms=30000)\n"
    "            return True, ''\n"
    "        if cmd == ['callsdemo', 'card2']:\n"
    "            a.popup('call:deadbeef', 'Other caller', [], headline='Other card', bypass=True, timeout_ms=30000)\n"
    "            return True, ''\n"
    "        if cmd == ['callsdemo', 'old']:\n"
    "            a.popup('old:1', 'Old style', [], 'omarchy-action')\n"
    "            return True, ''\n"
    "        if cmd == ['callsdemo', 'noclick']:\n"
    "            a.popup('call:feedbeef', 'No click caller', [], headline='No click card',\n"
    "                    bypass=True, timeout_ms=30000, click=False)\n"
    "            return True, ''\n"
    "        if len(cmd) == 3 and cmd[0] == 'callsdemo' and cmd[1] == 'close':\n"
    "            a.close(cmd[2])\n"
    "            return True, ''\n"
    "        if cmd == ['callsdemo', 'panel']:\n"
    "            self.panel = a.show_panel()\n"
    "            self.svc.publish()\n"
    "            return True, ''\n"
    "        return super().command(cmd, said)\n")


def rows(box, name):
    p = box.fake_dir / name
    if not p.exists():
        return []
    text = p.read_text()
    out = []
    for x in text[: text.rfind("\n") + 1].splitlines():
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def shown(box, body):
    return [r for r in rows(box, "notify.log") if r["body"] == body]


def shell_calls(box):
    return rows(box, "omarchy-shell.log")


box = L.Box(settings={"on": {"calls": True}}, stand_ins={"bus": str(HERE / "_alerts_bus.py"),
                                                         "screen": str(L.FAKE / "stand_in.py")},
            patch={"parts.OPTIONS_DIR": str(ROOT)})
(box.home / ".local/state/omarchy/notifications").mkdir(parents=True)
box.start()
try:
    box.command(["locked", "no"])
    app = L.Peer(box, who="app").dial()
    app.send({"type": "hello", "can": ["share"], "battery": 80, "charging": False})
    L.until(5, lambda: any(m.get("do") == "hello" for m in app.seen))
    app.send({"type": "synced", "ids": []})
    time.sleep(0.2)
    ok, _ = box.command(["callsdemo", "card"])
    L.check("the call card command is accepted", ok)
    L.until(5, lambda: shown(box, "Example caller"))
    card = shown(box, "Example caller")[0]
    L.check("the call card carries its own headline, buttons and 30000 ms timeout",
            card["summary"].startswith("Incoming call") and card["expire"] == 30000
            and len(card["actions"]) == 1 and card["actions"][0][0] == "Decline"
            and card["actions"][0][1][1:] == ["call", "0123abcd", "decline"], card)
    L.check("without Do Not Disturb a bypass card keeps the phone's name",
            card["app"] == common.PHONE["name"], card["app"])
    L.check("a call card keeps click True without click=False", card["click"] is True, card["click"])
    box.command(["callsdemo", "noclick"])
    L.until(5, lambda: shown(box, "No click caller"))
    nc = shown(box, "No click caller")[0]
    L.check("Part.popup passes click False through to the card", nc["click"] is False, nc)

    ok, _ = box.command(["callsdemo", "old"])
    L.until(5, lambda: shown(box, "Old style"))
    old = shown(box, "Old style")[0]
    L.check("a positional popup still uses 8000 ms, its app name and click True", old["expire"] == 8000
            and old["app"] == "omarchy-action" and old["click"] is True, old)

    quiet = box.home / ".local/state/omarchy/notifications/quiet.json"
    quiet.write_text(json.dumps({"dnd": True}))
    time.sleep(0.6)
    box.command(["callsdemo", "card2"])
    L.until(5, lambda: shown(box, "Other caller"))
    other = shown(box, "Other caller")[0]
    L.check("under Do Not Disturb a bypass card carries omarchy-action",
            other["app"] == "omarchy-action", other["app"])
    quiet.write_text(json.dumps({"dnd": False}))
    time.sleep(0.6)

    box.cli("locked", "yes")
    before = len(rows(box, "notify.log"))
    box.command(["callsdemo", "card"])
    box.command(["callsdemo", "old"])
    time.sleep(0.8)
    L.check("no card is drawn while the computer is locked", len(rows(box, "notify.log")) == before,
            rows(box, "notify.log")[before:])
    time.sleep(0.5)
    dismiss_before = len([a for a in shell_calls(box) if "dismiss" in a])
    box.command(["callsdemo", "close", "call:deadbeef"])
    box.command(["callsdemo", "panel"])
    time.sleep(0.4)
    st = box.state() or {}
    L.check("close does nothing while locked", len([a for a in shell_calls(box) if "dismiss" in a]) == dismiss_before)
    L.check("show_panel returns False while locked and summons nothing",
            (st.get("calls") or {}).get("panel") is False
            and not any("summon" in a for a in shell_calls(box)), (st.get("calls"), shell_calls(box)))
    box.cli("locked", "no")

    box.command(["callsdemo", "card2"])
    L.until(5, lambda: len(shown(box, "Other caller")) >= 2)
    time.sleep(0.2)
    d0 = len([a for a in shell_calls(box) if "dismiss" in a])
    box.command(["callsdemo", "close", "call:deadbeef"])
    L.until(5, lambda: len([a for a in shell_calls(box) if "dismiss" in a]) > d0)
    n1 = len([a for a in shell_calls(box) if "dismiss" in a])
    L.check("close takes the drawn key down with one dismiss", n1 == d0 + 1, shell_calls(box))
    box.command(["callsdemo", "close", "call:99999999"])
    time.sleep(0.4)
    L.check("close on a key that does not stand does nothing",
            len([a for a in shell_calls(box) if "dismiss" in a]) == n1, shell_calls(box))

    box.command(["callsdemo", "panel"])
    L.until(5, lambda: (box.state() or {}).get("calls", {}).get("panel") is True)
    L.until(5, lambda: any(a[:3] == ["-q", "shell", "summon"] for a in shell_calls(box)))
    summons = [a for a in shell_calls(box) if a[:3] == ["-q", "shell", "summon"]]
    st = box.state() or {}
    L.check("show_panel summons once while unlocked, with the plugin id, and leaves state.show unchanged",
            len(summons) == 1 and summons[0][3:] == ["harbor-initiative.pocketside", "{}"]
            and st.get("show") is None, (summons, st.get("show")))
    app.close()
finally:
    box.close()
L.finish()
