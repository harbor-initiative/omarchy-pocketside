# Phone

The program that runs on the phone, and how it is built and checked.

- `bridge/` the core: the link to the computer, the verbs of the core, the screen, the transfers and the lock.
  Options are not in it; an option is loaded by a `hello` that names it.
- `stubs/` declarations of the hidden Android classes the core calls, for compiling only. They never reach a dex.
- `app/` the phone's app, when there is one. The build makes an unsigned APK from it; setup signs it on the computer.
- `versions` the pinned JDK, build-tools, platform and file hashes. A build stops when a tool differs.
- `VERSION` the version of the phone's part; `manifest.json` says the same, and the build checks it.
- `build.sh` builds everything into one archive: `pocketside-phone-<version>.zip`, with `app-unsigned.apk` made from
  `phone/app`. A tree without `phone/app` gets an archive without the app. Not yet in this build: the release file
  (`release.json`); it comes with the release step.
- `pack.py` writes the archive with fixed names and times, so the same sources give the same bytes.

Build (the JDK and the SDK are not in this folder; point at them):

    JAVA_HOME=<jdk> ANDROID_SDK=<sdk> phone/build.sh [--out DIR] [--app DIR]

Each `options/<name>/phone` folder becomes `option-<name>.dex`, with the core on its class path and no core class in it.
A folder whose name begins with `_` is an example: it is built by no one and is in no archive.

Checks, run with the same JAVA_HOME and ANDROID_SDK:

    python3 -I tests/build_build.py     the archive, its bytes, its names, its hidden members
    python3 -I tests/build_refusals.py  what the build refuses: a hash, a second dex, an app with other classes
    python3 -I tests/build_sign.py      the signing tool and the APK it signs
    python3 -I tests/bridge_*.py        the program on a computer, with a made-up phone

The phone itself is checked by `tests/phone/bridge_live.py SERIAL PORT`: it changes the phone's state in steps that
say what to do, puts everything back, and is never run by the other tests.

The tests need a JDK; without one they print that they are skipped.
