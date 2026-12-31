# Setup guide

**0.1.0 has terminal setup only.** A computer-side graphical onboarding wizard with a QR code to download the
phone app and help connect the phone is planned for the first minor update (0.2.0); it is not part of this release.

Pocketside connects this computer with your Android phone. Setup is a guided terminal session of about ten
minutes. It can be stopped with Ctrl+C at any point; what is done stays, and running `pocketside setup` again
continues where it stopped. Ctrl+C exits with code 130 and prints no traceback.

Start it from the bar (**Set up** / **Finish setup**). Before the first setup has installed the `pocketside`
command, start it by hand with
`python3 -B -I ~/.config/omarchy/plugins/harbor-initiative.pocketside/service/pocketside setup`; afterwards
`pocketside setup` runs it. Run one step with
`pocketside setup STEP` (`computer`, `pair`, `tailscale`, `keys`, `bridge`, `connected`, `choices`, `app`,
`rights`, `calls`, `internet`, `desktop`, `check`; `calls` and `internet` are optional steps that do nothing
unless those options are switched on). `pocketside setup --build` builds the phone part from source (needs a JDK
and Android SDK you install). `phone/release.json` names the published archive `pocketside-phone-0.1.0.zip` in the
`v0.1.0` release; setup and update download it over HTTPS, check its size, SHA-256 and `SHA256SUMS`, and update
has no `--build` option. `setup`, `update` and `uninstall` hold one lock; a second one says so and ends.

## What you need before starting

- Your phone beside you, unlocked, on the same Wi-Fi as this computer.
- **Omarchy 4.5 or newer** (built and checked on 4.6.3; 4.5 untested).
- **Android 14 or newer** (only Android 17 on one Android phone has been tested). `lock`, `apps`, `add` and `search`
  need **Android 16 or newer** and say "Not possible on this phone" on older Android. Android 14 and 15 lack the
  lock listener and some app functions those options need.
- **Tailscale on both**, signed in with the same account. On the phone, install it from the Play Store.
- **scrcpy 5.0.1** (checked with `scrcpy --version`). Another version works, but setup and `pocketside check`
  say "not tested with this version".
- English texts only; other phone languages are untested.
- Administrator rights: none for the core. `calls` and `internet` have optional system files installed later by
  `sudo pocketside system calls` / `sudo pocketside system internet`; `system internet` needs a terminal.

At the terminal, setup first says:

```
Pocketside connects this computer with your Android phone. This takes about ten minutes.

You need:
  - your phone beside you, unlocked, on the same Wi-Fi as this computer
  - Tailscale on both, signed in with the same account (on the phone: from the Play Store)

It puts a command, a background service and window rules on this computer, and a helper and a
small app on your phone. pocketside uninstall takes everything back.

Press Enter to begin, or Ctrl+C to leave:
```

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

## Step 1: programs and Tailscale here

Setup checks the programs above, compares the scrcpy version, checks that Tailscale is on here and signed in
(`tailscale status --json`), and puts the `pocketside` command in `~/.local/bin`. If Tailscale is off here:
run `tailscale up` and run setup again. If it is signed out: sign in to Tailscale first.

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

The names differ a little from phone to phone. The six-digit code comes from that page on the phone; setup
passes it to `adb pair` on standard input, never as a command-line argument. Setup reads the serial from the
phone it connected to and compares it with the announced serial; later connections go only to that serial, which is
announced on the local network and checked against the phone's answer but is not a cryptographically pinned
identity.

**Pair on a network you trust.** A paired computer has full control of the phone (developer rights, adb shell).
Pocketside uses its own adb server on port 5041, its own HOME and key folder under `~/.config/pocketside/adb/`,
and never starts, stops or uses your own adb server on 5037. It stops its adb server at the end of each step.
Pairing uses the local network; `adb` pairing is not carried over Tailscale.

One phone belongs to one computer. A second phone would take the pairing away, so setup asks before doing that.

## Step 3: Tailscale on the phone

Setup checks that Tailscale is installed and on on the phone. It never turns it on from here:

- Not installed: "Tailscale isn't on your phone. Install it from the Play Store, sign in with the same account as
  on this computer, then press Enter:"
- Installed but off: setup says Tailscale is off on your phone and asks you to open the Tailscale app on the
  phone and turn it on.
- On but another account: the connection step says "Check that both are on Tailscale with the same account".

The link will only work while both devices are on the same tailnet.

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
  it and set `alerts` back to true.
- The app is signed with a key made on this computer. Setup checks the certificate of an app already on the
  phone: an app signed with another key or set up for another computer gets its own sentence and nothing is
  changed without your yes.
- The phone must be unlocked while the app's rights are given.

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
| Network | app manifest; it talks only over the link | "It talks only to your computer, over Tailscale." |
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
  600 when setup uses them (the service loads the link key without re-checking its mode);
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
  named. Uninstall refuses while any root file is recorded.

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
nothing that is already right. `pocketside setup` waits while setup, update or uninstall is already running. If
the plugin was updated and the service is older, the bar shows "Finish the update": run `pocketside update`.

## What is not installed by Pocketside

- Arch packages are never installed by setup; it prints the one command and waits.
- Tailscale itself is never installed or signed in by Pocketside.
- Developer options, Wireless debugging and the phone's pairing page are turned on by you on the phone.
- `calls` and `internet` system files are only installed when you run `sudo pocketside system calls` or
  `sudo pocketside system internet` yourself (see [options.md](options.md)); the system installer verifies
  `system/SHA256SUMS` and needs `sudo` (and a terminal for internet's beacon secret).
- The `judge` model and its programs are not downloaded by Pocketside; you fetch all 12 pinned files (including
  `LICENSE` and `Apache-2.0.txt`) and run `pocketside model get` to check them or `pocketside model put` to copy
  them (see [options.md](options.md)); `model get` downloads nothing.
- The phone part comes from `phone/release.json`; `pocketside setup --build` builds it locally (JDK and Android
  SDK needed).
- Nothing is installed on another computer or phone.
