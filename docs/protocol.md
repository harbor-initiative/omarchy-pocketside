# Protocol

This page describes the link between the computer and the phone as the code behaves now. One version (`0.2.0`)
and one protocol number (`proto: 1`) are carried by the plugin, service, helper and app. The protocol number is
included in every first line; it counts up only when something breaks between versions.

## Transport and addresses

- **Transport setting:** `settings.json` `link` is `tailscale` (default) or `lan`. The service follows the setting
  live and rebinds; `setup` asks once and stores it. Stored value other than `lan` is treated as `tailscale`.
- **Port 47561** on the computer, from `settings.json` (change by hand, then run `pocketside setup`). The listener
  binds one explicit address, never `0.0.0.0`/`::`.
  - `tailscale`: this computer's own Tailscale address, read from `tailscale status --json`, which must be in
    `100.64.0.0/10`. If Tailscale is off or the address is outside the tailnet, it does not listen.
  - `lan`: the first usable IPv4 LAN address from the kernel's `ip -4 -o addr show scope global` view, keeping
    only RFC1918 (`10/8`, `172.16/12`, `192.168/16`) and link-local (`169.254/16`) addresses on non-virtual
    interfaces (loopback, Tailscale, WireGuard, Docker/bridge/veth/tun/tap, podman, CNI, ZeroTier etc. excluded),
    deduplicated and ordered with the default-route interface first. With no usable address it does not listen
    and logs `no local network address, waiting`. It never calls Tailscale in LAN mode. An address change closes
    the old socket and binds the new first address.
- **TLS 1.3**, both sides with a self-signed EC P-256 certificate made on the device; each side pins the other's
  certificate bytes. The phone dials the computer. There are no TLS session tickets.
- Files: computer `computer.key`/`computer.crt` in `~/.config/pocketside/link/`, pinning the phone's `bridge.crt`
  and `app.crt`; LAN mode also has an opaque 16-hex `host.id` (600) and, only while the LAN transport is active,
  `pair.json` (600; token hash, expiry, replace flag). No `pair-phone.crt` state file is written (a legacy one is
  removed); the accepted phone certificate is pinned atomically as `app.crt` before `OK`. Phone
  `/data/local/tmp/pocketside/computer.crt`, `bridge.key`, `bridge.crt`; the app's key is in Android Keystore and
  its certificate is pinned at pairing.
- **Limits before a connection proves itself:** 8 connections per address and 32 in all. A line is at most 64 KB.
  A wrong certificate is refused and warns at most once an hour. The service sees `who` (`bridge` or `app`) from a
  pinned certificate; another certificate is refused.
- **No discovery:** the link transport is not advertised with mDNS/NSD. The phone uses its stored first host/port
  (from the pairing or exchange); discovery in setup is only adb's `_adb-tls-*` mDNS records.

## LAN QR pairing payload and enrollment

LAN setup creates a version-1 pairing URI (terminal setup prints the URI and draws a QR rendering of the same URI
in-process with `setup/qr.py`; the 0.2.0 wizard sends the URI as a `qr` event and draws it; no external `qrencode`
program is used):

```
pocketside://pair?v=1&id=<16hex>&fp=<64hex>&ep=<ipv4:port[,ipv4:port]>&token=<32hex>&exp=<unix-seconds>
```

| Field | Constraints | Meaning |
|---|---|---|
| `v` | exactly `1` | Payload version; other values are refused with the update sentence. |
| `id` | 16 lowercase hex | Opaque host installation id (generated once as `host.id`, or reused). |
| `fp` | 64 lowercase hex | SHA-256 of the computer certificate DER (`computer.crt`). |
| `ep` | 1–4 ordered `IPv4:port` values, comma-separated; canonical IPv4 octets, port 1–65535 without leading zero; only RFC1918 (`10/8`, `172.16/12`, `192.168/16`) or link-local (`169.254/16`) addresses | Endpoints the phone tries in order. Setup emits one (the first LAN address and configured port). Loopback, public, CGNAT, multicast, broadcast and unspecified addresses are rejected in production; loopback is accepted only by the sealed tests. |
| `token` | 32 lowercase hex (128-bit) | Single-use enrollment token; never stored by the host except as a SHA-256 hash. |
| `exp` | positive Unix seconds | Expiry; the phone rejects `exp <= now` before opening a socket. |

Parsing is strict: scheme/host `pocketside://pair`, no fragment, exactly these six fields once each, no unknown
fields; invalid/expired payloads produce fixed status sentences and no socket is opened. Opening the link as a
VIEW intent only fills the **Connect to your computer** screen and shows a confirmation sentence; pasting a link
does the same. No socket or token is sent until the person explicitly taps **Pair** (no auto-enrollment from the
VIEW intent). Setup writes the record `{"hash": sha256(token), "exp": now+600, "replace": bool}` to
`~/.config/pocketside/link/pair.json` (600) and logs `pairing token issued`. Any previous `pair.json` and legacy
`pair-phone.crt` is removed first. `pair.json` is active only in LAN mode: the service clears it (and the legacy
certificate) in Tailscale mode, and removes stale, expired or malformed records; Tailscale mode never uses the
pairing context. While an active (unexpired) record exists, accepted connections use a separate TLS 1.3
**pairing context**: the host presents `computer.crt`/`computer.key`, requests no client certificate, has no
session tickets, and serves only one bounded enrollment line; normal JSON is never served there.

Phone side, in order:

1. Parse/validate the URI; reject expired/malformed/unsupported version locally.
2. Check Android 17 local-network permission when an endpoint is RFC1918 or link-local LAN
   (`ACCESS_LOCAL_NETWORK`); if missing, the pairing screen asks before any socket is opened.
3. The person taps **Pair** (a deep link or pasted link alone opens no socket and sends no token). Connect to
   endpoints in order (5 s connect and handshake; once PAIR bytes are sent, no later endpoint receives the
   token). Start TLS 1.3 and require the server certificate DER SHA-256 to equal `fp`; a mismatch refuses before
   sending anything.
4. Send one ASCII line, at most 4096 bytes and 15 s from accept:
   `PAIR <token> <base64 DER phone certificate>\n`.
   The certificate is the app's existing key/cert (created if absent) in Android Keystore.
5. Read one fixed reply line: `OK <16hex host id>\n` or `ERR protocol|token|pair\n`.
6. On `OK`, store the host id, computer certificate bytes, alert secret (kept when the same computer certificate
   is re-paired; new for a new computer), first host/port, and the ordered endpoint list (the current app dials
   the first endpoint only), then poke the link and bind the notification listener. No token, URI, endpoint or
   fingerprint is logged or stored beyond the pairing fields above.

Host side in `serve_pairing`, after TLS: read the bounded line; require ASCII `PAIR <32hex token> <base64 DER>\n`
and a parseable certificate. Each source address has at most 8 enrollment connections for one pairing record;
further connections are dropped. Look up `pair.json` (missing/bad/expired behaves as token/expired refusal,
and stale/expired records are removed). Compare `sha256(token)` with the stored hash in constant time. If
`app.crt` already exists and `replace` is false, refuse `ERR pair`. Require `host.id`; write the phone
certificate atomically to `app.crt` (600); on replacement remove the old phone's `bridge.crt` and rebuild pins
so its app/bridge sessions are revoked; delete `pair.json`; log `pairing token used, phone paired` or `pairing
token used, phone replaced`; reply `OK <host id>`. Refusals log rate-limited fixed
`pairing refused: protocol|token|expired|pair|no_host_id|handshake_failed|write` and reply `ERR
protocol|token|pair`. Enrollment is single-use: after success `pair.json` is gone, so a replay reaches the normal
pinned listener and fails the certificate check. Setup's `exchange_lan` waits up to 5 minutes for the phone
certificate (the token's `exp` is 10 minutes); if none arrives it removes `pair.json` and any legacy
`pair-phone.crt`, logs `pairing token expired`, and ends with the "pairing code ran out" sentence. On success it
verifies and records the service-written `app.crt` (600), refreshes `bridge.crt` from the new phone on
replacement, and waits up to 30 s for a fresh app connection.

## Framing and first lines

Every connection sends one JSON line first, then JSON lines (`\n` terminated) until close or a data stream.

- **Bridge and app control first line** (phone to computer):

  ```json
  {"v":1,"proto":1,"version":"0.2.0","who":"bridge","stream":"control","boot":"<id>"}
  ```

  `who` is `bridge` or `app`. `boot` is a short identifier for this phone boot (at most 32 characters). A missing
  `proto` counts as 0. The old `build` field is gone; `proto` takes its place.
- **Data stream first line** (phone to computer): `{"v":1,"who":"bridge"|"app","stream":"data","ticket":"<32 hex>"}`.
  A data stream must arrive on a one-time ticket the computer handed out, once, within 15 s; otherwise it is
  closed. A `door` stream of the helper has `"door": <port>` and no ticket (see `kit` below).
- **Computer to app:** on each app control stream the computer first sends
  `{"v":1,"proto":1,"version":"0.2.0","who":"computer","stream":"control"}`. Until the app has it, the app
  answers nothing but `ping`. After it the computer sends `hello` with `options` and `codes`
  (`"codes": true|false`, only with the switch on and on Android 15+ where the code right exists). Switching
  `codes` runs `pocketside setup rights --auto` in the background over Pocketside's own adb server: on Android
  15+ it grants or revokes `RECEIVE_SENSITIVE_NOTIFICATIONS` (taking the notification listener off and giving it
  again around the change); on Android 14 and lower that right does not exist and the service drops code-like
  alert text on arrival.
- **Requests and answers:** a request is a JSON object `{"id":"<8-32 hex>","do":"<verb>", ...fields}`. The answer
  echoes `re` with the same id and has `"ok": true` or `"ok": false,"error":"<code>"`. A bridge request is
  answered within 5 s unless the verb says otherwise; a slow verb runs on the helper's option thread or a worker
  and is bounded. The bridge refuses a field it does not know with `bad_argument`; the app ignores unknown fields.
  `bad_argument` is also the answer to wrong types/ranges. Unknown verbs answer `unknown_verb`.
- **Phone-to-computer lines without `re`:** the helper sends a lock line and the app sends hello/trouble/alert/
  gone/synced/share and answers to asks.

## Versions and protocol numbers

- The computer sends its first line with `proto` and `version`. Another protocol number keeps the link but the
  service sends nothing but `ping`: `needs` says `phone_old` when the phone's number is lower and `service_old`
  when it is higher. The same protocol number with another `version` works; `needs` calmly offers the update
  (`phone_old`).
- An app with another protocol number gets nothing from the service and its stream is read until it ends.
- The bar compares its own version with the state's: an older service shows "Finish the update";
  a newer service and older plugin show "Update the plugin".

## Greeting, state and the helper's core verbs

**`hello`** (computer → bridge): `{"id":…,"do":"hello","options":["lock","apps", …]}` sends the option names that
have a bridge part and are loaded now. The helper answers with `ok` and:

| Field | Meaning |
|---|---|
| `name` | the phone's own name, else its model, 1-40 printable characters |
| `model` | model string |
| `sdk` | Android API level (whole number) |
| `width`, `height` | screen size in the phone's own pixels (100-20000) or null |
| `corner` | corner radius in pixels or null |
| `dialer` | dialer package name or null |
| `battery` | 0-100 or null |
| `charging`, `sound` | booleans |
| `net` | `"wifi"` or otherwise cell |
| `zone` | the phone's IANA time-zone name or null |
| `can` | list of verb/name capabilities the helper has |
| `failed` | option names the helper could not load |
| `boot` | the boot identifier |

The service re-sends `hello` when the set of loaded options changes; the helper loads/unloads options then. The
computer also asks `hello` again after an SDK change so sizes are re-read. `hello` may come again at any time on
one link; what stays is left alone.

**Core verbs of the bridge** (everything else belongs to an option):
`hello ping wake sleep stop forget screen-start screen-stop put get photos newest clip open-link nudge
open-window close-window`.

- `ping` is answered at once with the last battery/charging reading. The service pings every 240 s idle, 25 s while
  a part is busy and 2 s while a window is up; three missed pings (two with a window up) drop the link, and the
  phone dials again.
- **Lock line** (bridge → computer, no `re`): `{"type":"lock","locked":<bool>,"secure":<bool>}` after `hello` and
  at each change. The core can ask whether it is locked; it cannot unlock. The richer lock verbs
  (`lock-info`, `lock-page`, `unlock`, `lock-seen`) belong to the `lock` option. `dismiss-keyguard` is not a core
  verb; the only call is `dismissKeyguard` inside `options/lock/phone/LockDevice.java` behind a check of
  `locked && secure`, never on a swipe lock.
- `wake`/`sleep` wake the phone for a window or put back a phone we woke; `stop` stops the helper; `forget` wipes
  the app's pairing (key, address, queue, alert numbers) on the app side; `nudge` asks the alerts app to dial now.
- `screen-start` / `screen-stop` / `open-window` / `close-window` drive scrcpy's server and second-display windows.
  The server arguments are fixed on the helper; input goes through the allowlist of `service/touch.py`.
- `put` (`to: "downloads"` or an option's name, file data on a data stream), `get` (file/photos IDs), `photos`,
  `newest`, `clip` (watch/read/set; sensitive flags respected), `open-link` (https only unless links switch on),
  and `nudge` complete the core.
- `scope` is gone from `get`, `photos` and `newest`.

**Core verbs of the app** (control stream): `ping`, `hello`, `forget`, `icon`, `clear`, `open`, `share-go`,
`share-no`, and `reply` when the app's `can` lists replies. Replies, clears and opens follow the app's rules
and the computer's switches. The app ignores a verb it does not know; the computer refuses wrong types and
repeated ids.

## App connection and alerts

The app dials the computer's chosen transport address/port with its pinned certificate. The computer first sends its first line
(then `hello` with `options` and `codes`). The app sends `{"type":"hello","can":[...],"battery":…,"charging":…}`;
`can` may include `share`, `reply`, `media`, etc. It sends `trouble` with `code` `right_missing`,
`listener_off`, `codes_off`; `test_build` if only test alerts come. A mid-link `hello` is accepted.

An alert line from the app (no `re`) carries its main fields:

```json
{"type":"alert","n":12,"ver":3,"own":true,"when":1700000000,"k":"<16 hex>",
 "pkg":"…","app":"…","title":"…","text":"…","reply":false,"clear":true,"open":true,
 "category":"msg","chat":"…","active":true}
```

An `icon` field names an icon stamp the computer may ask for with the `icon` verb. An alert's snapshot is sent
with `active: true`, then a `synced` line with its numbers.

While the computer is unlocked, an option (such as `judge`) may mark an alert row in the computer's state
with `mark: true`; the field is optional, only ever `true`, and is absent while the computer is locked and after
the alert is cleared or the alerts are cleared. Any other value is ignored. The state lives only on the computer;
the wire protocol carries no mark from the phone.

`k` is the first 16 hex digits of HMAC-SHA256 over Android's notification key, its `when` and what the alert says,
with a secret the app makes at pairing, keeps on the phone and wipes on `forget`. The same alert has the same `k`
across app restarts; a new version changes it. The computer remembers what was told by `k` alone; an alert
without `k` or with a wrong one is refused like a broken line. A `gone` line (`{"type":"gone","n":…}`) says the
alert left the phone; `synced` has `ids`. Alerts and lines carry the pairing number that goes up with each
`forget`; an older number is dropped when it would be queued or written.

**What the phone shares** (any app there can do it):

- With `save` on, a file is saved into the "From phone" folder. With `save` off, the file waits in `held/` (at
  most 20 files and 1 GB, else `share-no` with `limit`); the panel and one pop-up name it with "Save" and "No";
  after 10 minutes it goes. `held/index.json` keeps the list over a restart. While the computer is locked nothing
  is named; after unlocking it is told once.
- Text and links are never written to disk: they stay in memory, shown with "Copy" and (for a link) "Open".
  `links` on opens a link by itself; `clipboard` on puts text on the clipboard by itself, otherwise only the
  click on "Copy" does. A password manager's sensitive mark never crosses, either direction. Text longer than
  100 KB is refused.

## Option loading and option verbs

The computer's `hello` names the loaded options; for each new name the helper calls
`addDexPath("/data/local/tmp/pocketside/option-<name>.dex")` on its own class loader and makes the class
`Option_<name>` (no package). Names are `[a-z]{2,12}`; the dex must be present and owned by the helper's user,
mode 400. A dex that fails is named in `failed`. When a name disappears, the helper calls `close()` then `stop()`
and does not ask again; the class stays loaded until the helper restarts, and `stop()` resets its static fields.
Option calls run on the options' thread with time limits so the bridge keeps answering `ping` and stops within
10 s; `Options.Interface` has `start`, `take`, `stop` and optional hooks (`greet`, `linked`, `lost`, `silent`,
`close`, `up`, `running`, `settle`, `look`, `woke`, `slept`, `typing`, `folder`). The watch never calls an option.
An option that says anything inside `take` sends it when `take` returns; progress goes through `Bridge.work`.
An option's `folder(to)` says where a file with `put` to that option goes (the core knows only `downloads`).

The app has its own option parts (`Door`, `Filming`, `Quiet`, `Ring`, `Players`), disabled in the manifest; the
computer's `hello` to the app carries the same option names and the app enables its own components
(`setComponentEnabledSetting(..., DONT_KILL_APP)`). `forget` disables all and resets each hook.

Option verbs (prefixes in `service/pocketside` are the computer's commands; every message is JSON with `id`/`do`).

| Option | Bridge/app messages | Notes |
|---|---|---|
| `lock` | `lock-info`, `lock-page`, `unlock` (`secret`), `lock-seen` ←, core `sleep` | `secret` is 4-32 printable ASCII; answers `ok`, `typed:false`, errors `wrong`, `wait`, `phone_only`, `failed`, `busy`, `repeat`, `bad_argument`; `lock-info` gives `locked`, `awake`, `kind`, `why`, `wait`, `left`. `lock-page` asks Android for the secure PIN page only while `locked && secure` (never on a swipe-only lock); keys are injected only while the phone is awake and its own secure PIN page is in front. |
| `apps` | `app-start` (`args`, 2 tickets), `app-open` (`open` object), `app-ready` ←, `opened` ←, `screen-ended` ←; bridge → app content provider `door` method `link` | `app-open` has no `locked` field; a locked phone is always refused. Results: `ok`, `gone`, `elsewhere`, `blocked`, `profile`, `locked`, `failed`. |
| `camera` | `camera-start` (`facing`, ticket, `version`), `camera-beat`, `camera-stop`, `camera-up` ←, `camera-ended` ←; app `camera` (`on` bool / `stop:true` ←) | Video data stream: ticket 10 s, first picture 8 s; 1280×720, 30 fps, 4 Mbit/s. |
| `kit` | `apk-info`, `apk-install` (`file`, `sha`, `test`), `apk-keep`, `apk-drop`, `kit-open`, `look`, `look-set`, `look-back`, `applog-start` (+ data stream), `applog-stop`, `door-open` (`port`), `door-close`, `door-closed` ←; data stream with `"door": PORT` | `apk-install` has no `first`; a locked phone installs nothing. `door` streams: at most 48 tasks (16 live). Log stream is a ticket. |
| `paper` | none of its own | Uses core `files`. Commands `paper pick ID`, `paper clear`, `paper make`, `paper cancel`. |
| `music` | `media` ← app (`title artist app`, `state`, `can`), `media` → app (`key`) | One per second at most; unknown `state` ignored. |
| `quiet` | `quiet` → app (`on: true`, `for: 1-3600`; or `on: false`), `quiet` ← app (`on: false`) | Lease 1,800 s, renewed every 600 s. |
| `ring` | `ring` → app (`on` bool), `ringing` ← app (`on` bool) | At start and stop of the sound. |
| `dial` | `dial` → bridge (`number`, `wake`) | `number` matches `\+?[0-9][0-9*#]{1,19}`; bridge starts `ACTION_DIAL`, never `CALL`. |
| `battery` | `wifi-mark` → bridge (`key` 64 hex) → `ok, mark` (first 32 hex of HMAC of the Wi-Fi name or null) | No network name crosses the link. |
| `add` | `add` → bridge (`order` with exact keys by kind), `add-undo` → bridge (`handle` 16 hex) | `can` gets `add` only when the option loaded and its helper program answered its check; an older phone has neither. `add` answers `ok` with `handle` (16 hex or null for an event, note or no single id) or errors `exists`, `locked`, `missing`, `busy`, `failed`, `bad_argument`, `repeat`; `add-undo` answers `ok` or errors `gone`, `locked`, `failed`, `bad_argument`, `repeat`. One program at a time; program stdin/stdout one JSON line; killed at 7 s; wake lock ≤8 s; one request at a time, answers/handles kept 60 s (5 handles, 100 answers). |
| `search` | `find` → bridge (`word` 1-60 code points, `max` 1-24, `ticket`) | `can` gets `search` only when the option loaded and the find program answered its check. Answer `ok, count, total`; data stream sends one line `{id, kind:"image", name, when, thumb}` (where `thumb` is the preview byte length) plus those preview bytes per item, then `{"end":true,"total":T,"more":bool}`; errors `locked`, `missing`, `failed`, `bad_argument`, `busy`, `repeat`. One search at a time; word only in a field/stdin, never an argument; phone locked checked before the program, after it and before the first preview line. |
| `judge` | `judge` → bridge (`body` ≤48,000 chars), `judge-stop` → bridge | `can` has `judge` only when the dex loaded and the model folder holds every file of `model.sums` at its size (checked on greeting and each press); a dex load failure is in `failed` (computer shows core `phone_old`), while a missing model is neither in `can` nor `failed` (computer shows `needs` code `judge_model`). Answer `ok, content, probs` (≤8 alternatives a piece, 4 decimals, answer under 60,000 bytes); when phone memory could not be read the answer also carries optional `"memory": "unknown"` and the phone writes fixed `Bridge.log` word `memory unknown` (service log `option_note judge look unknown`). Errors `busy missing call warm low saver stopped failed bad_argument repeat memory`; `judge-stop` answers `ok` at once. 105 s phone press. |
| `calls` | No bridge protocol. Uses D-Bus: PipeWire Telephony (`org.pipewire.Telephony`) and BlueZ (`org.bluez`) | Guard socket `RUN/guard.sock` (600, user only): `status` → `held`/`free`; `lease` → `ok held`/`ok free`/`no`; the lease lasts while the connection is open, 90 s while locked then a 60 s cool; no address in an answer. |
| `internet` | No bridge protocol. Phone listener only on the phone's Bluetooth PAN address, port 47555 (one connection at a time, 6 s read) | Challenge: 32-hex nonce on the first line, then `COMMAND PROOF` where COMMAND is `status`, `on` or `off` and PROOF is the 64-lowercase-hex double SHA-256 `h(key + ":" + h(key + ":" + nonce + ":" + cmd))` (no HMAC, no `svc.sh` hash); answers `OK on`/`OK off` or `ERR request|proof|start|off`. Scripts and a new 64-hex key are pushed only by `pocketside internet-arm` through setup's adb server on 5041 (exact serial, `kill-server` in every ending; never 5037). |

Option state is under the option's name in the state file; a command that opens or shows refuses while the
computer is locked. Words the user types (PIN, reply, page address, search word, dial number) travel on standard
input to the service, never as command-line arguments; the service sends them as fields over the pinned link.

## Pairing and adb

The LAN QR enrollment above replaces neither adb pairing nor helper/app installation: setup still uses
`setup/phone.py`'s adb pairing (Wireless debugging six digits) and `Setup` broadcast to install the helper and
app, give rights and exchange the certificate in Tailscale mode. LAN enrollment happens after the app is
installed and its rights are given, over the service's TLS listener. Only `setup/phone.py` runs adb, and only
against its own adb server:

- `ANDROID_ADB_SERVER_PORT=5041`, `HOME=<config>/adb`, `ADB_MDNS_AUTO_CONNECT=0`, key
  `<config>/adb/.android/adbkey`. The user's own adb server on 5037 is never started, stopped or used.
  `kill-server` runs before each step ends (in a `finally`).
- While the phone shows its pairing page it announces `_adb-tls-pairing._tcp`; `avahi-browse` gives address and
  port, and `_adb-tls-connect._tcp` gives the serial and model. These mDNS announcements are unauthenticated:
  setup shows the line `The network lists a phone at ADDRESS: serial SERIAL, model MODEL.` (or without the
  model when none was announced) and asks the person to check it is their phone before the six digits. The
  digits are checked by `adb`'s SPAKE2 pairing; setup hands them to `adb pair ADDRESS` on standard input (never
  as an argument), connects, reads serial and model from the phone, compares the serial with the announced one
  and writes `~/.config/pocketside/phone.json`. Later connections compare the phone's answer with that announced
  serial (not a pinned identity). Pair only on a network you trust.
- Setup's `call` commands go as argument lists (never a shell on the computer); shell lines on the phone are
  quoted and answers are bounded data. In LAN mode setup writes `host=<first LAN address>` and the configured
  `port` to the helper's `config`; the QR payload generation never passes the token/URI as an argument (the URI is
  encoded in-process by `setup/qr.py`, not passed to any program).
- Unpairing uses the helper's `Unpair` class (from the phone's paired-devices list): without `go` it only counts
  `listed N, matching M`; with `go` it removes exactly one matching entry. It compares both the full public key
  and its upper-case colon MD5, and acts only on exactly one match.

## scrcpy and the phone's folder

- **scrcpy never talks to adb.** The service sets `ADB=<service>/adb-standin` and
  `LINK_SOCK=<runtime>/adb.sock`; the stand-in names a made-up serial `pocketside` and gives scrcpy only the
  options it needs. Another scrcpy than 5.0.1 works, but `check` and `needs` (`scrcpy_other`) say "not tested
  with this version". The server file is the one of the installed scrcpy package (`/usr/share/scrcpy/scrcpy-server`),
  copied to the phone whenever its SHA-256 differs.
- **Phone folder** `/data/local/tmp/pocketside/` (700): `bridge.dex`, `option-*.dex`, `scrcpy-server.jar`,
  `server-run.jar`, `computer.crt`, `bridge.key`, `bridge.crt`, `config`, `pid`, `lock`, `ids`, `bridge.log`,
  `bridge.log.old`, plus option folders `kit/`, `model/`, `internet/` when used. Files the helper writes are
  owner-only.

## Limits that hold everywhere

Line 64 KB. A data ticket is used once and lives 15 s. The enrollment line is at most 4096 bytes with a 15 s
read limit; the pairing token lives 600 s and is deleted on use/timeout. Each source address has at most 8
enrollment connections for one pairing record, and pairing refusals are logged as rate-limited fixed forms. The
phone never retries a token to a later endpoint after PAIR bytes are sent, and pairing links accept only RFC1918
or link-local endpoints. Setup emits one endpoint and the phone uses its first host/port for the current link
(no failover across stored endpoints and no automatic address refresh); the link never uses mDNS/NSD. Every
field is type-checked and bounded. The helper
refuses unknown fields; the app ignores them. The bridge's options' thread never blocks `ping`; stop ends the
helper within 10 s. At rest the app has no timer and no thread that wakes; dial waits restart only after a
connection that lived 30 s, an alert tries at most once every 30 s, and network address changes are gathered for
3 s. The computer's event log holds only fixed forms, never a title, text, name, address, number or word the user
typed. The phone's `Bridge.log` also uses fixed words only; the fixed phone word `memory unknown` (in
`Bridge.log`) is distinct from the computer's service log line `option_note judge look unknown`.
