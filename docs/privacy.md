# Privacy

Pocketside has no analytics, no telemetry and no cloud service of its own. It sends nothing to HARBOR Initiative or
to anyone else, except the optional `internet` option's connectivity checks described below. Data stays on your
computer and your phone, and crosses between them only over the chosen link transport (the default Tailscale
tailnet, or the opt-in local network), with TLS 1.3 and pinned certificates made on the two devices. No mDNS/NSD
advertisement is sent for the link.

## What data exists and where it stays

| What | Where | Notes |
|---|---|---|
| Settings and switches | `~/.config/pocketside/settings.json` (600) | Port, `link` transport (`tailscale` default or `lan`), window size, picture quality, folders, `alerts`, the 24 switches. |
| Phone record | `~/.config/pocketside/phone.json` (600) | Serial, model, SDK from pairing. |
| Keys and certificates | `~/.config/pocketside/link/`, `sign/`, `adb/` (files 600) | This computer's TLS key and certificate, the phone's certificates, the app signing key, this computer's own adb key, the opaque 16-hex `host.id`, and in LAN mode only `pair.json` (token hash/expiry/replace flag). The accepted phone certificate is pinned atomically as `app.crt`; no `pair-phone.crt` state file is written (a legacy one is removed). |
| Installed copies and phone part | `~/.local/share/pocketside/versions/`, `current`, `phone/<version>/` | Copies of the Python/QML code and the phone archive when used (with the app signed here). |
| Runtime state | `$XDG_RUNTIME_DIR/pocketside/state.json` (600) | Alerts, photos list, transfer, phone battery/lock, switches, readiness. Only exists while the service runs; removed on stop. |
| Runtime snapshots | `$XDG_RUNTIME_DIR/pocketside/told.json`, `thumbs/`, `icons/`, `search/`, locks | Salted hashes of what was already told, thumbnails, short-lived icons and photo-search previews (`search/`, 600); mode 600/700. |
| Event log | `~/.local/state/pocketside/events.log` (600) | Fixed words, counts and times only. No alert text, file or app name, address or text from the phone. Kept 7 days; when it passes 300,000 bytes the last 1,500 lines are kept. |
| Setup record | `~/.local/state/pocketside/placed.json` (600) | Every file, folder, unit, entry, phone app, right and pairing that setup placed; used by uninstall. |
| Option memories | `~/.local/state/pocketside/<option>.json` (600) | Small state for options that need it (`camera.json`, `kit.json`, `quiet.json`, `battery.json`, `calls.json` with the phone's Bluetooth address, `internet.json` with key, address and month bytes). |
| Local model copy | `$XDG_DATA_HOME/pocketside/model/` (700) | The `judge` model: the 12 pinned files you fetched (1 weight, 9 programs, 2 licence source files) and `NOTICE.txt`/`model.sums` made by `model put`; the pinned files are swept at uninstall, other files you put there stay. |
| System files (optional) | `/etc/pocketside/phone-bt` (600), `/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf` (644), three NetworkManager profiles (600), dispatcher and firewall helper (755), `/etc/pocketside/link-rule` (600) | Only installed by `sudo pocketside system calls`, `sudo pocketside system internet` or `sudo pocketside system link` and recorded as kind `root`; `NAME --undo` removes them. For `link` it also removes the one UFW rule whose comment is `pocketside:link` (interface- and port-scoped). |
| Cache and waiting files | `~/.cache/pocketside/` (700) | Work of a running job; `held/` holds files shared from the phone when `save` is off, at most 20 files / 1 GB, gone after 10 minutes. |
| Files from the phone | your Pictures and Downloads folders, in "From phone" (or chosen folders) | Files you save or that are saved when `save` is on. Yours; they stay after uninstall. |
| Phone folder | `/data/local/tmp/pocketside/` (700) | Helper, option dexes, scrcpy server, certificates, this computer's certificate, config/pid/logs, and option files (`model/`, `internet/`, `kit/` when used). |
| Phone app data | Android app storage for `io.github.harbor_initiative.pocketside` | Pairing number, secret, alert queue and settings. Cleared by `forget` or uninstalling the app. |
| App on the phone | installed by setup over adb or (0.2.0) downloaded from https://pocketside.porb.dev/ and installed by the browser | 0.1.x and an adb-pushed 0.2.0 app are signed on this computer; the 0.2.0 browser APK is signed with the offline Pocketside publisher key. Only if you did not type `n`; `alerts` false when left out. |

Folders come from the XDG variables with their usual defaults. Nothing is written in the plugin folder.

The 0.2.0 onboarding wizard (`pocketside onboard`, bar **Set up**) talks to the existing setup code over a
local newline-delimited JSON pipe on standard input/output. It writes only the same config/state files setup
already uses and adds no separate wizard data record. The one-time `pocketside://pair` URI, QR matrix and pairing
token are held in memory only while their screen or step is active; they are never put in a file, log, process
argument, error text or QML console output. ADB pairing uses the six-digit code from the phone's pairing page in
both the wizard and terminal setup; there is no ADB QR password or ADB pairing QR flow in 0.2.0. The wizard's
**Copy link** button puts the pairing URI (including its token) on the Wayland clipboard with `wl-copy --sensitive`;
Pocketside does not clear the clipboard automatically, and clipboard managers may retain it (the token is
single-use and expires after 10 minutes). Closing or cancelling clears the pairing record and runs the same
cleanup as terminal setup. The wizard also refuses to open or stay open while the computer is locked. The
in-process QR encoder draws the LAN pairing QR in terminal setup and the wizard; no `qrencode` program is used.

## LAN pairing token and transport lifecycle

- **Pairing link/QR:** the `pocketside://pair` URI contains the computer certificate fingerprint, first LAN
  address/port, opaque host id, single-use 32-hex token and expiry. Setup prints it to the terminal and draws the
  same URI as a terminal QR with the built-in encoder; the 0.2.0 wizard renders it as a QR in the overlay (or
  standalone window) with the paste-able link and a **Copy link** button. Copying puts the URI on the Wayland
  clipboard with the sensitive hint (`wl-copy --sensitive`) and Pocketside does not clear it automatically;
  clipboard managers may retain it. The token is never logged, passed as a command argument or written to
  `events.log`, and it never leaves the process except as the QR/link shown to you or copied by your click.
- **Host record:** `~/.config/pocketside/link/pair.json` (600) stores only the token's SHA-256 hash, its expiry
  (600 s after issue) and the replace flag; it never stores the token itself. It is active only in LAN mode:
  the service clears it in Tailscale mode (which never uses the pairing context) and removes stale, expired or
  malformed records; setup removes any previous record and legacy `pair-phone.crt` before issuing a new one and
  removes it on success or when its 5-minute wait ends. The service pins the accepted phone certificate
  atomically as `app.crt` (600) before `OK` and writes no `pair-phone.crt` state file; setup records that
  existing `app.crt` (600). Replacing a phone removes the old `bridge.crt` and revokes the old app and bridge
  pins and live sessions; setup refreshes `bridge.crt` from the new phone and waits for a fresh app connection.
  Pairing refusals are logged as rate-limited fixed forms, and each source address is capped at 8 enrollment
  connections for one pairing record. The service logs only fixed forms (`pairing token issued`, `pairing token
  expired`, `pairing token used, phone paired`/`replaced`, `pairing refused: <fixed word>`) with no token, link,
  address, fingerprint or certificate.
- **Phone side:** a `pocketside://pair` deep link or pasted link only fills the **Connect to your computer**
  screen and shows a confirmation sentence; the person must tap **Pair** before any socket or token is sent (no
  auto-enrollment from the VIEW intent). The app parses the URI and accepts only RFC1918 (`10/8`,
  `172.16/12`, `192.168/16`) or link-local (`169.254/16`) endpoints (loopback only in sealed tests; public,
  CGNAT, multicast, broadcast and unspecified addresses are rejected). It asks for Android 17's local-network
  permission if needed, verifies the computer certificate by fingerprint before sending anything, and sends
  `PAIR <token> <phone certificate>` over TLS 1.3. It tries endpoints in order but never retries the token to a
  later endpoint after PAIR bytes are sent. On success it stores the computer certificate, host id, first
  host/port, ordered endpoint list and the alert secret in app preferences (not the token, URI, fingerprint or
  endpoint text in logs). A new computer gets a new secret; re-pairing the same computer keeps it.
- **Endpoint and firewall state:** choosing `lan` writes `"link": "lan"` in settings. `sudo pocketside system
  link` records only `/etc/pocketside/link-rule` (600: interface, port, comment) before adding the scoped UFW rule
  `pocketside:link`, and rolls back a newly written marker and record if adding the rule fails; no LAN address is
  stored in that marker. The interface comes from the same first LAN address the service binds. The service does
  not log the LAN address.
- **No address/endpoint logs:** the event log uses fixed words for the listener and pairing and never records the
  token, URI, fingerprint, certificate, IP address, hostname or port.

## Defaults: what is off until you choose

Every option is off by default. These core switches are also **off** by default:

`clipboard`, `codes`, `replies`, `photos`, `save`, `links`, `keys`, `dock`.

After setup, the screen, sound, alert pop-ups (no alert text while this computer is locked), sending files on
request and "send this page" work. Alert pop-ups show titles and text only while this computer is unlocked; while
locked, no title, text, file or photo name is shown, and actions that would open something are refused.

- **Login codes (`codes`) off:** on Android 15+ the app's `RECEIVE_SENSITIVE_NOTIFICATIONS` right is revoked (the
  notification listener is taken off and given again around the change), so the app cannot read code text; if the
  right change is refused, setup names the taps and the service still drops code-like text. On
  Android 14 and lower that right does not exist: the app still sends notification text to your own computer, and
  the service drops the title and text of an alert that looks like a code the moment it arrives. In both cases
  the alert reads "A login code. Look at your phone.", the state has only `code: true`, never the code, and no
  warning is shown about hidden codes. Switching `codes` on/off applies the right at runtime through `pocketside
  setup rights --auto` over Pocketside's own adb server.
- **Clipboard (`clipboard`) off:** text does not cross by itself. You can still press "Copy" on a shared text or
  link; that one click puts it on the clipboard. Text marked sensitive by a password manager never crosses, in
  either direction, even when the switch is on.
- **Saving shared files (`save`) off:** each file waits in `held/` and a pop-up asks "Save?" or "No"; after 10
  minutes it goes. Text and links shared from the phone are never written to disk; they stay in memory and are
  shown in the pop-up with "Copy" and (for a link) "Open".
- **Opening shared links (`links`) off:** links are shown, not opened until you click "Open".
- **Photos (`photos`) off:** the newest photos are not listed or fetched until you switch it on.
- **Replies (`replies`) off:** you cannot answer alerts from here; the reply field and command are refused.
- **Keyboard shortcuts (`keys`) and dock (`dock`) off:** no shortcuts are added and no dock icon is pinned until
  you switch them on.

The full switch texts are in [README.md](../README.md) and [options.md](options.md).

## Alerts and login codes

![Locked Pocketside panel reading Locked. Alerts are hidden., with no alert text or file names visible](media/previews/privacy-lock-card.webp)

*Locked panel hiding alerts and private titles; only a generic example file notice remains visible. [Full video (MP4, 1080p, 9.80 s, 87,872 bytes)](https://pocketside.porb.dev/media/v1/videos/privacy-lock-card.mp4).*

The phone app reads notifications and sends them to your own computer only. On Android 15+, with `codes` off,
setup's rights step revokes the app's right to read sensitive notifications (reconnecting the listener around the
change), so the app cannot read code text. On Android 14 and lower, or when that right is not granted, the app
cannot filter codes before sending: the notification text still reaches your own computer over the encrypted link,
and the service drops code-like title and text on arrival. Switching `codes` on/off runs `pocketside setup rights
--auto` in the background over Pocketside's own adb server to grant or revoke the right on Android 15+; on Android
14 and lower it does nothing and the service keeps dropping code-like text.

With `codes` on, a login code is shown only in the alert's own pop-up; the state stores "A login code from APP"
and `code: true`, never the code. "Copy code" puts the code on the clipboard for 60 seconds with the sensitive hint
(`wl-copy --foreground --sensitive`), ending by itself after 60 s, when something else is copied, or when the
service stops. Nothing runs `wl-copy --clear`. A clipboard manager that ignores the sensitive hint may keep the
code; that behaviour was not measured on every manager. The detector misses some codes and sometimes takes another
number; see [limits.md](limits.md).

While this computer is unlocked, `state.json` holds alert titles and texts for the alerts list (mode 600). Any
program running as your user can read it. That is accepted and stated in [security.md](security.md).

## Options add/search/judge/calls/internet and root files

- **add:** the typed line and order stay in the memory of the bar, service and phone helper only while the card
  shows them or the request runs; they are never in `state.json`, the event log, a file name, a program argument
  or an error. The items you make stay in the phone's own Clock, Reminder, Calendar and Notes apps; there is no
  `add.json`.
- **search:** the word stays in memory only and is never in state, logs, preview file names, arguments or errors;
  the phone's Gallery error text is dropped. Previews live under `RUN/search` and are deleted with the list (10
  minutes after the last list, on lock, phone loss or option stop).
- **judge:** the model and nine programs are fetched by you, not by Pocketside, and checked against
  `phone/model.json`; `model get` downloads nothing. Alert text goes only to the phone's local model; it is not
  logged, written or put in an error. Marks are salted hashes of package, title and text kept in memory only; the
  alert rows in state carry only optional `mark: true` while unlocked. The phone's helper log has fixed words
  (`memory unknown` when memory is unreadable) and the service log has `judge look unknown`.
- **calls:** the caller's name/number is in the state, memory, pop-up, card and glyph only while the computer is
  unlocked; it is never in the state, pop-up, card or glyph while locked and never in a log, event line, file or
  argument. `calls.json` (600) holds only the phone's Bluetooth address; `RUN/guard.sock` (600) answers only
  `status`/`lease` without the address.
- **internet:** `internet.json` (600) holds the month, byte count, the 64-hex helper key and the phone's Bluetooth
  address. The hotspot SSID/key are read from the phone when Android exposes them or asked once in a terminal and
  passed through the 600 `RUN/internet-install.conf` (read and deleted by `sudo pocketside system internet`); they
  live only in the root NetworkManager profile. The beacon SSID/key are generated once at system install and
  shown once in the terminal; they are not in `internet.json`, state or logs. No network name, SSID, hotspot or
  beacon key or address is in the state, pop-ups, logs or notifications; the phone helper log has fixed words only
  and is capped at 100 KB.
- **Root system files** are described in the table above: the `calls` and `internet` files are only placed by
  `sudo pocketside system NAME` after checking `system/SHA256SUMS`, are recorded before placement, and are taken
  back by `sudo pocketside system NAME --undo`. Uninstall refuses while any root item exists.

## Logs, reports and bug reports

- `events.log` contains only fixed forms with counts and times: no alert title, text, code, name, package, file
  name, address or number from the phone; LAN pairing adds fixed forms for token issue/expiry/use/refusal,
  listener state and `listening on the local network address`, never the token, URI, address or certificate. It is
  kept 7 days and trimmed when large.
- `pocketside report` prints only: Pocketside version and protocol, Omarchy, Hyprland and kernel release, Python,
  adb and scrcpy versions, the phone's model and Android API level, which switches are on, which `ready` and
  `needs` codes stand, counts, and log lines matching the fixed forms in `service/report.py`. It never includes an
  alert's title, text, package or name, a number, address, path below home, serial, certificate or another
  program's port. It is printed to your terminal and never sent.
- Bug reports go through GitHub (issues, or private vulnerability reporting for security). Do not paste alert text,
  personal data or screenshots with private content; `pocketside report` is designed to be enough.

## Retention and removal

- `state.json` and runtime files exist only while the service runs and are removed when it stops.
- `held/` files wait at most 10 minutes; search previews and option lists are dropped after 10 minutes, on lock, on
  phone loss or when the option stops.
- A copied login code lasts 60 seconds on the clipboard.
- A copied pairing link stays on the clipboard until you replace it or a clipboard manager clears it; Pocketside
  does not clear it automatically. The token is single-use and expires after 10 minutes.
- `events.log` keeps 7 days.
- `RUN/internet-install.conf` is deleted by `sudo pocketside system internet` after reading it; the phone helper's
  log is fixed words only, capped at 100 KB and removed with the phone folder at uninstall.
- `pocketside uninstall` removes everything setup recorded: keys, settings, installed copies, the local model
  copy's pinned files (`DATA/model`: 12 names plus `NOTICE.txt`/`model.sums`; unknown files you put there stay),
  `calls.json`/`internet.json`, `RUN/search`, `RUN/internet`, `RUN/guard.sock` and `RUN/internet-install.conf`,
  phone helper/app (only when the app is signed with this computer's key; a browser-installed publisher-signed
  app is left and named for removal by hand), app rights, pairing and the phone folder's closed lists (`model/`
  payloads and `internet/` scripts/key/log, leaving unknown files/subfolders/symlinks named); it asks "save" or
  "drop" for waiting files. The 0.2.0 wizard and `phone/download.json` add no new computer-side user state files;
  the public download metadata is a repository file, not data from your devices.
  Files you saved from the phone, files you fetched for the model elsewhere, Tailscale (optional), packages you
  installed, developer options/Wireless debugging on the phone, and system/Android logs stay. The LAN firewall
  marker and UFW rule are root items: take them out with `sudo pocketside system link --undo` before uninstall;
  uninstall refuses while the marker is recorded. See [uninstall.md](uninstall.md).

## Repository and publisher

The public repository contains no private values: only "HARBOR Initiative" as publisher, reserved/made-up test
values (555-01xx and Ofcom drama numbers, `example.*` and placeholder names, TEST-NET and CGNAT documentation
addresses), the hero `preview.png`, and the curated lightweight previews under `docs/media/` (with
`docs/media/manifest.json` and the [media gallery](media/README.md)), all rendered with made-up data and metadata
stripped. Nothing else is included in the repository. The full-resolution silent MP4 videos and posters are not
in the repository: they are plain static files on the same `pocketside.porb.dev` no-log site block under
`/media/v1/`, served as separate linked files with no scripts, cookies, analytics or third-party requests, and
no player embedded in the download page. As with the download page below, operational logs kept by software
outside the site block (the Caddy process, host OS/system journal, DNS or hosting provider) can exist and are not
used for analytics or tracking; the site block adds no access log of its own.

- **GitHub:** hosts this repository and its issues. GitHub's own terms (Section D.4, in force 27 April 2026)
  allow GitHub and its affiliates to train AI on public repositories; the MITNC-1.1 licence cannot change that.
  No data from your computer or phone is sent to GitHub unless you choose to file a report.
- **Google and Android:** the phone app uses Android's own notification list and share targets; nothing is sent
  to Google by Pocketside, except the optional `internet` option's reachability check below. The Android SDK and
  build tools (for `setup --build` or contributors) are used on your own machine under Google's SDK licence;
  nothing is uploaded. Tailscale on the phone is installed from the Play Store by you.
- **The optional `internet` option's connectivity checks:** to tell whether the computer has internet, when that
  option is on it requests `http://connectivitycheck.gstatic.com/generate_204` (Google's connectivity check, plain
  HTTP, no data in the request) and `https://1.1.1.1/cdn-cgi/trace` (Cloudflare's trace service, HTTPS). These
  reveal your computer's IP address to those services as any web request does. No other data is sent. When the
  option is off, nothing is requested.
- **The hosted download page (0.2.0):** `https://pocketside.porb.dev/` serves the signed 0.2.0 page and release
  files (the GitHub release `v0.2.0` is published; 0.1.1 is the previous release). The page is
  a static, self-contained `index.html` with inline CSS and system fonts: no JavaScript, no analytics, no cookies,
  no third-party fonts or subresources, no `Set-Cookie`, and no outbound request when the page renders. The Caddy
  site block for `pocketside.porb.dev` is configured with **no `log` directive**, so the site writes no access log.
  Server and TLS
  software outside the site block (the Caddy process, host OS/system journal, DNS or hosting provider) can keep
  ordinary operational logs; those are not used for analytics or tracking, and the site block adds no access log of
  its own. Serving any request necessarily exposes your IP address to the server's network stack as with any HTTPS
  site. The page and release files contain no pairing token, account, personal data or private key: only the
  version, versionCode, APK size/SHA-256, signer certificate SHA-256 fingerprint, checksums, public certificate and
  links to the public repository/docs; the public repository's `phone/download.json` and the site's `latest.json`
  share the same signed schema-1 fields (0.2.0, versionCode 200, 147,766 bytes, APK SHA-256 and publisher
  certificate fingerprint), and the repository pins that fingerprint in `phone/publisher.sha256`. The page's only
  external links are user-clicked links to the source and documentation; nothing is embedded from another origin.
  Checksums and the detached `SHA256SUMS.sig` / `latest.json.sig` signatures are generated on the signing machine
  and re-verified on the host after upload (`sha256sum -c` and `openssl`; `setup/publisher.py verify SITE` checks
  the whole tree, signatures and pinned fingerprint).
- **Android install gates (0.2.0):** Google Play Protect, Samsung Auto Blocker, Android's unknown-source and
  restricted-settings screens, and Android Developer Verification are Android/OEM security services outside
  Pocketside's control. Play Protect may scan a browser-installed APK and may send app details to Google; the
  restricted-settings and Auto Blocker screens can block installation, updates or notification access until you
  change the phone's settings or follow Google's official Developer Verification flow. Pocketside has no
  telemetry and cannot bypass, pre-accept or automate these gates.
- **Publisher signing (0.2.0):** the public repository and download page may hold only the public publisher
  certificate, its pinned SHA-256 fingerprint (`phone/publisher.sha256`) and signed artifacts; the private
  publisher signing key is offline, may be encrypted at rest (passphrase read from the file named by
  `POCKETSIDE_KEY_PASSPHRASE_FILE`, never from argv, an environment value, logs or errors), backed up separately
  and never in the repository, CI, this computer's runtime state or the web host. The publisher key authenticates
  the APK package only, not any pairing link or TLS identity. The computer-side adb path keeps signing its locally
  pushed app with this computer's local key. See [security.md](security.md).
- **Tailscale (optional transport):** in the default transport Tailscale carries the link and the phone/computer
  addresses on its tailnet; its own privacy policy and tailnet ACLs apply, and Pocketside adds no firewall rule for
  it. In LAN mode Tailscale is not used for the link (the `internet` option still requires it). LAN mode uses
  only your local network and TLS; it sends no discovery broadcast. See [security.md](security.md) for the LAN
  bind/firewall rules and Tailscale ACL limits.
- **No account, registration or key server** for Pocketside exists.
