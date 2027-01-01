# Known limits

This page lists every limit stated for the release: what was tested, what was not, and the behaviour you may
not expect. Where a feature works only under conditions, they are here. Preview images and short demo videos for
the interface and every option are collected in the [media gallery](media/README.md); they show made-up data and
do not change any limit or tested status on this page.

## Tested devices and versions

- **0.2.0 onboarding is experimental; 0.2.0 is the latest published GitHub release and 0.1.1 is the previous
  release.** The signed 0.2.0 APK and metadata are hosted at `https://pocketside.porb.dev/`, and the repository
  release `v0.2.0` (including the phone archive in `phone/release.json`) is published. The wizard, browser
  install, publisher-signed APK, 0.1.x-to-0.2.0 migration and hosted page have not yet completed the real-phone
  proof; only the 0.1.1 real-phone validation (LAN QR pairing and the Android 17 local-network permission) is
  recorded. Treat every new 0.2.0 flow as untested on a real phone.
  Computer-generated ADB pairing QR (`WIFI:T:ADB`), install QR and wizard ADB QR flows are not implemented in
  0.2.0; ADB pairing uses the phone's six-digit code and the wizard shows only the LAN pairing QR. They are
  documented later improvements.
- **One phone, one computer.** Pocketside has only ever run on one Android phone with Android 17 and one Omarchy
  computer. Other phones are **untested**, including other makers and other Android versions on a real phone.
- **LAN transport and QR pairing** are implemented and covered by sealed tests. In 0.1.1 the product QR pairing
  flow and the Android 17 local-network permission flow were validated on a real phone. A full setup/bridge run
  over LAN and long background use have **not yet run on a real phone**. There is no mDNS/NSD discovery for the
  link and the app has no camera QR scanner.
- **Android 14 or newer** is required for the core. Real Android 14 and 15 are untested; the code was compiled
  against their Android versions and checked against Android's sources, and the stand-ins exercise it.
- **Omarchy 4.5+** is required. It was built on 4.6.3; **4.5 is untested**.
- **One computer per phone.** Pairing a second phone/computer takes the pairing away, so setup asks (in LAN mode
  both the computer's setup step and the phone screen ask before replacing the existing pairing).
- **English only.** The phone app's rules match English words and some command output is parsed from English
  `dumpsys`; other phone languages are untested.
- **A home folder with non-ASCII names or spaces is untested**, including setup, update, uninstall and the
  translation catalogues.
- **A full disk is untested** for setup, update and uninstall; some error paths on a full disk were not run.
- **A phone restart** stops the helper until Wireless debugging is on, the phone is on the same Wi-Fi as before,
  and the computer is unlocked once. Alerts come back without that.
- **scrcpy 5.0.1** is the tested version. Another version works, but setup and `pocketside check` say "not tested
  with this version".
- **Phone part release:** `phone/release.json` names the 0.2.0 archive `pocketside-phone-0.2.0.zip`
  (507,952 bytes, SHA-256 `39376233…0f5811`) for the published `v0.2.0` release; setup/update download it over
  HTTPS and check its size, SHA-256 and `SHA256SUMS`. Building locally with `pocketside setup --build` needs a
  JDK and Android SDK you install yourself. The 0.2.0 publisher-signed browser APK is separate from that
  archive and is hosted: `phone/download.json` and the site's `latest.json` carry the same signed schema-1
  metadata (0.2.0, versionCode 200, 147,766 bytes, APK SHA-256 and publisher certificate fingerprint);
  `setup/publisher.py verify` checks the site tree, detached `latest.json.sig` and pin against
  `phone/publisher.sha256`. Note versionCode for 0.2.0 follows `phone/build.sh`
  (`major*10000 + minor*100 + patch` = 200, not 20000).

## Pairing and access

- **Onboarding wizard surface (0.2.0).** The in-plugin Qt Quick overlay is the primary surface, with a
  standalone Qt Quick window as fallback and terminal setup as the last resort. If the overlay cannot be summoned
  or rendered, `pocketside onboard` tries the standalone window and then prints the terminal setup command;
  `pocketside setup` always works independently. The wizard never writes into the plugin folder, never starts a
  second Quickshell/adb server, never runs sudo or installs packages, and refuses to open or closes on a locked
  computer. Long pairing QR scannability at typical display scaling has **not yet been validated on a real
  camera**; the paste-able link and terminal setup remain the fallback. Cancelling or timeout clears the pairing
  record. The wizard's `pocketside onboard` command does not run project code on the command line with secrets,
  and the on-screen QR/link/token stay in memory only while their screen is active. **Copy link** puts the
  pairing URI (including its token) on the Wayland clipboard with the sensitive hint (`wl-copy --sensitive`);
  Pocketside does not clear the clipboard automatically, and clipboard managers may retain it. The token is
  still single-use and expires after 10 minutes.
- **ADB pairing QR, install QR and wizard ADB QR (not in 0.2.0).** ADB pairing uses the six-digit code shown on
  the phone's *Pair device with pairing code* page over the local network, in both the wizard and terminal setup.
  A computer-generated `WIFI:T:ADB;...` pairing QR, a QR for downloading or installing the APK, and their wizard
  flows are documented later improvements, not implemented in 0.2.0. There is no ADB QR password or QR flow; the
  six-digit SPAKE2 code is the only ADB pairing path.
- **Custom pairing scheme (0.2.0 review item).** `pocketside://pair` is not ownership-verified by Android; another
  app could register the same scheme. The explicit **Pair** tap, pinned computer certificate fingerprint,
  single-use short-lived token and phone-side replace confirmation are the mitigations. A verified HTTPS App Link
  on `pocketside.porb.dev` and an in-app scanner are documented as later improvements if the proof finds a real
  interception risk; the app still has no camera QR scanner of its own.
- **Wireless-debugging pairing is trusted-network only.** A paired computer has full control of the phone with
  developer rights. Setup shows the address, serial and model the phone announces over the local network (mDNS is
  unauthenticated) and asks you to check it is your phone before typing the six digits. The code is checked by
  `adb`'s SPAKE2 pairing; later connections compare the phone's answer with the announced serial, not with a
  value pinned at pairing. Another device on the LAN can announce the same services, so check the shown
  address/serial/model and pair only on a trusted network.
- **adb pairing still uses the local network** (mDNS + adb pairing), not Tailscale; both devices must be on the
  same Wi-Fi for pairing and for starting the phone's helper. This is still true when the LAN transport is
  chosen: LAN mode adds QR enrollment for the app's link certificate, it does not remove the adb/Wireless
  debugging setup steps.
- **LAN transport is opt-in.** `settings.json` `link` defaults to `tailscale`; choosing `lan` is explicit (first
  setup question or `pocketside set link lan`). There is no automatic selection and no mDNS/NSD discovery for the
  link: the listener does not advertise, and the phone uses the address stored from the pairing link. If the
  computer's LAN address changes, rerun setup and a new LAN pairing link to update the phone.
- **Same local network only.** In LAN mode the phone and computer must be on the same local network (Wi-Fi or a
  cable on the same LAN). AP/client isolation, guest VLANs and firewall rules at the router block the connection;
  the failure is a timeout, not a different route. LAN mode does not traverse the internet, and there is no Wi-Fi
  Direct/NFC/Bluetooth link fallback. Allowed listener addresses are IPv4 RFC1918 (`10/8`, `172.16/12`,
  `192.168/16`) and link-local (`169.254/16`) only; loopback, Tailscale/CGNAT (`100.64/10`), public addresses,
  the wildcard address and virtual interfaces (Tailscale, Docker, bridges, veth, tun/tap, WireGuard, LXD/LXC/Incus,
  Flannel, Calico, Kubernetes, VMware/VirtualBox host interfaces, etc.) are excluded. The listener binds only the
  first usable address (default-route interface preferred), not every interface.
- **LAN firewall.** A default UFW input policy drops port 47561 silently. Setup does not add a rule; in LAN mode
  run `sudo pocketside system link` in a terminal (it needs UFW, `link=lan`, a valid port, and an RFC1918/link-local
  address on a non-virtual interface). The rule's interface is derived from the same first LAN address the
  service binds (not a separately sorted list), and the same extended virtual-interface names are excluded. It
  records `/etc/pocketside/link-rule` (root 600) as a root item before adding the one `allow in on IFACE proto tcp
  to any port PORT comment pocketside:link` rule; a newly written marker and record are rolled back if adding the
  rule fails. Because it is interface- and port-scoped, changing your LAN interface or port requires `sudo
  pocketside system link --undo` then `sudo pocketside system link`; the old rule is not updated automatically.
  If UFW is missing or refuses, nothing is changed and it says so. Uninstall refuses while the root marker is
  recorded and names the undo.
- **Android 17 local-network permission.** The app declares and checks `ACCESS_LOCAL_NETWORK` (shown in settings as
  Nearby devices) before opening a socket to an RFC1918 or link-local (`169.254/16`) LAN address on Android 17+.
  The pairing screen shows the permission state; the app has no separate permission report elsewhere. Its
  permission prompt or denial explanation appears before any socket; a denied permission pairs nothing. Setup
  also gives/checks the permission through adb in LAN mode and `pocketside check` expects it; if the phone
  refuses, setup names the taps "Settings > Apps > Pocketside > Permissions > Nearby devices". Revoking it in
  Android settings after pairing stops the app's LAN dials; the app retries when the permission is granted again.
  The app permission gate does not apply to the adb-shell helper in code; the helper's Android 17 LAN behavior
  was not exercised by a full setup/bridge run on a real phone.
- **No discovery or background service for LAN.** The LAN transport adds no mDNS/NSD advertisement and no
  foreground service. It does not keep the app process alive or run in the background on its own; if Android stops
  the app, the app reconnects when it runs again. The phone helper still runs under adb shell and depends on
  Wireless debugging staying on (a phone restart stops it until Wireless debugging is on, the same network is
  reachable, and the computer is unlocked once).
- **One phone and one computer.** A second phone is refused unless you confirm taking the pairing over: in LAN
  mode the host's setup asks before a pin is replaced and the phone asks before forgetting its current computer;
  cancelling changes nothing. Replacing the phone revokes the old `app.crt` and `bridge.crt` pins and closes the
  old phone's live sessions; setup refreshes `bridge.crt` from the new phone and waits for a fresh app connection.
  There is no separate "revoke" command: replacing the pinned phone certificate in setup or uninstalling removes
  the pins (`app.crt`, `bridge.crt`). A removed or replaced pin no longer connects. QR tokens are single-use,
  short-lived (issued with a 10-minute expiry; setup waits 5 minutes and then clears it) and wrong/expired tokens
  are refused. The host accepts the phone certificate atomically as `app.crt` before replying `OK`; no
  `pair-phone.crt` state file is written (a legacy one is removed). `pair.json` is active only in LAN mode, and
  stale/expired records are cleaned; Tailscale mode never uses the pairing context. Pairing refusals are logged
  as rate-limited fixed forms, and each source address has at most 8 enrollment connections for one pairing
  record.
- **Key file modes:** Setup creates its TLS, signing and adb keys mode 600 and sets an existing link key and adb
  key to 600 when it uses them (the signing tool refuses a readable key). The service loads the link key without
  re-checking its mode; keep `~/.config/pocketside/link/computer.key` and `adb/.android/adbkey` mode 600 if you
  copy or restore them. `host.id`, `pair.json` (only active in LAN mode) and `app.crt` are mode 600.
- **Tailscale is the default transport, not required in LAN mode.** Tailscale on both devices signed in with the
  same account is required for the default transport; setup skips the `tailscale` package check in LAN mode. The
  `internet` option still requires Tailscale on both even when `link` is `lan` (install it for that option).
- **LAN QR payload limits.** Setup emits one `ep=IPv4:port` endpoint (the first LAN address); the phone parser
  accepts 1-4 ordered endpoints but only RFC1918 (`10/8`, `172.16/12`, `192.168/16`) or link-local (`169.254/16`)
  endpoints. Loopback, public, CGNAT, multicast, broadcast and unspecified addresses are rejected in production;
  loopback is accepted only by the sealed tests. During pairing the phone tries endpoints in order; once PAIR
  bytes are sent it never retries the token to a later endpoint. It stores the ordered list, but the current app
  link and helper dial the stored first host/port only (no endpoint failover or automatic refresh). The phone app
  has no built-in camera QR scanner; a `pocketside://pair` deep link or pasted link only fills the **Connect to
  your computer** screen and asks for an explicit **Pair** tap before any socket or token is sent (no
  auto-enrollment from the VIEW intent).
- Taking this computer off the phone's list of paired devices works only on exactly one match; otherwise uninstall
  names the entry to remove by hand. Other Android versions were not tried for that removal.
- **Developer options and Wireless debugging** are turned off by you on the phone after uninstall; Pocketside
  does not turn them off.

## Browser install, Android gates and signing (0.2.0)

- **Browser install is not silent and does not remove adb.** Android requires the user to open the downloaded APK,
  allow **Install unknown apps** for that browser (a Settings round-trip), tap **Install**, and handle any Play
  Protect/Auto Blocker prompt. The signed 0.2.0 APK is available on the download page for manual browser install;
  setup's app step still pushes an app signed on this computer over adb, and the wizard shows no install QR. The
  computer setup still needs Wireless debugging and adb over the local network to pair the phone and
  install/start the helper. Features that need the helper (screen, alerts, sharing, options) still need that
  setup; a browser-installed app alone does not complete setup.
- **Google Play Protect** may warn, block or scan apps from outside the Play Store and may send app details (and
  related device/network information) to Google. It can also be turned on/off or configured by the user/device
  policy. This is Android's security service, not Pocketside telemetry; Pocketside cannot bypass it and does not
  claim the phone makes no contact with Google.
- **Samsung Auto Blocker** (on by default on some One UI 6.1.1+ devices) can block installs from outside Galaxy
  Store/Google Play and can block updates of a sideloaded app while enabled. The user may have to turn it off
  temporarily and back on; Pocketside cannot change it.
- **Restricted settings (Android 13+):** a freshly sideloaded app's notification access may be greyed out until
  Settings > Apps > Pocketside > three-dot menu > **Allow restricted settings** is used. Setup/wizard lists the
  taps; the app cannot grant this itself. Other OEM settings paths differ and were not tested.
- **Android Developer Verification:** Google has said verification requirements begin for participating app
  stores in Brazil, Indonesia, Singapore and Thailand from September 2026, with global expansion to all apps on
  certified Android devices announced for 2027. Unregistered apps can be blocked on certified devices; Google
  describes a one-time advanced flow that may include a 24-hour security delay. Requirements/dates vary by
  region/device and can change. Pocketside gives no bypass advice; verify current Google help and register the
  publisher before any region requires it. The exact behavior on the tested phone has not been recorded.
- **Publisher signing and migration:** the 0.2.0 browser APK uses one offline publisher key (EC P-256, APK
  Signature Scheme v2; verification accepts only a single v2 signer block). The key may be encrypted at rest
  (`--encrypted`), with the passphrase read from the file named by `POCKETSIDE_KEY_PASSPHRASE_FILE`; the
  repository pins the publisher certificate fingerprint in `phone/publisher.sha256`. Android cannot update a
  0.1.x app signed on each computer with it in place, and v2 has no proof-of-rotation lineage for many unrelated
  local keys; uninstall the old app (which erases its app data and old pairing), install the 0.2.0 APK, and
  re-pair. The package ID stays `io.github.harbor_initiative.pocketside`; downgrade is refused by Android. A
  locally signed adb-pushed app and the publisher-signed APK also cannot update each other in place. Losing the
  publisher key means every installed 0.2.0 app must be uninstalled/reinstalled under a new key. The app does not
  check which key signed it; the computer detects the installed certificate against its local key and the pinned
  publisher fingerprint. The real-phone migration and `INSTALL_FAILED_UPDATE_INCOMPATIBLE` handling still need
  the proof sitting.
  `pocketside uninstall` removes the app only when it is signed with this computer's key; a browser-installed
  publisher-signed app is left in place and named, so remove it by hand on the phone (Settings > Apps >
  Pocketside > Uninstall), which also erases its app data and pairing.
- **Hosted static page (0.2.0):** `https://pocketside.porb.dev/` serves the signed 0.2.0 page and release files
  (`latest.json` has `"signed": true`, version `0.2.0`); the repository `v0.2.0` release is published. The
  page is static and has no JavaScript; server/TLS/system operational logs outside the site block are still
  possible and are not used for analytics. The publisher key and its backups are offline (the key may be
  encrypted at rest); only the public certificate/fingerprint, pinned `phone/publisher.sha256` and signed
  artifacts go on the host.

## Alerts, login codes and clipboard

- **Codes right and older Android:** switching `codes` on/off runs `pocketside setup rights --auto` in the
  background over Pocketside's own adb server. On Android 15+ it grants or revokes
  `RECEIVE_SENSITIVE_NOTIFICATIONS` (taking the notification listener off and giving it again around the change),
  so with `codes` off the app cannot read code text. On Android 14 and lower that right does not exist:
  **alert texts reach your own computer first** — the phone app still sends notification titles and texts to
  your computer over the link, the computer drops code-like title and text on arrival, the app does not filter
  them before sending, and no warning is shown about hidden codes.
- **Login-code detector:** measured once on unseen made-up messages and public real forms: about **8% of codes
  are missed** (15 of 180) and about **2% of non-code messages are wrongly taken** (4 of 220), with no wrong number
  in the last set. Aim was 10% and 5%. Real forms: 7% missed, 0% wrongly taken.
  - Example that is **wrong** by design: `519204 is your code … Enter code: 482913` gives the second number.
  - Kinds still missed: a bank's TAN with the amount and receiver between the word and the number;
    "confirm/approve ... with N" (de/en/pt); "security code for your account: X4M9P2" (some languages); "N is your
    verification PIN" with a further sentence; some one-time words (German "Einmal...", Italian "usa e getta").
  - Kinds wrongly taken: a hotel confirmation number (en/fr), a game's gift code, a ticket number beside "PIN".
  - The test sets are used up; later changes are only checked for not getting worse. A code with `codes` off is
    replaced by "A login code. Look at your phone."; the state has only `code: true`.
- With `codes` on, the code itself appears only in the alert's own pop-up. The state stores "A login code from
  APP". "Copy code" puts it on the clipboard for 60 s with the sensitive hint; a clipboard manager that ignores
  the hint may keep it. Copying while the computer is locked says "Unlock the computer to copy it."
- **Alert state:** while this computer is unlocked, alert titles and texts are in `state.json` (mode 600), readable
  by any program of the same user. The state file stays under 120,000 characters; the oldest alerts go first.
- **Clipboard:** off by default. With it on, any program of the same user can read the clipboard; text marked
  sensitive by a password manager never crosses. Text copied while the phone is disconnected (or the computer
  locked) is **not queued and not sent when the connection returns**. The limit is 100 KB; longer text is refused
  with a sentence. A Wayland `wl-copy` that serves a copy in the background is normal; nothing runs
  `wl-copy --clear`.
- **Replies:** off by default; any program of the same user can send one when on. Replies are only for alerts that
  allow them; the alert is checked again before sending.
- **Sharing from the phone:** off by default (`save`, `links`, `clipboard` off). A shared file waits in `held/`
  (at most 20 files and 1 GB), asks "Save?"/"No", and goes after 10 minutes. Text and links are never written;
  they stay in memory. While the computer is locked, nothing is named; after unlocking it is told once.
- **Login-code supports only the languages/forms in the detector's word tables**; none of the sets is a proof for
  all messages.

## Core switches, keyboard and dock

- **Bar while locked:** while the computer is locked the bar opens no panel or menu and its tiles and rows do
  nothing except closing the phone's window; option windows are hidden. The `ring` command (`pocketside ring
  on|off`) still works while locked, but its tile and menu row cannot be used until unlock.
- **A key bound by code in your own Hyprland settings is only seen once Hyprland has loaded it.** A key you
  already gave another meaning is left alone and named; Omarchy's own meaning of a key stays outside the phone
  window.
- **Keyboard shortcuts** (`keys`) need the phone's window focused for the in-window shortcuts; the four from
  anywhere (`0`, `J`, `G`, `Q`) work while the computer is unlocked. `Q` opens quick add only with the `add`
  option on. No test could press the real shortcuts on a real keyboard; that check is in the phone sitting.
- **Dock icon** (`dock`) uses `omarchy dock pin/unpin`; unpinning can leave `shell.json` in another layout, named
  as a possible leftover.

## Options

### `lock` — Unlock from here

- **Android 16 or newer.** Android 14 and 15 lack the lock listener this option needs; those phones show the
  option as "Not possible on this phone" and the phone's window waits on the swipe page.
- The PIN is typed on this computer for one try and is never kept; there is no "keep PIN" or "open by itself"
  session. Android's own waiting time and lockout apply. A wrong PIN empties the field; after the last try it says
  "Unlock it on the phone."
- A pattern lock, a call, a locked SIM or no tries left: unlock on the phone. A swipe-only phone counts as
  unlocked; nothing is dismissed, and the window shows the swipe page and waits. The lock card is hidden and its
  command is refused while this computer is locked.
- If Android asks for the PIN after a restart or every three days, the card says so.
- `dismissKeyguard` is allowed only in `options/lock/phone/LockDevice.java`, behind one function that itself
  checks `locked && secure`; on a secure phone it shows the PIN page and dismisses nothing. It is never called on a
  swipe page; the build refuses it in every other dex.
- **Limit:** copies of the PIN that the card's text, the socket line and the JSON strings on both sides hold
  cannot all be wiped from memory; the PIN is in no log, state file, event line or file. Core dumps and ptrace are
  off.
- No timer, task or child at rest on the computer; the phone looks at its lock once a second only for at most
  60 s after a lock page is asked. The lock card's memory is under 1 MB over the core; dex under 60 KB.

### `apps` — Alerts open here

- **Android 16 or newer**; on Android 14/15 it is "Not possible on this phone".
- Opens the alert's app on a second screen of the phone, without sound. Screens that forbid pictures (banking
  apps, login codes) stay black. The phone must be unlocked (or unlocked with `lock`); the computer must be
  unlocked. A swipe-only phone counts as unlocked: whoever picks up such a phone, or sits at this computer while
  it is unlocked, sees the alert's app.
- Android does not guard an app window: the option's own check decides immediately before starting; a missing
  part, a fault or any answer but a clear yes starts nothing. A second click while a window is up switches the
  same window to the newer alert; a click within 0.8 s of the window ending opens a new one.
- Any same-user program can send `app open` while the computer is unlocked.
- One window at a time; an app window gives way to the phone window. Computer memory is like the phone window
  (one scrcpy); a watch each second here and each 0.5 s on the phone while a window is up; dex under 60 KB.
- A locked phone without `lock` says "Open your phone first."

### `camera` — Use the phone as a camera

- **Not over the phone's hotspot.** The camera needs the phone on Wi-Fi and this computer's default route on Wi-Fi
  or a cable; the phone's hotspot counts as not home and is refused with "For the camera, put your phone and this
  computer on the same Wi-Fi." Put both on the **same Wi-Fi** (or this computer on a cable on the same local
  network).
- Any same-user program can send `camera on` while the computer is unlocked; the phone notice and this computer's
  sign both have Stop and cannot be switched off as a feature. The camera stays off until both are confirmed.
- No "nearness" stop: the camera goes on while the phone is carried away until you stop it. It ends by itself if
  nothing uses the picture for 2 minutes ("Your phone's camera is off: nothing was using it."), after 2 hours
  ("... after 2 hours."), or if the phone is too warm, its battery is too low, another app takes the camera, or
  policy refuses it. A break inside one "on" starts again; twice failed or stalled within 30 s ends it. The bar's
  camera tile and rows are gated while this computer is locked.
- Requires hardware H.264 decoding (VA-API); without it: "This computer's graphics chip can't decode the camera
  picture, so the camera stays off." The program is compiled on your computer from source (`gcc`, `pkgconf`,
  `ffmpeg`, `libva`, `pipewire`, `bubblewrap`); no binary is shipped.
- The decoder runs in a bubblewrap box with no network and read-only system. **Limit:** the box can still talk to
  PipeWire, and the exact binds are not checked by code. Program under 200 MB; beat 2 s; sign look 3 s; after
  off the dark program may stay up to 1 hour while something looks. CPU figures are not measured.
- 1280×720, 30 frames/s, 4 Mbit/s; phone notice and wake lock only while on. First time opens the "Set up your
  browser" page.
- The camera program's build is per computer; not tested on another computer.

### `kit` — Testing kit

- Off by default. Installs an `.apk` only after a card showing the app's own label, package, version, signer
  fingerprint and whether the signer is new/same/different; "Just send" or no answer leaves the file in the
  phone's Downloads. `-t` (test-only) only for a file marked as a test build, after "Test build" on the card.
  A locked phone installs nothing.
- A same-user program can send an `.apk` (the card still stands) or send `door PORT` without a press. A same-user
  program can open a door by sending the command; nothing is remembered and no new port opens by itself. A door
  still open when the link drops is kept only if the link returns within 75 s; otherwise it closes and needs a
  new press. The Testing page states: "While a door is open, every web page open in the phone's browser can
  reach that port."
- **Locking this computer** cancels a door press still on its way and opens no new door. An open door closes after
  10 minutes with no byte while the computer is locked ("... this computer is locked."), after 30 minutes with no
  byte, or after 8 hours at most.
- A listener owned by root can be opened by a press on a page in front (the owner of a root listener is not you).
  At most 3 doors, 16 live connections, 32 waiting, 32 KB buffers.
- Ports refused for doors: 47561 and the port in `settings.json`, 5037, 5041, 5555, 9222, 9229, 2375, 2376, 2379,
  5984, 6443, 9200, 10250, 11434, 15672, 8384.
- App logs may contain private text; 200 lines at start, queue 1 MB on the phone, 256 K characters on the
  computer. Dark mode/text size are put back when the option stops; if the helper is gone the phone restores its
  look 75 s after the computer is gone. Installed apps stay; they are yours.
- Needs `xdg-terminal-exec`; dex under 120 KB.

### `paper` — Photos to PDF

- Runs on this computer only: `tesseract`, `tesseract-data-eng`, `tesseract-data-osd`, `imagemagick`,
  `bubblewrap`, `poppler` (`pdfunite`). Nothing is sent anywhere.
- 20 pages at most; one choice at a time; photo 600 MB; JPEG 30 MB; PDF 50 MB; 64 MB kept free; 300 s plus
  120 s a page; 150 s a program. HEIC cannot be read. Hard words can give "Saved as a PDF. No words could be
  read." or "Reading it took too long, so not all its words can be found."
- Locking the computer drops the choice; a running job goes on and its result is said after unlock without a file
  name. Scratch is removed after each job and at each start.

### `music` — Phone music here

- Needs the app (`music`); titles appear in this computer's media controls and on a shared screen. Its bar `Line`
  under the tiles has previous/play/pause/next and is hidden while locked or not connected. Any program on the
  session bus can read the titles and press the keys, as with any MPRIS player. The player disappears while
  locked, paused for 10 minutes, or when the phone/app/link is away; it comes back after unlocking. Memory under
  1 MB; no timer at rest.

### `quiet` — Quiet my phone too

- Needs the app. Do Not Disturb here puts the phone quiet through a lease (1,800 s, renewed every 600 s); calls
  won't ring on the phone while it lasts (the phone's own Do Not Disturb is never touched). The first time a card
  says "Your phone is quiet too. Calls won't ring." with [Keep it ringing], which switches the option off; that
  card and the no-access card "Your phone couldn't go quiet. Run pocketside setup." use the core pop-up default
  of 8 s.
- On lock, sleep or a normal service stop the lease is cut to 120 s (not ended); when the phone is away, the
  network gone or the service killed, the phone ends quiet by itself when the lease runs out (at most 30
  minutes). A lease from before a restart is cut to 120 s, not ended.
- **Calls and quiet:** calls do not change this lease. Call cards show through Do Not Disturb under the shell's
  action name `omarchy-action`, but if Do Not Disturb is on here the phone may be quiet because you chose this
  option; calls won't ring while Quiet lasts. If you want calls to ring, switch `quiet` off.

### `ring` — Find my phone

- Needs the app; rings at alarm volume for 30 s and puts the previous alarm volume back, also on silent. Works
  while the phone is locked and shows nothing private. The `pocketside ring on|off` command also works while the
  computer is locked, but the bar's tile and menu row cannot be used until unlock. No timer at rest.

### `dial` — Call numbers on the phone

- Needs `xdg-utils` (`xdg-mime`). A `tel:` link asks first and opens the phone's dialler; it never places a call.
  The number is sent on standard input and is in no log. Only becomes the default `tel:` handler where there was
  none; another program's default stays. A same-user program can send `dial` (it still asks / goes to dialler).
- The answer may take up to 20 s (a sleeping phone wakes first); cards last 60 s and are dropped when the computer
  locks.

### `battery` — Phone battery notices

- Low at 15% or less and not charging; again only after it has been over 25%. Charged at 100%, or resting 20
  minutes at 80, 85, 90 or 95 (a charge limit). "You left your phone" needs NetworkManager (`nmcli`) and works
  only when this computer has been on another Wi-Fi for 3 minutes while the phone stayed on the shared network
  for 10 minutes and that network is not in sight. No network name crosses the link or is stored; the phone uses
  HMAC marks and the key is new at each service start. The local network name is kept in memory only and appears
  only in the unlock-only notice.
- Notices wait while the computer is locked, Do Not Disturb, full screen, or alerts paused, and are shown later
  only if still true. No timer while the battery is mid-range and the network does not change.

### `folio` — Send to Phone in Folio

- Needs `folio`. Adds a "Send to Phone" menu entry for chosen files (not folders); an `.apk` goes to `kit` when
  that option is on. Option off/uninstall removes the entry. No timer or process.

### `add` — Quick add

- **Android 16 or newer** (`android: [36, 37]`), and only where Samsung One UI's stock Clock, Reminder, Calendar and
  Notes apps answer (other makers' apps are not supported); below 36 the option says "add isn't
  possible on this phone." English fixed lines; no repeat rules;
  events and notes have no undo. A title may be empty only for timers and alarms; a reminder start may be null
  only when `allDay` is false; all-day times have hour/minute 0; event end is after start and at most 366 days
  later (all-day at least the start day).
- Limits: title 200 bytes, note 4,000 bytes, shown line 300 code points, order JSON 12,000 bytes; timer 1 s to
  24 h; alarm start within +24 h; dates from yesterday to 10 years ahead; one order per 2 s, 30 an hour; at most
  one request on its way; 8 s answer + 60 s late; 5 handles / 100 answers per helper run kept 60 s; Undo card
  60 s; phone runs one program at a time (7 s, 64 KB output, killed at 10 s; wake lock at most 8 s); no timer at
  rest. The hidden app-function stack uses fixed ids and one program per action.
- A same-user program can make a reminder/timer/alarm/event/note and undo a timer/alarm/reminder made in this
  session; it cannot delete arbitrary items, open, call or pay. Words and lines stay in memory only (never in
  state, log, file name, argument or error).

### `search` — Find a photo

- **Samsung One UI's Gallery app only, Android 16 or newer** (`android: [36, 37]`; other makers' apps are not
  supported), no code for Android 14/15 (not possible, "search isn't possible on this phone."). English words are
  not required (the Gallery decides). The word goes
  only to the phone's Gallery and is not kept in state, logs, file names, arguments or errors.
- Limits: word 60 code points; 24 items; total 0-1,000; Gallery names at most 50 ("N of M+"); 15 s whole search;
  preview 200 KB; helper program 7 s, 64 KB output, one at a time; list forgotten 10 minutes after the last list;
  no timer at rest. A locked phone returns `locked` and no picture; the phone is asked before the program, after
  it and before the first preview line. The Gallery's answer is walked with limits (depth 8, 5,000 values, link
  80, whole ids, 60 numbers, pictures only).
- **Where the field is:** the search field is in the option's `Line` under the tiles, with the search button in
  `PhotosHead`. It is not in the photos head, because a field with its messages needs the taller Line place. `/`
  on the main page or the magnifier opens it; Enter searches; Tab/Down goes to the tiles; x/Esc closes it.
- A same-user program can send `search` with a word and `photo get/fetch` of a found picture while the computer
  is unlocked; the word goes only to the phone's Gallery. Previews live under `RUN/search` and drop with the
  list (10 minutes, lock, phone loss, stop).

### `judge` — What needs me?

- **Android 14 to 17 for the option** (`android: [34, 37]`; below 14 "judge isn't possible on this phone."),
  with only the tested phone's speed and heat known. The model (2.8 GB) and nine programs are **fetched by
  you**, not by Pocketside, and checked against the pinned names, sizes and SHA-256 in `phone/model.json`
  (sources and checksums in [options.md](options.md)); the product downloads nothing. **All 12 pinned files**
  must be in the local model folder (the weight, nine programs, and the two licence source files `LICENSE` and
  `Apache-2.0.txt`; the old 10-payload + `NOTICE.txt` layout fails naming the missing licences). `model get`
  only checks and downloads nothing; `model put` copies the 10 payload files, builds `NOTICE.txt` and writes
  `model.sums` last (11 lines); `model remove` takes the phone's closed list off and leaves unknown/licence
  files named. The local copy is the same size; the phone needs 1 GB free beyond the model. Without the model
  on the phone the option is on but not ready with `judge_model`: "The model isn't on your phone. Run: pocketside
  model put".
- Limits: 25 alerts / 7,600 bytes per look; 115 s whole look; 40 s load, 105 s press; heat 39 °C refuse / 43 °C
  stop; battery under 20% and not charging; Android saver; call in progress; phone memory below
  model + 512 MB refused; unreadable memory is not refused (phone `Bridge.log` fixed word `memory unknown`,
  answer field `memory: "unknown"`, service log `judge look unknown`); 4 threads from the phone's online/fast
  cores; wake lock ≤120 s; failure line 60 s; no other languages; only the question's kinds; nothing between
  presses; no timer at rest. Marks are guesses and can miss. Alert text goes to the model as input; a
  prompt-injection filter removes sentences that try to order the sorter, and marks never cause an action. Any
  same-user program can press `judge` and read the marks from the state while unlocked; marks are salted hashes
  in memory only, cleared on lock, clear, restart and option off.
- The model and programs live in `~/.local/share/pocketside/model/` and on the phone; uninstall sweeps the local
  pinned copy and the phone folder files by the pinned list (unknown files you put there stay; downloads
  elsewhere stay).

### `calls` — Calls on the phone

- Needs **Bluetooth hands-free (BlueZ/HFP) and PipeWire Telephony**, one phone, and root system files installed by
  `sudo pocketside system calls` (which needs your password): `/usr/local/lib/pocketside/boot-block.sh` (755),
  `/etc/pocketside/phone-bt` (600, the phone's address),
  `/etc/systemd/system/pocketside-boot-block.service` (644) and
  `/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf` (644, device-scoped only). Their sources are
  checked against `system/SHA256SUMS` before copy and each placed file is recorded as kind `root`.
  `sudo pocketside system calls --undo` reads `phone-bt` then
  `STATE/calls.json`, unblocks the phone in BlueZ, disables the boot unit, and removes exactly the recorded files
  (a changed file is left and named; with no valid address it refuses and leaves files and records). Uninstall
  refuses while any root file is recorded.
- No answering here and no call sound here: `call answer-here`, `mute` and `unmute` always refuse with the
  on-phone sentence; no Answer call exists; `RejectSCO` is always true and a device-scoped WirePlumber rule
  refuses call sound for this phone only (never a global rule, never another headset or speaker). Chat-app calls
  need our app; a call that neither the link nor the app shows is unknown.
- Not tested on another Bluetooth chip or phone. The installed WirePlumber path/version and the device-scoped
  property were not verified on the installed system; if the fixed rule file is missing or does not match this phone's card, or the
  address is missing, the option is not ready (`rule_missing`) and says "Calls aren't set up on this computer:
  the sound rule is missing."
- While the computer is locked or asleep (and while stopping or unknown), the phone's Bluetooth link is blocked
  in BlueZ and disconnected; unlock unblocks and reconnects. A guard socket (`RUN/guard.sock`, 600, user only)
  answers `status` (`held`/`free`) and `lease` (`ok held`/`ok free`/`no`); the lease lasts 90 s while locked then
  a 60 s cool, and a closed connection gives it back. Wait sequence 1, 10, 30, 60, 120, 300, 600 s; gap 5 s;
  stable 60 s; a logind delay inhibitor lets go before sleep; lock-screen probes 1, 3, 10 s; card 30 s; pairing
  10 s; hold 2 s; revive 3 s; watchers only at rest. A call that vanishes without ending is not treated as a
  hang-up; link loss, lock, restart or switching off never hangs up.
- **Switching `calls` off leaves the phone blocked in BlueZ** until switched on again or `sudo pocketside system
  calls --undo`.
- **Do Not Disturb:** a call card and an answer to your own press show through DND and over a full screen under
  the shell's action name `omarchy-action`; paused alerts do not hide it. The phone's own Do Not Disturb is never
  changed by calls; the `quiet` option's lease stays your choice (so calls won't ring while it lasts).
- Any same-user program can send `call ID decline|hangup` while unlocked and read the caller name/number from the
  state; `show`, `answer-phone`, refusals and state are all that an ID can reach. No address, number or caller
  name goes in the log, event line, file or argument, and no name/number is in the state, pop-up, card or glyph
  while this computer is locked.

### `internet` — Phone internet

- Needs Tailscale on both (even when the link transport is LAN), NetworkManager, UFW (or the route stays off with
  a sentence), and root system files installed by `sudo pocketside system internet` (password and a terminal
  required, because first install prints
  the beacon secret once). To test whether the computer has internet, while the option is on it requests Google's
  connectivity-check URL `http://connectivitycheck.gstatic.com/generate_204` (plain HTTP) and Cloudflare's trace URL
  `https://1.1.1.1/cdn-cgi/trace` (HTTPS), which reveal the computer's IP address to those services; nothing is
  requested while the option is off. The five fixed files are the three profiles
  `/etc/NetworkManager/system-connections/pocketside-{pan,hotspot,beacon}.nmconnection` (root 600), the
  dispatcher   `/etc/NetworkManager/dispatcher.d/90-pocketside-internet` and firewall helper
  `/usr/local/lib/pocketside/internet-fw.sh` (root 755); their sources are checked against `system/SHA256SUMS`
  and each placed file is recorded before copy. `sudo pocketside system internet --undo` removes those
  files/records and only the UFW rules for its three fixed `pocketside-*` connections (never another `pocketside-*`
  rule or a Tailscale interface), leaving a changed file named. Rules are per-interface DHCP (67/68 UDP) and DNS
  (53 UDP/TCP) only for those connections, removed on down and `--undo`; never a global port, never 47561, never
  Tailscale's interface. The NetworkManager beacon profile uses shared mode, which enables IPv4 forwarding/NAT on
  that beacon interface while armed; the firewall helper itself adds no forwarding rules. If UFW cannot scope by
  interface, the route stays off with a sentence.
- One phone. Routes in order: Bluetooth PAN, the phone's hotspot, then the computer's own temporary Wi-Fi beacon
  (random SSID/key generated once at system install and printed once in the terminal; the person joins it on the
  phone by hand; no adb Wi-Fi credential push), then Bluetooth-only internet (slow) as the last try. Arming needs
  the phone reachable on the same Wi-Fi **or** the phone joined to the beacon by hand; a phone that has never
  shared a network cannot be armed automatically. Hotspot SSID/key are read over adb when Android exposes them,
  else asked once in the terminal and written to `RUN/internet-install.conf` (600) for root `system internet` to
  read and delete; never in `internet.json`, state or logs.
- Bluetooth-only internet (slow; the tile says `Slow`) is the last try; it shares the calls link's lease and has a
  90 s locked limit. Auto switch after 20 s with no network or 40 s of Wi-Fi with no internet; return waits 120,
  300, 900, 1800 s; backoff 60, 180, 600, 1800 s; busy rate 40,000 B/s or return wait over 900 s; manual press
  0.7 s guard; Cancel cancels only a manual switch (an automatic switch refuses a manual press with "The internet
  is already being switched. Try again in a moment."). Helper hotspot idles off after 150 s unseen or 180 s used
  and leaves a person's own hotspot alone.
- Android 14 to 17 for the phone helper (`android: [34,37]`, no dex), with the hotspot start method verified on
  one tested Android build only; the fixed transaction form is allowed only on SDK 37 and a generic tethering
  command is tried first. Helper scripts live in `/data/local/tmp/pocketside/internet/` (folder 700, scripts 700,
  key 600, log inside that folder with fixed words only, capped at 100 KB / last 200 lines); the listener is only on the phone's Bluetooth
  PAN address, port 47555, one connection at a time (6 s read), and takes `status`/`on`/`off` with the exact
  double SHA-256 proof (32-hex nonce, 64-hex proof; no HMAC). Arming uses setup's own adb server on 5041, exact
  serial and `ro.serialno`, a new 64-hex key per arm, scripts/key over standard input, and `kill-server` in every
  ending; never port 5037.
- Month byte counts only while on the hotspot (counters of the hotspot interface). No IPv6 promise; no fixed
  numbers outside the tested build. Not tested on a clean account, another computer or another phone. The
  installed NetworkManager profile syntax and UFW scoping rules were not verified on a fresh Omarchy computer.
- Any same-user program can send `internet phone|wifi|cancel`; it cannot open a port or make a profile. No
  network name, hotspot key, beacon key or address is in the state, pop-up, log or notification; `STATE/internet.json`
  (600) holds key, Bluetooth address and month bytes only.
- At rest (option on, network unchanged) one 60 s timer, no child, no adb, no socket; while switching a short
  child and own adb server (killed after use); while on hotspot 4 s/20 s timer and month counting.
