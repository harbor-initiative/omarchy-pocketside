# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The stand-in phone's half of an alert's `k`: the first 16 hex digits of HMAC-SHA256 over the notification's key,
its time and what the alert says, with the secret the app made at its pairing. The computer cannot check it; it only
needs the same alert to give the same `k` after a restart, and another alert to give another."""
import hashlib
import hmac
import json

SECRET = bytes(range(16))              # a test value; the app makes its own at pairing and keeps it


def key_of(m, secret=SECRET):
    said = [m.get("title"), m.get("text"), m.get("ver")]
    notice = ["0", m.get("pkg"), m.get("n")]
    return hmac.new(secret, json.dumps([notice, m.get("when"), said]).encode(), hashlib.sha256).hexdigest()[:16]


def with_key(m, secret=SECRET):
    """The alert line as the app sends it: a copy of `m` with its `k`."""
    return {**m, "k": key_of(m, secret)}
