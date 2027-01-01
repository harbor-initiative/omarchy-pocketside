# Security policy

## Reporting a vulnerability

Please report security issues privately through **GitHub's private vulnerability reporting** on
`harbor-initiative/omarchy-pocketside` (the **Security** tab → **Report a vulnerability**). Do not open a public
issue for an unfixed vulnerability and do not include personal data, alert text, keys or addresses in a report;
`pocketside report` prints a sanitised summary you can include.

No personal e-mail address is published. We ask that you give us a reasonable time to fix and release before
public disclosure. There is no bug bounty. No response time is promised.

## Supported versions

Only the latest published release receives fixes. The current published release, **0.2.0**, is **experimental**:
it has only ever been tested on one Android phone with Android 17 and one Omarchy computer. Other phones,
Android 14-16 on a real phone, Omarchy 4.5, other languages and many options are untested; see
[docs/limits.md](docs/limits.md).

**0.2.0 onboarding is published as the GitHub release `v0.2.0`** (graphical wizard, browser install,
publisher-signed APK and the static page at `https://pocketside.porb.dev/`). The signed 0.2.0 APK and metadata
are hosted there. 0.2.0 has not completed the real-phone proof: its wizard, browser install, publisher-signed
APK, migration and hosted page remain unverified on a real phone (the earlier 0.1.1 LAN QR pairing and Android 17
local-network permission flows were validated on a real phone). ADB pairing uses the six-digit code;
computer-generated ADB pairing QR (`WIFI:T:ADB`), install QR and wizard ADB QR flows are not implemented in
0.2.0. 0.1.1 is the previous release.

## Scope

**In scope:**

- this project's source code, bar/panel QML, service, helper and phone app;
- the 0.2.0 onboarding wizard (overlay/standalone window, `pocketside onboard`, JSON protocol, LAN pairing QR
  rendering and copy-to-clipboard behavior), six-digit adb pairing, and setup refusal/migration handling;
- its installer (`setup`), updater (`update`), uninstaller (`uninstall`), root installer (`pocketside system`)
  and publisher release tool (`setup/publisher.py`, `phone/download.json`, `latest.json` schema);
- the network listener in both Tailscale and LAN transports, adb pairing and LAN QR/link enrollment, keys,
  tokens and certificate handling, and the optional `system link` UFW rule;
- Android 17's local-network permission handling in the app and setup;
- the hosted publisher-signed APK, checksums, detached signatures (`SHA256SUMS.sig`, `latest.json.sig`), signer
  certificate fingerprint, release metadata, the pinned `phone/publisher.sha256` trust anchor, and the static
  download page's content/Caddy site-block configuration (hosting files are outside the public repository; the
  publisher private key is offline, optionally encrypted at rest, and not in this repository, CI or the web
  host). A mismatch between the served APK, `SHA256SUMS`, `SHA256SUMS.sig`, `publisher-cert.pem`,
  `latest.json`, `latest.json.sig` or the signer fingerprint in `latest.json`/`phone/download.json`/pinned
  `phone/publisher.sha256` is in scope;
- default settings (all options and risky switches off, Tailscale transport default) and the documented threat
  model.

**Out of scope:**

- rooted or modified phones; Android, vendor or firmware bugs;
- Tailscale, scrcpy, NetworkManager, UFW, BlueZ, WirePlumber, Firefox/Chrome/Folio, QR scanners, routers/access
  points and other third-party software; local-network conditions such as AP/client isolation or guest VLANs;
- Google Play Protect, Samsung Auto Blocker, Android's unknown-source and restricted-settings screens, Android
  Developer Verification and other Android/OEM installer gates; the offline publisher key's custody, encryption
  passphrase file and backups outside the published public certificate and signed artifacts;
- physical access to an unlocked computer or phone, or a user who runs their own shell on the phone;
- other apps on the phone and third-party notification content;
- a program running as the same user on the computer (accepted in the threat model: it can use every Pocketside
  command and read runtime state — see [docs/security.md](docs/security.md)).

## More

The threat model, what is kept out and what is not, and the limits of each option are in
[docs/security.md](docs/security.md), [docs/privacy.md](docs/privacy.md) and [docs/limits.md](docs/limits.md).
The publisher certificate fingerprint is pinned in `phone/publisher.sha256` and published in the signed
`phone/download.json`, `https://pocketside.porb.dev/latest.json` and the download page (release checksums and
detached signatures alongside); the 0.2.0 values are signed and live, and 0.2.0 is the latest published release.
Report any mismatch privately rather than opening a public issue.
