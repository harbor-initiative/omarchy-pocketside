# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""What scrcpy is told and how its output is read: the made-up device it is pointed at, the version it was tested
with, the sound settings, and the errors that end the sound. Pure: no process is run here."""
import settings

SERIAL = "pocketside"                    # the made-up device scrcpy is told to use
TESTED = "5.0.1"                         # the scrcpy the server and the touch layer were tested with
# opus bit/s, and the ms scrcpy holds back against stutter: at home, then away
SOUND = {True: (128_000, 80), False: (64_000, 160)}
# how scrcpy 5.0.1 begins the errors its sound ends it with; other lines may name a file that has "audio" in it
SOUND_ERRORS = tuple(b"ERROR: " + x for x in (
    b"Could not initialize SDL audio", b"Could not set audio", b"Could not open audio", b"Could not resume audio",
    b"Failed to initialize the resampling", b"Demuxer 'audio'", b"Decoder 'audio'"))


def scrcpy_flags(quality, home, sound, title):
    """The arguments of scrcpy for one window: the picture's longest side, pictures a second and bits a second
    (settings.picture), the sound for the link in use, and the window's title. Nothing else is asked of scrcpy."""
    longest, fps, rate = settings.picture(quality, home)
    flags = ["-s", SERIAL, "--force-adb-forward", f"--window-title={title}", f"--max-size={longest}",
             f"--video-bit-rate={rate}", f"--max-fps={fps}", "--turn-screen-off", "--power-off-on-close",
             "--no-clipboard-autosync", "--no-mouse-hover", "--shortcut-mod=lalt", "--keyboard=uhid"]
    if sound:
        bits, buffer_ms = SOUND[home]
        flags += ["--audio-source=output", f"--audio-bit-rate={bits}", f"--audio-buffer={buffer_ms}"]
    else:
        flags.append("--no-audio")
    return flags
