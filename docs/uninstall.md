# Uninstall

**Run `pocketside uninstall` before `omarchy plugin remove harbor-initiative.pocketside`.**

`omarchy plugin remove` deletes only the plugin folder and runs no hook of ours. The service, the installed copies
under `~/.local/share/pocketside/`, the command link, keys and certificates, settings, desktop entry, icon, dock
pin, window rules (and the LAN UFW rule/marker if you installed it separately) and everything on the phone would
stay behind and go on running. `pocketside uninstall` is the command that takes all of that back; root system
items must be undone first.

## Steps

1. If `calls`, `internet` or `link` system files are installed (whether or not the option/transport is still
   in use), take them out first:

   ```
   sudo pocketside system calls --undo
   sudo pocketside system internet --undo
   sudo pocketside system link --undo
   ```

   (only the ones you installed). `pocketside system` with no name lists the fixed files; `sudo pocketside
   system NAME --undo` checks each recorded mark, removes exactly the recorded files and records, leaves a
   changed file and names it, and never touches shared folders. For `calls` it reads `/etc/pocketside/phone-bt`
   then `STATE/calls.json`, disables the boot unit and unblocks the phone in BlueZ; if neither address source
   is valid it refuses and leaves files and records. For `internet` it removes only the four per-interface
   DHCP/DNS UFW rules for Pocketside's three fixed connections on non-Tailscale interfaces (matched by comment
   `pocketside:<connection>`), never another `pocketside-*` rule or a Tailscale interface, and all five files; if
   UFW refuses it leaves them and says so. For `link` it removes only rules of the exact `pocketside:link` shape
   (`in on IFACE proto tcp to any port PORT comment pocketside:link`, never a global rule, another `pocketside-*`
   rule, a person's rule or a Tailscale interface rule) and the recorded `/etc/pocketside/link-rule` (600); if
   UFW refuses it leaves the marker and record and says so. While any root file is recorded, `pocketside
   uninstall` stops, names the files and tells you to take them out first (for the LAN firewall it names
   `sudo pocketside system link --undo`); it removes nothing until they are gone.

2. From the plugin folder (`~/.config/omarchy/plugins/harbor-initiative.pocketside`) run:

   ```
   pocketside uninstall
   ```

   If `pocketside` is not on your PATH, run `./service/pocketside uninstall` there. It asks once: type `yes`
   (or run `pocketside uninstall --yes` in a terminal). It holds the setup lock, so `setup`, `update` and another
   `uninstall` wait or are refused.

3. Remove the plugin folder with Omarchy:

   ```
   omarchy plugin remove harbor-initiative.pocketside
   ```

   (or `omarchy plugin remove harbor-initiative.pocketside --yes`). This removes the bar entry and the plugin
   folder. If you had already deleted the folder by hand, run the same command anyway to remove the entry.

## What uninstall does

- Stops and disables the user service `pocketside.service` (and its unit file), then walks `placed.json`
  backwards one item at a time: checks, removes, checks again, takes the item off the list.
- Removes the phone app only if it is signed with this computer's key (as an adb-pushed 0.2.0 app and a 0.1.x app
  are); an app signed with another key, another computer's app or a 0.2.0 browser-installed app signed with the
  Pocketside publisher key is left and named. App rights go with our app. The 0.2.0 onboarding wizard and
  `phone/download.json` add no new computer-side user files; the download metadata lives in the public repository,
  not in your home folder. A browser-installed publisher-signed app must be removed on the phone by hand:
  Settings > Apps > Pocketside > Uninstall (or `adb uninstall io.github.harbor_initiative.pocketside`), which also
  erases its app data and old pairing.
- Removes the rights this computer's setup gave the app: notification listener, battery exemption, its own
  notifications, login-code access (Android 15+, only if it had been given), and Android 17's local-network
  permission (`ACCESS_LOCAL_NETWORK`, only if setup gave it in LAN mode). Draw-over-other-apps is never given by
  setup and is not touched.
- Takes this computer off the phone's **Paired devices** list only when exactly one entry matches its public key;
  with no match or more than one match it names the entry to remove by hand.
- Stops the phone's helper, removes Pocketside's folder `/data/local/tmp/pocketside/` and its files by closed
  lists (helper, option dexes, scrcpy server copy, certificates, config/pid/logs, `kit/`, `model/` payload names
  from `phone/model.json` plus `model.sums` (stale too), `NOTICE.txt`, `run/*` and `*.new`, `internet/` names
  `svc.sh`, `h.sh`, `hs.sh`, `key`, `log`, `svc.pid`, `keep`, `stop`, `stopping`, `log.n`, `version`), leaving
  any unknown file, subfolder or symlink in place and naming it; the folders go only when empty. Licence entries
  of `phone/model.json` are not phone payloads, so any licence file on the phone is left and named. The phone's
  app and the phone's own logs are Android's to keep.
- Removes this computer's command link (`~/.local/bin/pocketside`), installed copies (`~/.local/share/pocketside/`),
  settings, keys (`~/.config/pocketside/`, including the adb key after the phone has forgotten it, the pinned
  phone certificates `app.crt`/`bridge.crt` and `host.id`), state and
  cache (`~/.local/state/pocketside/`, `$XDG_RUNTIME_DIR/pocketside/`, `~/.cache/pocketside/`), the desktop
  entry and icon, the dock pin (`omarchy dock unpin`), and the window rules file
  (`~/.local/state/omarchy/toggles/hypr/pocketside.lua`) with a Hyprland reload. It also sweeps the local model
  copy's pinned names (`DATA/model`: the 12 names of `phone/model.json`, `NOTICE.txt`, `model.sums`; unknown files
  you put there stay), the two option memories (`STATE/calls.json`, `STATE/internet.json`), and the runtime files
  (`RUN/search`, `RUN/internet`, `RUN/guard.sock`, `RUN/internet-install.conf`).
- Asks first about files waiting in `held/` (files shared from the phone that were not saved): type `save` to put
  them in your "From phone" folder or `drop` to delete them; Enter keeps them (saved). Files the user changed are
  left and named.
- Ends with the line `To remove the plugin itself, run: omarchy plugin remove harbor-initiative.pocketside` (or
  says the folder is already gone and how to remove Omarchy's entry).

If anything could not be removed, it stays on the list and is named at the end; a second run of `pocketside
uninstall` goes on from there.

## What stays

Uninstall leaves, and says it leaves:

- Files you sent or saved from the phone, in your "From phone" folders (Pictures and Downloads, or your chosen
  folders).
- Files you fetched for the model or put in `~/.local/share/pocketside/model/` whose names are not the pinned
  ones (the folder is kept if it still holds them; `model remove` names such files on the phone).
- Tailscale and any Arch packages you installed (Tailscale is optional in LAN mode; the `internet` option uses it
  and the `tailscale` package is installed as part of the packages list).
- Developer options and Wireless debugging on the phone, and Tailscale on the phone if you use it. Turn them off
  yourself: Settings > Developer options > Wireless debugging off; Developer options off; Tailscale off/uninstall
  if you no longer use it; and Settings > Apps > Pocketside > Uninstall if the app was left. If the app stays,
  turn off its local-network permission in Settings > Apps > Pocketside > Permissions > Nearby devices.
- The LAN UFW rule and `/etc/pocketside/link-rule` are root items and are **not** removed by `pocketside
  uninstall`: take them out first with `sudo pocketside system link --undo`.
- Lines in the computer's system journal and Android's own logs and usage records.
- The bar's entry in Omarchy's plugin list and its `shell.json` entry until `omarchy plugin remove` (and that
  file's layout after unpinning the dock icon).
- A 0.2.0 browser-installed app signed with the publisher key: `pocketside uninstall` does not remove it because
  it is not signed with this computer's key; remove it on the phone by hand (Settings > Apps > Pocketside >
  Uninstall). Its helper, adb pairing and computer-side files are still removed by uninstall; the app is named.
- Your own other files.

That is the complete closed list of what may be left. Anything else is a fault; run uninstall again and report it
with `pocketside report`.

## Phone out of reach

If the phone cannot be reached over adb (off, not on the same Wi-Fi, Wireless debugging off, or paired away), the
computer side is removed, but the phone items stay listed and it says so (including the model and internet phone
files when the phone folder cannot be cleared). It keeps only what a second run needs: `placed.json`, `phone.json`
with the serial, the adb key folder, the signing key to recognise our app, the installed command and current
version. It also prints the by-hand steps:

- Settings > Apps > Pocketside > Uninstall (removes the app and its rights; this is also how to remove a 0.2.0
  browser-installed publisher-signed app that uninstall left);
- Developer options > Wireless debugging > Paired devices: remove this computer;
- turn off Wireless debugging and Developer options;
- turn off Tailscale on the phone if you no longer use it;
- if you had installed the LAN firewall rule, remove it on the computer with `sudo pocketside system link --undo`.

Bring the phone back to the same Wi-Fi with Wireless debugging on, then run `pocketside uninstall` again to finish
the phone side.

## If the plugin folder is gone

The installed command (`~/.local/bin/pocketside`) and its copy under `~/.local/share/pocketside/` are separate
from the plugin folder. If you deleted the plugin folder or ran `omarchy plugin remove` first, run `pocketside
uninstall` from a terminal; it removes the installed copy, service, keys and phone side and tells you to remove
Omarchy's entry if it is still listed (or that the folder is already gone and how to remove the entry).

If the plugin folder is gone while the service runs, the service drops the link to the phone, shows the one
sentence "The plugin folder is gone; run pocketside uninstall to finish." as what it needs, and deletes nothing:
the keys, the record and the files stay. Finish with `pocketside uninstall`; it names Omarchy's entry if the
folder was removed with `omarchy plugin remove` or by hand. If the service is stopped, the unit is not removed
until uninstall runs.
