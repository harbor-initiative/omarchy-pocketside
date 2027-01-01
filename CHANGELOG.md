# Changelog

## Unreleased

- **Docs media gallery.** Added curated lightweight WebP previews for the core, setup, privacy and all 16 options
  under `docs/media/`, with `docs/media/manifest.json` (canonical inventory) and `docs/media/README.md` (gallery,
  provenance, budgets and privacy checklist), embedded in the README and docs with full video links to the static
  hosted MP4s. The previews use made-up data and synthetic state only and make no real-phone validation claim.

## 0.2.0 — published GitHub release (experimental onboarding)

2027-01-01

**The repository release `v0.2.0` (and its phone archive) is published; 0.1.1 is the previous release.** 0.2.0
remains experimental and has not completed the real-phone proof: the wizard, browser install, publisher-signed
APK, 0.1.x-to-0.2.0 migration and hosted page are untested on a real phone, and camera QR scanning is not
implemented. The signed 0.2.0 APK and metadata are hosted at `https://pocketside.porb.dev/`; `phone/download.json`
and the site's `latest.json` carry the real signed 0.2.0 values (147,766 bytes, APK SHA-256 and publisher
certificate fingerprint), pinned in `phone/publisher.sha256`.

- **Graphical onboarding wizard.** The plugin adds a Qt Quick overlay (`bar/Onboard.qml`/`OnboardCard.qml`) and
  a standalone fallback window (`desktop/OnboardWindow.qml`), opened from the bar **Set up** / **Finish setup**
  or `pocketside onboard`. It drives the existing setup steps under the same lock (welcome, connection mode,
  programs, pairing, keys/helper, phone app, permissions, connect, optional features, check) with structured
  questions, refusal sentences shown verbatim with retry/fallback/terminal remedies, Escape/cancel cleanup, and
  a locked-computer guard (refuses to open or closes on lock). It writes nothing into the plugin folder, never
  runs sudo/package installs or a terminal, keeps the on-screen pairing URI/QR/token in memory only while their
  screen is active (the **Copy link** action writes the URI to the sensitive clipboard via `wl-copy --sensitive`
  and does not clear it automatically; clipboard managers may retain it), and discards backend stderr. Terminal
  setup stays fully supported and one action away (**Use terminal
  setup** / **Open terminal setup** / `pocketside setup`); if no wizard surface can open, `pocketside onboard`
  prints the terminal setup command.
- **Built-in QR encoder.** `setup/qr.py` encodes QR codes in-process for terminal setup and the wizard; the
  optional `qrencode` program is no longer needed or used. The backend emits only the LAN pairing QR; the wizard
  renders it with the paste-able link and **Copy link** (which puts the URI on the sensitive clipboard via
  `wl-copy --sensitive` and does not clear it automatically; clipboard managers may retain it). The renderer
  validates the matrix (square, bits only, quiet zone and no RTL mirroring).
- **ADB pairing uses the six-digit code.** Both wizard and terminal setup pair ADB with the six-digit code from
  the phone's *Pair device with pairing code* page, passed to `adb pair` on standard input only. The
  computer-generated `WIFI:T:ADB;...` pairing QR, an install QR and their wizard ADB QR flows are documented
  later improvements, not implemented in 0.2.0; the six-digit SPAKE2 flow is the only ADB pairing path.
- **Android install gates and browser path.** The signed 0.2.0 APK is hosted at
  `https://pocketside.porb.dev/` for manual browser install; setup's app step still pushes an app signed on this
  computer over adb, and the wizard shows no install QR. Docs and the page explain the unavoidable Android gates:
  per-browser **Install unknown apps**, Google Play Protect warnings/scans (and Google data-sharing caveat),
  Samsung **Auto Blocker**, Android 13+ **Allow restricted settings** before notification access, and Google's
  Android Developer Verification timelines/advanced flow. Pocketside cannot bypass or pre-accept these gates,
  and a browser-installed app alone does not remove the adb/Wireless debugging requirement for the helper and
  full setup.
- **Publisher signing and migration.** New public tool `setup/publisher.py` (`key`, `release`, `verify`,
  `fingerprint`) signs the downloadable APK with an offline publisher EC P-256 key using APK Signature Scheme v2
  (verification accepts only a single v2 signer block and refuses v3 or extra signer pairs) and emits
  `releases/<version>/` (`pocketside-<version>.apk`, `publisher-cert.pem`, `publisher-cert.sha256`,
  `SHA256SUMS`, `SHA256SUMS.sig`) plus signed `latest.json` and detached `latest.json.sig`. `phone/download.json`
  carries the signed schema-1 metadata (same fields as `latest.json`: schema, signed, version, version_code, apk,
  url, bytes, sha256, signer_sha256, page_url, latest_url, certificate_url, certificate_sha256_url,
  checksums_url, checksums_signature_url); versionCode for 0.2.0 is 200 by `phone/build.sh`
  (major*10000 + minor*100 + patch). `phone/publisher.sha256` pins the publisher certificate SHA-256;
  `setup/publisher.py verify` and the phone's download metadata check against it. `publisher.py key FOLDER
  --encrypted` and `sign.py key FOLDER --encrypted` store the private key encrypted at rest, with the passphrase
  read from the file named by `POCKETSIDE_KEY_PASSPHRASE_FILE` (never argv, an environment value, logs or
  errors).
  Setup classifies the installed app's certificate as local/publisher/other and states that a 0.1.x
  per-computer-signed app cannot update in place to the publisher-signed 0.2.0 APK: uninstall the old app (app
  data and old pairing erased), install 0.2.0 and re-pair; the package ID is unchanged. A local adb-pushed app
  and the publisher-signed APK are different signers; the helper/adb pairing are separate; downgrade is refused.
  Uninstall removes the app only when signed with this computer's key, so a browser-installed publisher-signed app
  is left and named for removal by hand. No private publisher key is in the repository, CI or web host.
- **Static download page and no-log hosting.** Private hosting files provide a
  self-contained `index.html` template (inline CSS, system fonts, no JavaScript, cookies, analytics or external
  requests) showing the version/versionCode, APK link, size, SHA-256, signer certificate fingerprint,
  `sha256sum`/`openssl` verification commands, Android install gates, Developer Verification notice, migration
  note and source/privacy links; a `latest.schema.json` matching the publisher metadata; a private publish
  script with disk checks, checksum/signature/signer verification, same-filesystem staging, atomic rename in
  order (versioned directory, `latest.json`, `index.html`), backup/rollback and current+one-previous retention;
  and a Caddy site block snippet (static root `/var/www/pocketside`, security/cache/MIME headers, no `log`
  directive). The site block has no access log configured or analytics; server/TLS/system operational logs
  outside the block remain possible and are documented. The signed 0.2.0 page and release files are hosted at
  `https://pocketside.porb.dev/` (including `latest.json.sig`), and the repository release `v0.2.0` is
  published; this tree does not deploy anything.
- **Docs and tests.** `README.md`, `docs/setup.md`, `docs/privacy.md`, `docs/security.md`, `docs/limits.md`,
  `docs/uninstall.md`, `SECURITY.md` and this changelog cover the wizard, terminal fallback, publisher
  signing/migration, no-log hosting wording, Android/OEM gates and 0.2.0 untested status. Sealed tests cover the
  QR encoder, wizard protocol/command/overlay, and updated bar routing/locks; `setup/publisher.py` and
  `phone/download.json` land with the signing work package. 0.2.0 remains experimental, with several flows
  untested on a real phone.

## 0.1.1 — experimental LAN update

2026-12-31

- **Opt-in LAN transport.** `settings.json` gains `link` (`tailscale` default, `lan` opt-in); setup asks once
  ("Enter for Tailscale, or type `lan` for this local network"), and `pocketside set link` changes it live. In
  LAN mode the service listens only on this computer's first explicit RFC1918/link-local IPv4 address (never the
  wildcard, loopback, Tailscale/CGNAT, public or virtual interface; the virtual-interface exclusion list now also
  covers LXD/LXC/Incus, Flannel, Calico, Kubernetes, VMware/VirtualBox and similar interfaces), follows address
  changes, and does not call Tailscale. TLS 1.3, pinned certificates, framing, tickets and limits are unchanged.
  Tailscale on both remains required for the default transport and for the `internet` option.
- **LAN QR pairing.** Setup prints a one-time `pocketside://pair?...` link and, if `qrencode` is installed, a
  terminal QR. The app validates the strict v1 URI (`v`, opaque 16-hex `id`, computer certificate SHA-256 `fp`,
  1–4 ordered IPv4:port `ep` restricted to RFC1918 and link-local addresses, 128-bit `token`, Unix `exp`),
  verifies the computer certificate by fingerprint over TLS 1.3, and enrolls with `PAIR <token> <base64 DER phone
  cert>` on a separate pairing TLS context. The host pins the accepted phone certificate atomically as `app.crt`
  before `OK` (no `pair-phone.crt` state file), stores only the token hash in 600 `pair.json` (600 s expiry;
  active only in LAN mode, stale/expired records cleaned; Tailscale never uses the pairing context), enforces
  single use and one-phone replacement confirmation, and logs pairing refusals as rate-limited fixed forms with
  at most 8 enrollment connections per source address per record. Replacement revokes the old app/bridge pins
  and live sessions; setup refreshes `bridge.crt` from the new phone and waits for a fresh app connection. The
  phone app's **Connect to your computer** screen accepts a `pocketside://pair` deep link or pasted link but only
  fills the screen: the person must explicitly tap **Pair** before any socket or token is sent (no
  auto-enrollment from the VIEW intent). It shows the local-network permission state and asks before replacing a
  different computer. During pairing the phone tries endpoints in order but never retries the token to a later
  endpoint after PAIR bytes are sent. Loopback, public, CGNAT, multicast, broadcast and unspecified endpoints are
  rejected in production (loopback only in sealed tests).
- **Android 17 local-network permission.** The app declares and requests `ACCESS_LOCAL_NETWORK` (Nearby devices)
  before LAN sockets/pairing, with the permission classification including RFC1918 and link-local
  addresses; setup grants/checks it in LAN mode and names the taps if refused. The pairing screen shows the
  permission state; after pairing, revoking it stops the app's LAN dials and the app retries when granted again,
  with no separate permission report elsewhere. No mDNS/NSD discovery or background foreground service is added
  for the LAN link.
- **LAN firewall part.** New `sudo pocketside system link` (terminal required, `link=lan` and valid port) adds one
  interface- and port-scoped UFW rule with comment `pocketside:link`; its interface is derived from the same
  first LAN address the service binds, with the extended virtual-interface exclusions. It records
  `/etc/pocketside/link-rule` (600, root) before adding the rule and rolls back a newly written marker/record if
  adding the rule fails; `--undo` removes only the exact rule and marker. Setup never runs sudo or changes the
  firewall. Uninstall names `sudo pocketside system link --undo` while the root marker is recorded.
- **Docs, tests and real-phone validation.** Sealed tests cover LAN address policy/rebinding, QR payload/host
  enrollment, settings, setup flow, firewall part, and phone pairing/UI/permission; public docs updated for both
  transports, pairing, privacy/token lifecycle, limits and uninstall. The product QR pairing flow and the Android
  17 local-network permission flow were validated on a real phone. Still untested on a real phone: a full
  setup/bridge run over LAN and long background use. Limits: there is no mDNS/NSD discovery for the link and no
  camera QR scanner in the app (the link is opened by the phone's camera/QR app or pasted).

## 0.1.0 — experimental first release

The first public release of Pocketside, and the first release contains everything at once (the core and all
options). It is experimental: only ever run on one Android phone with Android 17 and one Omarchy computer;
other phones, Android 14-16 on a real phone, Omarchy 4.5, other languages and several options are untested.
Protocol 1.

**Status of this tree:** the core and all sixteen options are implemented and covered by the sealed tests; several
options are untested on a real device. `phone/release.json` names
the published phone archive `pocketside-phone-0.1.0.zip` in the `v0.1.0` release; setup/update download it over
HTTPS and check its size, SHA-256 and `SHA256SUMS`. `pocketside setup --build` builds it locally (JDK and
Android SDK needed).

### Core

- Omarchy bar plugin (`harbor-initiative.pocketside`) with a panel, phone window (scrcpy 5.0.1), sound, touch,
  keyboard input and window rules/shortcuts installed by setup.
- Link over Tailscale only: TLS 1.3 with pinned certificates made on the two devices, the phone dials the
  computer, port 47561; own adb server on 5041 with its own key.
- Alerts from the phone app (pop-ups, clear, pause, silence; no alert text while the computer is locked); replies,
  login codes, clipboard, photos, saving shared files, opening shared links, shortcuts and the dock icon are
  **off** by default.
- File and photo transfer both ways, shared text/links with a click ("Copy"/"Open") when the auto switches are
  off, held files bounded to 20 files / 1 GB for 10 minutes.
- `pocketside` commands: `status`, `check`, `report`, `log`, `setup`, `update`, `uninstall`, `option`, `set`,
  `send`, `screen`, `sound`, `alerts`, `alert`, `photos`, `photo`, `page`, `ask`, `share`, `reconnect`, `start`.
- `pocketside report` prints only sanitised versions, counts and fixed-form log lines; never sent.
- `codes` off by default: switching it on/off grants or revokes the phone app's `RECEIVE_SENSITIVE_NOTIFICATIONS`
  right at runtime through `pocketside setup rights --auto` on Android 15+; on Android 14 and lower the app still
  sends notification text and the service drops code-like text on arrival.

### Setup, update and removal

- Guided `pocketside setup` with package checks (install nothing itself; one `omarchy pkg add ...` command),
  pairing with the phone's six-digit code (the address, serial and model announced on the local network are shown
  for you to check before the digits; the code is SPAKE2-checked; pair only on a trusted network), Tailscale
  check, the "What may it do?" choices (all off), the app question with its rights, local app signing, service
  unit, installed copy under XDG data, desktop entry/icon, window rules and check. Re-runnable and safe to stop
  with Ctrl+C.
- Leave the alerts app out (`n`), add it later with `pocketside setup app`; options that need it stay off until
  then.
- `pocketside update` updates the installed copy, helper and app and restarts shell/service; `omarchy plugin
  update` only changes the plugin folder, so the bar/service notice says "Finish the update". `pocketside
  update` uses the released phone part named in `phone/release.json`; `pocketside setup --build` makes a local
  build instead.
- `pocketside uninstall` walks the recorded list backwards on the computer and phone, removes keys, settings,
  app, rights, pairing, the local model copy's pinned files, option memories and runtime files, and Pocketside's
  phone folder by closed lists (model payloads and internet scripts/key/log; unknown files/subfolders named),
  names what is left and finishes with the exact `omarchy plugin remove` command. `omarchy plugin remove` alone
  runs no hook, so uninstall comes first. If the plugin folder is deleted while the service runs, the service
  drops the link, shows "The plugin folder is gone; run pocketside uninstall to finish." and deletes nothing.
- Optional `pocketside setup calls` and `setup internet` steps prepare BlueZ/BT and hotspot details; root system
  files are installed only by `sudo pocketside system calls` / `sudo pocketside system internet`
  (`system internet` needs a terminal for the one-time beacon secret) and taken back with `NAME --undo`; uninstall
  refuses while root files are recorded. `pocketside model get` only checks the local 12 pinned files and
  downloads nothing; `model put` copies the 10 payload files plus `NOTICE.txt` and `model.sums`; `model remove`
  takes the closed list off the phone.

### Options (all off by default)

- `lock` (PIN card, Android 16+; PIN page only while `locked && secure`, one try, never kept), `apps`
  (app windows, Android 16+; own strict check before every window), `camera` (phone as camera, built locally in a
  bubblewrap box, VA-API required, ends when unused for 2 min or after 2 h), `kit` (testing kit: app installs
  after a card showing label/package/signer/test build, logs, dark mode/text, local web pages with the door
  warning and lock/75 s rules), `paper` (photos to searchable PDF in Documents/Scans), `music` (MPRIS plus bar
  `Line`), `quiet` (lease cut to 120 s on lock/sleep/stop), `ring` (bar tile/row gated while locked; command works
  locked), `dial`, `battery` (HMAC Wi-Fi marks), `folio`.
- `add` (quick add to Samsung One UI's Clock/Reminder/Calendar/Notes apps, Android 16+; other makers' stock apps
  are not supported; closed list of doings, Undo 60 s for timer/alarm/reminder, no undo or handle for
  events/notes, words in memory only), `search`
  (Samsung One UI's Gallery photo search, Android 16+; other makers' Gallery apps are not supported; field in
  `Line`, button in `PhotosHead`, word in memory only,
  list/previews cleared after 10 min/lock/stop), `judge` ("What needs me?" with a user-fetched model pinned in
  `phone/model.json` as 12 entries incl `LICENSE` and `Apache-2.0.txt`; marks are guesses in memory only, no
  action on alerts, unreadable phone memory logs fixed `memory unknown` and returns optional `memory:"unknown"`),
  `calls` (caller name/decline/hang up via Bluetooth hands-free and PipeWire Telephony; no answer-here or call
  sound; device-scoped WirePlumber rule and boot block/unit via `sudo pocketside system calls`; guard socket
  with 90 s locked lease; switching off leaves the phone blocked until on or undo), `internet` (phone
  hotspot/Bluetooth/beacon with NetworkManager and per-interface DHCP/DNS firewall rules; own adb 5041 arming,
  new key per arm, double SHA-256 helper proof, generic tethering first/fixed SDK 37, beacon SSID/key printed
  once in a terminal; system files via `sudo pocketside system internet`). `quiet` cards use the core 8 s popup
  default; lock PIN page only while `locked && secure`; kit states the door warning.

### Tests, licence and docs

- Sealed test suite (`tests/run`, `--quick`) and GitHub workflow running only the quick sealed tests on push/PR
  with `permissions: contents: read` and no secrets.
- Licence MITNC-1.1 (source-available, not OSI open source; <https://github.com/the-shop/mitnc>), publisher
  HARBOR Initiative. Third-party notices in `THIRD-PARTY.md`.
- Documentation: README, setup, privacy, security, limits, uninstall, protocol and options.
