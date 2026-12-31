#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The model of "What needs me?" in phone/model.json and the model commands: the 12 pinned entries with kinds; the
local copy needs all 12 files (the old 10-payload + NOTICE layout fails naming the licences); model get checks the
local files, downloads nothing and needs a terminal; model put creates the phone folder 700 before the room check,
clears stale sums first, checks every phone copy by sha256, writes NOTICE and model.sums last (11 lines), sets modes
and keeps 1 GB free; model remove takes only the closed list and leaves unknown or licence files named; wrong serial
refused; every adb call uses port 5041 and ends with kill-server."""
import hashlib
import io
import json
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _stand as S  # noqa: E402

box = S.Box()
import model  # noqa: E402
import phone  # noqa: E402
from placed import Refused  # noqa: E402

PINNED = {
    "e2b.gguf": (2841481184, "8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52", "weights"),
    "llama-server": (7192, "db82377125f69e87c06b402bba1af072e2a4c4cc9945946e4d6378cc213a84d7", "program"),
    "libllama-server-impl.so": (79217056, "ccad79975b57d67e195cef23e6e2ba94d35a8d232af433a19a7bc6eb4750bf5b", "program"),
    "libllama-common.so": (96200728, "39857f2a8c1085584a822eea32cf6203c82321654c0cee86c1ff410fec5536c4", "program"),
    "libmtmd.so": (24852160, "0efe516b5279ea02067ec358290a385088937ec2f1ac14f5060f3fa866464ff5", "program"),
    "libllama.so": (48673712, "e92885289b5ff46ae7e1f65f0c45ef6ba0bda3b4b25d9a6010b3787836c53c31", "program"),
    "libggml.so": (4930384, "9e6e4fd01ee2d104df5acac5384ac9f9ac38a99138b38b228f64eccceb769b7b", "program"),
    "libggml-base.so": (8764760, "74c81748183035f926a9efaf7096e4589da1bfcecdc8930841de088c8dc1b45e", "program"),
    "libggml-cpu-android_armv8.6_1.so": (6186280, "e5447d25d98140ade4882a1eb48bf4b5e2b1963400945f4bf9957ab281df34e4", "program"),
    "libggml-cpu-android_armv8.2_2.so": (6075944, "976656f8905bdd3e2ec35c8ae738b5fe657ad405a8d40ea8f2af2ec4e9ba7273", "program"),
    "LICENSE": (1078, "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d", "licence"),
    "Apache-2.0.txt": (10280, "074e6e32c86a4c0ef8b3ed25b721ca23aca83df277cd88106ef7177c354615ff", "licence"),
}
PAYLOAD = ("e2b.gguf", "llama-server", "libllama-server-impl.so", "libllama-common.so", "libmtmd.so",
           "libllama.so", "libggml.so", "libggml-base.so", "libggml-cpu-android_armv8.6_1.so",
           "libggml-cpu-android_armv8.2_2.so")

data = json.loads((S.SRC / "phone" / "model.json").read_text())
S.check("phone/model.json is the 12-entry list with name, bytes, sha256 and kind",
        isinstance(data, list) and len(data) == 12 and {e["name"] for e in data} == set(PINNED)
        and all(set(e) == {"name", "bytes", "sha256", "kind"} for e in data), data[:2])
S.check("every pinned entry matches its bytes, sha256 and kind",
        all((e["bytes"], e["sha256"], e["kind"]) == PINNED.get(e["name"]) for e in data),
        [e["name"] for e in data if (e["bytes"], e["sha256"], e["kind"]) != PINNED.get(e["name"])])


def make_pins():
    """Small local files and a matching pin file, so get/put/remove run on a test-sized phone folder."""
    root = box.root / "pins"
    local = root / "model"
    local.mkdir(parents=True, exist_ok=True)
    entries = []
    for name in PAYLOAD:
        b = (f"{name} small stand-in\n").encode()
        kind = "weights" if name == "e2b.gguf" else "program"
        entries.append({"name": name, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "kind": kind})
        (local / name).write_bytes(b)
    for name, text in (("LICENSE", "MIT stand-in licence text\n"), ("Apache-2.0.txt", "Apache stand-in text\n")):
        b = text.encode()
        entries.append({"name": name, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "kind": "licence"})
        (local / name).write_bytes(b)
    pin = root / "model.json"
    pin.write_text(json.dumps(entries))
    return root, local, entries, pin


class TTY(io.StringIO):
    def isatty(self):
        return True


root, local, entries, pin = make_pins()
real_json = phone.MODEL_JSON
phone.MODEL_JSON = pin
try:
    # model get: complete passes, changed names are printed, no adb call and no download
    (box.stand / "calls.log").unlink(missing_ok=True)
    said = []
    S.check("model check passes on the 12 complete local files", model.check(local, said.append) and said, said)
    (local / "LICENSE").unlink()
    said = []
    ok = model.check(local, said.append)
    S.check("model get reports a missing licence with the damage sentence and its name",
            not ok and phone.MODEL_DAMAGE in said[0] and any("LICENSE" in x for x in said), said)
    old_default, real_in = model.DEFAULT, sys.stdin
    model.DEFAULT = local
    def no_phone(*a, **kw):
        raise AssertionError("model get must not touch the phone")
    real_phone = phone.Phone
    phone.Phone = no_phone
    try:
        sys.stdin = io.StringIO("")
        S.check("model get without a terminal exits 2 with the terminal sentence",
                model.main(["get"]) == 2)
        sys.stdin = TTY("")
        S.check("model get from a terminal exits 1 on the incomplete local copy",
                model.main(["get"]) == 1)
        (local / "LICENSE").write_bytes(b"MIT stand-in licence text\n")
        S.check("model get from a terminal exits 0 on all 12 files and names no download",
                model.main(["get"]) == 0)
        S.check("model get made no adb call and no file", box.calls() == []
                and not list(local.glob("*.part")), box.calls())
    finally:
        phone.Phone = real_phone
        sys.stdin = real_in
        model.DEFAULT = old_default
    S.check("model main wrong use exits 2", model.main(["put", "a", "b"]) == 2)
    for args in (["put"], ["remove"], ["get"]):
        sys.stdin = io.StringIO("")
        try:
            S.check(f"model {args[0]} without a terminal exits 2", model.main(args) == 2)
        finally:
            sys.stdin = real_in

    # model put over the adb stand-in
    (box.stand / "calls.log").unlink(missing_ok=True)
    box.stand_phone()
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok = phone.model_put(p, local, said.append)
        calls = box.calls()
        files = box.stand / "files" / "model"
        sums = (files / "model.sums").read_text().splitlines()
        notice = (files / "NOTICE.txt").read_bytes()
        S.check("model put succeeds and says the model is on your phone",
                ok and said[-1:] == ["The model is on your phone."], said[-2:])
        S.check("the phone's model folder is 700", files.is_dir() and stat.S_IMODE(files.stat().st_mode) == 0o700)
        mk = next((i for i, c in enumerate(calls) if c.get("stdin") and "mkdir -p" in c["stdin"]
                   and "/model" in c["stdin"]), None)
        df = next((i for i, c in enumerate(calls) if c.get("stdin") and "df -k" in c["stdin"]), None)
        pushes = [i for i, c in enumerate(calls) if c["argv"] and c["argv"][0] == "-s" and "push" in c["argv"]]
        S.check("the folder is made 700 before df and stale sums are cleared before the first push",
                mk is not None and df is not None and mk < df < min(pushes)
                and "rm -f -- 'model.sums'" in calls[mk]["stdin"], (mk, df, pushes[:2]))
        S.check("all 10 payload files are there, the weights 600 and the programs 700",
                all((files / n).is_file() for n in PAYLOAD)
                and stat.S_IMODE((files / "e2b.gguf").stat().st_mode) == 0o600
                and all(stat.S_IMODE((files / n).stat().st_mode) == 0o700 for n in PAYLOAD[1:]))
        S.check("NOTICE.txt is 644 with both licence texts and model.sums is 600",
                stat.S_IMODE((files / "NOTICE.txt").stat().st_mode) == 0o644
                and b"MIT stand-in licence text" in notice and b"Apache stand-in text" in notice
                and stat.S_IMODE((files / "model.sums").stat().st_mode) == 0o600,
                stat.S_IMODE((files / "model.sums").stat().st_mode))
        S.check("model.sums has 11 lines: the 10 payload lines and NOTICE.txt with its size and sha256",
                len(sums) == 11 and [line.split()[0] for line in sums[:10]] == list(PAYLOAD)
                and sums[10].split() == ["NOTICE.txt", str(len(notice)), hashlib.sha256(notice).hexdigest()],
                sums)
        S.check("model.sums is the last file written on the phone",
                pushes and calls[pushes[-1]]["argv"][-1].endswith("/model.sums.new"), pushes[-1:])
        S.check("every adb call uses port 5041, the config adb home and no mDNS",
                all(c["port"] == "5041" and c["mdns"] == "0" and c["home"].endswith("/pocketside/adb")
                    for c in calls), calls[0])
        S.check("the serial is not printed", S.SERIAL not in " ".join(said), said)
    end_calls = box.calls()
    S.check("kill-server is the last adb call after a successful model put",
            end_calls[-1]["argv"] == ["kill-server"], end_calls[-1:])

    # a changed local byte is refused before any push and kill-server still ends the run
    (box.stand / "calls.log").unlink(missing_ok=True)
    bad_local = box.root / "bad-model"
    bad_local.mkdir()
    for f in local.iterdir():
        (bad_local / f.name).write_bytes(f.read_bytes())
    (bad_local / "llama-server").write_bytes(b"changed")
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok = phone.model_put(p, bad_local, said.append)
        pushes = [c for c in box.calls() if "push" in c["argv"]]
        S.check("a changed local byte is refused with the damage sentence and nothing is pushed",
                not ok and phone.MODEL_DAMAGE in said[0] and any("llama-server" in x for x in said)
                and not pushes, (said, pushes))
    fail_calls = box.calls()
    S.check("kill-server is the last adb call after a refused put",
            fail_calls[-1]["argv"] == ["kill-server"], fail_calls[-1:])

    # the old 10-payload + NOTICE layout fails, naming the missing licences
    old_local = box.root / "old-model"
    old_local.mkdir()
    for f in local.iterdir():
        if f.name not in ("LICENSE", "Apache-2.0.txt"):
            (old_local / f.name).write_bytes(f.read_bytes())
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok = phone.model_put(p, old_local, said.append)
        S.check("the old 10-payload + NOTICE layout fails naming the missing licence files",
                not ok and phone.MODEL_DAMAGE in said[0]
                and any("LICENSE" in x and "Apache-2.0.txt" in x for x in said), said)

    # not enough room keeps 1 GB free
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        p._model_room = lambda: 0
        said = []
        ok = phone.model_put(p, local, said.append)
        S.check("not enough room refuses with N.N GB more and 1 GB kept free",
                not ok and any("Not enough room on your phone" in x and "1 GB kept free" in x for x in said),
                said)

    # a corrupted phone copy is refused by the phone's sha256 and leaves nothing
    box.stand_phone(mode="corrupt")
    for f in (box.stand / "files" / "model").glob("*"):
        if f.is_file():
            f.unlink()
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok = phone.model_put(p, local, said.append)
        left = sorted(x.name for x in (box.stand / "files" / "model").iterdir())
        S.check("a changed byte on the phone leaves no file and no model.sums",
                not ok and left == [] and any("Nothing of it was kept" in x for x in said), (left, said))
    box.stand_phone(mode="")

    # wrong serial refused before any push
    (box.stand / "calls.log").unlink(missing_ok=True)
    box.stand_phone(serial=S.OTHER_SERIAL)
    refused = False
    try:
        with phone.Phone(S.SERIAL) as p:
            p.connect()
    except Refused as e:
        refused = e.code == "wrong_phone"
    calls = box.calls()
    S.check("a wrong serial is refused and nothing is pushed",
            refused and not [c for c in calls if "push" in c["argv"]]
            and calls[-1]["argv"] == ["kill-server"], (refused, calls[-1:]))
    box.stand_phone(serial=S.SERIAL)

    # model remove: only the closed list goes; unknown and licence files stay and are named; no rm -rf
    files = box.stand / "files" / "model"
    files.mkdir(parents=True, exist_ok=True)
    for n in PAYLOAD:
        (files / n).write_bytes(b"x")
    (files / "model.sums").write_bytes(b"s")
    (files / "NOTICE.txt").write_bytes(b"n")
    (files / "el.gguf.new").write_bytes(b"new")
    (files / "run").mkdir(exist_ok=True)
    (files / "run" / "key").write_bytes(b"k")
    (files / "unknown.txt").write_bytes(b"u")
    (files / "LICENSE").write_bytes(b"l")
    (box.stand / "calls.log").unlink(missing_ok=True)
    said = []
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        ok = phone.model_remove(p, local, said.append)
    calls = box.calls()
    left = sorted(x.name for x in files.iterdir())
    joined = " ".join(said)
    S.check("model remove takes the closed list off and leaves unknown and licence files named",
            ok and left == ["LICENSE", "unknown.txt"] and "unknown.txt" in joined and "LICENSE" in joined,
            (left, said))
    S.check("model remove says where the local copy is and its size",
            any(str(local) in x and "GB" in x for x in said), said)
    shell_text = "\n".join(c.get("stdin") or "" for c in calls)
    S.check("model remove never uses rm -rf", "rm -rf" not in shell_text, shell_text[-400:])
    S.check("model remove ends with kill-server", calls[-1]["argv"] == ["kill-server"], calls[-1:])
finally:
    phone.MODEL_JSON = real_json

S.finish()
