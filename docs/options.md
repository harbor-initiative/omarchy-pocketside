# Options

An option is a separate folder under `options/<name>/` that the core loads only when its switch is on, on both the
computer and the phone. Every option is **off by default**. When an option is off, nothing of it is imported or
loaded, no phone dex is loaded, no app component is enabled, and no timer or child of it runs.

All sixteen options are implemented and off by default: `lock`, `apps`, `camera`, `kit`, `paper`, `music`, `quiet`,
`ring`, `dial`, `battery`, `folio`, `add`, `search`, `judge`, `calls` and `internet`. The exact switch text, bar
places and packages below come from each `option.json`. Each option below has a preview image and a full video
link; see the [media gallery](media/README.md) for all 24 previews, captions and provenance.

Switch options with `pocketside option NAME on|off`, in the panel under **What may it do?** (the core switches can
also be chosen in setup). `pocketside option` lists every switch and option with one sentence. An option that this
phone's Android cannot run is shown greyed: "Not possible on this phone". Switching an option restarts the service
for a moment; the bar says Starting until it is back. Switching is refused while a file transfer or incoming share
is running or while the phone's own window is open.

Common rules:

- Options that use the phone's app (`apps`, `camera`, `music`, `quiet`, `ring`) cannot be switched on if you left
  the alerts app out at setup: `<title> needs Pocketside's app on your phone. Put it in with: pocketside setup app`.
- `calls` and `internet` need root system files installed by `sudo pocketside system calls` / `sudo pocketside
  system internet`; without them they are not ready and say `<title> needs its system files. Run: sudo pocketside
  system <name>`. `pocketside system` alone lists the files and changes nothing; `sudo pocketside system NAME
  --undo` removes them.
- The default link transport is Tailscale. The opt-in LAN transport (`link=lan`) removes the Tailscale account
  requirement for the core link; setup skips the `tailscale` package check in LAN mode. It still requires the same local
  network for the phone and computer; see [setup.md](setup.md), [limits.md](limits.md) and [security.md](security.md).
  The `internet` option below still requires Tailscale on both regardless of the link transport. The LAN firewall
  rule is a separate root part, `sudo pocketside system link` (undo with `--undo`), not an option.
- On a locked computer, an option shows no title, text, file name or photo name and refuses commands that open or
  show something; the bar opens no panel or menu and its tiles/rows do nothing except closing the phone's window.
  Option windows are hidden. The `ring` command works while locked, but its bar tile and row cannot be used until
  unlock.
- The phone side of an option is updated with `pocketside update`; an older phone part gets "Your phone's copy of
  Pocketside needs an update. Run pocketside update."
- Packages listed below are never installed by Pocketside; install them yourself (`omarchy pkg add ...`).
- Detailed limits for every option are in [limits.md](limits.md).

## `lock` — Unlock from here

![Lock option card asking for the phone PIN with a numeric keypad and one-try wording](media/previews/options/option-lock.webp)

*Lock option card with a made-up PIN keypad and one-try wording; no real PIN is entered. [Full video (MP4, 1080p, 11.70 s, 131,423 bytes)](https://pocketside.porb.dev/media/v1/videos/option-lock.mp4).*

**Switch text:** "Type your phone's PIN on this computer to unlock it. The PIN goes to your phone for that one try
and is not kept."

- **Requirements:** Android 16 or newer (`android: [36, 37]`); no extra packages. Bar places: `Window` (the
  "Pocketside lock" card).
- **What it does:** when the phone's window is wanted and the phone is locked with a PIN or password, the card
  says "`<name>` is locked", "Type your PIN" (or "Type your password"), "or unlock it on the phone"; the phone
  wakes and shows Android's secure PIN page. Typing the PIN and pressing Return sends it for one try; a wrong PIN
  empties the field ("That PIN is not right"). Android's waiting time is shown and counted down ("Too many
  tries", "The phone takes a PIN again in N s."). After the last try or with a pattern lock, a call, a locked SIM
  or no tries left: "Unlock it on the phone."
- **What it never does:** it never keeps the PIN and has no "open by itself" session; it cannot dismiss a lock.
  `dismissKeyguard` is only in `options/lock/phone/LockDevice.java`, behind one function that itself checks
  `locked && secure`, where it shows Android's PIN page instead of dismissing it; never on a swipe page. A phone
  with a swipe-only lock counts as unlocked and the window shows and waits. The card is hidden and `unlock` is
  refused while this computer is locked.
- **Commands:** `pocketside unlock` (PIN on standard input), `pocketside unlock wake`.
- **Permissions and limits:** none new on the phone. Copies of the PIN in the card text, socket line and JSON
  strings cannot all be wiped from memory. Android's own lockout applies. No timer/task/child at rest; dex under
  60 KB; memory under 1 MB over the core. See [limits.md](limits.md#lock--unlock-from-here).

## `apps` — Alerts open here

![Alert click opening an example app window beside the Pocketside panel](media/previews/options/option-apps.webp)

*Apps option opening a synthetic Demo Chat window from an example alert. [Full video (MP4, 1080p, 11.80 s, 183,111 bytes)](https://pocketside.porb.dev/media/v1/videos/option-apps.mp4).*

**Switch text:** "A click on an alert, or its Open button, opens the app in a window here, on a second screen of
your phone. Screens that forbid pictures, like a bank or codes, stay black."

- **Requirements:** Android 16 or newer; the alerts app (`app: true`); no extra packages. Bar place: `AlertItem`.
- **What it does:** a click on an alert, or its Open button, opens that alert's app in a window "`<name>` app"
  (window class `pocketside-app`) on a second screen of the phone, without sound. While the phone's window is
  up, the alert opens there instead. A second click while a window is up switches the same window to the newer
  alert. The computer must be unlocked; if the phone is locked and `lock` is on, the lock card comes first, then
  the app window; otherwise "Open your phone first."
- **What it never does:** it does not open screens that forbid pictures (they stay black). Android does not guard
  an app window; the option's own check decides immediately before starting, and a missing part, fault, timeout
  or any answer but a clear yes starts nothing. A swipe-only phone counts as unlocked.
- **Commands:** `pocketside app open ID [SEEN]`, `pocketside app close`.
- **Permissions and limits:** no new right; the app's `.Door` component is enabled while the option is on. That
  exported content provider requires the `DUMP` permission and accepts only uid 2000 (shell). The phone's own
  panel is dark while a second display exists and comes back when the window ends; a dead-man shell ends it 8 s
  after the link is gone. One window at a time; watch 1 s here / 0.5 s on the phone; dex under 60 KB. See
  [limits.md](limits.md#apps--alerts-open-here).

## `camera` — Use the phone as a camera

![Camera preview showing a synthetic test pattern instead of a real scene](media/previews/options/option-camera.webp)

*Camera option preview showing the synthetic Harbor Demo test card, not a real scene. [Full video (MP4, 1080p, 11.27 s, 265,912 bytes)](https://pocketside.porb.dev/media/v1/videos/option-camera.mp4).*

**Switch text:** "The phone's camera streams to this computer while you switch it on. The phone and this computer
show a notice. It goes on when the phone is carried away, until you stop it."

- **Requirements:** phone on Wi-Fi and this computer on Wi-Fi or cable (same local network; the phone's hotspot
  counts as not home and is refused with "For the camera, put your phone and this computer on the same Wi-Fi.");
  hardware H.264 decoding (VA-API); the alerts app; packages `gcc`, `pkgconf`, `pipewire`, `ffmpeg`, `libva`,
  `bubblewrap` for the program compiled here. Bar places: `Tile`, `Row`, `Page`, `Window` (the sign).
- **What it does:** pressing the tile or `pocketside camera on` starts: ping, route check, the sign on this
  screen ("Phone camera starting", then "Phone camera on · Stop"), the camera program (compiled here if missing
  or older than its source, checked, started in a bubblewrap box), the phone's notice ("Your computer is using
  the camera" with Stop) and the phone's camera. Video is 1280×720, 30 frames/s, 4 Mbit/s; audio and control are
  off. Stop on either side ends it. A break inside one "on" starts it again; a lock, sleep, Stop or restart ends
  it and nothing starts again by itself. It also ends if nothing uses the picture for 2 minutes ("Your phone's
  camera is off: nothing was using it."), after 2 hours ("... after 2 hours."), or if the phone is too warm, its
  battery is too low, another app takes the camera, or policy refuses it.
- **What it never does:** it does not work over the phone's hotspot or without hardware H.264 decoding; it does
  not switch off the two notices; it does not stop when the phone is carried away (it stops when nothing uses the
  picture, after 2 minutes). The bar's camera tile and rows are gated while this computer is locked.
- **Commands:** `pocketside camera` (one line of state), `camera on|off|told|front|back|turn|keep|again-firefox|again-chrome`.
- **Permissions and limits:** no new right (the phone notice uses POST_NOTIFICATIONS, already given; if refused,
  the camera stays off). Any same-user program can send `camera on`. The box can still talk to PipeWire; the
  exact binds are not checked by code. Program under 200 MB; beat 2 s; dark program may stay up to 1 hour after
  off; CPU figures not measured. See [limits.md](limits.md#camera--use-the-phone-as-a-camera).

## `kit` — Testing kit

![Testing kit page with log entries, dark mode, big text and a local test page](media/previews/options/option-kit.webp)

*Testing kit page with made-up log entries, display toggles and a local demo page. [Full video (MP4, 1080p, 12.73 s, 173,265 bytes)](https://pocketside.porb.dev/media/v1/videos/option-kit.mp4).*

**Switch text:** "For your own app builds: install them after you confirm, read their logs, set dark mode and big
text. Web servers on this computer whose port you give become reachable from the phone's browser."

- **Requirements:** package `xdg-terminal-exec` for terminal helpers; bar places `Row`, `Page`.
- **What it does:** sending an `.apk` (drop, `pocketside send`, or "Send to Phone") gives it to the kit. It
  uploads, reads the package's own label, version, signer and whether it is new/the same signer/another signer,
  and shows a card before **every** install: "Install NAME VERSION on your phone?" or "Install the test build NAME
  VERSION on your phone?" with buttons **Install** and **Just send**. "Just send" or no answer leaves the file in
  the phone's Downloads. It also shows app logs (`applog`), reads and sets dark mode and text size (`look`), and
  opens local web pages ("doors") on the phone: type a port or send this page; the phone's browser reaches that
  port while the door is open.
- **What it never does:** it does not install without the card; `-t` is given only for a test build after the
  card says so; it does not remember a port and opens no new port by itself (a door kept over a short link loss
  stays only if the link returns within 75 s); a locked phone installs nothing.
- **Commands:** `pocketside apk yes|no KEY`, `apk open PKG`, `apk forget PKG`, `look`, `look back`,
  `look dark|text on|off`, `door PORT`, `door stop [PORT]`, `applog [PKG] [--pause]`, `applog open [PKG]`.
- **Permissions and limits:** no new right. A same-user program can send an `.apk` (the card still stands) or
  `door PORT` without a press. At most 3 doors, 16 live connections, 32 waiting, 32 KB buffers; log 200 lines at
  start, 1 MB queue on the phone, 256 K characters here; ports 47561/settings port, 5037, 5041, 5555, 9222, 9229,
  2375, 2376, 2379, 5984, 6443, 9200, 10250, 11434, 15672, 8384 are refused. The Testing page says: "While a
  door is open, every web page open in the phone's browser can reach that port." A root listener can be opened by
  a press on a page in front. Locking this computer cancels a pending door press, opens no new door, and closes an
  open door after 10 minutes with no byte (otherwise 30 minutes idle, 8 hours at most); a link lost longer than
  75 s closes it and it is not reopened without a new press. Installed apps stay after uninstall. See
  [limits.md](limits.md#kit--testing-kit).

## `paper` — Photos to PDF

![Page photos selected with a Make PDF action and a searchable PDF preview](media/previews/options/option-paper.webp)

*Paper option selecting two synthetic page photos and producing one searchable PDF. [Full video (MP4, 1080p, 13.77 s, 167,071 bytes)](https://pocketside.porb.dev/media/v1/videos/option-paper.mp4).*

**Switch text:** "Choose photos of pages and make one searchable PDF. The pages are read on this computer, in a
closed box; nothing is sent anywhere."

- **Requirements:** packages `tesseract`, `tesseract-data-eng`, `tesseract-data-osd`, `imagemagick`,
  `bubblewrap`, `poppler` (for `pdfunite`); no code on the phone. Bar places: `Line`, `PhotoItem`.
- **What it does:** mark photos of pages (the corner mark or the P key), then "N pages · Make PDF". It gets the
  pages, reads them with tesseract/ImageMagick in a bubblewrap box on this computer, and writes one searchable
  PDF into Documents/Scans, with "Saved as a searchable PDF" and Show in folder/Open.
- **What it never does:** nothing is sent to the phone or any server; it does not read HEIC; it does not keep the
  choice across a lock, a new photo list or a lost option.
- **Commands:** `pocketside paper pick ID`, `paper clear`, `paper make`, `paper cancel`.
- **Permissions and limits:** no right, nothing on the phone; scratch in the cache removed after each job and at
  each start. 20 pages; 300 s + 120 s a page; 150 s a program; photo 600 MB; JPEG 30 MB; PDF 50 MB; 64 MB kept
  free. See [limits.md](limits.md#paper--photos-to-pdf).

## `music` — Phone music here

![Phone music controls showing the synthetic Quiet Harbor track and placeholder art](media/previews/options/option-music.webp)

*Music option controls showing the synthetic Quiet Harbor track by Harbor Demo. [Full video (MP4, 1080p, 12.20 s, 132,939 bytes)](https://pocketside.porb.dev/media/v1/videos/option-music.mp4).*

**Switch text:** "What the phone plays shows in this computer's media controls, and the media keys steer it. Song
titles can be seen on a shared screen."

- **Requirements:** the alerts app; no extra packages. Bar place: `Line` (previous/play/pause/next under the
  tiles, shown only while unlocked and connected; it also appears in the computer's media controls).
- **What it does:** shows the phone's player as "Phone" in MPRIS media controls with title, artist and app name,
  and play/pause/next/previous steer the phone's own player. Paused for 10 minutes, the player goes; locked, it
  goes and comes back after unlocking.
- **What it never does:** it does not simulate media keys on the phone; it does not show titles while locked.
- **Commands:** `pocketside media play|pause|next|previous`.
- **Permissions and limits:** no new right (the notification listener gives media sessions). Any program on the
  session bus can read the titles and press the keys, as with any MPRIS player. Memory under 1 MB; no timer at
  rest. See [limits.md](limits.md#music--phone-music-here).

## `quiet` — Quiet my phone too

![Do-not-disturb card saying the phone is quiet too with a Keep it ringing button](media/previews/options/option-quiet.webp)

*Quiet option showing the do-not-disturb card with a Keep it ringing action. [Full video (MP4, 1080p, 11.30 s, 136,653 bytes)](https://pocketside.porb.dev/media/v1/videos/option-quiet.mp4).*

**Switch text:** "While Do Not Disturb is on here, your phone goes quiet too. Calls won't ring."

- **Requirements:** the alerts app; no extra packages; no bar place (the panel head says "Quiet").
- **What it does:** while Do Not Disturb is on here and the computer is unlocked, the phone goes quiet through a
  lease renewed every 600 s (1,800 s max). The first time, a card says "Your phone is quiet too. Calls won't ring."
  with [Keep it ringing], which switches the option off; the card uses the core pop-up default of 8 s. Do Not
  Disturb off here rings the phone again at once.
  On lock, sleep or a normal service stop the lease is cut to 120 s (not ended); when the phone is away, the
  network is gone or the service is killed, the phone ends quiet when the lease runs out (at most 30 min). If the
  phone refuses, a card says "Your phone couldn't go quiet. Run pocketside setup." with no buttons, also on the
  core pop-up default of 8 s.
- **What it never does:** it never changes the phone's own Do Not Disturb, never lengthens the lease, and calls do
  not change the lease (see [limits.md](limits.md#quiet--quiet-my-phone-too) and calls below).
- **Commands:** none.
- **Permissions and limits:** no new right (the listener may ask for interruption filtering; the battery exemption
  lets the lease end on time). No timer at rest; one timer every 600 s here and one alarm there while quiet. See
  [limits.md](limits.md#quiet--quiet-my-phone-too).

## `ring` — Find my phone

![Ring tile for finding the phone with the 30 second ring wording and Stop button](media/previews/options/option-ring.webp)

*Ring option tile with the 30 second ring wording and a Stop ringing button. [Full video (MP4, 1080p, 12.27 s, 147,725 bytes)](https://pocketside.porb.dev/media/v1/videos/option-ring.mp4).*

**Switch text:** "Makes your phone ring loudly for 30 seconds from here, also when it is on silent."

- **Requirements:** the alerts app; no extra packages. Bar places: `Tile`, `Row`.
- **What it does:** rings with the alarm sound for 30 s at full alarm volume (works on silent) and restores the
  previous alarm volume; the tile and row say "Stop ringing" while ringing. Works while the phone is locked and
  shows nothing private. The `pocketside ring on|off` command also works while this computer is locked, but the
  bar's tile and row cannot be used until unlock.
- **What it never does:** no longer than 30 s; if the app is killed, the volume is put back at the app's next
  start.
- **Commands:** `pocketside ring on`, `ring off`.
- **Permissions and limits:** no new right (foreground service right is in the manifest); uses alarm volume for
  the time of the ringing. No timer at rest. See [limits.md](limits.md#ring--find-my-phone).

## `dial` — Call numbers on the phone

![Dial card asking to open an example 555 number in the phone dialler](media/previews/options/option-dial.webp)

*Dial option card asking to open a made-up 555-01xx number in the phone dialler. [Full video (MP4, 1080p, 11.63 s, 172,399 bytes)](https://pocketside.porb.dev/media/v1/videos/option-dial.mp4).*

**Switch text:** "A phone number you click here can be put into your phone's dialler. Pocketside asks first, and
you still press call on the phone."

- **Requirements:** package `xdg-utils` (`xdg-mime`); no bar place. Installs a desktop entry for `tel:` links.
- **What it does:** opening a `tel:` link shows a card "Call NUMBER on your phone?" [Open dialler] for 60 s;
  pressing it puts the number into the phone's dialler and shows "Ready to call on your phone". The phone is woken
  if needed; an app window gives way first. Only becomes the default handler for `tel:` links if there was none
  before; another program's default stays.
- **What it never does:** it never places a call; the number is sent on standard input and never logged.
- **Commands:** `pocketside dial number` (number on standard input), `dial link URL`, `dial yes N`, `dial no N`.
- **Permissions and limits:** no new right; phone `option-dial.dex`. Cards show through Do Not Disturb (your own
  click); the answer may take 20 s. No timer or process at rest. See
  [limits.md](limits.md#dial--call-numbers-on-the-phone).

## `battery` — Phone battery notices

![Battery notice showing a full charge and the you left your phone reminder](media/previews/options/option-battery.webp)

*Battery option notices showing a full charge and the you left your phone reminder. [Full video (MP4, 1080p, 12.27 s, 155,028 bytes)](https://pocketside.porb.dev/media/v1/videos/option-battery.mp4).*

**Switch text:** "Tells you when your phone's battery is low or full and, with NetworkManager, when you leave a
network and your phone stays behind."

- **Requirements:** no extra packages; `nmcli` (NetworkManager) is optional and only used for "you left your
  phone" on network changes. No bar place.
- **What it does:** tells you "Your phone is at N%." at 15% or less and not charging (again only after it has
  been over 25%), and "Your phone is charged." at 100% or after resting 20 minutes at 80-95% (a charge limit). With
  NetworkManager, if this computer is on another Wi-Fi for 3 minutes while the phone stayed on the shared network
  for 10 minutes and that network is out of sight, it says "Your phone is still at NAME." once per trip.
- **What it never does:** it never sends a network name over the link or stores one (the phone sends an HMAC mark;
  the key is new each service start). The local network name is kept in memory only and appears only in the
  unlock-only notice. Notices wait while locked, Do Not Disturb, full screen or alerts paused.
- **Commands:** none.
- **Permissions and limits:** no new right; phone `option-battery.dex`. `nmcli` is only read on a network change
  and at the end of a 10 or 3 minute wait; no timer while the battery is mid-range. See
  [limits.md](limits.md#battery--phone-battery-notices).

## `folio` — Send to Phone in Folio

![Folio file menu with Send to Phone on an example demo notes file](media/previews/options/option-folio.webp)

*Folio option file menu with Send to Phone on the synthetic demo-notes.txt file. [Full video (MP4, 1080p, 12.27 s, 181,644 bytes)](https://pocketside.porb.dev/media/v1/videos/option-folio.mp4).*

**Switch text:** "Adds \"Send to Phone\" to the file manager's menu. It only sends the files you choose."

- **Requirements:** package `folio`; no bar place. Places `$XDG_DATA_HOME/folio/plugins/pocketside-send/` with
  `manifest.json` and `send` (755).
- **What it does:** adds "Send to Phone" for selected files (not folders) in Folio; shows "Sending NAME to your
  phone…" and then what `send` does. An `.apk` goes to `kit` when that option is on.
- **What it never does:** nothing runs at rest; folders are not sent; the files must be chosen by you.
- **Commands:** none.
- **Permissions and limits:** no right; no timer or process. Its files are in `placed.json` and removed by
  uninstall or switching the option off. See [limits.md](limits.md#folio--send-to-phone-in-folio).

## `add` — Quick add

![Quick-add line with kind chips and an example reminder confirmation](media/previews/options/option-add.webp)

*Add option quick-add line with kind chips and a made-up reminder confirmation. [Full video (MP4, 1080p, 12.20 s, 170,254 bytes)](https://pocketside.porb.dev/media/v1/videos/option-add.mp4).*

**Switch text:** "Add a reminder, timer, alarm, event or note to your phone by typing one line here. It is made
only in your phone's own apps, and only where those apps answer."

- **Requirements:** Android 16 or newer (`android: [36, 37]`); Samsung One UI's stock Clock, Reminder, Calendar and
  Notes apps must answer (other makers' apps are not supported); no extra packages. Bar places: `Row` (menu row "Add to your phone") and `Window` (the card, class
  `pocketside-add`). Keyboard shortcut `SUPER + CTRL + Q` while `keys` is on.
- **What it does:** the window "Pocketside add" takes one typed line in English: a grey example (one of six), a
  line under it saying what will be made, and kind chips Reminder, Timer, Alarm, Event and Note (Tab moves
  through them; Enter makes it; Esc or a click beside closes; a paste of 4+ letters or 8 letters within 0.3 s
  shows "Enter again" first). It makes the item in the phone's own app; a timer, alarm or reminder made in this
  session can be undone within 60 s from the card's pop-up or `pocketside add undo`. A closed list of doings is
  accepted as exact lines: pause alerts (for a length, until a time or tomorrow), alerts on/resume, What needs
  me? (`judge`), find photos of X (`search`), newest photo to the clipboard (`photo grab`), open a page or
  `open HOST on my phone` (`page`), ring my phone/stop ringing, show phone screen, play/pause/next/previous
  music, and phone status. The phone's zone sets wall time ("(phone's time)" when it differs).
- **What it never does:** no filled form; it cannot delete arbitrary items, open, call or pay; no repeat rules;
  events and notes have no handle and no undo; words and lines stay in memory (no `add.json`). The hidden
  app-function stack uses fixed ids, one program per action, killed after 7 s; the phone is kept awake only for
  one run (at most 8 s).
- **Commands:** `pocketside add open`, `add closed` (the card closed while a request is on its way), `add undo`,
  `add` (the order as JSON on standard input, at most 12,000 bytes; title at most 200 bytes, text at most 4,000
  bytes in UTF-8).
- **Permissions and limits:** no new right; phone `option-add.dex`. Android below 36: "add isn't possible on
  this phone."; older phone part: the core `phone_old` sentence. Only where Samsung One UI's stock Clock, Reminder,
  Calendar and Notes apps answer (other makers' apps are not supported); English fixed lines. Limits:
  title 200 bytes, note 4,000 bytes, shown line 300 code points;
  timer 1 s to 24 h; alarm start within +24 h; dates from yesterday to 10 years ahead; event end after start and
  at most 366 days later (all-day: at least the start day, hour/minute 0); reminder start null only when
  `allDay` is false; title may be empty only for timers and alarms; one order per 2 s, 30 an hour; 8 s answer
  and 60 s late answer; one request on its way; 5 handles and 100 answers per helper run kept 60 s; phone one
  program at a time (7 s, 64 KB output, killed at 10 s; wake lock at most 8 s); no timer at rest. A same-user
  program can make these items and undo a timer/alarm/reminder made this session. See
  [limits.md](limits.md#add--quick-add).

## `search` — Find a photo

![Gallery search results for a sample word using placeholder images](media/previews/options/option-search.webp)

*Search option showing example Gallery results for a sample search word using placeholder images. [Full video (MP4, 1080p, 13.67 s, 170,821 bytes)](https://pocketside.porb.dev/media/v1/videos/option-search.mp4).*

**Switch text:** "Search your phone's photos for what is in them, in the Gallery. The word goes only to your
phone and is not kept."

- **Requirements:** Android 16 or newer (`android: [36, 37]`); Samsung One UI's Gallery app only (other makers'
  apps are not supported); no extra packages. Bar
  places: `PhotosHead` (the "Find a photo" button) and `Line` (the search field and its messages, under the
  tiles).
- **What it does:** the magnifier or `/` opens the search line ("What's on it?"); type up to 60 characters and
  press Enter. Up to 24 previews from the Gallery show in place of the newest photos; the line shows "N of M"
  when the Gallery reports a total, or "N of M+" when the Gallery named as many as it ever does (50); none says
  "Nothing found. Try one simple word, like receipt." Tab or Down goes to the first tile; a found photo can be
  fetched, shown or opened like the newest ones. x, Esc in the field, or `search close` closes the line and
  forgets the word; a new word while searching keeps the previous tiles until the newest answer comes.
- **What it never does:** the word is not stored in state, logs, preview file names, arguments or errors; the
  Gallery's own search answers; nothing is searched while the phone is locked; a lock, phone loss, option off or
  10 minutes after the last list closes the line and drops the list and previews.
- **Commands:** `pocketside search open`, `search close`, `search` (word on standard input, at most 60
  characters).
- **Permissions and limits:** no right; phone `option-search.dex`. **Note:** the search field is in `Line` (with
  the button in `PhotosHead`), not in the photos head, because a field with its messages needs the taller Line
  place. Limits: word 60 code points; 24 items; total 0-1,000; Gallery names at most 50; 15 s whole search;
  preview 200 KB; helper program 7 s, 64 KB output, one at a time; list forgotten 10 min after the last list;
  no timer at rest. English words not required (the Gallery decides). A same-user program can search and fetch
  a listed picture while unlocked. See [limits.md](limits.md#search--find-a-photo).

## `judge` — What needs me?

![What needs me? marks on example alerts with the can be wrong caveat](media/previews/options/option-judge.webp)

*Judge option marking example alerts with the can be wrong caveat visible. [Full video (MP4, 1080p, 13.30 s, 151,906 bytes)](https://pocketside.porb.dev/media/v1/videos/option-judge.mp4).*

**Switch text:** "Marks the alerts that may need you, using a model on your phone. It never answers, deletes,
opens or calls anything. It can be wrong."

- **Requirements:** Android 14 to 17; no extra packages (the model and nine programs are fetched by you); all
  12 pinned files in `$XDG_DATA_HOME/pocketside/model/` (default `~/.local/share/pocketside/model/`) or a
  folder you pass to `model put`; bar places `AlertsHead`, `AlertItem`, `Line`.
- **What it does:** on request (the head button or `pocketside judge`), it picks up to 25 recent alerts, asks the
  phone's model once and marks alerts that may need you with a dot and a result line ("3 of 14 may need you.
  It can miss one."). Marks are guesses; nothing is changed on the phone. It reads the phone's cores, memory,
  heat, battery, saver and call state before starting the local server and refuses when any is not fit. Without
  the model on the phone it is on but not ready: `needs` is `judge_model` with "The model isn't on your phone.
  Run: pocketside model put" (Set up); a failed dex is the core `phone_old` sentence; Android below 14 says
  "judge isn't possible on this phone."
- **What it never does:** it never answers, deletes, opens, calls, clears or replies to an alert; it never runs a
  timer at rest or between presses; it never downloads anything; it never marks while the computer is locked.
  `model get` only checks the local 12 files and downloads nothing.
- **Commands:** `pocketside judge`, `judge stop`, `judge clear`; `model get`, `model put [DIR]`, `model remove`
  (terminal only, setup-side).
- **Permissions and limits:** no new right; phone `option-judge.dex`. Model 2.8 GB and nine programs, 12 files
  pinned (1 weight, 9 programs, 2 licence source files); local copy same size; phone needs 1 GB free beyond;
  25 alerts / 7,600 bytes per look; 115 s whole look; 40 s load, 105 s press; heat 39 °C refuse / 43 °C stop;
  battery under 20% and not charging; saver; memory below model + 512 MB refused; unreadable phone memory is
  not refused (phone logs fixed word `memory unknown`, answer carries optional `memory: "unknown"`, service log
  is `judge look unknown`); 4 threads; failure line 60 s; no other languages; only the examined kinds; marks
  can miss. Any same-user program can press `judge` and read the marks while unlocked. See
  [limits.md](limits.md#judge--what-needs-me).
- **Model sources, layout and checksums.** The product downloads nothing. Fetch the model and the nine
  `llama.cpp` release files yourself from the public sources, and put **all 12 pinned files** in
  `$XDG_DATA_HOME/pocketside/model/` (default `~/.local/share/pocketside/model/`); the old 10-payload +
  `NOTICE.txt` layout fails naming the missing licence files:
  - Hugging Face `ggml-org/gemma-4-E2B-it-GGUF`, file `gemma-4-E2B-it-Q4_0.gguf` (save it as `e2b.gguf`),
    Apache-2.0.
  - `ggml-org/llama.cpp` release tag `b13759` (Android arm64 binaries and their libraries), MIT.
  - The two licence source files `LICENSE` (MIT) and `Apache-2.0.txt` (Apache-2.0).

  `phone/model.json` is the authoritative 12-entry list in the repository (name, bytes, SHA-256, kind):

  | File | Kind | Bytes | SHA-256 |
  |---|---|---|---|
  | `e2b.gguf` | weights | 2,841,481,184 | `8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52` |
  | `llama-server` | program | 7,192 | `db82377125f69e87c06b402bba1af072e2a4c4cc9945946e4d6378cc213a84d7` |
  | `libllama-server-impl.so` | program | 79,217,056 | `ccad79975b57d67e195cef23e6e2ba94d35a8d232af433a19a7bc6eb4750bf5b` |
  | `libllama-common.so` | program | 96,200,728 | `39857f2a8c1085584a822eea32cf6203c82321654c0cee86c1ff410fec5536c4` |
  | `libmtmd.so` | program | 24,852,160 | `0efe516b5279ea02067ec358290a385088937ec2f1ac14f5060f3fa866464ff5` |
  | `libllama.so` | program | 48,673,712 | `e92885289b5ff46ae7e1f65f0c45ef6ba0bda3b4b25d9a6010b3787836c53c31` |
  | `libggml.so` | program | 4,930,384 | `9e6e4fd01ee2d104df5acac5384ac9f9ac38a99138b38b228f64eccceb769b7b` |
  | `libggml-base.so` | program | 8,764,760 | `74c81748183035f926a9efaf7096e4589da1bfcecdc8930841de088c8dc1b45e` |
  | `libggml-cpu-android_armv8.6_1.so` | program | 6,186,280 | `e5447d25d98140ade4882a1eb48bf4b5e2b1963400945f4bf9957ab281df34e4` |
  | `libggml-cpu-android_armv8.2_2.so` | program | 6,075,944 | `976656f8905bdd3e2ec35c8ae738b5fe657ad405a8d40ea8f2af2ec4e9ba7273` |
  | `LICENSE` | licence | 1,078 | `94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d` |
  | `Apache-2.0.txt` | licence | 10,280 | `074e6e32c86a4c0ef8b3ed25b721ca23aca83df277cd88106ef7177c354615ff` |

  `pocketside model get` checks all 12 local files and prints what is missing or changed; it downloads nothing
  and exits 0/1. `pocketside model put` checks all 12 again, then copies the 10 payload files, builds
  `NOTICE.txt` from the two licence files (they are not copied as separate phone files) and writes `model.sums`
  last (11 lines: 10 payload + `NOTICE.txt`); weights 600, programs 700, `NOTICE.txt` 644, `model.sums` 600,
  folder 700. `pocketside model remove` takes the phone's closed list off, leaves unknown files and any
  licence files named, and says where the local copy is and its size. All three commands need a terminal.
  Gemma's own terms of use were not read beyond its Apache-2.0 tag in this release's checks.

## `calls` — Calls on the phone

![Incoming-call card from Example Name with decline and hang-up buttons](media/previews/options/option-calls.webp)

*Calls option incoming-call card from made-up caller Example Name with decline and hang-up. [Full video (MP4, 1080p, 12.77 s, 149,030 bytes)](https://pocketside.porb.dev/media/v1/videos/option-calls.mp4).*

**Switch text:** "Shows who is calling on your phone and lets you decline or hang up from here. Answering and call
sound stay on the phone."

- **Requirements:** Bluetooth hands-free (BlueZ) and PipeWire Telephony; packages `bluez-utils`, `systemd`
  (`bluetoothctl`, `busctl`); root system files installed by `sudo pocketside system calls` (needs your password);
  no code on the phone (`phone: false`, no android range); bar places `Card` (rank 50), `Glyph` (rank 50).
- **What it does:** shows a call card and pop-up with the caller's name or number and "Incoming call" (second
  call: "Second call") with Open, Answer on phone, Decline; the bar glyph shows a call symbol and the caller's
  short name; an active call shows "On a call" with Hang up. App call alerts and the Bluetooth hands-free link
  are paired within 10 s (chat-app calls need the app). **Answer on phone** does nothing to the call (the phone
  keeps ringing; the panel card says "Pick up on your phone."). Decline hangs up only while the call is still
  ringing, re-read before acting; Hang up only when the link sees it active. A call card shows through Do Not
  Disturb and over a full screen under the shell's action name `omarchy-action`. While the computer is locked or
  asleep (and while stopping or unknown), the phone is blocked in BlueZ and disconnected; unlock unblocks and
  reconnects. The setup step `pocketside setup calls` finds exactly one paired HFP phone matching the model in
  `phone.json` (and the phone's name in the state when present), writes `STATE/calls.json` (600,
  `{"address"}`), and says so; none or several changes nothing and prints no device names.
- **What it never does:** never answers here, never carries call sound, never uses the microphone, never sends a
  call; `answer-here` is always "Couldn't answer from here. Answer on the phone." and `mute`/`unmute` always
  "The sound is on your phone."; no `Answer`/`HoldAndAnswer`/`Activate` call exists; `RejectSCO` is always true
  and call sound is refused for this phone only by a device-scoped WirePlumber rule (never a global rule, never
  another headset or speaker); it never hangs up on link loss, lock, service restart or switching off.
- **System files** (`sudo pocketside system calls`; sources checked against `system/SHA256SUMS`, each placed file
  recorded as kind `root` before placement): `/usr/local/lib/pocketside/boot-block.sh` (755),
  `/etc/pocketside/phone-bt` (600, the phone's address), `/etc/systemd/system/pocketside-boot-block.service`
  (644), `/etc/wireplumber/wireplumber.conf.d/zz-pocketside-calls.conf` (644, matches only
  `bluez_card.<address>` and sets `bluez5.telephony.default-reject-sco = true` and
  `bluez5.auto-connect = [ hfp_ag ]`). `pocketside system` with no name lists them. `sudo pocketside system
  calls --undo` disables the boot unit, reloads systemd, reads `/etc/pocketside/phone-bt` then `STATE/calls.json`,
  unblocks the phone in BlueZ, removes exactly the recorded files and leaves a changed file named; if neither
  address source is valid it refuses and leaves files and records. If the fixed rule file is missing or does not
  match this phone's card, or the address is missing, the option is not ready (`rule_missing`) and says "Calls
  aren't set up on this computer: the sound rule is missing." (the installed WirePlumber's reading of that folder
  and acceptance of the property were not verified on the installed system); switching off leaves the phone blocked in BlueZ until
  switched on again or `sudo pocketside system calls --undo`.
- **Commands:** `pocketside call ID show|answer-phone|decline|hangup|answer-here|mute|unmute` (ID 8 lowercase
  hex). `show` opens the panel; other verbs act or refuse; unknown verbs say "That command wasn't understood."
- **Permissions and limits:** root system files as above; `STATE/calls.json` holds the phone's Bluetooth address;
  the guard socket `RUN/guard.sock` (mode 600, user only) answers `status` (`held`/`free`) and `lease`
  (`ok held`/`ok free`/`no`) with the connection holding the lease, 90 s while locked then 60 s cool; the phone
  is blocked while locked/asleep/stopping/unknown and confirmed with lock-screen probes 1, 3, 10 s; connect
  waits 1, 10, 30, 60, 120, 300, 600 s (gap 5 s, stable 60 s); a logind delay inhibitor lets go before sleep;
  card 30 s, pairing 10 s, hold 2 s, revive 3 s; watchers only at rest. One phone. Not tested on another
  Bluetooth chip or phone; the installed WirePlumber path/version and device-scoped property were not verified
  here. Any same-user program can send `call ID decline|hangup` while unlocked and read caller names from the
  state. Caller name/number never appear while locked or in a log, event line, file or argument. DND and quiet:
  see [limits.md](limits.md#calls--calls-on-the-phone); the `quiet` option's lease is not changed by calls.

## `internet` — Phone internet

![Hotspot network card with Example-Hotspot SSID and example connection state](media/previews/options/option-internet.webp)

*Internet option hotspot card with the made-up Example-Hotspot SSID and example state. [Full video (MP4, 1080p, 12.77 s, 145,378 bytes)](https://pocketside.porb.dev/media/v1/videos/option-internet.mp4).*

**Switch text:** "Uses your phone's hotspot on this computer when there is no network. It needs Tailscale and the
system files this option asks for."

- **Requirements:** Tailscale on both, even when the link transport is LAN; NetworkManager and UFW (if UFW cannot
  scope rules by interface, the
  own-network/beacon route stays off with a sentence); programs `nmcli`, `bluetoothctl`, `iw`, `curl`, `ip`,
  `tailscale`; packages `networkmanager`, `bluez-utils`, `iw`, `curl`, `iproute2`, `tailscale`; root system files
  installed by `sudo pocketside system internet` (needs a terminal); phone shell scripts pushed by the arming
  step (`phone/svc.sh`, `h.sh`, `hs.sh`; no dex, `phone: false`, `android: [34,37]`); bar places `Tile`, `Card`
  (rank 10), `Glyph` (rank 10), `Row`.
- **What it does:** switches this computer to the phone's internet and back. To tell whether the computer has
  internet, while the option is on it requests Google's connectivity-check URL
  `http://connectivitycheck.gstatic.com/generate_204` (plain HTTP) and Cloudflare's trace URL
  `https://1.1.1.1/cdn-cgi/trace` (HTTPS), revealing the computer's IP address to those services as any web request
  does; no other data is sent and nothing is requested while the option is off. Routes in order: Bluetooth PAN, then
  the phone's hotspot; when that fails, the computer's own temporary Wi-Fi beacon (random SSID/key generated once
  at system install, shown once in the terminal and joined on the phone by hand; no adb Wi-Fi credential push)
  lets the phone join, the helper is armed over adb (own server 5041, exact serial and `ro.serialno`, new 64-hex
  key per arm, `kill-server` in every ending) and the hotspot started; Bluetooth-only internet (slow, tile says
  `Slow`) is the last try. Hotspot SSID/key are read over adb when Android exposes them, else asked once in a
  terminal and written to `RUN/internet-install.conf` (600) for root `system internet` to read and delete; never
  stored in `internet.json`, state or logs. The setup step `pocketside setup internet` writes `STATE/internet.json`
  (600: month, bytes, key, bt, preserving existing values) and the hotspot details. `pocketside system internet`
  installs the three NetworkManager profiles (root 600), the dispatcher and firewall helper (root 755) and prints
  the beacon name and password once on first install. While on the hotspot it counts bytes this month from the
  hotspot interface's counters. Auto: 20 s with no network, or 40 s of Wi-Fi with no internet; return waits 120,
  300, 900, 1800 s; backoff 60, 180, 600, 1800 s; a switch waits for a call/download at 40,000 B/s or a return
  wait over 900 s; a manual press has a 0.7 s guard and Cancel only cancels a manual switch.
- **What it never does:** it never changes Do Not Disturb; never opens a global firewall port or a port on
  Tailscale's interface (only per-interface DHCP 67/68 UDP and DNS 53 UDP/TCP for its three fixed `pocketside-*`
  connections, with comment `pocketside:<connection>`, removed on down and on `--undo`; the NetworkManager beacon
  profile uses shared mode, which enables IPv4 forwarding/NAT on that beacon interface while armed, while the
  firewall helper itself adds no forwarding rules); never stores the hotspot
  name/key, network name or address in state, logs, pop-ups or notifications; never works without Tailscale on
  both (choosing the LAN link transport does not replace it);
  never arms a phone that has never shared a network (it must be on the same Wi-Fi or join the beacon by hand);
  never turns on a person's own hotspot or stops one it did not start; never leaves a changed root file removed
  by undo.
- **System files** (`sudo pocketside system internet`, needs a terminal because first install prints the beacon
  secret; sources checked against `system/SHA256SUMS`, each placed file recorded kind `root` before copy):
  `/etc/NetworkManager/system-connections/pocketside-pan.nmconnection`,
  `/etc/NetworkManager/system-connections/pocketside-hotspot.nmconnection`,
  `/etc/NetworkManager/system-connections/pocketside-beacon.nmconnection` (root 600);
  `/etc/NetworkManager/dispatcher.d/90-pocketside-internet` and
  `/usr/local/lib/pocketside/internet-fw.sh` (root 755). `sudo pocketside system internet --undo` removes exactly
  the recorded files and only the UFW rules for its three fixed `pocketside-*` connections (never another
  `pocketside-*` rule or a Tailscale interface), leaves a changed file named, and refuses anything else.
  `pocketside system` with no name lists them.
- **Phone helper:** three fixed scripts under `/data/local/tmp/pocketside/internet/` (folder 700, scripts 700,
  key 600, log inside that folder with fixed words only, capped at 100 KB / last 200 lines); the listener runs only on the phone's
  Bluetooth PAN address, port 47555, one connection at a time (6 s read), takes only `status`, `on`, `off` with
  the exact double SHA-256 proof (32-hex nonce and 64-hex proof; no HMAC), starts the hotspot by the generic
  tethering command first (fixed transaction only on SDK 37), leaves a person's hotspot alone, and stops it after
  150 s unseen or 180 s used.
- **Commands:** `pocketside internet phone|wifi|cancel`; `pocketside internet-arm` is internal setup-side (no
  arguments), runs through setup's own adb server on 5041 and writes the new key into `STATE/internet.json`
  (600) keeping month/bytes/bt.
- **Permissions and limits:** root system files as above; `STATE/internet.json` (600) holds key, Bluetooth
  address and month bytes; no network name, SSID or key in it. Android 14 to 17 for the phone helper, with the
  hotspot start method verified on one tested Android build only; fixed transaction only on SDK 37, generic
  tethering command tried first. One phone; month bytes only while on hotspot; no IPv6 promise; not tested on a
  clean account, another computer or phone. Bluetooth-only is slow and shares the calls link's lease with a 90 s
  locked limit; helper idles off after 150/180 s. If UFW cannot scope by interface, the route stays off with a
  sentence. Any same-user program can send `internet phone|wifi|cancel`; it cannot open a port or make a profile.
  See [limits.md](limits.md#internet--phone-internet).
