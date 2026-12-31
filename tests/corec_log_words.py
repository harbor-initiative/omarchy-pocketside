# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""option_note takes the option names, events and closed code words (none among them), and refuses
`option call` and planted words; common.FORMS and report.LOG_FORMS stay equal on the form."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import common  # noqa: E402
import report  # noqa: E402

EXPECTED = {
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
L.check("the option_note form is option <option>: <event> <code>",
        common.FORMS["option_note"] == "option {}: {} {}", common.FORMS.get("option_note"))
for name, events in EXPECTED.items():
    L.check(f"report.NOTES has the option {name}", report.NOTES.get(name) == {e: c for e, c in events.items()},
            report.NOTES.get(name))
    for event, codes in events.items():
        words = codes.split("|")
        good = [f"option {name}: {event} {code}" for code in (*words, "none")]
        L.check(f"option_note {name}/{event}: every listed word and none is kept",
                all(report.keep_log([f"2026-12-30 10:00:00 {line}"]) == [f"2026-12-30 10:00:00 {line}"]
                    for line in good), good)
        for line in (f"option {name}: {event} ExampleName", f"option {name}: {event} 12345",
                     f"option {name}: other {words[0]}"):
            L.check(f"option_note {name}/{event}: a planted word or number is refused",
                    report.keep_log([f"2026-12-30 10:00:00 {line}"]) == [], line)

L.check("option calls: call ring is accepted",
        report.keep_log(["2026-12-30 10:00:00 option calls: call ring"])
        == ["2026-12-30 10:00:00 option calls: call ring"])
for line in ("option call: call ring", "option call: ring none", "option calls: ring call",
             "option internet: hotspot ok", "option add: order 1"):
    L.check(f"a wrong option name or word is refused: {line}",
            report.keep_log([f"2026-12-30 10:00:00 {line}"]) == [], line)
sent = common.FORMS["option_note"].format("search", "find", "bad_word")
L.check("the form common.FORMS writes is kept by the report's LOG_FORMS",
        report.keep_log([f"2026-12-30 10:00:00 {sent}"]) == [f"2026-12-30 10:00:00 {sent}"], sent)
L.finish()
