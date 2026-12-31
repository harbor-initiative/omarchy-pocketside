# Third-party components and notices

Pocketside itself is under the MIT + No Capture License (MITNC-1.1); see [LICENSE](LICENSE). This file lists the
other programs and components it uses or builds against, and the notices that apply. Pocketside ships **source
only**: no APK, dex, compiled camera program, model weights or third-party binaries are in this repository.

"Used as an installed program" means Pocketside runs the program by path; it does not copy its code or bundle it.

| Component | Licence | In this repository? | How Pocketside uses it |
|---|---|---|---|
| scrcpy 5.0.1 (program and `scrcpy-server` jar) | Apache-2.0 | No | Installed package; the service runs `scrcpy` with its own adb stand-in, and setup copies the installed package's `scrcpy-server` to the phone. The jar stays under its own package and notices. |
| adb / android-tools | Apache-2.0 AND BSD-3-Clause AND GPL-2.0-or-later AND LGPL-2.1-or-later AND MIT AND libselinux (Arch package metadata) | No | Installed program; used only by `setup/phone.py` through Pocketside's own adb server on port 5041. No linking. |
| Tailscale | BSD-3-Clause (upstream licence; Arch metadata says MIT) | No | Installed program/service; default link transport (carries the link's tailnet address) and required by the optional `internet` option. The opt-in LAN transport does not use it, though setup still checks the `tailscale` package. |
| qrencode (`libqrencode`) | LGPL-2.1-or-later | No | Optional installed program; if present, setup draws the LAN pairing URI as a terminal QR (the URI is passed on standard input, not as an argument). If absent, setup prints the link only. |
| OpenSSL | Apache-2.0 (OpenSSL 3) | No | Installed program; setup makes EC P-256 keys and self-signed certificates with `openssl`. |
| Avahi (`avahi-browse`) | LGPL-2.1-or-later | No | Installed program; setup reads `_adb-tls-pairing._tcp` and `_adb-tls-connect._tcp` mDNS records. |
| wl-clipboard (`wl-copy`, `wl-paste`) | GPL-3.0-or-later | No | Installed program; clipboard sync and copying a login code to the Wayland clipboard. Started as a separate program, not linked. |
| Python 3 | PSF-2.0 | No | Runtime on the computer; Pocketside uses the standard library only. |
| systemd (`systemctl`, `busctl`, logind) | LGPL-2.1-or-later | No | User service unit installed by setup; `systemctl` used by setup/uninstall and options, `busctl` and logind D-Bus by the optional `calls` and `internet` integration. |
| NetworkManager (`nmcli`), UFW (`ufw`), BlueZ (`bluetoothctl`), WirePlumber, iw, curl, iproute2 (`ip`), iputils (`ping`), xdg-utils | their own licences (LGPL-2.1-or-later / GPL-2.0-or-later / MIT / BSD / GPL-2.0-only etc., as installed) | No | Used as installed system programs/services only for the optional `internet`, `calls` and `dial` options. |
| bubblewrap (`bwrap`) | LGPL-2.1-or-later | No | Installed program; sandbox for the optional `camera` and `paper` options. |
| tesseract and its language data (`tesseract`, `tesseract-data-eng`, `tesseract-data-osd`) | Apache-2.0 | No | Installed programs for the optional `paper` option. |
| ImageMagick (`magick`) | ImageMagick License (Apache-2.0-compatible) | No | Installed program for the optional `paper` option. |
| Poppler (`pdfunite`) | GPL-2.0-or-later | No | Installed program for the optional `paper` option (combining page PDFs). Called as a program. |
| FFmpeg libraries (`libavcodec`, `libavfilter`, `libavutil`) | Arch `ffmpeg` is GPL-3.0-only; FFmpeg upstream is LGPL-2.1-or-later with optional GPL parts | No binary shipped; source only | Used only by the optional `camera` program (`options/camera/pocketside-camera.c`), which the **user compiles on their own computer** against their installed FFmpeg and PipeWire. Pocketside publishes no binary built against it. Arch's GPL-3.0 FFmpeg is incompatible with MITNC-1.1 for a distributed combined binary; that is why only source is published and the program is built locally. |
| PipeWire / libpipewire | MIT (some parts LGPL-2.1-or-later) | No | Linked at build time by the optional camera program on the user's machine; used as the sound/video service on the computer. |
| libva | MIT | No | Used by the camera program's `--check` and decoding (VA-API hardware H.264). |
| gcc, pkgconf | GPL-3.0-or-later / GPL-2.0-or-later (as installed) | No | Optional build tools for the camera program (`packages` of `camera`). |
| xdg-terminal-exec | MIT (as installed) | No | Optional program named by `kit` to open a terminal. |
| Folio | its installed licence | No | Optional file manager integration named by `folio`. |
| Android SDK (`android.jar`), build-tools (`aapt2`, `d8`, apksig), OpenJDK | Android Software Development Kit License; Apache-2.0 (aapt2/apksig, as applicable); OpenJDK GPL-2.0 with Classpath Exception | No | Needed only for `pocketside setup --build` and for building the phone part; installed and accepted by the user themselves, never redistributed here. |
| Gemma 4 E2B GGUF (`e2b.gguf`) | Apache-2.0 (Hugging Face tag) | No | Optional `judge` model fetched by the user from `ggml-org/gemma-4-E2B-it-GGUF` (`gemma-4-E2B-it-Q4_0.gguf`); 2,841,481,184 bytes, sha256 `8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52`. Not made or endorsed by Google. Gemma's own terms of use were not read beyond the licence tag. |
| llama.cpp release `b13759` (nine Android arm64 files) | MIT | No | Optional `judge` programs fetched by the user from `ggml-org/llama.cpp`; names, sizes and sha256 are pinned in `phone/model.json` and in [docs/options.md](docs/options.md). All 12 pinned entries include the licence source files `LICENSE` (MIT) and `Apache-2.0.txt`; `model put` builds `NOTICE.txt` from them on the phone. |
| Nerd Font / Material Design icon codepoints | codepoints are facts; fonts are SIL OFL 1.1, icons Apache-2.0 and others | No font or icon art shipped | Glyphs are drawn by the font installed on the user's computer. The Pocketside icon (`desktop/pocketside.svg`) was drawn new. |

## Omarchy

Pocketside is a plugin for Omarchy. It uses Omarchy's plugin API, bar parts and QML libraries, and its window rules
are loaded from Omarchy's toggles folder. No Omarchy source is copied into this repository; the login-code
detector in `service/codes.py` was written new. Omarchy itself is MIT-licensed:

```
MIT License

Copyright (c) David Heinemeier Hansson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

If a later change copies any part of Omarchy's source, that file and this file must carry the notice above.
The same applies to any fragment that follows other MIT/Apache-2.0 code: keep its notice in the file and list it
here.

## No copied code found

A comparison found no copied lines (30 characters or more, whitespace-normalised) from scrcpy 5.0.1, PipeWire
1.6.12 or Google's Edge Gallery in the Pocketside sources. scrcpy's server
class names and protocol layout are used for interoperability; protocol values are facts. scrcpy, adb, Tailscale,
OpenSSL, tesseract and the other programs above are used as installed programs.

## Licence notes

- MITNC-1.1 is source-available, not OSI open source. Distributions or stores with OSI-only policies (for example
  F-Droid) will refuse it.
- Every copy or substantial portion of Pocketside must keep the copyright notice, the whole `LICENSE` including
  its Sections 1 and 2, and the SPDX identifier.
- The camera program is built on the user's machine because a binary linked with Arch's GPL-3.0 FFmpeg cannot be
  distributed under MITNC-1.1. No such binary is published.
- Source files start with the two lines:

  ```
  SPDX-License-Identifier: LicenseRef-MITNC-1.1
  Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
  ```

  Files that would carry a third-party notice keep that notice as well.
