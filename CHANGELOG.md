# Changelog

## Planned for the next minor release (0.2.0)

- Graphical computer-side onboarding with a QR code/link to download the phone app and help connect a phone
  (0.1.0 keeps the guided terminal `pocketside setup`).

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
