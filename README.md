# Pocketside

Shows your Android phone in the Omarchy bar: battery, alerts, screen, sound and shared files, on this computer.
Publisher: **HARBOR Initiative**. Licence: **MIT + No Capture License (MITNC-1.1)**, source-available and not OSI
open source; see [Licence](#licence).

**Documentation:** [Setup guide](docs/setup.md) · [Options](docs/options.md) · [Privacy](docs/privacy.md) ·
[Security](docs/security.md) · [Media gallery](docs/media/README.md) · [Known limits](docs/limits.md) ·
[Uninstall](docs/uninstall.md) · [Protocol](docs/protocol.md) · [Changelog](CHANGELOG.md) ·
[Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Third-party notices](THIRD-PARTY.md).

![Pocketside panel showing an example phone connected at 80%, Clipboard and Sound tiles and example alerts](preview.png)

*Pocketside panel with made-up data: Example phone at 80%, Clipboard and Sound tiles, and example alerts. See the
[media gallery](docs/media/README.md) for all previews, full videos and provenance.*

> **Removing Pocketside?** From the plugin folder (`~/.config/omarchy/plugins/harbor-initiative.pocketside`) run
> `pocketside uninstall` **before** `omarchy plugin remove harbor-initiative.pocketside`. Omarchy's
> `plugin remove` deletes only the plugin folder and runs no hook: the service, installed copy, keys, desktop
> entry, dock icon, window rules and everything on the phone would otherwise stay behind. `pocketside uninstall`
> names exactly what it left.

**Releases are experimental.** The latest published release, 0.2.0, has only ever been tested on one Android
phone with Android 17 and one Omarchy computer. Other phones, Android 14 to 16 on a real phone, Omarchy 4.5 and
non-English phones or computers are untested. The opt-in LAN transport and QR pairing are covered by the sealed
tests; the product QR pairing and Android 17 local-network permission were validated on a real phone in 0.1.1,
but a full setup/bridge run and long background use have not run yet. The 0.2.0 wizard, browser install,
publisher-signed APK, 0.1.x-to-0.2.0 migration and hosted page have not completed the real-phone proof, and
camera QR scanning is not implemented. See [Known limits](docs/limits.md).

**0.2.0 onboarding and release files.** 0.2.0 adds the graphical onboarding wizard, a publisher-signed phone APK
on the static page <https://pocketside.porb.dev/>, and a one-time migration path from 0.1.x per-computer signing
(uninstall the old app, install 0.2.0, re-pair). It is published as the GitHub release `v0.2.0`, with 0.1.1 as
the previous release. `phone/release.json` names the phone archive for this release,
`pocketside-phone-0.2.0.zip` (507,952 bytes, SHA-256 `39376233…0f5811`), hosted in that release.
`phone/download.json` and the site's `latest.json` carry the signed schema-1 0.2.0 metadata (147,766 bytes, APK
SHA-256 and publisher certificate fingerprint), with the publisher certificate fingerprint pinned in
`phone/publisher.sha256`.

**Everything in one release.** The first release contains the core and every option (lock card, app windows,
camera, testing kit, Photos to PDF, small helpers, calls, internet, quick add, photo search, "What needs me?").
Only the core works after setup; every option is off until you switch it on.

**Status of this tree.** The core, the opt-in LAN transport with QR pairing, all sixteen options (`lock`,
`apps`, `camera`, `kit`, `paper`, `music`, `quiet`, `ring`, `dial`, `battery`, `folio`, `add`, `search`, `judge`,
`calls`, `internet`), and the 0.2.0 onboarding backend and wizard overlay are implemented and covered by the
sealed tests (a made-up phone and stand-ins); several options, a full LAN setup/bridge run and the new onboarding
signing/hosting/browser flows are untested on a real device. See [Known limits](docs/limits.md).

**Releases and updates.** `omarchy plugin update` clones and fast-forwards mutable upstream `HEAD`; it does not
check a tag or signature. Read `git log` and the tags in the plugin folder before updating.

## Contents

- [Preview](#preview)
- [Requirements](#requirements)
- [Install](#install)
- [First-run setup](#first-run-setup)
- [What each switch does](#what-each-switch-does)
- [Settings](#settings)
- [Privacy and security](#privacy-and-security)
- [Known limits](#known-limits)
- [Troubleshooting](#troubleshooting)
- [Update](#update)
- [Uninstall](#uninstall)
- [Licence](#licence)
- [Development](#development)

## Preview

These stills show the real 0.2.0 interface against synthetic state and made-up data; the full-resolution silent
videos are hosted separately. See the [media gallery](docs/media/README.md) for all 24 previews, captions,
budgets and provenance, and [docs/options.md](docs/options.md) for all 16 option videos (each with a preview
under its option heading).

<img src="docs/media/previews/core-bar-panel.webp" alt="Pocketside bar item with 82% and 5 alerts beside the Demo Phone panel, quick tiles and example alerts" width="420">

*Bar item and open panel with made-up data: Demo Phone at 82%, quick tiles and example alerts. [Full video (MP4, 1080p, 9.57 s, 101,904 bytes)](https://pocketside.porb.dev/media/v1/videos/core-bar-panel.mp4).*

<img src="docs/media/previews/core-alerts.webp" alt="Pocketside panel with the Demo Chat alert expanded, showing Reply, Open on phone, Silence app and Clear" width="420">

*Alert actions with made-up data: the Demo Chat alert row open on the panel with reply and clear controls. [Full video (MP4, 1080p, 9.33 s, 101,873 bytes)](https://pocketside.porb.dev/media/v1/videos/core-alerts.mp4).*

<img src="docs/media/previews/core-mirror.webp" alt="Phone mirror window showing the synthetic Harbor Demo page beside the Pocketside bar item" width="420">

*Phone mirror window with the synthetic Harbor Demo page recorded on a demo phone; made-up data only. [Full video (MP4, 1080p, 8.50 s, 239,207 bytes)](https://pocketside.porb.dev/media/v1/videos/core-mirror.mp4).*

<img src="docs/media/previews/core-shortcuts.webp" alt="Keyboard shortcuts page listing Super+Ctrl chords, anywhere keys and solo keys for Pocketside" width="420">

*Keyboard shortcuts page showing Super+Ctrl chords, anywhere keys and solo keys. [Full video (MP4, 1080p, 8.93 s, 135,872 bytes)](https://pocketside.porb.dev/media/v1/videos/core-shortcuts.mp4).*

<img src="docs/media/previews/core-files-options.webp" alt="What may it do? settings page with Picture and Options switches and short descriptions" width="420">

*What may it do? page with made-up example settings, file transfers and option switches. [Full video (MP4, 1080p, 9.77 s, 198,741 bytes)](https://pocketside.porb.dev/media/v1/videos/core-files-options.mp4).*

<img src="docs/media/previews/setup-onboarding.webp" alt="Setup wizard Connection step offering Tailscale and this local network as connection choices" width="420">

*Setup wizard Connection step; example computer and phone labels only, no live pairing. [Full video (MP4, 1080p, 13.20 s, 104,731 bytes)](https://pocketside.porb.dev/media/v1/videos/setup-onboarding.mp4).*

<img src="docs/media/previews/setup-lan-qr.webp" alt="Setup wizard LAN step with a fake QR code, paste-able example link and Copy link button" width="420">

*LAN pairing step with a made-up, non-scannable QR and a fake 192.0.2.10 link; not a working pairing code. [Full video (MP4, 1080p, 8.00 s, 129,804 bytes)](https://pocketside.porb.dev/media/v1/videos/setup-lan-qr.mp4).*

<img src="docs/media/previews/privacy-lock-card.webp" alt="Locked Pocketside panel reading Locked. Alerts are hidden., with no alert text or file names visible" width="420">

*Locked panel hiding alerts and private titles; only a generic example file notice remains visible. [Full video (MP4, 1080p, 9.80 s, 87,872 bytes)](https://pocketside.porb.dev/media/v1/videos/privacy-lock-card.mp4).*

## Requirements

- **Omarchy 4.5 or newer.** Built and checked on 4.6.3; 4.5 is untested.
- **Android 14 or newer**, tested on Android 17 only. The options `lock`, `apps`, `add` and `search` need
  **Android 16 or newer** (see [docs/limits.md](docs/limits.md)).
- **A link transport.** The default is **Tailscale on both devices**, signed in with the same account. The
  optional **LAN transport** (`link` set to `lan`) needs no Tailscale account or phone Tailscale app: the phone and
  computer must share a local network, and the phone app needs **Android 17's local-network permission** (shown as
  Nearby devices). The `internet` option still requires Tailscale on both, whichever transport is chosen.
- **scrcpy 5.0.1** is the tested version. Another version works, but setup and `pocketside check` say
  "not tested with this version".
- English texts only.

Arch packages (the rest, including `python`, comes with Omarchy):

`scrcpy`, `android-tools`, `openssl`, `avahi`, `wl-clipboard` and `tailscale`.

Setup checks the five non-Tailscale packages in LAN mode and all six in Tailscale mode (`tailscale` is skipped in LAN mode); `python` is
not in its missing-package check or install command. If any are missing, setup shows the one command and installs
nothing itself:

```
omarchy pkg add android-tools avahi openssl scrcpy tailscale wl-clipboard
```

Options that need extra programs list their packages in [docs/options.md](docs/options.md) and in the panel; they
are only needed when you switch those options on. Nothing is installed by Pocketside without showing you the
command first.

**How it connects.** The link between this computer and the phone is TLS 1.3 with pinned certificates made on the
two devices; the phone dials in. It uses one of two transports, chosen once in `settings.json`:

- `tailscale` (default): the service listens only on this computer's own Tailscale address; both devices are
  signed in to the same tailnet.
- `lan` (opt-in): the service listens only on this computer's first usable local-network IPv4 address (RFC1918 or
  link-local, never the wildcard address). No Tailscale account or phone Tailscale app is needed. When UFW is on,
  the user adds one interface- and port-scoped rule with `sudo pocketside system link`. The phone reaches the
  computer only on that same local network; there is no automatic discovery (no mDNS/NSD for the link) and no
  internet access.

The same Wi-Fi is used for adb pairing, starting the phone's helper, update and the camera; this is still true in
LAN mode. Bluetooth is used only by the `calls` and `internet` options; neither Wi-Fi nor Bluetooth is a link
transport. See [docs/setup.md](docs/setup.md) and [docs/protocol.md](docs/protocol.md).

## Install

1. Install the packages above if needed. For the default Tailscale transport, sign in to Tailscale here
   (`tailscale up`). For the opt-in LAN transport, no Tailscale sign-in is needed; choose `lan` when setup asks
   how the phone should reach this computer.
2. Add the plugin:

```
omarchy plugin add https://github.com/harbor-initiative/omarchy-pocketside --enable
```

Omarchy warns that plugins run unsandboxed with your user permissions. Pocketside's core needs no administrator
rights; only the optional `calls` and `internet` options put system files in place, and only when you run
`sudo pocketside system calls` or `sudo pocketside system internet` yourself.

After installing, the bar shows a phone with **Set up**. In the 0.2.0 release, clicking it opens the graphical
wizard (overlay in the bar, or `pocketside onboard`), and **Use terminal setup** in the wizard or menu opens
terminal setup; in the previous 0.1.1 release it opened setup in a terminal. If the
wizard surface cannot open, `pocketside onboard` prints the terminal setup command. Before the first setup has
installed the `pocketside` command, start terminal setup by hand with:
`python3 -B -I ~/.config/omarchy/plugins/harbor-initiative.pocketside/service/pocketside setup`. After setup,
`pocketside setup` re-runs it. The full guide is [docs/setup.md](docs/setup.md).

The optional `calls` and `internet` options have extra steps after you switch them on: run `pocketside setup
calls` or `pocketside setup internet`, then `sudo pocketside system calls` or `sudo pocketside system internet`
yourself (`system internet` needs a terminal because first install prints the beacon secret once). Details are in
[docs/options.md](docs/options.md) and [docs/setup.md](docs/setup.md).

## First-run setup

**The 0.2.0 release adds the graphical onboarding wizard** opened from **Set up** / **Finish setup** in the bar
or with `pocketside onboard`; the previous 0.1.1 release uses the terminal setup described below.
The wizard walks through the same resumable steps (connection mode, programs, pairing, phone app, permissions,
connect, optional features, check), shows the LAN pairing QR code drawn with the built-in encoder, and keeps
**Use terminal setup** one action away. It never runs sudo or installs packages; missing
packages and optional root system commands are shown for you to run in a terminal. Terminal setup (`pocketside
setup`) remains fully supported for scripting, repair, headless use and failure recovery.

The 0.2.0 phone app on the static page <https://pocketside.porb.dev/> is publisher-signed and can be installed
manually from the phone's browser; setup's app step still pushes an app signed on this computer over adb. The
page has no JavaScript, analytics, cookies or third-party requests and the server's Pocketside site block has no
access log configured (see [docs/privacy.md](docs/privacy.md)). `phone/download.json` holds the same signed
schema-1 metadata as the site's `latest.json` (0.2.0, versionCode 200, 147,766 bytes, APK SHA-256 and publisher
certificate fingerprint). The repository pins the publisher certificate fingerprint in
`phone/publisher.sha256`; `setup/publisher.py release` writes the signed artifacts and detached `latest.json.sig`,
and `verify` checks the whole site tree against the pin. The publisher private key is offline and may be
encrypted at rest, with the passphrase read from the file named by `POCKETSIDE_KEY_PASSPHRASE_FILE` (never from
argv). A 0.1.x app signed on your computer cannot update
in place to the publisher-signed 0.2.0 APK: uninstall the old app on the phone, install the 0.2.0 APK and re-pair.
Android may also require **Install unknown apps**, show a **Play Protect** warning (which may send app details to
Google), block the install with Samsung **Auto Blocker**, or require **Allow restricted settings** before
notification access; Android Developer Verification is an additional platform gate described in
[docs/setup.md](docs/setup.md) and [docs/limits.md](docs/limits.md). Pocketside cannot bypass these gates.

Setup is one guided session, wizard or terminal. It can be stopped at any point (Escape/Cancel in the wizard,
Ctrl+C in the terminal, exit code 130) and run again; it only does what is still missing and never pairs a second
phone silently.

1. **Programs and transport here.** Setup first asks how the phone should reach this computer:
   `How should your phone reach this computer? Enter for Tailscale, or type lan for this local network:`.
   Enter keeps Tailscale; `lan` (or `2`, `local`) chooses the local network and stores `"link": "lan"` in
   `settings.json`. The choice is asked once on a terminal; change it later with `pocketside set link lan` or
   `pocketside set link tailscale`, then `pocketside setup`. Missing packages are named with the one
   `omarchy pkg add ...` command; setup waits for you and never installs them. In Tailscale mode it checks
   Tailscale here and signed in; in LAN mode it only checks that this computer has a usable local-network address,
   and if UFW is on reminds you to run `sudo pocketside system link` (setup never adds the firewall rule itself).
2. **Pairing over wireless debugging.** This step is the same in both transports (it installs the helper and
   prepares the app path). On the phone: Settings > About phone > Software information, tap Build number seven
   times; then Settings > Developer options, turn on Wireless debugging. Both the wizard and terminal setup use
   the six-digit code from **Pair device with pairing code**: leave that page open, and setup finds the phone on
   the local network, shows the address, serial and model it announces, asks you to check it is your phone, and
   asks for the six digits the phone shows. The announced identity is not cryptographically verified; the
   six-digit code from the phone screen, checked by `adb`'s SPAKE2 pairing, is the out-of-band check, so pair
   only on a network you trust. A paired computer has full control of the phone. A computer-generated ADB
   pairing QR (`WIFI:T:ADB`) is not implemented in 0.2.0 and is listed as a later improvement in
   [docs/limits.md](docs/limits.md).
3. **Tailscale on the phone.** In the default Tailscale transport, setup checks it and says what to do if it is
   missing or signed in to another account. In LAN mode setup skips this and says `LAN is chosen, so Tailscale is
   not needed.` It never turns Tailscale on for you.
4. **What may it do?** All eight core switches start **off** (and every option too; options are switched on later
   in the panel or with `pocketside option`). Setup lists the eight switches with one sentence each; type the
   numbers to turn on, or press Enter to leave them all off.
5. **The alerts app and LAN pair code.** One question asks for the phone app and all its rights together, with
   their reasons. Type `n` to leave it out: the phone's screen still works, but alerts and sharing from the phone do
   not. You can add it later with `pocketside setup app`. In 0.1.x the app is signed with a key made on this
   computer; in 0.2.0 the browser APK from <https://pocketside.porb.dev/> is publisher-signed
   while an adb-pushed app is still signed here, and setup detects a 0.1.x app and states that it cannot update in
   place (uninstall, install 0.2.0, re-pair; app data and old pairing are erased). In LAN mode, after the app is
   installed and its rights are given (including Android 17's local-network permission), setup prints a one-time
   `pocketside://pair?...` link and draws a terminal QR code in-process (no `qrencode` program is needed; the
   0.2.0 wizard shows the same URI as a QR with a paste-able link and a **Copy link** button, which puts the link
   on the Wayland clipboard with `wl-copy --sensitive` and is not cleared automatically; clipboard managers may
   retain it). Open
   it on the phone with the camera/QR app or a link opener, or paste it into Pocketside's **Connect to your
   computer** screen. Opening a link only fills that screen and asks you to tap **Pair**; pasting it there also
   needs the **Pair** tap. Nothing is sent to the computer until you tap **Pair**: the phone then verifies the
   computer's exact certificate fingerprint, asks for local-network access if needed, and enrolls. Only RFC1918
   (`10/8`, `172.16/12`, `192.168/16`) and link-local (`169.254/16`) endpoints are accepted in a pairing link. A
   different computer already paired on the phone asks before replacing it. The token works once, has a 10-minute
   expiry, and setup clears it and stops if no phone enrolls within 5 minutes. If the phone already has a pin on
   this computer, setup asks before replacing it; replacing it revokes the old phone's app and bridge pins and
   live sessions, refreshes `bridge.crt` from the new phone and waits for a fresh app connection. The phone side
   of this flow is mapped in [docs/setup.md](docs/setup.md).
6. **Keys, service and desktop.** Setup makes this computer's key and TLS certificate, the signing key for the app,
   the installed copy under `~/.local/share/pocketside/`, the `~/.local/bin/pocketside` command, the systemd user
   service, the window rules file under `~/.local/state/omarchy/toggles/hypr/`, and the desktop entry and icon.
   It copies the helper and app to the phone, starts the helper, waits for the link, installs and grants the
   app's rights, enrolls the app over the LAN QR flow when LAN is chosen, and finishes with `pocketside check`.
   Setup's app step pushes an app signed on this computer over adb; the publisher-signed 0.2.0 APK is a separate
   manual browser install from <https://pocketside.porb.dev/>. The phone app archive still comes from
   `phone/release.json` over HTTPS with its size, SHA-256 and `SHA256SUMS` checked.

Where codes and permissions come from:

- The **pairing code** is shown by Android on the phone's *Pair device with pairing code* page. The address, serial
  and model shown before it are the phone's own announcements on the local network (not verified); the code is
  checked by `adb`'s SPAKE2 pairing. Later connections compare the phone's answer with the announced serial, not
  with a pinned identity.
- The **app rights** are granted by setup over adb after the app is installed: notification listener, no battery
  limit, its own notifications, and login-code access only when the `codes` switch is on (Android 15+). Switching
  `codes` on/off grants or revokes that login-code right at runtime through `pocketside setup rights --auto`. On
  Android 14 and lower the right does not exist: the app still sends notification text to your own computer and
  the service drops code-like text on arrival. A refused right does not stop setup; it is named with the taps that
  give it.
- The phone must be unlocked during setup for its app rights to be given. The computer must be unlocked too.

Re-run setup at any time with `pocketside setup` (or one step, e.g. `pocketside setup app`). It is safe to
repeat. `pocketside setup --build` builds the phone part from source with a JDK and Android SDK you install
yourself. Setup downloads the archive named in `phone/release.json` over https, checks its size and SHA-256 and
its `SHA256SUMS`, and signs the app locally; update uses the same release file. The archive carries `bridge.dex`,
`option-*.dex`, `app-unsigned.apk`, `LICENSE` and `SHA256SUMS`.

## What each switch does

All switches and options default to **off**; the screen, sound, alert pop-ups (no text while the computer is
locked), sending files on request and "send this page" work after setup. Change any switch with `pocketside
option NAME on|off`, or in the panel under **What may it do?** (the core switches can also be chosen in setup).
`pocketside option` lists them all.

### Core switches

| Switch | Default | What it does |
|---|---|---|
| `clipboard` | off | Text you copy goes to the other device by itself, both ways. Any program here can read it. |
| `codes` | off | Login codes that reach your phone show here too. Off hides the words of an alert that looks like one. |
| `replies` | off | You can answer alerts from this computer. Any program here can send such an answer. |
| `photos` | off | The newest photos of your phone show here, so you can send or copy them. |
| `save` | off | Files you share from your phone are saved here by themselves, without asking. |
| `links` | off | Links you share from your phone open here by themselves. |
| `keys` | off | Keyboard shortcuts for the phone's window: Super and Ctrl with a number or a letter. |
| `dock` | off | Your phone gets its own icon in the dock. |

### Options

Every option is off until switched on. Each is a separate part; a fault in one does not stop the others. Detailed
requirements, commands and limits are in [docs/options.md](docs/options.md).

| Option | What it does |
|---|---|
| `lock` | Type your phone's PIN on this computer to unlock it. One try, never kept. Android 16+. |
| `apps` | A click on an alert opens that app in a window here. Android 16+. |
| `camera` | Use the phone's camera as a camera of this computer. |
| `kit` | Testing kit for your own app builds: installs after you confirm, app logs, dark mode, big text, local web pages. |
| `paper` | Choose photos of pages and make one searchable PDF, read on this computer in a closed box. |
| `music` | The phone's music in this computer's media controls. |
| `quiet` | While Do Not Disturb is on here, your phone goes quiet too. Calls won't ring. |
| `ring` | Make the phone ring loudly for 30 seconds ("find my phone"). |
| `dial` | A number you click here can be put into the phone's dialler. Asks first; you still press call on the phone. |
| `battery` | Battery low or full notices, and "you left your phone" when NetworkManager sees you left its network. |
| `folio` | Adds "Send to Phone" to Folio's file manager menu. |
| `add` | Add a reminder, timer, alarm, event or note to the phone by typing one line here. Samsung One UI's stock apps, Android 16+. |
| `search` | Search the phone's Gallery photos by what is in them. The phone's Gallery app, Android 16+. |
| `judge` | "What needs me?": marks alerts that may need you using a model on the phone. Can be wrong. Model fetched by you. |
| `calls` | Show who is calling and decline or hang up from here. Answering and call sound stay on the phone. Needs system files (undone with `sudo pocketside system calls --undo`). |
| `internet` | Use the phone's hotspot on this computer when there is no network. Needs Tailscale and system files (undone with `sudo pocketside system internet --undo`; system internet needs a terminal). |

## Settings

Settings live in `~/.config/pocketside/settings.json` (mode 600), normally changed with the panel or commands.
Unknown keys are kept; a wrong value counts as the default. A missing file is all defaults.

| Setting | Default | Values | How to change |
|---|---|---|---|
| `port` | `47561` | 1024-65535 | Edit by hand, then run `pocketside setup` (the listener binds only on this computer's Tailscale address, or its first LAN address when `link` is `lan`; if a LAN firewall rule was added for the old port, run `sudo pocketside system link --undo` then `sudo pocketside system link`). |
| `link` | `tailscale` | `tailscale`, `lan` | Setup's transport question on first run, or `pocketside set link tailscale\|lan` then `pocketside setup` (the service rebinds to the chosen transport's address). |
| `size` | `auto` | `auto`, `small`, `large` | Panel (Size) or `pocketside set size VALUE` |
| `quality` | `medium` | `low`, `medium`, `high` | Panel (Quality) or `pocketside set quality VALUE` |
| `folders.photos` | `null` | absolute path or null | `pocketside set photos-folder PATH`; null uses your Pictures folder, with a "From phone" folder inside |
| `folders.files` | `null` | absolute path or null | `pocketside set files-folder PATH`; null uses your Downloads folder, with a "From phone" inside |
| `alerts` | `true` | `true` or `false` | Set to `false` when you leave the alerts app out at setup; `pocketside setup app` sets it back to `true` |
| `on.<name>` | all `false` | `true` or `false` | `pocketside option NAME on\|off`, the panel, or setup (setup offers the core switches) |

Other useful commands: `pocketside status`, `pocketside check`, `pocketside report`, `pocketside log`,
`pocketside reconnect`, `pocketside start`, `pocketside update`, `pocketside uninstall`, `pocketside setup
calls`, `pocketside setup internet`, `pocketside model get|put [DIR]|remove`, and `pocketside system` (with no
name it only lists its files; `sudo pocketside system NAME` installs them and `sudo pocketside system NAME
--undo` takes them back, with NAME `calls`, `internet` or `link`; `internet` and `link` need a terminal, and `link`
is for the LAN firewall rule). Any program running as your user can run these commands; see
[docs/security.md](docs/security.md).

## Privacy and security

- **No analytics, telemetry or cloud.** Pocketside has no cloud service of its own; data stays on this computer
  and on your phone. The 0.2.0 download page at <https://pocketside.porb.dev/>, which serves the signed 0.2.0 APK
  and metadata, is a static self-contained page (inline CSS, no JavaScript,
  cookies, analytics or third-party requests); the Pocketside site
  block on that server has no access log configured (server/TLS/system logs outside the block are operational and
  not used for analytics; see [docs/privacy.md](docs/privacy.md)). The optional `internet` option makes
  reachability checks to Google's connectivity-check URL and Cloudflare's trace service; nothing else leaves your
  devices.
- **Publisher signing (0.2.0).** The 0.2.0 APK hosted at <https://pocketside.porb.dev/> is signed with one offline
  Pocketside publisher key (APK Signature Scheme v2; verification accepts only a single v2 signer block); the
  public certificate fingerprint and checksums are printed on the download page and in `latest.json`, with
  `SHA256SUMS`, `SHA256SUMS.sig`, `latest.json.sig` and `publisher-cert.pem` for verification. The repository pins
  the publisher certificate fingerprint in `phone/publisher.sha256`; `setup/publisher.py verify` and the phone's
  download metadata check against it. The publisher key is separate from each phone/computer's pinned TLS identity
  and from the local key setup uses for an adb-pushed app; the private publisher key is offline, may be encrypted
  at rest (passphrase read from the file named by `POCKETSIDE_KEY_PASSPHRASE_FILE`), and is never in this
  repository, CI or the web host.
  Android updates only across matching signers, so a 0.1.x per-computer-signed app must be uninstalled and the
  0.2.0 APK installed and re-paired; the package ID is unchanged. Google Play Protect, Samsung Auto Blocker,
  Android's unknown-source/restricted-settings gates and Android Developer Verification are Android/OEM controls
  outside Pocketside's reach (see [docs/setup.md](docs/setup.md) and [docs/limits.md](docs/limits.md)).
- **The link stays on your chosen network.** The service listens only on this computer's own Tailscale address
  (default), or its first explicit local-network IPv4 address when `link` is `lan`; never on every interface.
  TLS 1.3 with pinned certificates made on the two devices; the phone dials in. Port 47561 by default. No mDNS/NSD
  discovery runs for the link. The LAN firewall rule is added only when you run `sudo pocketside system link`, is
  scoped to one interface and port with comment `pocketside:link`, and is removed by `sudo pocketside system link
  --undo`.
- **Pairing.** Setup (wizard or terminal) pairs the phone over adb's six-digit SPAKE2 code (on a network you
  trust; full developer control of the phone); no computer-generated ADB pairing QR (`WIFI:T:ADB`) is offered in
  0.2.0, and it is a documented later improvement. LAN mode adds a one-time QR/link enrollment: the token is
  128-bit, stored only as a SHA-256 hash, expires after 10 minutes, works once, and the phone sends it only after
  you tap **Pair** and it verifies the computer certificate's exact SHA-256 fingerprint over TLS 1.3. The wizard
  draws the LAN pairing QR in-process and keeps the link/QR/token in memory only while its screen is active;
  cancelling clears the pairing record. **Copy link** puts the pairing URI on the Wayland clipboard with
  `wl-copy --sensitive` and Pocketside does not clear it automatically; clipboard managers may retain it. The
  `pocketside://pair` custom scheme is not ownership-verified by Android;
  the explicit **Pair** tap, certificate pin and one-time token limit interception (see
  [docs/security.md](docs/security.md)).
  Pairing links accept only RFC1918 and link-local endpoints; the host accepts the phone's certificate atomically
  as `app.crt` before replying `OK`, and the pairing record is used only in LAN mode. Replacing an existing phone
  or computer asks first; replacement revokes the old app and bridge pins and their live sessions, and setup
  waits for a fresh app connection.
- **Off until chosen:** clipboard, login codes, replies, photos, saving shared files by themselves, opening shared
  links, keyboard shortcuts, the dock icon and every option.
- **Alerts** are read by the phone app and sent over the link to this computer. While this computer is locked, no
  alert title or text is shown. With `codes` off, on Android 15+ the app's sensitive-notifications right is revoked
  so it cannot read code text; on Android 14 and lower the phone still sends notification text to your own
  computer first and the computer drops the title and text of an alert that looks like a login code when it
  arrives. Switching `codes` applies the right at runtime through `pocketside setup rights --auto`.
- **Bug reports:** `pocketside report` prints only versions, tool versions, phone model, Android API level, which
  switches are on, counts and log lines that match fixed forms. It never includes alert text, names, numbers,
  addresses, paths, serials or certificates. It is printed, never sent.
- **Model and options:** the `judge` model (2.8 GB) and nine programs are fetched by you and checked against the
  12 pinned entries (including `LICENSE` and `Apache-2.0.txt`) in `phone/model.json`; `model get` only checks and
  the product downloads nothing. Alert text goes only to the phone's local model; marks are guesses and cause no
  action. Quick-add lines and search words stay in memory, never in the log, state or file names. Caller
  name/number is hidden while locked and never logged; internet names/keys/addresses stay out of state and logs.
- **Not kept out:** any program running as your user on this computer can use every Pocketside command and read
  its runtime state, keys and settings, including the commands and state of any option you switch on (see
  [docs/security.md](docs/security.md)). Shell access on the phone means full trust of the phone side. Rooted or
  modified phones, Android and vendor firmware bugs, Tailscale, scrcpy, physical access to unlocked devices, and
  other apps on the phone are outside the threat model.
- **Root:** the core needs none. `calls`, `internet` and the optional LAN firewall part (`link`) have system files
  installed only by `sudo pocketside system calls` / `sudo pocketside system internet` / `sudo pocketside system
  link` (`internet` and `link` need a terminal). Every source is checked against `system/SHA256SUMS`, each fixed
  file has a named mode and is recorded as kind `root` before placement, and `sudo pocketside system NAME --undo`
  removes exactly those files and its exact firewall rule (a changed file is left and named). For `link`, the
 recorded file is `/etc/pocketside/link-rule` (600) and the rule is exactly `ufw allow in on LAN-INTERFACE proto
 tcp to any port PORT comment pocketside:link`. The interface is the one for the same first LAN address the
 service binds; the marker is recorded before the UFW rule is added, and a newly written marker and record are
 rolled back if adding the rule fails. The checksum list lives in your own plugin tree, so use a copy you trust;
 uninstall asks you to undo the files first.

Read more: [docs/privacy.md](docs/privacy.md), [docs/security.md](docs/security.md), and [docs/limits.md](docs/limits.md).

## Known limits

The full list is in [docs/limits.md](docs/limits.md). In short:

- Only ever run on one Android phone with Android 17; other phones, Android 14-16 on a real phone, Omarchy 4.5,
  other languages and a home folder with non-ASCII names are untested. The product LAN transport and QR pairing
  have sealed tests; product QR pairing and Android 17 local-network permission were validated on a real phone,
  while a full setup/bridge run and long background use were not. There is no mDNS/NSD discovery for the link and
  no camera QR scanner. The 0.2.0 wizard, browser install, publisher-signed APK, migration and hosted
  0.2.0 page have not completed the real-phone proof. Computer-generated ADB pairing QR (`WIFI:T:ADB`), install
  QR and wizard ADB QR flows are not implemented in 0.2.0 (ADB pairing uses the six-digit code; the wizard shows
  only the LAN pairing QR) and are documented as later improvements. Android install gates (Play Protect, Auto
  Blocker, restricted settings, Developer Verification) are described in [docs/limits.md](docs/limits.md).
- Tailscale is the default transport, not a requirement in LAN mode, but the `internet` option still requires
  Tailscale on both devices. In LAN mode the phone and computer must be on the same local network (Wi-Fi or a
  cable on the same LAN); AP isolation or guest networks block them. UFW does not allow the port until you run
  `sudo pocketside system link`; that rule covers only the chosen interface and port. Android 17's local-network
  permission (`Nearby devices`) must be allowed for the app; if it is denied or revoked, the phone does not
  dial over LAN. No mDNS/NSD discovery and no background foreground service are added for the LAN link; the helper
  still depends on Wireless debugging, and the app does not keep itself alive on its own. LAN mode does not reach
  devices on other networks.
- Login-code detection misses about 8% of codes and wrongly takes about 2%; see the examples in
  [docs/limits.md](docs/limits.md).
- `lock` and `apps` need Android 16 or newer; `add` and `search` need the phone's stock apps and Android 16 or newer.
- The camera does not work over the phone's hotspot; it needs the phone and computer on the same Wi-Fi. It ends
  if nothing uses its picture for 2 minutes or after 2 hours.
- Wireless-debugging pairing needs a trusted network: the address, serial and model shown before the six digits
  are announced on the local network, not verified; the six-digit code is the check. A paired computer has full
  control of the phone. LAN QR pairing is pinned to the computer's certificate fingerprint and uses a one-time
  token, but the link is still only on the local network.
- Copying text while the phone is disconnected is not queued and sent later.
- Alert text reaches this computer before the login-code filter drops it only on Android 14 and lower (or where
  the sensitive-notifications right is not granted); on Android 15+ switching `codes` off revokes that right.
- While the computer is locked the bar's controls do not act; the `ring` command still works, but its bar tile
  and menu row cannot be used until unlock.
- A full disk is untested for setup, update and uninstall.
- `judge` needs a 2.8 GB model and nine programs fetched by you with pinned checksums, and all 12 pinned files
  in the local model folder (including `LICENSE` and `Apache-2.0.txt`); `model get` only checks local files and
  the product downloads nothing. The model payload names on the phone and the local pinned files are swept at
  uninstall (unknown files stay); files you fetched elsewhere stay.
- Calls need Bluetooth hands-free and PipeWire Telephony; answering and call sound stay on the phone. Calls show
  through Do Not Disturb; the `quiet` option's lease is not changed by calls. Switching `calls` off leaves the
  phone blocked in BlueZ until switched on or `sudo pocketside system calls --undo`. The card lasts 30 s; the
  guard's locked lease lasts 90 s; the WirePlumber path/version was not verified on the installed system.
- Internet needs Tailscale on both (even when the link uses LAN), NetworkManager, UFW (or the route stays off),
  root system files and a phone that has shared a network at least once. `sudo pocketside system internet` needs a
  terminal and prints the beacon SSID
  and password once; a phone that has never shared a network must join that beacon by hand. Bluetooth-only is a
  slow last try sharing the calls lease (90 s locked); helper idles off after 150 s unseen / 180 s used; month
  bytes count only on the hotspot; no IPv6 promise.
- `quiet`'s first-time card and its no-access card last the core pop-up default of 8 s.
- The phone part comes from the archive named in `phone/release.json`; `pocketside setup --build` builds the same
  archive locally (needs a JDK and Android SDK you install) and compares it with the release.

## Troubleshooting

- **`pocketside check`** reports the service, program, key and link state it reads from the service's state:
  programs, scrcpy version, `lan` (or Tailscale here when Tailscale is the transport or `internet` is on), keys,
  service, phone seen, helper, app, rights and screen.
  `pocketside setup check` reports the same chain and also asks the phone for its paired status, app and rights.
  The first line that is wrong says what to do.
- **`pocketside report`** prints the bug-report text described above. Paste it into a GitHub issue; it is never
  sent anywhere.
- **`pocketside log`** shows the last 40 log lines. Logs hold fixed words, counts and times only, no alert text.
- **`pocketside status`** says whether the phone is connected and the battery level.
- **The bar says "Finish the update"** after `omarchy plugin update`: run `pocketside update` in a terminal. The
  bar keeps the old code until restarted; `pocketside update` ends with `omarchy restart shell`.
- **After a phone restart**, the screen needs Wireless debugging on, the same Wi-Fi (or, in LAN mode, the same
  local network reachability) as before and the computer unlocked once. Alerts come back without that.
- **The phone's app was left out** at setup: the panel says alerts are left out. Run `pocketside setup app`.
  In LAN mode this is also when the QR pairing link is shown if it was not enrolled yet.
- **The wizard does not open or the bar opens nothing**: run `pocketside onboard`; if the shell overlay is
  unavailable it opens a standalone window, and if that also fails it prints the terminal setup command. Run
  `pocketside setup` to use terminal setup directly.
- **Browser install is blocked on the phone** (0.2.0): allow **Install unknown apps** for the browser, check the
  APK's SHA-256 against the download page, handle Google Play Protect's warning (it may send app details to
  Google), temporarily turn off Samsung **Auto Blocker** if it blocks the install, and on Android 13+ use
  **Allow restricted settings** before granting notification access. If Android Developer Verification blocks an
  unregistered app, follow Google's current official flow; Pocketside cannot bypass these gates.
- **The 0.2.0 APK will not install over the old app** (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`): 0.1.x was signed on
  this computer and 0.2.0 is publisher-signed. Uninstall the old app on the phone (this erases its data and old
  pairing), install the 0.2.0 APK, then rerun setup and re-pair. The package ID is unchanged.
- **LAN does not connect**: check that both devices are on the same local network (AP isolation and guest
  networks block it), that this computer has a usable LAN address, that UFW allows the port (run `sudo pocketside
  system link` if UFW is on), and that Android 17's Nearby devices/local-network permission is allowed for
  Pocketside. `pocketside check` shows the `lan` row and the phone connection row.
- **Changed LAN address or port**: run `pocketside setup` again (and redo `sudo pocketside system link --undo`
  then `sudo pocketside system link` after a port or interface change); the phone's stored address is updated by
  a new LAN pairing link.
- **The service isn't running**: `pocketside start`; if the plugin folder was removed on purpose, finish with
  `pocketside uninstall`.
- **The plugin folder was removed while the service runs**: it shows "The plugin folder is gone; run pocketside
  uninstall to finish." and deletes nothing; run `~/.local/bin/pocketside uninstall`.

## Update

- `omarchy plugin update harbor-initiative.pocketside` updates only the files in the plugin folder. The bar keeps
  its old code until restarted; the service keeps its old code until you run `pocketside update`. `pocketside
  update` installs the new copy under `~/.local/share/pocketside/versions/`, updates the helper and app on the
  phone when needed, restarts the service, and ends with `omarchy restart shell`. It waits up to 5 minutes while a
  file transfer is running or the phone's picture is open; if still busy it stops, says why and changes nothing.
  It puts the old files back on both sides if the new copy does not come up within 30 s.
  It uses the released phone part named in `phone/release.json`; if the release file is absent or names no
  archive it stops with the not-released sentence and changes nothing.
- A new plugin with an old service shows "Finish the update"; an old plugin with a new service shows "Update the
  plugin". The protocol number must match for the link to work; a same protocol number with a new version works
  and offers the update calmly.
- `omarchy plugin update` follows mutable `HEAD`; it does not check tags or signatures. Release tags mark finished
  releases; read `git log` and tags in the plugin folder before updating.
- A 0.2.0 browser-installed publisher-signed app cannot be updated in place over a 0.1.x app signed on this
  computer (different signer); uninstall the old app and install the new APK once, then re-pair. A locally signed
  adb-pushed app and the publisher-signed APK are also different signers. Android refuses installing an older
  version over a newer one. The computer-side `phone/release.json` archive remains the source setup/update uses.

## Uninstall

From the plugin folder (`~/.config/omarchy/plugins/harbor-initiative.pocketside`):

```
pocketside uninstall
omarchy plugin remove harbor-initiative.pocketside
```

`pocketside uninstall` asks you once, stops the service, and walks the list setup wrote (`placed.json`) backwards:
it removes the program link, installed copies, keys, settings, unit, desktop entry, icon, dock pin, window rules
file, the local model copy's pinned files, option memories and runtime files, the app on the phone (only when it
is signed with this computer's key, as an adb-pushed app is), the app's rights (including Android 17's
local-network permission if setup gave it), this computer's pairing on the phone (only on exactly one match), and
Pocketside's files on the phone by closed lists (leaving unknown files and subfolders named). A 0.2.0 app
installed from the browser is signed with the publisher key, not this computer's key, so uninstall leaves it and
names it: remove it on the phone with Settings > Apps > Pocketside > Uninstall (or `adb uninstall
io.github.harbor_initiative.pocketside`), which erases its app data and old pairing. Files waiting in the cache
(`held/`) are named first
("save" or "drop"). Files you sent or saved from the phone stay in their "From phone" folders, and it says so.

If the phone is not in reach, it says so and leaves the phone items listed, keeping the minimal computer state
needed for a second run. It also prints the by-hand steps: Settings > Apps > Pocketside > Uninstall; Developer
options > Wireless debugging > Paired devices, remove this computer; then turn off Wireless debugging/Developer
options and Tailscale on the phone yourself if you used Tailscale. Full details and the closed list of what may be
left are in [docs/uninstall.md](docs/uninstall.md).

If `calls`, `internet` or `link` system files are recorded, uninstall stops, names the files and that you must
take them out first with `sudo pocketside system calls --undo`, `sudo pocketside system internet --undo` or
`sudo pocketside system link --undo`; it removes nothing until they are gone. For `link`, that removes the
recorded `/etc/pocketside/link-rule` marker and the exact UFW rule with comment `pocketside:link`.

## Licence

Pocketside is under **MIT + No Capture License (MITNC-1.1)**, `SPDX-License-Identifier: LicenseRef-MITNC-1.1`
(<https://github.com/the-shop/mitnc>). It is **not** an OSI open-source licence: commercial use is allowed, but
the licence reserves text and data mining and gives no rights to parties excluded as described there. The full
text is in [LICENSE](LICENSE).

- Publisher: **HARBOR Initiative**.
- GitHub's own terms allow GitHub and its affiliates to train AI on public repositories; the licence cannot change
  that.
- Third-party components and notices: [THIRD-PARTY.md](THIRD-PARTY.md).

## Development

Tests run sealed (no network, no real phone or desktop). Quick tests:

```
python3 -I -B tests/run --quick
```

The full suite needs the local build environment (JDK, Android SDK) and some tests need a hidden desktop or
session bus; `.github/workflows/test.yml` runs only the quick sealed tests. See [CONTRIBUTING.md](CONTRIBUTING.md),
[SECURITY.md](SECURITY.md), [CHANGELOG.md](CHANGELOG.md) and [docs/protocol.md](docs/protocol.md).
