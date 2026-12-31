#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Tailscale on the phone, three cases and three sentences: not installed (a question, then the sentence that it is still
missing), off (the sentence; nothing turns it on from this computer), and on the phone with another account (the
connection step's sentence). The package is found with the phone's package manager."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _setup_cases as X  # noqa: E402
import _stand as S  # noqa: E402

NOT_INSTALLED = ("Tailscale isn't on your phone. Install it from the Play Store, sign in with the same account as on "
                 "this computer, then press Enter:")
STILL_MISSING = "Tailscale isn't on your phone yet. Install it from the Play Store"
CHECKING = "Checking that Tailscale is on your phone."
OFF = "Tailscale is off on your phone. Open the Tailscale app on the phone and turn it on, then run setup again."
OTHER_ACCOUNT = "Check that both are on Tailscale with the same account"

C = X.Cases()
box = C.box

C.start()
C.ready("tailscale")
box.phone_set(tailscale_app=False)
code, text = C.run("tailscale", "\n")
S.check("not installed: the question is asked after the check",
        NOT_INSTALLED in text and CHECKING in text, text.strip()[-300:])
S.check("not installed and still missing after Enter: the sentence says so, and the run fails",
        STILL_MISSING in text and code != 0, (code, text.strip()[-200:]))

C.start()
C.ready("tailscale")
box.phone_set(tailscale_on=False)
code, text = C.run("tailscale", "")
S.check("off: the sentence says to turn it on on the phone, and the run fails",
        OFF in text and code != 0, text.strip()[-300:])
S.check("off: no broadcast turns it on from this computer",
        not any("CONNECT_VPN" in " ".join(c["argv"]) for c in box.calls()) and box.phone_state().get("tailscale_on") is False,
        [c["argv"] for c in box.calls()][-3:])

C.start()
C.ready("connected")
box.phone_set(other_tailnet=True)
code, text = C.run("connected", "")
S.check("another account: the connection step says to check the same account, and the run fails",
        OTHER_ACCOUNT in text and code != 0, (code, text.strip()[-300:]))

box.cleanup()
S.finish()
