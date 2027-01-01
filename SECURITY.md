# Security policy

## Reporting a vulnerability

Please report security issues privately through **GitHub's private vulnerability reporting** on
`harbor-initiative/omarchy-pocketside` (the **Security** tab → **Report a vulnerability**). Do not open a public
issue for an unfixed vulnerability and do not include personal data, alert text, keys or addresses in a report;
`pocketside report` prints a sanitised summary you can include.

No personal e-mail address is published. We ask that you give us a reasonable time to fix and release before
public disclosure. There is no bug bounty. No response time is promised.

## Supported versions

Only the latest published release receives fixes. The current published release, **0.1.1**, is **experimental**:
it has been tested on one Android phone with Android 17 and one Omarchy computer. Other phones, Android 14-16 on a
real phone, Omarchy 4.5, other languages and many options are untested; see [docs/limits.md](docs/limits.md).

**0.2.0 onboarding is unreleased in this tree** (graphical wizard, ADB pairing QR, browser install,
publisher-signed APK and the static page at `https://pocketside.porb.dev/`). It is experimental, not published
until the real-phone proof, privacy/security review and clean gates are complete, and has not yet been validated
on a real phone.

## Scope

**In scope:**

- this project's source code, bar/panel QML, service, helper and phone app;
- the unreleased 0.2.0 onboarding wizard (overlay/standalone window, `pocketside onboard`, JSON protocol and QR
  encoder/rendering), ADB pairing QR flow, and setup refusal/migration handling;
- its installer (`setup`), updater (`update`), uninstaller (`uninstall`), root installer (`pocketside system`)
  and publisher release tool (`setup/publisher.py`, `phone/download.json`, `latest.json` schema);
- the network listener in both Tailscale and LAN transports, adb pairing and LAN QR/link enrollment, keys,
  tokens and certificate handling, and the optional `system link` UFW rule;
- Android 17's local-network permission handling in the app and setup;
- the published publisher-signed APK, checksums, detached signature, signer certificate fingerprint, release
  metadata and the static download page's content/Caddy site-block configuration (hosting files are outside the
  public repository; the publisher private key is offline and not in this repository, CI or the web host).
  A mismatch between the served APK, `SHA256SUMS`, `SHA256SUMS.sig`, `publisher-cert.pem` or the signer
  fingerprint in `latest.json` is in scope;
- default settings (all options and risky switches off, Tailscale transport default) and the documented threat
  model.

**Out of scope:**

- rooted or modified phones; Android, vendor or firmware bugs;
- Tailscale, scrcpy, NetworkManager, UFW, BlueZ, WirePlumber, Firefox/Chrome/Folio, QR scanners, routers/access
  points and other third-party software; local-network conditions such as AP/client isolation or guest VLANs;
- Google Play Protect, Samsung Auto Blocker, Android's unknown-source and restricted-settings screens, Android
  Developer Verification and other Android/OEM installer gates; the offline publisher key's custody and backups
  outside the published public certificate and signed artifacts;
- physical access to an unlocked computer or phone, or a user who runs their own shell on the phone;
- other apps on the phone and third-party notification content;
- a program running as the same user on the computer (accepted in the threat model: it can use every Pocketside
  command and read runtime state — see [docs/security.md](docs/security.md)).

## More

The threat model, what is kept out and what is not, and the limits of each option are in
[docs/security.md](docs/security.md), [docs/privacy.md](docs/privacy.md) and [docs/limits.md](docs/limits.md).
The publisher certificate fingerprint and release checksums are published in `phone/download.json` and at
`https://pocketside.porb.dev/latest.json` once a release is signed (they are `"signed": false` placeholders until
then); report any mismatch privately rather than opening a public issue.
