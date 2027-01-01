# Media gallery

This page is the human guide to the curated Pocketside previews. The machine-readable source of truth is
[`manifest.json`](manifest.json): every asset ID, path, preview hash and size, video URL, alt text, caption and
embed list comes from it. The previews in this repository are lightweight WebP stills; the full-resolution silent
MP4 videos are hosted separately at `https://pocketside.porb.dev/media/v1/videos/<id>.mp4`.

All 24 previews are rendered from **made-up data** (`Demo Phone`, `Harbor Demo`, `Demo Chat`, `Example-Hotspot`,
`Example Name`, `555-01xx`, `192.0.2.10`), with metadata stripped and no private values. They are supplementary to
the prose in the README and docs, never the only explanation of a feature.

## Provenance

- **Made-up data only.** No real screenshot, real notification, contact, phone number, address, hostname, token,
  pairing QR, certificate fingerprint, device serial, home path or file name appears in any preview or manifest
  text. Names, messages, media titles, SSIDs, numbers and addresses are invented; LAN examples use RFC 5737
  documentation addresses (`192.0.2.0/24`).
- **Real 0.2.0 UI over synthetic state.** The stills show the real Pocketside 0.2.0 QML/Qt Quick components,
  rendered against synthetic demo state and stand-ins, not real phone data or a live phone setup.
- **`core-mirror` screen demo.** The `core-mirror` preview shows a synthetic "Harbor Demo" page from a synthetic
  phone-screen demo, not an owner device recording, real account screen or camera image.
- **Metadata stripped.** Each WebP was encoded without EXIF, XMP, ICC, GPS, text chunks or other container
  metadata. The repository contains no masters, capture scripts, raw stills, posters, audio or full videos.
- **Silent videos.** Hosted MP4s are silent H.264 High yuv420p, 1920x1080, without audio, so no transcript is
  needed. Links are plain hyperlinks; no `<video>` player, autoplay or third-party host is embedded.
- **Licence.** The previews and manifest are covered by the repository's MITNC-1.1 licence like the rest of the
  tree. No third-party icons, fonts, music or footage are used.

## Coverage checklist

- [x] Core — bar and panel: `core-bar-panel`
- [x] Core — alert actions: `core-alerts`
- [x] Core — phone mirror window: `core-mirror`
- [x] Core — keyboard shortcuts: `core-shortcuts`
- [x] Core — files and options: `core-files-options`
- [x] Setup — wizard onboarding: `setup-onboarding`
- [x] Setup — LAN pairing QR (fake, non-working example): `setup-lan-qr`
- [x] Privacy — locked panel: `privacy-lock-card`
- [x] Option `lock`: `option-lock`
- [x] Option `apps`: `option-apps`
- [x] Option `camera`: `option-camera`
- [x] Option `kit`: `option-kit`
- [x] Option `paper`: `option-paper`
- [x] Option `music`: `option-music`
- [x] Option `quiet`: `option-quiet`
- [x] Option `ring`: `option-ring`
- [x] Option `dial`: `option-dial`
- [x] Option `battery`: `option-battery`
- [x] Option `folio`: `option-folio`
- [x] Option `add`: `option-add`
- [x] Option `search`: `option-search`
- [x] Option `judge`: `option-judge`
- [x] Option `calls`: `option-calls`
- [x] Option `internet`: `option-internet`

## Core

### `core-bar-panel` — Bar and panel

![Pocketside bar item with 82% and 5 alerts beside the Demo Phone panel, quick tiles and example alerts](previews/core-bar-panel.webp)

*Bar item and open panel with made-up data: Demo Phone at 82%, quick tiles and example alerts. [Full video (MP4, 1080p, 9.57 s, 101,904 bytes)](https://pocketside.porb.dev/media/v1/videos/core-bar-panel.mp4).*

### `core-alerts` — Alert actions

![Pocketside panel with the Demo Chat alert expanded, showing Reply, Open on phone, Silence app and Clear](previews/core-alerts.webp)

*Alert actions with made-up data: the Demo Chat alert row open on the panel with reply and clear controls. [Full video (MP4, 1080p, 9.33 s, 101,873 bytes)](https://pocketside.porb.dev/media/v1/videos/core-alerts.mp4).*

### `core-mirror` — Phone mirror window

![Phone mirror window showing the synthetic Harbor Demo page beside the Pocketside bar item](previews/core-mirror.webp)

*Phone mirror window with the synthetic Harbor Demo page recorded on a demo phone; made-up data only. [Full video (MP4, 1080p, 8.50 s, 239,207 bytes)](https://pocketside.porb.dev/media/v1/videos/core-mirror.mp4).*

### `core-shortcuts` — Keyboard shortcuts

![Keyboard shortcuts page listing Super+Ctrl chords, anywhere keys and solo keys for Pocketside](previews/core-shortcuts.webp)

*Keyboard shortcuts page showing Super+Ctrl chords, anywhere keys and solo keys. [Full video (MP4, 1080p, 8.93 s, 135,872 bytes)](https://pocketside.porb.dev/media/v1/videos/core-shortcuts.mp4).*

### `core-files-options` — Files and options

![What may it do? settings page with Picture and Options switches and short descriptions](previews/core-files-options.webp)

*What may it do? page with made-up example settings, file transfers and option switches. [Full video (MP4, 1080p, 9.77 s, 198,741 bytes)](https://pocketside.porb.dev/media/v1/videos/core-files-options.mp4).*

## Setup

### `setup-onboarding` — Setup wizard

![Setup wizard Connection step offering Tailscale and this local network as connection choices](previews/setup-onboarding.webp)

*Setup wizard Connection step; example computer and phone labels only, no live pairing. [Full video (MP4, 1080p, 13.20 s, 104,731 bytes)](https://pocketside.porb.dev/media/v1/videos/setup-onboarding.mp4).*

### `setup-lan-qr` — LAN pairing QR

![Setup wizard LAN step with a fake QR code, paste-able example link and Copy link button](previews/setup-lan-qr.webp)

*LAN pairing step with a made-up, non-scannable QR and a fake 192.0.2.10 link; not a working pairing code. [Full video (MP4, 1080p, 8.00 s, 129,804 bytes)](https://pocketside.porb.dev/media/v1/videos/setup-lan-qr.mp4).*

## Privacy

### `privacy-lock-card` — Locked panel

![Locked Pocketside panel reading Locked. Alerts are hidden., with no alert text or file names visible](previews/privacy-lock-card.webp)

*Locked panel hiding alerts and private titles; only a generic example file notice remains visible. [Full video (MP4, 1080p, 9.80 s, 87,872 bytes)](https://pocketside.porb.dev/media/v1/videos/privacy-lock-card.mp4).*

## Options

### `option-lock` — Lock option

![Lock option card asking for the phone PIN with a numeric keypad and one-try wording](previews/options/option-lock.webp)

*Lock option card with a made-up PIN keypad and one-try wording; no real PIN is entered. [Full video (MP4, 1080p, 11.70 s, 131,423 bytes)](https://pocketside.porb.dev/media/v1/videos/option-lock.mp4).*

### `option-apps` — Apps option

![Alert click opening an example app window beside the Pocketside panel](previews/options/option-apps.webp)

*Apps option opening a synthetic Demo Chat window from an example alert. [Full video (MP4, 1080p, 11.80 s, 183,111 bytes)](https://pocketside.porb.dev/media/v1/videos/option-apps.mp4).*

### `option-camera` — Camera option

![Camera preview showing a synthetic test pattern instead of a real scene](previews/options/option-camera.webp)

*Camera option preview showing the synthetic Harbor Demo test card, not a real scene. [Full video (MP4, 1080p, 11.27 s, 265,912 bytes)](https://pocketside.porb.dev/media/v1/videos/option-camera.mp4).*

### `option-kit` — Testing kit option

![Testing kit page with log entries, dark mode, big text and a local test page](previews/options/option-kit.webp)

*Testing kit page with made-up log entries, display toggles and a local demo page. [Full video (MP4, 1080p, 12.73 s, 173,265 bytes)](https://pocketside.porb.dev/media/v1/videos/option-kit.mp4).*

### `option-paper` — Paper option

![Page photos selected with a Make PDF action and a searchable PDF preview](previews/options/option-paper.webp)

*Paper option selecting two synthetic page photos and producing one searchable PDF. [Full video (MP4, 1080p, 13.77 s, 167,071 bytes)](https://pocketside.porb.dev/media/v1/videos/option-paper.mp4).*

### `option-music` — Music option

![Phone music controls showing the synthetic Quiet Harbor track and placeholder art](previews/options/option-music.webp)

*Music option controls showing the synthetic Quiet Harbor track by Harbor Demo. [Full video (MP4, 1080p, 12.20 s, 132,939 bytes)](https://pocketside.porb.dev/media/v1/videos/option-music.mp4).*

### `option-quiet` — Quiet option

![Do-not-disturb card saying the phone is quiet too with a Keep it ringing button](previews/options/option-quiet.webp)

*Quiet option showing the do-not-disturb card with a Keep it ringing action. [Full video (MP4, 1080p, 11.30 s, 136,653 bytes)](https://pocketside.porb.dev/media/v1/videos/option-quiet.mp4).*

### `option-ring` — Ring option

![Ring tile for finding the phone with the 30 second ring wording and Stop button](previews/options/option-ring.webp)

*Ring option tile with the 30 second ring wording and a Stop ringing button. [Full video (MP4, 1080p, 12.27 s, 147,725 bytes)](https://pocketside.porb.dev/media/v1/videos/option-ring.mp4).*

### `option-dial` — Dial option

![Dial card asking to open an example 555 number in the phone dialler](previews/options/option-dial.webp)

*Dial option card asking to open a made-up 555-01xx number in the phone dialler. [Full video (MP4, 1080p, 11.63 s, 172,399 bytes)](https://pocketside.porb.dev/media/v1/videos/option-dial.mp4).*

### `option-battery` — Battery option

![Battery notice showing a full charge and the you left your phone reminder](previews/options/option-battery.webp)

*Battery option notices showing a full charge and the you left your phone reminder. [Full video (MP4, 1080p, 12.27 s, 155,028 bytes)](https://pocketside.porb.dev/media/v1/videos/option-battery.mp4).*

### `option-folio` — Folio option

![Folio file menu with Send to Phone on an example demo notes file](previews/options/option-folio.webp)

*Folio option file menu with Send to Phone on the synthetic demo-notes.txt file. [Full video (MP4, 1080p, 12.27 s, 181,644 bytes)](https://pocketside.porb.dev/media/v1/videos/option-folio.mp4).*

### `option-add` — Add option

![Quick-add line with kind chips and an example reminder confirmation](previews/options/option-add.webp)

*Add option quick-add line with kind chips and a made-up reminder confirmation. [Full video (MP4, 1080p, 12.20 s, 170,254 bytes)](https://pocketside.porb.dev/media/v1/videos/option-add.mp4).*

### `option-search` — Search option

![Gallery search results for a sample word using placeholder images](previews/options/option-search.webp)

*Search option showing example Gallery results for a sample search word using placeholder images. [Full video (MP4, 1080p, 13.67 s, 170,821 bytes)](https://pocketside.porb.dev/media/v1/videos/option-search.mp4).*

### `option-judge` — Judge option

![What needs me? marks on example alerts with the can be wrong caveat](previews/options/option-judge.webp)

*Judge option marking example alerts with the can be wrong caveat visible. [Full video (MP4, 1080p, 13.30 s, 151,906 bytes)](https://pocketside.porb.dev/media/v1/videos/option-judge.mp4).*

### `option-calls` — Calls option

![Incoming-call card from Example Name with decline and hang-up buttons](previews/options/option-calls.webp)

*Calls option incoming-call card from made-up caller Example Name with decline and hang-up. [Full video (MP4, 1080p, 12.77 s, 149,030 bytes)](https://pocketside.porb.dev/media/v1/videos/option-calls.mp4).*

### `option-internet` — Internet option

![Hotspot network card with Example-Hotspot SSID and example connection state](previews/options/option-internet.webp)

*Internet option hotspot card with the made-up Example-Hotspot SSID and example state. [Full video (MP4, 1080p, 12.77 s, 145,378 bytes)](https://pocketside.porb.dev/media/v1/videos/option-internet.mp4).*

## Budgets and formats

| Kind | Format | Dimensions | Target | Hard cap |
|---|---|---|---|---|
| UI preview | WebP lossy, metadata stripped | 1280–1440 px wide | ≤ 80 KB (81,920 bytes) | ≤ 150 KB (153,600 bytes) |
| Option preview | WebP lossy, metadata stripped | 960–1280 px wide | ≤ 60 KB | ≤ 100 KB |
| Full video (hosted only) | MP4 H.264 High yuv420p, silent | 1920×1080 | ≤ 6 MiB, 10–30 s | ≤ 12 MiB, 45 s |
| Whole `docs/media/` | — | — | ≤ 3 MB | ≤ 4 MiB (4,194,304 bytes) |

The manifest's `budgets` object holds the exact byte ceilings. The repository keeps only WebP stills; adding
full-resolution video, audio, GIFs, archives, fonts, executables or masters to the repository is not allowed.

## Naming and layout

- Flat, predictable paths: `previews/<id>.webp` for core, setup and privacy assets;
  `previews/options/option-<name>.webp` for the 16 option assets.
- Asset IDs are the filename stem without extension and never include dates, versions, usernames or hostnames.
  They use lowercase kebab-case only: `^[a-z0-9]+(?:-[a-z0-9]+)*$`, with group prefixes `core-`, `setup-`,
  `privacy-` and `option-`.
- Stable IDs survive format and encoding changes. No symlinks, no nested themes, no per-version folders and no
  unrecognised files under `docs/media/` (only `README.md`, `manifest.json` and the previews listed in
  `manifest.json`).
- The root `preview.png` hero is separate and is not duplicated in `docs/media/`.

## Manifest fields

`manifest.json` is canonical (schema 1). Its fields are:

- `schema`, `updated`, `license`, `site_base`, `budgets`: document metadata and byte ceilings.
- `assets`: sorted by `id`; each asset has:
  - `id`, `area`, `title`; `demo_data` (`"made-up"`) and `captured` date;
  - `preview`: `path` (relative to `docs/media/`), `format` (`"webp"`), `bytes`, `width`, `height`, `sha256`;
  - `still`: always `null` for the current still-only set;
  - `video`: `url`, `mirror_url` (or `null`), `bytes`, `width`, `height`, `duration_s`, `codec`, `sha256`;
  - `poster`: hosted poster `url`, `bytes`, `width`, `height`, `sha256`;
  - `alt` and `caption`: required, non-empty, and identical to the text used when the asset is embedded;
  - `embeds`: repository-relative Markdown files that actually embed the asset.
- `coverage`: the required core, setup, privacy groups and all 16 option keys mapped to their asset IDs.

## Adding or updating an asset

1. Render the preview from made-up data only, with the real 0.2.0 UI over synthetic state; label any fake LAN QR or
   link as a non-working example. Strip all metadata (`exiftool -all=` or `magick -strip`).
2. Encode a WebP within the budgets above and confirm its dimensions, bytes and SHA-256. Do not put videos,
   masters, raw captures or capture tooling in the repository.
3. Save it at the stable path (`previews/<id>.webp` or `previews/options/option-<name>.webp`).
4. Update `manifest.json` (keep assets sorted by `id`, update `bytes`/`sha256`/`width`/`height`, keep `alt` and
   `caption` non-empty, and list every Markdown file that embeds the preview in `embeds`).
5. Embed the image with the exact manifest `alt`, the exact manifest `caption` in the caption line, and a plain
   link to the full video with duration and size. Embed everywhere the planned map expects it (`README.md`,
   `docs/options.md`, `docs/setup.md`, `docs/privacy.md`, `docs/security.md`, and this gallery).
6. If the video or poster is new or re-encoded, publish it under a new immutable hosted version (`/media/v2/`)
   before switching repository links; never overwrite a published `/media/v1/` file.
7. Run the offline validation below and the privacy checklist.

## Offline validation

No network is needed:

```sh
python3 -I -B tests/run docs_media_manifest
python3 -m json.tool docs/media/manifest.json >/dev/null
```

The sealed test checks the manifest schema, the 24 asset IDs, all 16 option mappings, coverage, every preview file
(existence, bytes, SHA-256 and WebP dimensions), the total budget, non-empty alt/caption, embed files and paths,
no extra files or symlinks under `docs/media/`, no video/audio/binaries outside the allowlist, and the privacy
scan.

## Privacy checklist

- [x] Made-up data only: `Demo Phone`, `Harbor Demo`, `Demo Chat`, `Example-Hotspot`, `Example Name`; no real
  contacts, messages, calendar, photos or app content.
- [x] Phone numbers only in `555-01xx` form; addresses only RFC 5737 documentation ranges (`192.0.2.0/24`,
  `198.51.100.0/24`, `203.0.113.0/24`); no real IP, hostname, SSID or certificate fingerprint.
- [x] No home paths, usernames, emails, private capture paths, tokens, keys, serials, device names or live pairing
  QR/link; the LAN QR preview is fake, non-scannable and labelled as non-working.
- [x] Metadata stripped from every WebP (no EXIF/XMP/ICC/GPS/text chunks); no audio track in hosted videos.
- [x] Alt text and captions are accurate, concise, describe the visible subject and state, and say that the data
  is made up; every preview is supplementary to prose.
- [x] Public repository contains only curated lightweight previews and this manifest/guide; full videos and
  posters live only on the no-log static site block, with no scripts, cookies, analytics or third-party requests.
- [x] No claim of real-phone validation is made by any preview or caption.
