# AGENTS.md

For coding agents working in this public repository. Read [README.md](README.md) for what Pocketside is and
[CONTRIBUTING.md](CONTRIBUTING.md) for contribution terms before changing code. Everything in this repository is
public: do not add private data, secrets, personal identifiers, or claims that are not true of this tree.

## Project at a glance

Pocketside shows an Android phone in the Omarchy bar: battery, alerts, screen, sound and shared files, on this
computer. It is an Omarchy plugin (`manifest.json`) made of:

- a QML bar widget, panel parts and the onboarding overlay in `bar/`;
- a computer-side Python 3 service and CLI in `service/` (standard library only);
- setup, the onboarding backend, update, uninstall, signing and placement in `setup/`;
- an Android app and bridge compiled against a pinned JDK and Android SDK in `phone/`;
- independent options in `options/<name>/`;
- system-level files for the optional `calls` and `internet` options in `system/`;
- sealed tests in `tests/`.

Releases are experimental; read the tested/untested status in [README.md](README.md) and the limits in
[docs/limits.md](docs/limits.md).

## Repository map

| Path | What lives there |
|---|---|
| `manifest.json` | Omarchy plugin manifest: id, version, entry points, bar widget metadata. |
| `bar/` | Bar widget, panel, onboarding overlay and their QML/JS. `bar/OPTIONS.md` documents the parts API options may use. |
| `desktop/` | Desktop entry template, icon, window rules and shortcut rules. |
| `service/` | Service modules, `service/pocketside` CLI, `service/version.py` (`VERSION`, `PROTO`). |
| `setup/` | Setup, onboard backend, update, uninstall, publisher/release signing and system placement. |
| `phone/` | Android app (`app/`), core bridge (`bridge/`), compile stubs (`stubs/`), `build.sh`, `pack.py`, pinned tools in `versions`, release/download metadata. See `phone/README.md`. |
| `options/<name>/` | One self-contained option: `option.json`, Python parts, QML parts, optional `i18n/en.json` and `phone/*.java`. `_`-prefixed folders (`_template`) are examples and are never built. |
| `system/` | Files installed by `pocketside system` for `calls` / `internet`, with `SHA256SUMS`. |
| `docs/` | User-facing guides: `setup.md`, `options.md`, `security.md`, `privacy.md`, `limits.md`, `protocol.md`, `uninstall.md`. |
| `docs/media/` | Curated lightweight previews for the docs and README, with `manifest.json` (canonical inventory) and `README.md` (gallery and validation rules). No full-resolution video. |
| `tests/` | Sealed tests: `tests/run` runner, `tests/sealed.sh` sandbox, helpers named `_*.py`, fixtures and `bar/` harness. |
| `.github/workflows/test.yml` | CI: quick sealed tests only, with `contents: read` and no secrets. |

Root documents: [README.md](README.md) (users), [CONTRIBUTING.md](CONTRIBUTING.md) (contributors), [SECURITY.md](SECURITY.md)
(private vulnerability reports and scope), [THIRD-PARTY.md](THIRD-PARTY.md), [CHANGELOG.md](CHANGELOG.md),
[LICENSE](LICENSE) (MITNC-1.1, source-available, not OSI open source).

## Safe commands

All commands run from the repository root; use repo-relative paths. Tests are sealed and need no phone, desktop,
session bus, JDK, Android SDK or network for the quick set. They do need `python3` and `bubblewrap` (`bwrap`).

```text
python3 -I -B tests/run --quick             # quick sealed tests (about a minute)
python3 -I -B tests/run NAME [NAME...]      # selected tests by file stem (e.g. settings_load)
tests/run --strict                          # full sealed suite (long; needs the local build environment)
tests/run --no-skips                        # fail if a test cannot run here (pre-release check)
python3 -I -B service/pocketside help       # read-only CLI usage text
python3 -m json.tool manifest.json >/dev/null
python3 -I -B tests/run docs_media_manifest # docs/media manifest, hashes, coverage, budgets
python3 -m json.tool docs/media/manifest.json >/dev/null
git diff --check                            # whitespace/conflict check
```

- The full suite needs a JDK and Android SDK for build/bridge tests (`JAVA_HOME` and `ANDROID_SDK`); tests that
  need a session bus, user systemd or a Wayland clipboard report `skipped: <reason>` when those are absent. Some
  long build tests have their own timeouts in `tests/run`.
- `tests/phone/bridge_live.py SERIAL PORT --go` changes a real phone in steps and is never run by `tests/run`.
  Do not run it, or anything that installs/updates/uninstalls on this machine or a phone, unless the task
  explicitly asks for it. Inside tests, use the stand-ins and `tests/sealed.sh`; never add a test switch,
  environment variable or path to product code.
- New tests are named `<area>_<topic>.py` (matching `*_*.py` without a leading `_`), run through `tests/run`, and
  print `PASS` lines, no `FAIL` lines on success, and exit 0; when a prerequisite is missing print one
  `skipped: <reason>` line and exit 0.
- Phone builds are manual: `JAVA_HOME=<jdk> ANDROID_SDK=<sdk> phone/build.sh [--out DIR] [--app DIR]`, using the
  pinned versions and hashes in `phone/versions`. See `phone/README.md`.

## Verify before handing off

1. Run `git diff --check`, validate any JSON you changed (`python3 -m json.tool FILE >/dev/null`), and run the
   relevant tests: `python3 -I -B tests/run --quick` for general changes, plus the named tests for the area touched.
2. If both sides of the link or the phone build changed, check the matching `tests/option_*`, `tests/build_*` or
   `tests/bridge_*` tests where the local build environment allows.
3. If a version changed, update `manifest.json`, `phone/VERSION` and `service/version.py` together. If the link
   protocol changed, bump `PROTO` in `service/version.py` and update [docs/protocol.md](docs/protocol.md).
4. For user-visible behaviour changes, update the matching page in `docs/` and, for release-visible changes,
   [CHANGELOG.md](CHANGELOG.md). Docs are written in the present tense.
5. Re-read your diff for private data and unsupported claims before finishing.

## Invariants

### Public neutrality and privacy

- Never commit or paste into code, comments, tests, logs, fixtures or screenshots: your name, username, e-mail,
  home or work paths, hosts, IP or Tailscale addresses, Wi-Fi/hotspot/Bluetooth names or addresses, serial numbers,
  phone numbers, real device models, contacts, alert/message text, calendar data, keys, tokens, certificates,
  pairing QR/token contents, or real screenshots.
- Use made-up data in tests and examples: `example` names/domains, documentation addresses and `555-01xx` phone
  numbers. `preview.png` and every preview under `docs/media/` must be rendered from made-up data with metadata
  stripped; no live pairing QR/token, real device name, path, host or alert text. Full-resolution videos are hosted
  outside this repository; see `docs/media/README.md` and `docs/media/manifest.json`.
- Files and commits name the publisher only as **HARBOR Initiative**. Contributions are accepted under
  MITNC-1.1; add a DCO sign-off (`git commit -s`) to every commit.
- Report vulnerabilities privately through GitHub's private vulnerability reporting (see [SECURITY.md](SECURITY.md)),
  never in a public issue. `pocketside report` prints a sanitised bug-report summary.
- No unsupported claims: keep the tested/untested status and known limits in `README.md`, `docs/limits.md`,
  `docs/options.md` and `SECURITY.md` honest. Do not describe real-phone validation or feature support that was
  not actually verified.

### Dependencies and platform

- The computer side is Python 3 standard library only and is run with `python3 -I` (do not add pip packages).
  Installed programs Pocketside uses (`scrcpy`, `adb`, `openssl`, `avahi`, `wl-clipboard`, `tailscale`) are listed
  in `README.md`; options list their optional packages in `docs/options.md` and in the panel.
- The phone side compiles only against the pinned JDK, build-tools and platform in `phone/versions` plus the
  small stubs in `phone/stubs/` and `options/*/phone/stubs/`.
- The bar uses Omarchy's and Quickshell's documented QML API (see `bar/OPTIONS.md`); do not copy Omarchy source.
  Do not add fonts, icons or other binaries except `preview.png` and curated previews under `docs/media/` listed in
  `docs/media/manifest.json` (no video, audio, archives, fonts or executables).
- No symlinks, and no runtime writes into the plugin folder (a write there reloads the bar).
- Do not commit build output or runtime state: `.apk`, `.dex`, `.jar`, `.zip`, `.class`, `.so`, logs, state files,
  `__pycache__`, model files. `.gitignore` and `.gitattributes` (LF text, binary PNG) are the source of truth.

### Licence headers

Every new source file (Python, QML, JavaScript, Java, C, shell, Lua, desktop/setup templates) starts with these
two lines in the file's comment syntax:

```text
SPDX-License-Identifier: LicenseRef-MITNC-1.1
Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
```

Do not join the two lines with `|`. Keep third-party notices with their component and list the component in
[THIRD-PARTY.md](THIRD-PARTY.md).

### Options, bar and backend

- An option is a folder `options/<name>/` with `option.json`, its Python parts, its QML parts and optional phone
  code. A folder whose name starts with `_` is an example and is never built or shipped.
- The bar never names an option. Options fill **places** (files named in `option.json`'s `bar` list such as
  `Row.qml`, `Page.qml`, `Tile.qml`, `Glyph.qml`, `Window.qml`); `bar/OPTIONS.md` is the contract. Load an
  option's parts only while the state's `ready` names it; an option that is off costs nothing.
- Every option defaults to off and is independent: a fault in one must not stop the core or other options.
- Option QML must show nothing private when the computer is locked: panel places are empty, tiles/glyphs/windows
  show no title, name, file or photo, and nothing from state is retained where it could appear later.
- Option code lives in the option folder, not in core files. Core phone code lives in `phone/app/` or
  `phone/bridge/`; option phone code lives in `options/<name>/phone/*.java` and becomes its own `option-<name>.dex`.
- Changing option requirements or user-visible limits updates `option.json`/panel text as appropriate and
  [docs/options.md](docs/options.md) or [docs/limits.md](docs/limits.md).

### Style and focus

- Reuse existing patterns, helpers and naming in the touched area; comments explain the code, not its history.
- Keep user-facing text in English (the tree ships English texts only).
- Do not weaken or delete tests to make a change pass. If behaviour changes, update the matching docs and tests
  together. Do not add dead code, shims or unused compatibility aliases.
