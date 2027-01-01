# Security

This is a short threat model and a statement of what Pocketside keeps out and what it does not. It describes the
design as released; the limits page lists what is untested. All sixteen options are implemented; the paragraphs
below give the security answer of each one.

## Trust model in one paragraph

Pocketside connects one computer and one phone over a chosen link transport: the default Tailscale tailnet, or
the opt-in LAN transport on the same local network. The phone dials the computer; the computer listens only on one
explicit address of the chosen transport (its own tailnet address, or its first usable local-network IPv4
address). Both sides pin each other's self-signed certificate. LAN QR pairing adds a separate, short-lived,
single-use enrollment token on the same port. On the phone, the helper runs with Android's developer (adb shell)
rights: **shell access on the phone is full trust of the phone side.** On the computer, **any program running as
your user is equivalent to you**: it can run every `pocketside` command and read the runtime state, keys and
settings. That is accepted, not hidden; what it means for each option is below. A locked computer hides alert
titles/text, suppresses service pop-ups, and gates the bar: no panel or menu opens and tiles/rows do nothing
except closing the phone's window; option windows are hidden and commands that would open or show something are
refused. The `ring` command (`pocketside ring on|off`) still works while locked, but its bar tile and menu row do
not. If the plugin folder named by `placed.json` is deleted while the service runs, the service cuts the link to
the phone, shows "The plugin folder is gone; run pocketside uninstall to finish." as its one need, logs one fixed
line, and deletes nothing (keys, record and files stay; the phone cannot link again until uninstall or the folder
is restored). The 0.2.0 onboarding wizard is a second front end over the same setup code: it runs
under the same setup lock, writes nothing into the plugin folder, refuses to open or stays closed while the
computer is locked, and never starts sudo, package installation or a terminal of its own. The 0.2.0 browser APK
is authenticated by an offline publisher key (optionally encrypted at rest) separate from every TLS/pairing key,
and the hosted download page is a static page with no access log configured (details below).

## Network listener and link

- **Transport choice:** `settings.json` `link` is `tailscale` by default or `lan` when chosen explicitly. The
  service reads it live and rebinds; it is never switched automatically.
- **Tailscale address:** in the default transport the listener binds only this computer's own tailnet address,
  read from `tailscale status --json`, which must lie in `100.64.0.0/10`; no setting changes that. If Tailscale is
  off or the address is not on the tailnet, the service does not listen. Another tailnet address after a restart
  is written to the phone by setup's link step.
- **LAN address:** in the LAN transport the service asks the kernel (`ip -4 -o addr show scope global`) for this
  computer's IPv4 addresses and keeps only RFC1918 (`10/8`, `172.16/12`, `192.168/16`) and link-local
  (`169.254/16`) addresses on non-virtual interfaces (loopback, Tailscale, WireGuard, Docker/bridge/veth/tun/tap,
  podman, CNI, ZeroTier, LXD/LXC/Incus, Flannel, Calico, Kubernetes, VMware/VirtualBox host interfaces etc. are
  excluded). It binds only the first usable address, preferring the default-route interface, and never binds
  `0.0.0.0` or `::`; it does not call Tailscale in LAN mode. If the address changes or
  disappears the old socket is closed and the service rebinds (or waits with the `lan_off_here` reason when there
  is none). No listener is left on a removed address, and the address is not written to the log or state.
- **Encryption:** TLS 1.3, both sides with a pinned certificate made on the device; the phone dials in. A wrong
  certificate is refused and gives a warning at most once an hour. There is no unauthenticated command channel.
- **Limits:** unproven connections are limited (8 per address, 32 in all); a line is at most 64 KB; data streams
  need a one-time ticket that expires after 15 s; fields are checked and a bridge refuses unknown fields. The
  default port is 47561 (`settings.json`; edit by hand then run `pocketside setup`). These limits and the pinned
  TLS listener are shared by both transports; LAN does not add a weaker path.
- **Firewall:** in the Tailscale transport Pocketside adds no rule. In the LAN transport a default UFW input policy
  otherwise drops the port; the rule is added only when the user runs `sudo pocketside system link` in a terminal,
  with `link` set to `lan` and a valid port. The rule's interface is derived from the same first LAN address the
  service binds (not a separately sorted list), and the extended virtual-interface exclusions apply. It records
  `/etc/pocketside/link-rule` (root 600) as a `root` item in `placed.json` before adding exactly one interface-
  and port-scoped rule (`ufw allow in on LAN-INTERFACE proto tcp to any port PORT comment pocketside:link`); a
  newly written marker and record are rolled back if adding the rule fails. It never adds a global port rule,
  never a rule on Tailscale's interface, and setup itself never runs sudo or changes the firewall. `--undo`
  removes only rules of that exact shape and comment (never another `pocketside-*` rule, a person's rule or a
  Tailscale rule) and the marker; if UFW refuses it leaves the marker and record and says so. Only the optional
  `internet` option additionally adds per-interface DHCP/DNS rules for its own NetworkManager connections (never
  a global port, never 47561, never Tailscale's interface).

## Pairing and keys

- **adb pairing (both transports):** pairing for installing the helper and starting it uses the six-digit code
  shown on the phone's *Pair device with pairing code* page, over the local network. Setup shows the address,
  serial and model or name that the phone announces over the local network, as `The network lists a phone at
  ADDRESS: serial SERIAL, model MODEL.` (or without the model), and asks you to check it is your phone before you
  type the code. The six-digit code from the phone's screen is the out-of-band check (`adb` pairing is SPAKE2);
  the announced identity is not cryptographically verified. These mDNS announcements are unauthenticated: a device
  on the same LAN can announce the same services. Checking the shown address/serial/model against your phone and
  comparing the six-digit code on a trusted network are the mitigations. Setup hands the code to `adb pair` on
  standard input and reads the serial from the phone it connected to, comparing it with the announced serial;
  later connections go only to that serial, which is announced on the local network and checked against the
  phone's answer but is not a pinned identity. Pair only on a network you trust: a paired computer has full
  control of the phone while Wireless debugging is on.
- **LAN QR enrollment (LAN transport only):** setup shows a `pocketside://pair?v=1&id=...&fp=...&ep=...&token=...
  &exp=...` link and draws a QR code in-process (no `qrencode` program is needed); in the 0.2.0 wizard
  the same URI is rendered as a QR in the overlay/standalone window with the paste-able link beside it. Every
  endpoint must be RFC1918
  (`10/8`, `172.16/12`, `192.168/16`) or link-local (`169.254/16`); loopback, public, CGNAT, multicast, broadcast
  and unspecified endpoints are rejected in production (loopback only in sealed tests). Opening the deep link
  only fills the **Connect to your computer** screen and asks for an explicit **Pair** tap; pasting the link
  also needs that tap before any socket or token is sent (no auto-enrollment from the VIEW intent). The host
  certificate's exact DER SHA-256 fingerprint is in `fp`; the phone verifies it during TLS 1.3 before sending
  anything, so there is no trust-on-first-use and no plaintext fallback. Once PAIR bytes are sent, the phone does
  not retry that token to a later endpoint. The 128-bit token (`token`, 32 hex) is single-use, stored on the
  host only as a SHA-256 hash in `~/.config/pocketside/link/pair.json` (600) with its expiry and a replace flag,
  and removed on success or timeout. `pair.json` is active only in LAN mode; stale, expired or malformed records
  are cleaned, and Tailscale mode never uses the pairing context. While an active pairing record exists, the
  listener uses a separate TLS 1.3 pairing context: the host presents its certificate, requests no client
  certificate, has no session tickets, and serves only the bounded enrollment line `PAIR <token> <base64 DER
  phone cert>` (4096-byte line, 15 s limit). It replies with fixed `OK <16-hex host id>` or `ERR
  protocol|token|pair`; wrong/expired/replayed tokens and bad lines are refused and logged as rate-limited fixed
  forms without the token, address or certificate, and each source address has at most 8 enrollment connections
  for one pairing record. The host pins the accepted phone certificate atomically as `app.crt` (600) before
  replying `OK`; setup records that existing `app.crt`, and no `pair-phone.crt` state file is written (a legacy
  one is removed). A successful enrollment removes `pair.json`; normal pinned app/bridge JSON is never served on
  the pairing context, and replay after the record is removed fails the normal pinned-certificate check. An
  existing `app.crt` requires an explicit replace confirmation on the computer, and the phone asks before
  forgetting a different computer's pairing. Cancelling either question changes nothing. The on-screen
  QR/link/token stay in memory only while their screen is active and are cleared on close, cancel, expiry or
  timeout; **Copy link** instead puts the URI (including the token) on the Wayland clipboard with
  `wl-copy --sensitive`, and Pocketside does not clear the clipboard automatically, so it stays until replaced or
  cleared by you or a clipboard manager, which may retain it (the token is still single-use and expires after
  10 minutes); the pairing record is removed on success, failure, timeout and cancellation. The
  `pocketside://pair` custom scheme is not
  ownership-verified by Android: another installed app can register the same scheme. The explicit **Pair** tap
  before any socket/token is sent, the exact computer certificate pin verified over TLS 1.3, the single-use
  short-lived token and the phone-side replace confirmation limit that risk; a verified HTTPS App Link
  (`assetlinks.json` on `pocketside.porb.dev` with the pairing payload in the fragment) and an in-app scanner are
  documented as later improvements if a proof or security review finds a realistic interception risk. The wizard
  and terminal setup share the same LAN-only pairing context and the same Tailscale path; the wizard adds no
  weaker pairing path.
- **ADB pairing QR (not in 0.2.0):** ADB pairing uses the six-digit code shown on the phone's *Pair device with
  pairing code* page, passed to `adb pair` on standard input only; both wizard and terminal setup use this flow.
  A computer-generated `WIFI:T:ADB;...` QR pairing flow, an install QR, and their wizard flows are documented
  later improvements and are not implemented in 0.2.0. No insecure shortcut is taken; the six-digit SPAKE2 code
  is the only ADB pairing path.
- **One phone; replacement and revocation:** the host accepts only the pinned `bridge.crt` and `app.crt`
  certificates. Replacing a phone through setup's confirmation (or the phone's replace confirmation) replaces the
  pins and revokes the old app and bridge pins and closes the old phone's live sessions; setup refreshes
  `bridge.crt` from the new phone and waits for a fresh app connection. Uninstall removes the recorded pins
  (`app.crt`, `bridge.crt`) and keys. There is no separate revoke command; a removed/replaced pin no longer
  authenticates. The obsolete token cannot be replayed after use. The phone stores no token, link, endpoint or
  fingerprint in logs; its prefs hold the pinned computer certificate, host id, first host/port, the ordered
  endpoint list and the alert secret, and a new computer gets a new secret.
- **Android 17 local-network permission:** the phone app checks `ACCESS_LOCAL_NETWORK` before opening a LAN
  socket to an RFC1918 or link-local (`169.254/16`) address on Android 17+; the pairing screen shows the
  permission state, asks for it with a one-sentence reason and opens app settings on denial. A refused permission
  opens no socket and pairs nothing. Setup grants the permission over adb in LAN mode and `pocketside check`
  reports it. Revoking it in Android after pairing stops the app's LAN dials; the app retries when the permission
  is granted again. This gate is in the app; the adb-shell helper's own LAN dial is not gated by the app
  permission in code; the app's Android 17 local-network permission flow was validated on a real phone, while the
  helper's LAN dial was not exercised by a full setup/bridge run.
- **Key files and adb isolation:** the computer keeps `computer.key`/`computer.crt`, signing key, adb key, `host.id`,
  `pair.json` (only active in LAN mode) and `app.crt` under `~/.config/pocketside/` with mode 600 (directories
  private). No `pair-phone.crt` state file is written; a legacy one is removed.
  The service loads the link key without re-checking its mode, so keep it 600 yourself if you copy or restore it.
- Pocketside uses its own adb server on port 5041, its own HOME/key folder (`~/.config/pocketside/adb/`) and never
  starts, stops or uses your own adb server on 5037. It stops its own server at the end of each step and on
  uninstall.
- Setup creates the computer TLS key, signing key and adb key at mode 600 under `~/.config/pocketside/` and sets
  an existing link key and adb key to 600 when it uses them; the signing tool refuses a signing key readable by
  others. The service loads the link key without re-checking its mode, so keep it 600 yourself if you copy or
  restore it. The app's key is in Android Keystore and not exportable. The phone makes the helper's key; its
  certificate is pinned here. The computer pins the phone certificates exactly.
- `forget` on the phone wipes the app's key, address, queue and alert numbers. Uninstall takes this computer off
  the phone's list of paired devices only when exactly one entry matches; otherwise it names the entry to remove
  by hand. Uninstall deletes this computer's adb key only after the phone has forgotten it.

## Publisher signing, download page and wizard (0.2.0)

- **Two keys, two jobs.** The publisher key signs the browser-downloadable APK package only (APK Signature Scheme
  v2, EC P-256; verification accepts only a single v2 signer block and refuses v3 or extra signer pairs). It is
  separate from each device's TLS/pairing certificate and from the per-computer key setup uses for an adb-pushed
  app. The publisher private key is generated and kept offline on an owner-controlled machine and may be encrypted
  at rest (`--encrypted`; the passphrase is read from the file named by `POCKETSIDE_KEY_PASSPHRASE_FILE`, never
  from argv, an environment value, logs or error text), with two encrypted backups in separate locations; it is
  never in the public repository, CI, this server's web root or the runtime state. Only public artifacts are
  published: the signed APK, `SHA256SUMS`, detached `SHA256SUMS.sig`, `publisher-cert.pem`,
  `publisher-cert.sha256`, `latest.json` and detached `latest.json.sig` with version, versionCode, APK
  filename/size/SHA-256 and the signer certificate SHA-256 fingerprint. The public repository pins the publisher
  certificate fingerprint in `phone/publisher.sha256`; the site metadata links only `https://pocketside.porb.dev/`
  addresses; the public repository's `phone/download.json` carries the same signed schema-1 fields and must match
  that pinned fingerprint; `setup/publisher.py verify` checks the whole site tree, the signatures and the pin,
  and the page prints `sha256sum`/`openssl` verification commands. The signed 0.2.0 APK and metadata are hosted at
  `https://pocketside.porb.dev/`; the GitHub release `v0.2.0` is published. Losing the
  publisher key means every installed 0.2.0 app must be uninstalled and reinstalled under a new key: Android v2
  has no proof-of-rotation lineage, and the documented rotation plan is a future publisher key change requiring
  one reinstall. A downgrade/older-version APK is refused by Android.
- **Migration from 0.1.x.** Android updates an app only when package ID, signing certificate and versionCode
  allow it; unrelated per-computer keys cannot be rotated into one publisher key. Setup compares the installed
  app's certificate with this computer's key and the pinned publisher fingerprint (`phone/publisher.sha256`, also
  carried in signed `phone/download.json`) and, on a mismatch, states
  that the 0.2.0 publisher-signed APK cannot update in place: the old app must be uninstalled on the phone (which
  erases its data and old pairing) and the 0.2.0 APK installed, then the phone is re-paired. The helper in
  `/data/local/tmp/pocketside/` and adb pairing are separate and remain until setup or uninstall removes them. The
  package ID never changes, so no second app is created. The computer replaces the stale `app.crt` pin only
  through the existing normal replace-confirmation path, revoking the old pin and live sessions. The same
  one-time uninstall/reinstall applies when switching between a locally signed adb-pushed app and the
  publisher-signed APK. `pocketside uninstall` removes the app only when it is signed with this computer's key,
  so a browser-installed publisher-signed app is left and named for removal by hand on the phone; no new
  computer-side files are added by signing or the wizard, and no private key is ever on the host.
- **Static download page and no-log hosting.** `https://pocketside.porb.dev/` is a self-contained `index.html`
  with inline CSS, system fonts, no JavaScript, no cookies, no analytics, no third-party fonts or subresources,
  and no outbound request when rendered. The Caddy site block uses static file serving, security headers
  (`nosniff`, frame denial, CSP `default-src 'none'` with inline style only, referrer/permissions/cross-origin
  policies, HSTS), correct APK MIME type, no-cache HTML/`latest.json`/checksums and immutable versioned
  APK/archive paths, and **no `log` directive**, so no site access log is written. Server and TLS software outside
  the site block (Caddy process, host OS/system journal, DNS/hosting provider) can keep ordinary operational logs;
  those are not used for analytics or tracking.   The page and artifacts hold no pairing token, account, personal
  data or private key. The signed 0.2.0 page and release files are hosted at `https://pocketside.porb.dev/`
  (`latest.json` is `"signed": true`, version `0.2.0`); the repository release `v0.2.0` is published.
  Publication is staged and atomic on the same filesystem (versioned directory first, then root `latest.json` and
  `latest.json.sig`, then `index.html`, with backup and rollback), and the host re-verifies `SHA256SUMS` and the
  detached signatures after upload.
- **Android install gates are outside Pocketside.** Unknown-sources/install-unknown-apps, Google Play Protect
  (which may scan the APK and send app details to Google), Samsung Auto Blocker, Android 13+ restricted settings
  for notification access, and Android Developer Verification are Android/OEM controls. The 0.2.0 page and wizard
  explain them and give no bypass advice; Pocketside cannot pre-accept them, grant them to itself, or claim the
  phone makes no contact with Google. Play Protect and Developer Verification are not Pocketside telemetry.
- **Wizard protocol and secrets.** The wizard UI and backend speak newline-delimited JSON over standard
  input/output; backend stderr is discarded and never displayed or logged. Events carry fixed-form progress text,
  structured asks, refusal code/text and a `qr` payload for the active QR (the backend emits only the LAN pairing
  QR; no ADB or install QR is emitted in 0.2.0); pairing URI/token never appear in progress text, logs, event
  log, exception text, argv or QML console. The QR matrix is validated (square, bits only, size ≤ 177) before
  drawing and cleared when the screen closes. **Copy link** writes the URI to `wl-copy --sensitive` on standard
  input and does not clear the clipboard afterwards; clipboard managers may retain it. One setup lock prevents a
  concurrent setup/update/uninstall. The wizard adds no privileged operation: `pocketside onboard` does not run
  terminal setup itself and falls back to standalone window, then to printing `pocketside setup` in a terminal.

## Helper with adb shell rights

The helper runs from `/data/local/tmp/pocketside/` (mode 700) as Android's shell user. It can do what adb shell
can: read notifications only through the app's listener, transfer files, start scrcpy's server, use hidden
interfaces for clipboard/lock/camera/options. Anything that obtains shell on the phone can read the helper key
and use the helper. The app's exported `Setup` receiver accepts only developer tools (`DUMP` permission) and
checks this computer's pinned certificate/private address; another computer's certificate is refused.

## Alerts and login codes

- **Codes off by default.** Switching `codes` on/off runs `pocketside setup rights --auto` in the background over
  Pocketside's own adb server. On Android 15+ it grants or revokes the app's `RECEIVE_SENSITIVE_NOTIFICATIONS`
  right (taking the notification listener off and giving it again around the change); with `codes` off the app
  cannot read code text. On Android 14 and lower that right does not exist: the phone app still sends
  notification titles and texts to your own computer over the pinned TLS link before any filter, and the service
  drops the title and text of an alert that looks like a login code as soon as it arrives; the state has only
  `code: true`, and the alert reads "A login code. Look at your phone." The detector is heuristic: it misses
  about 8% of codes and wrongly takes about 2% of other numbers (see [limits.md](limits.md)).
- **With `codes` on**, the code is shown only in the alert's pop-up. The state stores "A login code from APP",
  never the code. `Copy code` puts it on the clipboard for 60 s with the password hint; it ends after 60 s, when
  something else is copied, or when the service stops. Password-manager marks are respected; a clipboard manager
  that ignores the hint may keep the code.
- **While this computer is unlocked**, `state.json` (mode 600) holds alert titles and texts for the alerts list.
  Any same-user program can read it. While locked, no title, text, file or photo name is in the state, the bar
  tooltip or any window, and actions that open or show something are refused.
- **Alert `k`:** each alert carries a salted HMAC identifier so the computer remembers what was told by `k`
  alone; the secret is 16 random bytes made by the app at pairing and wiped by `forget`. An older pairing number
  is dropped.

## Clipboard

Off by default. When on, text copied on either device goes to the other while both are connected and unlocked, in
either direction; any program running as your user can read the clipboard, and any program on the phone with the
clipboard can read it there. Text marked sensitive by a password manager never crosses, in either direction.
Text copied while disconnected is not queued and is not sent when the connection returns; text longer than the
100 KB limit is refused with a sentence. On the computer the clipboard is read/written with `wl-paste`/`wl-copy`
and copying our own text back is suppressed.

## Replies

Off by default. With `replies` on, you can answer a chat alert from the computer; the reply is sent as you, without
a second confirmation, and any program of the same user can send such an answer. Replies are only for alerts that
allow one, and the alert is checked again before sending.

## App installs and local pages (option `kit`)

Off by default.

- **App installs:** every `.apk` sent from here gets a card before every install showing the app's own label,
  package, version, signer fingerprint and whether it is new, the same signer as the installed app, or not. A
  test-only build is titled "Install the test build ..." and `-t` is given only after that card. A same-user
  program can send an `.apk` (`pocketside send`), but the card still stands; a phone that is locked installs
  nothing. Installed apps stay after uninstall; the card is the gate, not the file name.
- **Local web pages ("doors"):** a port is opened only by your press ("Add a port" or "send this page") and no
  new port opens by itself. The Testing page states: "While a door is open, every web page open in the phone's
  browser can reach that port." A listener owned by root can be opened by a press on a page in front (the owner
  of a root listener is not you). A same-user program can send `door PORT` without a press, and a same-user
  program can send an `.apk` (still after the card). Doors: at most 3, 16 live connections, 32 waiting, 32 KB
  buffers. Locking this computer cancels a pending press, opens no new door, and closes an open door after 10
  minutes with no byte (otherwise 30 minutes idle, 8 hours at most); a link lost longer than 75 s closes a door
  and it is not reopened without a new press.
- **Logs and look:** app logs may hold private text; the look (dark mode, text size) is restored after a timeout
  or by uninstall.

## PIN card (option `lock`)

![Locked Pocketside panel reading Locked. Alerts are hidden., with no alert text or file names visible](media/previews/privacy-lock-card.webp)

*Locked panel hiding alerts and private titles; only a generic example file notice remains visible. [Full video (MP4, 1080p, 9.80 s, 87,872 bytes)](https://pocketside.porb.dev/media/v1/videos/privacy-lock-card.mp4).*

Off by default; Android 16 or newer. The lock card is hidden and its command refused while this computer is
locked. The PIN is typed on this computer for one try and is not kept. It goes to the phone over the link, keys
are injected only when Android's own secure PIN page is in front. The option's
`LockDevice.java` is the only place allowed to call `dismissKeyguard`; it does so behind one function that itself
checks `locked && secure` and only on a secure phone, where the call shows the PIN page instead of dismissing it.
It is never used on a swipe-only lock. A swipe-only phone counts as unlocked (a swipe page protects nothing on the
phone); a pattern lock, a call, a locked SIM or no tries left asks you to unlock on the phone. Android's own
waiting time and lockout apply; Pocketside does not keep the PIN or a "kept" session.

**Limit:** one `bytearray` is wiped, core dumps and ptrace are off, and the parsed message's `secret` is removed
and the array wiped, but the text the card holds in QML, the socket line and the JSON strings on both sides
cannot all be wiped from memory. The PIN is in no log, state file, event line or file under the home folder.

## App windows (option `apps`)

Off by default; Android 16 or newer. A click on an alert or its Open button opens that alert's app in a window on
a second screen of the phone. Android does not guard such a window, so directly before it starts the core asks
the `apps` option's own check; a missing part, a fault, a timeout or any answer but a clear yes starts nothing.
The computer must be unlocked and the phone either unlocked or unlocked through the `lock` card. Screens that
forbid screenshots (banking apps, codes) stay black. A swipe-only phone counts as unlocked: whoever picks up such a phone, or sits at this computer while it is
unlocked, sees the alert's app. A same-user program can send
`app open` while the computer is unlocked. While this computer is locked, option windows are hidden and the
panel, tiles and rows show no private title, text, file or photo name (see the
[locked-panel preview](media/previews/privacy-lock-card.webp)).

## Camera

Off by default. The camera starts only on your press of the tile or a `camera on` command — so any program of your
user can start it (`camera on`), accepted under the same-user rule. Both sides show a notice (this computer's
sign and the phone's "Your computer is using the camera" with Stop) and the notices cannot be switched off as a
feature; the camera stays off unless both are confirmed. The phone and computer must be on the same local Wi-Fi
(not the phone's hotspot), and decoding needs hardware H.264 (VA-API). There is no "nearness" stop, so it goes on
while the phone is carried away until you stop it. It ends if nothing uses the picture for 2 minutes, after 2
hours, or if the phone is too warm, its battery is too low, another app takes the camera, or policy refuses it. The bar's camera tile and rows are gated
while the computer is locked. Decoding runs in a bubblewrap box with no network and a read-only system; **limit:**
the box can still talk to PipeWire, and that the program runs with exactly those binds is not checked by code (this
was checked by hand during development). The program is compiled on your computer and never shipped as a binary.

## Music, quiet, ring, dial, battery, folio

- **music:** titles and players appear in this computer's media controls, and its bar `Line` under the tiles has
  previous/play/pause/next (hidden while locked or not connected); on a shared screen titles can be seen. Any
  program on the session bus can read the titles and press the keys, as with every MPRIS player. The player
  disappears while locked.
- **quiet:** Do Not Disturb here sets a lease on the phone (max 30 min, renewed every 600 s; lock, sleep or a
  normal service stop cuts it to 120 s), so the phone rings again if the computer goes away. The phone's own Do
  Not Disturb is never touched. Calls are not changed by this option: a call card shows through Do Not Disturb,
  while the phone may be quiet if you chose this option (see [limits.md](limits.md)).
- **ring:** rings at alarm volume for 30 s and restores the previous volume; works while the phone is locked, and
  the `pocketside ring on|off` command works while this computer is locked, but the bar tile and menu row are
  gated while locked; shows nothing private.
- **dial:** a `tel:` link asks first ("Call NUMBER on your phone?"); the number goes to the dialler, never places
  a call; the number is never logged. Only sets the default handler if none existed; another default stays.
- **battery:** battery notices and "you left your phone" keep network names on the phone using HMAC marks; no
  Wi-Fi name crosses the link or is stored. The local network name is kept in memory only and appears only in the
  unlock-only notice.
- **folio:** sends only the files you choose from its menu; no folder.

## Root system files and LAN firewall (`calls`, `internet`, `link`)

`calls` and `internet` are options off by default; `link` is the optional firewall half of the LAN transport.
None installs anything root by itself, and none is installed by setup. Each has a closed list of fixed root items
placed only by `sudo pocketside system NAME` (with NAME `calls`, `internet` or `link`; `internet` and `link` also
need a terminal). `pocketside system` with no name only prints the exact files, modes, owners and why, and changes
nothing. Before any copy, every source under `system/` is verified against `system/SHA256SUMS`; the copy goes to a
root-owned fixed path with its named mode (calls: `/usr/local/lib/pocketside/boot-block.sh` 755,
`/etc/pocketside/phone-bt` 600, `/etc/systemd/system/pocketside-boot-block.service` 644,
`/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf` 644; internet: three NetworkManager profiles 600,
`/etc/NetworkManager/dispatcher.d/90-pocketside-internet` 755 and
`/usr/local/lib/pocketside/internet-fw.sh` 755; link: `/etc/pocketside/link-rule` 600 generated from the chosen
interface and port); each file is recorded as kind `root` before it is placed. `sudo pocketside system NAME
--undo` removes exactly the recorded files and records after checking their marks, leaves a changed file and names
it, and never touches shared folders (it also disables the boot unit and unblocks the phone for calls, removes
only the UFW rules whose comments name Pocketside's three fixed connections for internet, never another
`pocketside-*` rule or a Tailscale interface, and for `link` removes only the exact `pocketside:link`
interface/port rule and marker). The root NetworkManager dispatcher and firewall helper accept exactly those three
connection IDs and ignore Tailscale interfaces. For `link`, `_lan_target` requires `link=lan`, a valid port and an
RFC1918/link-local IPv4 address on a real interface (default-route interface preferred), never loopback or a
virtual interface; adding the rule is idempotent and refuses if UFW is missing or reports an error, changing
nothing. Root refuses symlinked state/config folders and never changes ownership or modes through a symlink (its
own `placed.json` and the folders under the user's state folder are opened without following symlinks). Uninstall
refuses and names the recorded files while any root item exists, and removes nothing until the files are taken
out.

**Residual limit:** `system/SHA256SUMS` and the source files live in the user's own plugin tree; the
checksum is not a proof against a same-user attacker who changes both the source and the list. The check protects
against a damaged or swapped file and makes the set closed and reversible; running `sudo pocketside system NAME`
is the moment the person gives root, so read the printed list and use a plugin tree you trust.

- **calls** needs Bluetooth hands-free (BlueZ/HFP) and PipeWire Telephony. It shows who is calling and lets you
  decline or hang up from here; it can never answer, hear call sound, use the microphone or place a call, even if
  another same-user program sends `call ID ...`: `answer-here`, `mute` and `unmute` are refused with on-phone
  sentences, no `Answer`/`HoldAndAnswer`/`Activate` call exists, and `RejectSCO` is always true. Call sound is
  refused for this phone only by a device-scoped WirePlumber rule matching `bluez_card.<address>` (never a global
  rule, never another headset or speaker); if the rule is missing or not accepted the option is not ready
  (`rule_missing`). Any same-user program can send `call ID decline|hangup` while unlocked and read the caller
  name/number from the state; `decline` re-reads that the call is still ringing and `hangup` acts only when the
  link sees it active, and link loss, lock, restart or switching off never hangs up. Caller name and number are
  never in the state, pop-up, card or glyph while locked and never in a log, event line, file or argument (length
  limited and cleaned). While the computer is locked, asleep, stopping or unknown, the phone is blocked by BlueZ
  and disconnected; unlock unblocks and reconnects; the boot block covers the time before login. The user-only
  guard socket (`RUN/guard.sock`, 600) answers only `status`/`lease` without the address; its lease is 90 s while
  locked then a 60 s cool, and connection death releases it. A call card (and an answer to your own press) shows
  through Do Not Disturb under the shell's action name `omarchy-action`; the `quiet` option's lease is not changed
  by calls. One phone; chat-app calls need the app; a call not shown by the link or the app is unknown; switching
  `calls` off leaves the phone blocked until on or `sudo pocketside system calls --undo`. Not tested on another
  Bluetooth chip or phone; the WirePlumber path/version acceptance was not verified on the installed system.
  The option's own check is that the rule file matches this phone's card and holds the rejection; it cannot
  prove WirePlumber loaded it.
- **internet** needs Tailscale on both (even when `link` is `lan`), NetworkManager and UFW (if UFW cannot scope by
  interface the own-network route stays off with a sentence) and its root system files. On activation only DHCP (67/68 UDP) and DNS (53
  UDP/TCP) are allowed on that connection's interface, with comment `pocketside:<connection>`; removed on down and
  `--undo`; never a global port, never 47561, never Tailscale's interface; the helper itself adds no forwarding
  rules. NetworkManager's `shared` mode for the beacon profile does enable IPv4 forwarding/NAT on that beacon
  interface, as its name says; it is used only while the beacon is armed and is taken down by the same undo.
  setup's own adb server on port 5041, exact serial and `ro.serialno` verified, `kill-server` in every ending and
  never 5037; no code path uses 5037 or leaves a server, and the child program has no adb at all. The helper key
  is 32 random bytes (64 hex) per arm, pushed only after the exact serial check over standard input, 600 on both
  sides, overwritten on the next arm, never in an argument, log, bar state or pop-up; `STATE/internet.json` (600)
  is the allowed option memory. The phone helper's challenge uses the exact double SHA-256 proof (nonce 32 hex,
  proof 64 hex; no HMAC and no `svc.sh` hash); wrong proofs and unknown commands are refused with fixed words. The
  listener runs only on the phone's Bluetooth PAN address, port 47555, one connection at a time with a 6 s read,
  fixed commands `status|on|off`, fixed-word log capped at 100 KB, and starts/stops the hotspot by the generic
  Android command first (the fixed transaction only on SDK 37), leaving a person's own hotspot alone and idling
  off after 150 s unseen or 180 s used. The hotspot SSID/key are read from the phone when Android exposes them or
  asked once in a terminal, passed through a 600 temp file that root `system internet` reads and deletes, and live
  only in the root NetworkManager profiles; never in `internet.json`, state, pop-ups, logs or notifications. The
  beacon SSID/key are generated once at system install, printed once in the terminal and joined on the phone by
  hand; a phone that has never shared a network cannot be armed automatically. No network name, SSID or address is
  logged or in state; Bluetooth-only internet is a slow last try sharing the call link's lease with a 90 s locked
  limit; month byte counts come from the hotspot interface only; no IPv6 promise. Any same-user program can send
  `internet phone|wifi|cancel` (it cannot open a port or make a profile); Tailscale is required (also in LAN mode)
  and the option opens no listener of its own. Not tested on a clean account, another computer, another phone, or
  the installed NetworkManager/UFW versions.

## "What needs me?" (option `judge`)

Off by default; Android 14 to 17 (`android: [34, 37]`). The model (2.8 GB) and nine programs are fetched by you,
not by Pocketside, and pinned by name, size and SHA-256 with a kind in `phone/model.json` (12 entries: 1 weight, 9
programs, 2 licence source files `LICENSE` and `Apache-2.0.txt`). The local folder must hold all 12 files (the old
10-payload + `NOTICE.txt` layout fails naming the missing licences); `pocketside model get` checks only and
downloads nothing; `pocketside model put` checks every local file before pushing, builds `NOTICE.txt` from the two
licence files, checks each copy by SHA-256 on the phone, and writes `model.sums` last (11 lines: 10 payload +
`NOTICE.txt`); `model remove` takes only the closed list and leaves unknown/licence files named. The server runs
only on `127.0.0.1` on a random port with a short-lived per-run key file (600, deleted after its health check),
is owned by uid 2000, receives one POST, and is killed with its watcher and waited for afterwards; nothing is
downloaded by the service. Before starting it reads the phone's call state, heat (39 °C refuses, 43 °C stops),
battery (under 20% and not charging refuses), saver, memory (below model + 512 MB refuses; unreadable memory is
not refused: the phone logs fixed word `memory unknown`, the answer carries optional `memory: "unknown"`, and the
service logs `judge look unknown`), and online/fast cores for 4 threads. Alert text goes to the model to mark
alerts; the model never answers, deletes, opens, calls or changes an alert, and marks are guesses that can miss.
A prompt-injection filter removes sentences that speak to the sorter before the model reads, and marks never
cause an action. Marks are salted hashes of package, title and text held in the option's memory only, carried to
the bar as optional `mark: true` on alert rows while unlocked, never in the judge state, and cleared on clear,
lock, restart or option off. Any same-user program can press `judge` and read the marks from the state while
unlocked. The model is Apache-2.0, llama.cpp is MIT; the NOTICE is generated by `model put`.

## Quick add and photo search (options `add` and `search`)

- **add** (Android 16+): the closed command list can make a reminder, timer, alarm, event or note in the phone's stock
  Clock, Reminder, Calendar and Notes and undo a timer/alarm/reminder made this session; it cannot delete arbitrary
  items, open, call or pay, and events/notes have no handle and no undo. Hidden app-function calls use fixed
  methods and ids; one program runs at a time, is killed after 7 s, output capped at 64 KB, and the wake lock is
  held only for one run (≤8 s). The typed line/order is in memory only while shown or on its way, never in state,
  log, event line, file name, program argument or error; the helper sends only fixed words. Any same-user program
  can make the closed list of items and undo a timer/alarm/reminder made this session.
- **search** (Android 16+, the phone's Gallery app only): the word goes only to the phone's Gallery; it is in memory only
  and never in state, log, preview name, argument or error, and the Gallery's error text is dropped. Any same-user
  program can send `search` with a word and `photo get/fetch` of a listed picture while unlocked. The Gallery's
  answer is hostile data and is walked with limits (depth 8, 5,000 values, link 80, whole ids once, ≤60 numbers,
  pictures only, total 0-1,000, preview ≤200 KB); one search at a time; a locked phone is checked before the
  program, after it and before the first preview line and returns `locked` with no picture; previews live under
  `RUN/search` and are dropped with the list (10 minutes, lock, phone loss, stop); no timer at rest.

## What is kept out, and what is not

**Kept out:**

- Other devices on the network or tailnet: the listener is on one explicit tailnet or LAN address only, requires
  pinned certificates, and ignores connections that do not prove themselves. In LAN mode, peers without the
  pinned certificates cannot use the link; enrollment requires the active single-use token and a phone
  certificate, and expires or is consumed after use. Network peers can still reach the listening port subject to
  the user's firewall and try a TLS handshake; failed attempts are rate-limited in the log and a wrong certificate
  raises the warning at most once an hour.
- **LAN local-network permission and firewall:** the phone app does not open a LAN socket without Android 17's
  local-network permission (the pairing screen shows the permission state; after pairing, revocation stops LAN
  dials and retries when granted again, with no separate permission report elsewhere), and the computer adds no
  LAN firewall rule unless the user explicitly runs `sudo pocketside system link`; the rule is not a global port
  or Tailscale interface.
- Other apps on the phone: they cannot use the notification listener (only Android binds it), cannot call the
  app's non-exported parts, and the `Setup` receiver is restricted to developer tools and this computer's pinned
  certificate; the app's door provider is exported with `DUMP` and accepts only uid 2000 (shell). Sharing from
  the phone only holds/saves with a click unless the relevant switch is on.
- People at a locked computer or locked phone: no alert title/text/name is shown or in the state while locked;
  service pop-ups are suppressed; opening or showing refuses; the bar opens no panel or menu and its tiles/rows do
  nothing except closing the phone window; camera has notices; the lock card asks Android's secure screen; a
  locked computer hides option windows.
- Network peers without the pinned certificates, and a wrong-certificate device.
- **LAN enrollment without the token:** without the active token hash or an accepting phone certificate, a LAN
  peer cannot enroll; a stale/replayed token is refused, and each source address is capped at 8 enrollment
  connections for one pairing record. A peer that obtains the live token before use can attempt enrollment, which
  is why the token is single-use, short-lived and shown only to you. Pairing records are used only in LAN mode;
  Tailscale mode never uses the pairing context. The phone never retries the token to a later endpoint after PAIR
  bytes are sent.

**Not kept out:**

- **Any program of the same user on this computer.** It can run every `pocketside` command and read the state,
  keys and settings. With `replies`, `lock`, `kit`, `camera`, `add`, `search`, `judge`, `calls` or `internet` on,
  it can use those too: send replies, try a PIN, install an APK (after the card), send `door PORT` without a
  press, start the camera (with the notices), create/undo only the closed list of quick-add items, search photos
  and fetch listed photos, read marks, decline/hang up calls and read caller names, switch the network.
- **Shell on the phone**, or a rooted/modified phone: full control of the phone side.
- **Physical access** to an unlocked computer or phone; **Android, vendor firmware, Tailscale or scrcpy bugs**;
  **other apps on the phone** reading what they can normally see; **third-party notification content**; a user who
  runs their own shell on the phone; **local-network conditions** such as AP isolation, guest networks, routers or
  other devices on the same LAN, and anyone who obtains a valid pairing link/token before it is consumed or
  expires (the token is shown in the terminal/QR and is single-use).
- **Android/OEM install security controls**, including Google Play Protect, Samsung Auto Blocker, Android's
  unknown-source and restricted-settings screens, and Android Developer Verification; **the offline publisher
  private key, its encryption passphrase file and its backups outside the published public certificate and
  artifacts** (the public repo, CI and web host must hold only the public certificate/fingerprint, pinned
  `phone/publisher.sha256` and signed artifacts).

## Reporting a vulnerability

Use GitHub's private vulnerability reporting on `harbor-initiative/omarchy-pocketside` (the Security tab). No
personal address is published. Only the latest release gets fixes; 0.2.0 is experimental and has only been
tested on one phone and one computer, with several flows unverified on a real phone. No response time or bounty is
promised. Please give us a reasonable time to fix and
release before public disclosure. See [SECURITY.md](../SECURITY.md) for scope.
