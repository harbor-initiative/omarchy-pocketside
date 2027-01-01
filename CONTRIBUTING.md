# Contributing

Thank you for helping with Pocketside. Contributions are accepted under the project's licence, **MIT + No Capture
License (MITNC-1.1)** (`LicenseRef-MITNC-1.1`), the same terms as the repository. By opening a pull request you
confirm you have the right to contribute the work under that licence.

## Sign-off

Add a Developer Certificate of Origin (DCO 1.1) sign-off to every commit:

```
Signed-off-by: Your Name <someone@example.org>
```

`git commit -s` adds it. Use a public identity you are comfortable publishing; do not put private addresses,
hosts or device names in commits or code. Files and commits in this repository name the publisher only as
"HARBOR Initiative".

## Source headers

Every new Python, Java, QML, JavaScript, shell or other source file starts with the project's two lines:

```
SPDX-License-Identifier: LicenseRef-MITNC-1.1
Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
```

Use the comment syntax of the file. Do not append the second line to the SPDX line with `|`. If a file carries
third-party code, keep that component's own notice and list it in [THIRD-PARTY.md](THIRD-PARTY.md).

## No private data

The repository is public. Do not include:

- your name, username, e-mail, home or work paths, hosts, IP or Tailscale addresses, Wi-Fi/hotspot names, Bluetooth
  addresses, serial numbers, phone numbers, device model, contacts, alert/message text, calendar data, keys,
  tokens, certificates, live pairing QR/link content or real screenshots;
- comments about your own devices, days, habits or decisions;
- real phone numbers: use `555-01xx`; names and addresses only from `example`;
- built output: APKs, dex files, jars, compiled camera programs, model files, logs, state files.

Test examples must be made up. `preview.png` and previews under `docs/media/` must be rendered with made-up data
with metadata stripped; use only the curated lightweight stills listed in `docs/media/manifest.json` (no
full-resolution video, audio, archives, fonts or executables in the repository). Before proposing a pull request,
read every changed line and check that no private value slipped in.

## Dependencies

- The computer side uses only the **Python standard library** (`python3 -I`). Do not add a pip package. The
  installed programs Pocketside needs (scrcpy, adb, openssl, avahi, wl-clipboard, tailscale) are listed in the
  README and used as installed programs; options list their own optional packages in [docs/options.md](docs/options.md).
  `tailscale` is the default link transport; setup skips the `tailscale` package check in LAN mode, though the
  `internet` option still needs it. The built-in QR encoder draws the LAN pairing QR in the terminal and wizard
  (`qrencode` is not used). UFW is only needed for the optional `sudo pocketside system link` firewall rule.
- The phone side compiles against the pinned JDK, Android build-tools and platform in `phone/versions` (Google's
  official SDK plus our small stand-ins for unpublished classes). Do not add a dependency that is not pinned
  there.
- The bar uses Omarchy's and Quickshell's QML API. Do not copy Omarchy source; use the documented parts in
  `bar/OPTIONS.md`. No font, third-party icon art or other binary is added to the repository; `preview.png` and
  curated previews under `docs/media/` (listed in `docs/media/manifest.json`) are rendered with made-up data and
  metadata stripped, and `desktop/pocketside.svg` is the project's own drawn icon.
- No symlinks; no writes into the plugin folder at run time (a write there reloads the bar).
- Never put a real LAN address, hostname, pairing token, QR link, certificate fingerprint or `pair.json` content in
  a test fixture, log, screenshot, preview or commit; use made-up documentation addresses and tokens. The LAN QR
  preview in `docs/media/` is a made-up, non-working example and is labelled as such.

## Tests

Tests run sealed: `tests/run` runs each test in `tests/sealed.sh` (no network, empty home, no desktop or session
bus, repository read-only, one temporary folder). The product contains no test switch, environment variable or
path; tests set the XDG variables and `HOME` and put stand-ins for `adb`, `scrcpy`, `tailscale`, `ufw`, `ip`,
`omarchy-*` and `hyprctl` first on `PATH`, and start the service through `tests/_service.py`. LAN transport,
QR payload/enrollment and the `system link` firewall part have sealed tests (no real phone, network or root).

```
python3 -I -B tests/run --quick     # the quick sealed tests (about a minute)
tests/run --strict                  # full sealed suite where the local environment allows it
```

The full suite needs a JDK and Android SDK for build/bridge tests, and some tests are `session_*.py` that need a
session bus, user systemd or a Wayland clipboard. The manual real-phone bridge test is
`tests/phone/bridge_live.py SERIAL PORT --go`; it is never run by `tests/run`, says what it will do before doing
it, and must only be run when explicitly asked. `.github/workflows/test.yml` runs only the quick sealed tests on
push and pull request, with `permissions: contents: read` and no secrets.

When changing user-visible behaviour, update the matching page in `docs/` (setup, privacy, security, limits,
uninstall, protocol, options) and `CHANGELOG.md` if it is a release-visible change. Comments explain the code,
not its history; the protocol document is in the present tense. A version change touches `manifest.json`,
`phone/VERSION` and `service/version.py` together; a protocol change bumps `proto` in the same change.
