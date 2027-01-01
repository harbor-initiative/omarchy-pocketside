# Setup guide

**0.2.0 is published as the GitHub release `v0.2.0` and is experimental; 0.1.1 is the previous release.** The
0.2.0 onboarding release adds a computer-side graphical wizard, a publisher-signed phone APK and the static
download page at `https://pocketside.porb.dev/`, where the signed 0.2.0 APK and metadata are hosted. The
repository release `v0.2.0` (including the phone archive named in `phone/release.json`) is published, but 0.2.0
has not completed the real-phone proof: the wizard, browser install, publisher-signed APK, migration and hosted
page remain unverified on a real phone. The previous 0.1.1 release uses terminal setup; 0.2.0 adds the wizard.
Both interfaces drive the same resumable setup steps, and terminal setup stays fully supported for scripting,
repair, headless use and failure recovery.

Pocketside connects this computer with your Android phone. Setup is a guided session of about ten minutes. It
can be stopped at any point (Escape/Cancel in the wizard, Ctrl+C in the terminal); what is done stays, and running
setup again continues where it stopped. Ctrl+C exits with code 130 and prints no traceback.

## Start setup

**Graphical wizard (0.2.0).** Click **Set up** / **Finish setup** in the bar (or the menu row **Set up
Pocketside...** / **Finish setup...**), or run `pocketside onboard`. `pocketside onboard` asks the running shell to
open the wizard overlay; if that is unavailable it opens a standalone Qt Quick window using the same protocol; if
neither can open it prints `Run setup in a terminal: pocketside setup` and changes nothing. The wizard refuses to
open (and closes) while this computer is locked, so a pairing QR/link or code is never shown on a locked desktop.
The wizard holds the same setup lock as the terminal commands, writes nothing into the plugin folder, never runs
sudo and never installs packages: when a step needs a terminal command (the `omarchy pkg add ...` line, or
`sudo pocketside system calls|internet|link`) it shows the exact command. Every refusal sentence from setup is
shown verbatim with a remedy (retry, the six-digit pairing fallback, or **Open terminal setup**). Closing or
cancelling clears the pairing record and leaves completed steps in place.

**Terminal setup (all releases, including 0.1.1).** Choose **Use terminal setup** in the wizard or menu, or from
the bar menu **Use terminal setup** / **Open terminal setup**. Before the first setup has installed the
`pocketside` command, start it by hand with
`python3 -B -I ~/.config/omarchy/plugins/harbor-initiative.pocketside/service/pocketside setup`; afterwards
`pocketside setup` runs it. Run one step with
`pocketside setup STEP` (`computer`, `pair`, `tailscale`, `keys`, `bridge`, `connected`, `choices`, `app`,
`rights`, `calls`, `internet`, `desktop`, `check`; `calls` and `internet` are optional steps that do nothing
unless those options are switched on). `pocketside setup --build` builds the phone part from source (needs a JDK
and Android SDK you install). `phone/release.json` names the 0.2.0 archive `pocketside-phone-0.2.0.zip` (507,952 bytes,
SHA-256 `39376233…0f5811`) for the published `v0.2.0` release; setup and update download it over HTTPS, check its size, SHA-256 and `SHA256SUMS`, and update
has no `--build` option. `setup`, `update` and `uninstall` hold one lock; a second one says so and ends.

## Wizard steps (0.2.0)

![Setup wizard Connection step offering Tailscale and this local network as connection choices](media/previews/setup-onboarding.webp)

*Setup wizard Connection step; example computer and phone labels only, no live pairing. [Full video (MP4, 1080p, 13.20 s, 104,731 bytes)](https://pocketside.porb.dev/media/v1/videos/setup-onboarding.mp4).*

The wizard mirrors the terminal steps and shows which are already done:

1. **Welcome.** What will happen, prerequisites, that the phone needs unavoidable taps, and that every placed
   file is recorded. **Start** / **Continue** runs the next step.
2. **Connection.** Only when `link` is not set yet: **Tailscale** (default, same account on both) or **This local
   network** (same Wi-Fi, no Tailscale). It writes `settings.json`; changing later uses `pocketside set link`.
3. **Programs.** The same missing-program check; the one `omarchy pkg add ...` command is shown with **Check
   again**, never run by the wizard; Tailscale sign-in is checked only in Tailscale mode, and LAN requires a
   usable LAN address.
4. **Pair with your phone.** The wizard runs the same six-digit adb pairing flow as terminal setup: on the
   phone's **Wireless debugging** screen open **Pair device with pairing code**, leave it open, check the
   announced address/serial/model, and type the six digits in the wizard. No computer-generated ADB pairing QR
   (`WIFI:T:ADB`) is offered in 0.2.0; the wizard has no ADB QR flow. If the phone is already paired, the
   existing "Your phone is paired already." sentence is shown and nothing changes.
5. **Keys and phone helper.** Makes this computer's keys once, fetches the verified phone archive from the GitHub
   release named in `phone/release.json`, pushes the helper dex, starts it and pins its certificate. Progress
   text only.
6. **Pocketside on your phone.** The wizard shows the same app question as terminal setup and installs the app
   that setup signs on this computer over adb; it does not show an install QR or a download-page QR. The signed
   0.2.0 APK is also hosted at `https://pocketside.porb.dev/` for browser install (see below). If the phone
   already has a 0.1.x app signed on this computer or a publisher-signed 0.2.0 app, setup detects the signer first
   and shows the migration notice below instead of updating in place.
7. **Phone permissions.** Grants the rights adb can grant (notification listener, battery, own notifications,
   local network on Android 17 in LAN mode, login codes only when `codes` is on) and lists the exact Settings
   taps for anything refused, including Android 13+ **Allow restricted settings** for notification access before
   granting it. Nothing is reported as granted until verified.
8. **Connect.** In LAN mode the wizard shows the one-time `pocketside://pair?...` URI as a QR drawn by the
   in-process encoder, with the paste-able link and **Copy link** as fallback, a countdown, and **Show a new
   code** after timeout. **Copy link** puts the URI on the Wayland clipboard with `wl-copy --sensitive`;
   Pocketside does not clear the clipboard automatically, and clipboard managers may retain it (the token is
   single-use and expires in 10 minutes). The on-screen QR/link/token stay in memory only while that screen is
   open. In Tailscale mode the existing adb `Setup` broadcast enrollment is used. An existing phone pin shows
   the existing take-over confirmation.
9. **Optional features.** The existing "What may it do?" choices; all off, **Continue** skips.
10. **Check and finish.** Runs `pocketside check` and shows each line with its remedy, then the same finish
    sentence as terminal setup. Errors are the existing fixed sentences, never stack traces; **Open terminal
    setup** is always one action away.

## What you need before starting

- Your phone beside you, unlocked, on the same Wi-Fi as this computer. The browser download of the 0.2.0 phone
  APK needs internet; pairing and the phone helper still use the local network even when the link transport is
  LAN or Tailscale.
- **Omarchy 4.5 or newer** (built and checked on 4.6.3; 4.5 untested).
- **Android 14 or newer** (only Android 17 on one Android phone has been tested). `lock`, `apps`, `add` and `search`
  need **Android 16 or newer** and say "Not possible on this phone" on older Android. Android 14 and 15 lack the
  lock listener and some app functions those options need.
- **A link transport.** The default is **Tailscale on both**, signed in with the same account; install it on the
  phone from the Play Store. Or choose the opt-in **LAN transport** at the first question: it needs no Tailscale
  account or phone Tailscale app, only that both devices are on the same local network. The `tailscale` Arch
  package is checked only in Tailscale mode (install it for `internet`), and the `internet` option still requires
  Tailscale on both.
  On Android 17 in LAN mode the app also needs the local-network permission (Nearby devices).
- **scrcpy 5.0.1** (checked with `scrcpy --version`). Another version works, but setup and `pocketside check`
  say "not tested with this version".
- English texts only; other phone languages are untested.
- Administrator rights: none for the core. `calls`, `internet` and the optional LAN firewall part (`link`) have
  system files installed later by `sudo pocketside system calls` / `sudo pocketside system internet` /
  `sudo pocketside system link`; `system internet` and `system link` need a terminal. Setup never runs sudo.

At the terminal, setup first says:

```
Pocketside connects this computer with your Android phone. This takes about ten minutes.

You need:
  - your phone beside you, unlocked, on the same Wi-Fi as this computer
  - for Tailscale: Tailscale on both, signed in with the same account (on the phone: from the Play Store)
  - for a local network: both on the same Wi-Fi or local network

It puts a command, a background service and window rules on this computer, and a helper and a
small app on your phone. pocketside uninstall takes everything back.

Press Enter to begin, or Ctrl+C to leave:
```

The opening text still mentions Tailscale; the transport question in Step 1 immediately offers the opt-in LAN
choice, in which Tailscale is not required for the link.

## Packages

Pocketside uses the programs installed on the computer as they are and **never installs packages itself**.
The programs setup needs, with their Arch packages:

| Program | Arch package |
|---|---|
| `adb` | `android-tools` |
| `scrcpy` | `scrcpy` |
| `openssl` | `openssl` |
| `avahi-browse` | `avahi` |
| `wl-copy` / `wl-paste` | `wl-clipboard` |
| `tailscale` | `tailscale` |
| `python3` | `python` (comes with Omarchy) |

If something is missing, setup lists every missing program at once with the one command that installs them, for
example:

```
omarchy pkg add android-tools avahi openssl scrcpy tailscale wl-clipboard
```

It then waits for you to run that command and press Enter, and looks again. Setup stops with a sentence if
programs are still missing. It also needs `systemctl` (systemd), which comes with Omarchy.

Options may need more packages; they are listed in [options.md](options.md) and shown with the option. These are
also not installed by Pocketside.

## Step 1: programs, transport and Tailscale here

On the first terminal run setup asks the transport question before checking programs:

```
How should your phone reach this computer? Enter for Tailscale, or type lan for this local network:
```

Enter keeps the default Tailscale transport; `lan` (also `2` or `local`) writes `"link": "lan"` to
`~/.config/pocketside/settings.json`. Setup asks once: a stored `link` is not asked again, and `--auto` or a
non-terminal run uses the stored value (default `tailscale`). To change it later run `pocketside set link lan`
or `pocketside set link tailscale`, then `pocketside setup`; the running service follows the setting and rebinds
to the new transport's address.

Setup then checks the programs above and compares the scrcpy version. In the default Tailscale transport it also
checks that Tailscale is on here and signed in (`tailscale status --json`): if Tailscale is off here run
`tailscale up`; if it is signed out, sign in first. In LAN mode it skips the Tailscale check and instead requires
a usable local-network IPv4 address on this computer (RFC1918 or link-local; loopback, Tailscale/CGNAT, public and
virtual interfaces are excluded). With none it refuses with "LAN is chosen, but this computer has no local
network address. Connect it to Wi-Fi or a cable network, then run setup again." It also prints:
`Firewall: if UFW is on, run: sudo pocketside system link`. Setup does not add that rule.

### LAN firewall rule: `sudo pocketside system link`

In LAN mode the service listens on this computer's first usable LAN address and port (default 47561). A default
UFW input policy drops that port, so if UFW is on, run in a terminal as yourself:

```
sudo pocketside system link
```

It needs a terminal, `link` set to `lan` in your settings, a valid port and a usable LAN address on a non-virtual
interface; its interface comes from the same first LAN address the service binds, with the extended virtual
interface exclusions (Tailscale, Docker, veth, tun/tap, LXD/LXC/Incus, Flannel, Calico, Kubernetes, VMware,
VirtualBox and similar interfaces). If UFW is missing or refuses, it says so and changes nothing. It adds
exactly one rule scoped to that interface and port:

```
ufw allow in on LAN-INTERFACE proto tcp to any port PORT comment pocketside:link
```

and records `/etc/pocketside/link-rule` (root 600) as a `root` root-owned file in `placed.json` before adding the
UFW rule; a newly written marker and record are rolled back if adding the rule fails. Running it again is safe
and reports "already installed". It never adds a global port rule or a rule on Tailscale's interface.
Take it back with `sudo pocketside system link --undo`, which removes only rules of that exact shape/comment and
the marker; if UFW refuses it leaves the marker and record and says so. Change the port or LAN interface by taking
the old rule back and running `sudo pocketside system link` again. `pocketside system` with no name lists the
marker and rule shape without changing anything.

## Step 2: pairing

While the phone shows its pairing page it announces itself on the local network. Setup finds it and shows the
line `The network lists a phone at ADDRESS: serial SERIAL, model MODEL.` (or without the model when the phone
announced none), asks you to check it is your phone, and asks for the six digits the phone shows. That announced
identity is not verified (mDNS on the local network is
unauthenticated); the six-digit code from the phone's screen, checked by `adb`'s SPAKE2 pairing, is the
out-of-band check, so only pair on a network you trust. Setup looks every 2 seconds for 5 minutes,
then says the page was not showing (`NOT_SHOWING`). A wrong code or an expired code says so (`WRONG_CODE`) and
waits for the page again, three tries in all. If the phone is paired already, setup only says "Your phone is
paired already." and does not ask again. If the phone is older than Android 14, setup says so and changes nothing
further.

The phone side:

```
  1. Settings > About phone > Software information: tap Build number seven times.
     This shows Developer options. Skip it if you have them already.
  2. Settings > Developer options: turn on Wireless debugging.
  3. Tap the words Wireless debugging, then Pair device with pairing code. Leave that page open.
```

The names differ a little from phone to phone. Both the wizard and terminal setup use this six-digit code,
passed to `adb pair` on standard input, never as a command-line argument. A computer-generated ADB pairing QR
(`WIFI:T:ADB`) is not implemented in 0.2.0 and is listed as a later improvement in [limits.md](limits.md).
Setup reads the serial from the
phone it connected to and compares it with the announced serial; later connections go only to that serial, which is
announced on the local network and checked against the phone's answer but is not a cryptographically pinned
identity.

**Pair on a network you trust.** A paired computer has full control of the phone (developer rights, adb shell).
Pocketside uses its own adb server on port 5041, its own HOME and key folder under `~/.config/pocketside/adb/`,
and never starts, stops or uses your own adb server on 5037. It stops its adb server at the end of each step.
adb pairing uses the local network; it is not carried over Tailscale, and this step still runs in LAN mode
because it installs the helper and app. The LAN transport's separate QR/link enrollment for the app happens in
the alerts app step below.

One phone belongs to one computer. A second phone would take the pairing away, so setup asks before doing that.

## Step 3: Tailscale on the phone

In LAN mode setup prints `LAN is chosen, so Tailscale is not needed.` and does not check Tailscale on the phone.

In the default Tailscale transport, setup checks that Tailscale is installed on the phone and turned on. It never
turns it on from here:

- Not installed: "Tailscale isn't on your phone. Install it from the Play Store, sign in with the same account as
  on this computer, then press Enter:"
- Installed but off: setup says Tailscale is off on your phone and asks you to open the Tailscale app on the
  phone and turn it on.
- On but another account: the connection step says "Check that both are on Tailscale with the same account".

The link works while both devices are on the same tailnet. In LAN mode both devices must instead be on the same
local network; it does not cross the internet.

## Step 4: choices — "What may it do?"

All switches start **off**. Setup lists the eight core switches with one sentence each; type the numbers of the
switches to turn on (for example `1 4`), or press Enter to leave them all off. All sixteen options also start off;
switch them on later in the panel under **What may it do?** or with `pocketside option`. Nothing in this step is
pre-ticked.

The screen, sound, alert pop-ups (no alert text while this computer is locked), sending files on request and
"send this page" work after setup without a switch. See the switch texts in [README.md](../README.md) and
[options.md](options.md) for every option.

## Step 5: the alerts app

Setup asks one question for the app and all its rights together:

```
App on your phone: To show your phone's alerts here, a small app goes on your phone. It is signed on
this computer. It gets these rights:
  - Notifications: it reads all of your phone's notifications and sends them to this computer only.
  - Battery: it may run in the background, so alerts still arrive while the screen is off.
  - Its own notices: it may show a note while it shares a file.
  - Login codes: Android lets it read them too.          (only with the switch `codes` on)
Without the app the phone's screen still works here, but no alerts and no sharing from the phone.
Press Enter to install it, or type n to leave it out:
```

- Press Enter to install it, or type `n` to leave it out. If you leave it out, the setting `alerts` becomes
  false, setup goes on, `pocketside check` says "App on the phone: left out", and the bar does not nag. The
  phone's screen still works, but alerts and sharing from the phone do not, and options that need the app
  (`apps`, `camera`, `music`, `quiet`, `ring`) cannot be switched on. Run `pocketside setup app` later to install
  it and set `alerts` back to true; in LAN mode that run also shows the QR/link enrollment.
- **Signing differs by release and install path.** In 0.1.x the app is signed with a key made on this computer.
  In 0.2.0 the browser-installable APK from `https://pocketside.porb.dev/` is signed with the offline Pocketside
  publisher key (APK Signature Scheme v2), while an app pushed over adb by setup is still signed on this
  computer. Android only updates an app whose package ID, signing certificate and versionCode allow it, so a
  0.1.x per-computer-signed app cannot update in place to the publisher-signed 0.2.0 APK; the migration below
  applies. Setup checks the certificate of an app already on the phone, compares it with this computer's key and
  the published publisher fingerprint, and names a different signer before changing anything; nothing is
  replaced without your yes.
- The phone must be unlocked while the app's rights are given.

### Browser install, publisher signing and Android gates (0.2.0)

The signed 0.2.0 APK is hosted on the static page `https://pocketside.porb.dev/` and can be downloaded and
installed in the phone's browser; setup's own app step still pushes an app signed on this computer over adb. The
page is self-contained (inline CSS, system fonts, no JavaScript, no analytics, no cookies, no third-party
requests) and shows the version, versionCode, file size, SHA-256, signer certificate SHA-256 fingerprint and the
`sha256sum`/`openssl` commands to check the download against `SHA256SUMS`, `SHA256SUMS.sig`, `latest.json.sig`
and `publisher-cert.pem`; the same values are in `latest.json` and the public `phone/download.json` (signed 0.2.0
schema-1 metadata: 147,766 bytes, APK SHA-256 and publisher certificate fingerprint). The repository pins that
fingerprint in `phone/publisher.sha256`; `setup/publisher.py verify` checks the site tree, detached signatures
and pin. The publisher private key is offline and may be encrypted at rest, with the passphrase read from the
file named by `POCKETSIDE_KEY_PASSPHRASE_FILE` (never from argv). The site block on the server has no access log
configured; see [privacy.md](privacy.md) for the exact wording and the operational server/TLS caveat.

These Android prompts are unavoidable; Pocketside cannot accept them for you:

1. Open `https://pocketside.porb.dev/` in the phone's browser, download the APK and open it.
2. If asked, allow **Install unknown apps** for the browser that opened it (Settings > Apps > Special app access >
   Install unknown apps > browser > Allow), then return to the APK.
3. Tap **Install**. If Google Play Protect warns or scans the app, choose install anyway only after checking the
   SHA-256 values above. Play Protect is Android's security service; it may send app details to Google. That is
   outside Pocketside's control and is not Pocketside telemetry.
4. On phones with Samsung **Auto Blocker** on (on by default on some devices), temporarily turn it off in
   Settings > Security and privacy > Auto Blocker to install or update, then turn it back on if you want.
5. On Android 13 and newer, notification access may be blocked by **restricted settings**. If its toggle is
   greyed out: Settings > Apps > Pocketside > three-dot menu > **Allow restricted settings**, confirm, then grant
   notification access again.
6. Open **Pocketside** and continue to connect in the wizard.

**Android Developer Verification** is outside Pocketside's control: Google has said verification starts for
participating app stores in Brazil, Indonesia, Singapore and Thailand from September 2026 and expands to all
apps on certified Android devices in 2027. Unregistered apps can be blocked; Google describes a one-time
advanced flow that may include a 24-hour security delay. Requirements vary by region/device and can change;
check Google's current help. Pocketside provides no bypass advice.

### Upgrading from 0.1.x per-computer-signed installs (0.2.0)

A publisher-signed 0.2.0 APK cannot install as an update over a 0.1.x app signed on your computer, and Android's
proof-of-rotation cannot bridge many unrelated per-computer keys to one publisher key. The one-time migration is:

1. Uninstall the old app on the phone: Settings > Apps > Pocketside > Uninstall (or, after explicit
   confirmation, `adb uninstall io.github.harbor_initiative.pocketside`). This erases the app's data and old
   pairing.
2. Install the 0.2.0 APK from the download page (or the adb push path if you use it).
3. Run setup/wizard again and replace the old pairing (LAN QR/link or Tailscale adb enrollment) and let setup
   re-enroll the phone. The computer asks before replacing the stale `app.crt` pin; the old pin and live
   sessions are revoked.

The package ID stays `io.github.harbor_initiative.pocketside`, so there is no second app. The helper in
`/data/local/tmp/pocketside/`, Wireless debugging and adb pairing are separate from the app and stay until setup
or uninstall removes them. Android refuses installing an older version over a newer one. The same
uninstall/reinstall rule applies if you switch between an app signed on this computer and the publisher-signed
APK. `pocketside uninstall` removes the app only when it is signed with this computer's key; a browser-installed
publisher-signed app is left and named, so uninstall it by hand on the phone.

### LAN mode: QR / link enrollment

![Setup wizard LAN step with a fake QR code, paste-able example link and Copy link button](media/previews/setup-lan-qr.webp)

*LAN pairing step with a made-up, non-scannable QR and a fake 192.0.2.10 link; not a working pairing code. [Full video (MP4, 1080p, 8.00 s, 129,804 bytes)](https://pocketside.porb.dev/media/v1/videos/setup-lan-qr.mp4).*

The QR code and link shown in this preview are a made-up demonstration and are not scannable or usable to pair a
phone.

In LAN mode the app's certificate is enrolled after the app is installed and its rights are given (setup's
`exchange` step for LAN). Setup prints a one-time link and draws a QR code in-process (no `qrencode` program is
needed); in 0.2.0 the wizard shows the same URI as a QR with the link beside it:

```
Pairing code: Open Pocketside on your phone and scan this code, or open the link below on your
phone. It works once and expires in 10 minutes (Ctrl+C stops) ...
pocketside://pair?v=1&id=...&fp=...&ep=IP:PORT&token=...&exp=...
```

The link (and its QR rendering) is the only place the token appears. Open it on the phone with the camera/QR app
or a link opener; the Pocketside app registers `pocketside://pair`, opens its **Connect to your computer**
screen, fills in the link and shows a confirmation sentence. Opening the link sends nothing: tap **Pair** to
verify and connect. Pasting the link into that screen's field also requires the **Pair** tap. No socket or token
is sent before that tap (no auto-enrollment from the VIEW intent). The screen shows the local-network permission
state and one fixed status sentence.

Opening a deep link or pasting one only fills the screen; the phone validates every field and rejects an expired
or malformed link before opening a socket. Every endpoint must be RFC1918 (`10/8`, `172.16/12`, `192.168/16`) or
link-local (`169.254/16`); loopback, public, CGNAT, multicast, broadcast and unspecified endpoints are rejected in
production (loopback only in sealed tests). It requires the local-network permission when an endpoint is RFC1918
or link-local LAN and Android is 17 or newer, verifies the computer's certificate by the exact SHA-256
fingerprint in `fp` over TLS 1.3, and only then sends its own certificate and the token. During pairing it tries
endpoints in order; once PAIR bytes are sent, it never retries the token to a later endpoint. On Android 17 the
permission prompt or denial explanation appears here; **Allow** requests it and **Open settings** opens the
app's settings page. A denied permission pairs nothing. Revoking the permission after pairing stops LAN dials;
the app retries when it is granted again. The pairing screen shows the permission state; the app has no
separate permission report elsewhere.

If the phone is already paired to a different computer, the screen asks **Replace your current computer?**
first; cancelling keeps the current pairing. On the computer, if a phone certificate is already pinned
(`app.crt` exists), setup asks `The alerts app on your phone is set up for another computer. Type y to set it up
for this computer instead, which forgets the other one.` before issuing a code; refusing changes nothing. A
`replace: true` enrollment forgets the phone's old computer before storing the new one and replaces the pinned
certificate; the old token is consumed. A phone pairing to the same computer keeps its alert secret and updates
its address.

The token is 32 hex characters, stored on the computer only as a SHA-256 hash with expiry and replacement flag in
`~/.config/pocketside/link/pair.json` (600), and works once. Setup waits up to 5 minutes for the phone's
`app.crt`; if none arrives it removes `pair.json` and any legacy `pair-phone.crt`, logs `pairing token expired`, and
ends with "The pairing code ran out before your phone paired. Run setup again to show a new code." (The token itself
is issued with a 10-minute expiry.) `pair.json` is active only in LAN mode; the service clears stale/expired
records and clears pairing files in Tailscale mode, which never uses the pairing context. On the host the
accepted phone certificate is pinned atomically as `app.crt` (600) before `OK`; no `pair-phone.crt` state file is
written (a legacy one is removed). Setup verifies and records the service-written `app.crt` (600), refreshes
`bridge.crt` from the new phone on replacement, waits up to 30 s for a fresh app connection, and logs `pairing
token used, phone paired` or `pairing token used, phone replaced`. Replacing a phone revokes the old app and
bridge pins and their live sessions. Pairing refusals are logged as rate-limited fixed forms, and each source
address has at most 8 enrollment connections for one pairing record. No token, link, address or certificate is
logged.

### Rights on the phone

Setup gives these rights after installing the app; `placed.json` lists them and `pocketside uninstall` takes
them back. A right that is refused does not stop setup: it is named with the taps that give it on the phone, and
`pocketside check` reports it. Without the notification listener there are no alerts, and the panel says so.

| Right | When | Sentence the user sees |
|---|---|---|
| Wireless debugging and pairing | at pairing | "Your computer may control this phone with developer rights, until you remove it." |
| Read notifications (notification listener) | always, with the app | "The app can read all your notifications. That is how they get to your computer." |
| Notifications with login codes (`RECEIVE_SENSITIVE_NOTIFICATIONS`) | only while `codes` is on, only from Android 15; switching `codes` grants or revokes it at runtime through `pocketside setup rights --auto`; on Android 14 and lower it does not exist | "Codes sent to you will also show on your computer." |
| No battery limit (battery exemption) | always, with the app | "So that alerts still arrive when the phone sleeps." |
| Its own notifications | always, with the app; refused is fine | "So that it can show progress and errors." |
| Network | app manifest; it talks only over the link | "It talks only to your computer, over Tailscale." (the app talks over the chosen transport) |
| Local network (Android 17, LAN mode only: `ACCESS_LOCAL_NETWORK`) | with the app in LAN mode; setup grants it with `pm grant` after installing, and the pairing screen asks if needed; an Android that refuses or lacks it is named with the taps "Settings > Apps > Pocketside > Permissions > Nearby devices" | "Local network access is needed to reach your computer on this network." |
| Draw over other apps | only for the moment of "Open on phone"; given by the helper, taken back after 3 s | setup never gives this right |
| Parts of the app for an option (door, quiet, camera notice, ring) | only while that option is on; the app enables its own components | option's sentence in [options.md](options.md) |

How the rights are given: notification listener with `cmd notification allow_listener`, battery exemption with
`cmd deviceidle whitelist +`, own notifications with `pm grant ... POST_NOTIFICATIONS`, and login-code access
with `cmd appops set ... allow` (back to `default` when `codes` is off). Switching `codes` runs the rights step
in the background (`pocketside setup rights --auto`) over Pocketside's own adb server: on Android 15+ it grants
or revokes `RECEIVE_SENSITIVE_NOTIFICATIONS`, taking the notification listener off and giving it again around
the change. On Android 14 and lower that right does not exist: the app still sends notification text and the
service drops code-like text on arrival. A right this Android does not have is "no such right here", never a
failure.

An install that the phone blocks (Auto Blocker, Play Protect) has its own sentence. On the phone the app is
labelled **Pocketside** and appears in the Share menu as **My computer**.

## Step 6: keys, service, desktop and the phone's helper

After the choices and app, setup:

- makes this computer's TLS key and certificate (`~/.config/pocketside/link/computer.key` and `computer.crt`) and
  the app signing key (`~/.config/pocketside/sign/`), all mode 600; an existing link key and adb key are set to
  600 when setup uses them (the service loads the link key without re-checking its mode); LAN mode also makes an
  opaque 16-hex `host.id` (600) once and puts the first LAN address and port in the helper's `config` on the
  phone;
- gets the phone part into `~/.local/share/pocketside/phone/<version>/` and signs the app here: it downloads the
  archive named in `phone/release.json` over HTTPS and checks its size, SHA-256 and `SHA256SUMS`; with `--build`
  it builds `phone/build.sh` locally and compares the result with the release;
- copies the helper, scrcpy's server file, this computer's certificate and the signed app to
  `/data/local/tmp/pocketside/` on the phone (folder mode 700), starts the helper, and waits for the phone to
  dial in;
- installs the app and gives its rights;
- puts the service unit in `~/.config/systemd/user/pocketside.service`, reloads systemd and enables/starts it;
- copies the installed version under `~/.local/share/pocketside/versions/<version>/` with `current` pointing to
  it; the command is a link at `~/.local/bin/pocketside`;
- in LAN mode pins the phone app's certificate as `app.crt` during the QR/link enrollment above;
- writes the desktop entry and icon into `~/.local/share/applications/` and
  `~/.local/share/icons/hicolor/scalable/apps/`, and the window rules and keyboard shortcuts file into
  `~/.local/state/omarchy/toggles/hypr/pocketside.lua` (no file of yours is changed; a key you already bound in
  your own settings is left alone and named). Hyprland is reloaded;
- finishes with `pocketside check` and says:

```
Pocketside is ready. Click the phone in the bar to see your phone's alerts and to open its screen.
What it may do: pocketside option        If something doesn't work: pocketside check
Remove everything: pocketside uninstall, then omarchy plugin remove harbor-initiative.pocketside
```

Nothing is ever written into the plugin folder (a write there reloads the bar). Everything setup places is
recorded in `~/.local/state/pocketside/placed.json` before it is placed. If the computer is locked during setup,
setup waits and says so.

## Optional steps: calls and internet

These two steps run only when the `calls` or `internet` option is switched on, change nothing when it is off,
never run sudo or systemctl as root and never touch the phone when it is away. Safe to repeat.

- **`pocketside setup calls`:** asks BlueZ for paired devices offering hands-free calls (HFP AG UUID
  `0000111f-0000-1000-8000-00805f9b34fb`) whose announced name/Alias matches the model in `phone.json` (and
  the phone's name in the state when present). Exactly one match writes its Bluetooth address to
  `$XDG_STATE_HOME/pocketside/calls.json` (600, `{"address"}`) and says "Saved the phone's Bluetooth address for
  calls." None or more than one says so ("Bluetooth shows no paired phone with hands-free calls; nothing was
  changed." / "Bluetooth shows more than one paired phone with hands-free calls; nothing was changed.") and
  prints no device names.
- **`pocketside setup internet`:** takes the address from `calls.json` when present, else the same BlueZ HFP
  lookup (none or several refuses with "Bluetooth shows no paired phone with hands-free calls, so internet was
  not prepared." / "More than one paired phone offers hands-free calls, so internet was not prepared."). It
  writes or updates `$XDG_STATE_HOME/pocketside/internet.json` (600: month, bytes, key and `bt`, preserving
  existing values) and says "Saved the phone's Bluetooth address for internet." Then it gets the hotspot name
  and password: read over adb when the phone is connected and Android exposes them, otherwise asked once in a
  terminal (`Hotspot name on your phone:` / `Hotspot password on your phone:`); a repair or auto run that
  cannot ask says "No hotspot name and password were given; run setup internet in a terminal." It writes the
  pair to `$XDG_RUNTIME_DIR/pocketside/internet-install.conf` (600) and says "The hotspot name and password are
  ready. Run: sudo pocketside system internet". The server's own option Part (not setup) later runs
  `pocketside internet-arm` over setup's own adb server on 5041 to push the three helper scripts and a new key.
- **System files:** after those steps run `sudo pocketside system calls` or `sudo pocketside system internet`
  yourself. `pocketside system` with no name prints the exact paths, modes, owners and why and changes nothing.
  It verifies `system/SHA256SUMS`, copies to the fixed root-owned paths, records kind `root` before placement,
  reloads/enables the boot unit for calls, and for internet reads and deletes `internet-install.conf` and
  prints the beacon network and password once on first install ("Beacon network: ...", "Beacon password: ...",
  "Join it on your phone by hand."). `sudo pocketside system internet` needs a terminal; without one it prints
  "Run it in a terminal: sudo pocketside system internet" and exits 2. Take the files back per part with
  `sudo pocketside system calls --undo` / `sudo pocketside system internet --undo`; a changed file is left and
  named. The third part, `sudo pocketside system link`, is the optional LAN firewall rule described in Step 1
  (needs a terminal); `--undo` removes its marker and exact UFW rule. Uninstall refuses while any root file is
  recorded.

## The app left out

If you typed `n` at the app question:

- `alerts` is false in `settings.json`. No `needs` asks for the app; the panel shows one line: "Alerts are left
  out. Put them in with: pocketside setup app". The bar does not nag.
- The screen still works. Sharing from the phone and alerts do not.
- Options that have a part in the app (`apps`, `camera`, `music`, `quiet`, `ring`) cannot be switched on and say
  they need the app: "`<title>` needs Pocketside's app on your phone. Put it in with: pocketside setup app".
- `pocketside setup app` installs the app, gives its rights and sets `alerts` back to true.

## Re-running setup

Setup is safe to repeat at any time. Each step looks first and does only what is missing. A second run changes
nothing that is already right. The transport question is not asked again after `link` is stored; switch it with
`pocketside set link lan` or `pocketside set link tailscale` and run `pocketside setup`. `pocketside setup` waits
while setup, update or uninstall is already running. If the plugin was updated and the service is older, the bar
shows "Finish the update": run `pocketside update`.

## What is not installed by Pocketside

- Arch packages are never installed by setup; it prints the one command and waits.
- Tailscale itself is never installed or signed in by Pocketside; it is not needed in LAN mode (except by the
  `internet` option); the `tailscale` package is checked only when Tailscale is chosen (install it for `internet`).
- The LAN UFW rule and `/etc/pocketside/link-rule` marker are only placed when you run
  `sudo pocketside system link` yourself in a terminal; setup never runs sudo or changes the firewall.
- Developer options, Wireless debugging and the phone's pairing page are turned on by you on the phone.
- `calls`, `internet` and `link` system files/rule are only installed when you run `sudo pocketside system
  calls`, `sudo pocketside system internet` or `sudo pocketside system link` yourself (see [options.md](options.md)
  and Step 1 above); the system installer verifies `system/SHA256SUMS` and needs `sudo` (and a terminal for
  internet's beacon secret and the link firewall rule).
- The `judge` model and its programs are not downloaded by Pocketside; you fetch all 12 pinned files (including
  `LICENSE` and `Apache-2.0.txt`) and run `pocketside model get` to check them or `pocketside model put` to copy
  them (see [options.md](options.md)); `model get` downloads nothing.
- The phone part comes from `phone/release.json`; `pocketside setup --build` builds it locally (JDK and Android
  SDK needed).
- The 0.2.0 browser APK is downloaded by you from `https://pocketside.porb.dev/`; setup does not install a
  browser, change Android's unknown-sources, Play Protect, Auto Blocker or Developer Verification settings, or
  bypass those gates.
- Nothing is installed on another computer or phone.
