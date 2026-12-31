#!/usr/bin/env -S python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Model handling: phone/model.json holds the 12 pinned entries with kinds (weights, program, licence); model get
checks the local 12 files and downloads nothing; model put requires all 12 local files, creates the phone folder 700
before asking room, checks sums before the first push and on the phone, writes model.sums last with the 10 payload
lines and NOTICE.txt, sets modes 700/600/644; model remove takes the closed list only and names an unknown file."""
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


def check_json():
    data = json.loads((S.SRC / "phone" / "model.json").read_text())
    S.check("phone/model.json is the 12-entry array with name, bytes, sha256 and kind",
            isinstance(data, list) and len(data) == 12
            and {e["name"] for e in data} == set(PINNED)
            and all(e["kind"] in ("weights", "program", "licence") for e in data), data[:2])
    bad = [e["name"] for e in data
           if (e["bytes"], e["sha256"], e["kind"]) != PINNED.get(e["name"])
           or set(e) != {"name", "bytes", "sha256", "kind"}]
    S.check("every pinned entry matches its bytes, sha256 and kind", not bad, bad)


check_json()


def make_pins():
    """Small local model files and a matching pin file, so put/get/remove can run on a test-sized phone folder."""
    root = box.root / "pins"
    folder = root / "model"
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for name in PAYLOAD:
        data = (f"{name} small stand-in\n").encode()
        kind = "weights" if name == "e2b.gguf" else "program"
        entries.append({"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "kind": kind})
        (folder / name).write_bytes(data)
    for name, text in (("LICENSE", "MIT stand-in licence text\n"), ("Apache-2.0.txt", "Apache stand-in text\n")):
        data = text.encode()
        entries.append({"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                        "kind": "licence"})
        (folder / name).write_bytes(data)
    pin = root / "model.json"
    pin.write_text(json.dumps(entries))
    return root, folder, entries, pin


root, local, entries, pin = make_pins()
real_json = phone.MODEL_JSON
phone.MODEL_JSON = pin
try:
    # model get: complete passes, missing or changed names are printed, no adb call is made
    said = []
    S.check("model check passes on the 12 complete local files", model.check(local, said.append) and said,
            said)
    (local / "LICENSE").unlink()
    said = []
    ok = model.check(local, said.append)
    S.check("model get reports a missing licence with the damage sentence and its name",
            not ok and phone.MODEL_DAMAGE in said[0] and any("LICENSE" in x for x in said), said)
    old = model.DEFAULT
    model.DEFAULT = local
    fake_in = io.StringIO("")
    real_in = sys.stdin
    sys.stdin = fake_in
    try:
        code = model.main(["get"])
    finally:
        sys.stdin = real_in
    S.check("model get requires a terminal and exits 2 with its sentence",
            code == 2, code)
    class TTY(io.StringIO):
        def isatty(self):
            return True
    sys.stdin = TTY("")
    try:
        code = model.main(["get"])
    finally:
        sys.stdin = real_in
    S.check("model get from a terminal exits 1 on the old layout, naming the missing licence",
            code == 1, code)
    model.DEFAULT = old
    S.check("model main wrong use exits 2", model.main(["put", "a", "b"]) == 2)
    (local / "LICENSE").write_bytes(b"MIT stand-in licence text\n")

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
        S.check("model put succeeds and says the model is on the phone",
                ok and said[-1:] == ["The model is on your phone."], said[-2:])
        S.check("model put creates the phone model folder 700 before asking room",
                files.is_dir() and stat.S_IMODE(files.stat().st_mode) == 0o700)
        mk = next((i for i, c in enumerate(calls) if c.get("stdin") and "mkdir -p" in c["stdin"]
                   and "/model" in c["stdin"]), None)
        df = next((i for i, c in enumerate(calls) if c.get("stdin") and "df -k" in c["stdin"]), None)
        pushes = [i for i, c in enumerate(calls) if c["argv"] and c["argv"][0] == "-s" and "push" in c["argv"]]
        S.check("the folder is made before df and the first push comes after the room check",
                mk is not None and df is not None and mk < df < min(pushes), (mk, df, pushes[:2]))
        S.check("all 10 payload files are there, with modes 600 for the weights and 700 for programs",
                all((files / n).is_file() for n in PAYLOAD)
                and stat.S_IMODE((files / "e2b.gguf").stat().st_mode) == 0o600
                and all(stat.S_IMODE((files / n).stat().st_mode) == 0o700 for n in PAYLOAD[1:]))
        S.check("NOTICE.txt is 644 and holds both licence texts",
                stat.S_IMODE((files / "NOTICE.txt").stat().st_mode) == 0o644
                and b"MIT stand-in licence text" in notice and b"Apache stand-in text" in notice)
        S.check("model.sums has 11 lines: the 10 payload lines and NOTICE.txt with its real size and sha256",
                len(sums) == 11 and [line.split()[0] for line in sums[:10]] == list(PAYLOAD)
                and sums[10].split() == ["NOTICE.txt", str(len(notice)), hashlib.sha256(notice).hexdigest()],
                sums)
        S.check("model.sums is the last file written on the phone",
                pushes and calls[pushes[-1]]["argv"][-1].endswith("/model.sums.new"), pushes[-1:])
        S.check("every adb call uses port 5041, the config adb home and no mDNS",
                all(c["port"] == "5041" and c["mdns"] == "0" and c["home"].endswith("/pocketside/adb")
                    for c in calls), calls[0])
    end_calls = box.calls()
    S.check("kill-server is the last adb call after a successful model put",
            end_calls[-1]["argv"] == ["kill-server"], end_calls[-1:])

    # a changed local byte is refused before any push
    (box.stand / "calls.log").unlink(missing_ok=True)
    bad_local = box.root / "bad-model"
    bad_local.mkdir()
    for p in local.iterdir():
        (bad_local / p.name).write_bytes(p.read_bytes())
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

    # old 10-payload + NOTICE layout: missing licence files are named
    old_local = box.root / "old-model"
    old_local.mkdir()
    for p in local.iterdir():
        if p.name not in ("LICENSE", "Apache-2.0.txt"):
            (old_local / p.name).write_bytes(p.read_bytes())
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok = phone.model_put(p, old_local, said.append)
        S.check("the old 10-payload + NOTICE layout fails with the damage sentence naming the licence files",
                not ok and phone.MODEL_DAMAGE in said[0]
                and any("LICENSE" in x and "Apache-2.0.txt" in x for x in said), said)

    # not enough room
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        p._model_room = lambda: 0
        said = []
        ok = phone.model_put(p, local, said.append)
        S.check("not enough room refuses with N.N GB more needed and 1 GB kept free",
                not ok and any("Not enough room on your phone" in x and "1 GB kept free" in x for x in said),
                said)

    # a corrupted push leaves no destination file and no model.sums
    box.stand_phone(mode="corrupt")
    for p in (box.stand / "files" / "model").glob("*"):
        if p.is_file():
            p.unlink()
    (box.stand / "files" / "model" / "model.sums").unlink(missing_ok=True)
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        said = []
        ok = phone.model_put(p, local, said.append)
        left = sorted(p.name for p in (box.stand / "files" / "model").iterdir())
        S.check("a changed byte on the phone leaves nothing of that file and no model.sums",
                not ok and left == [] and any("Nothing of it was kept" in x for x in said), (left, said))
    box.stand_phone(mode="")

    # model remove: closed list off, unknown and licence files left and named, local copy named with its size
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
    said = []
    with phone.Phone(S.SERIAL) as p:
        p.connect()
        ok = phone.model_remove(p, local, said.append)
    left = sorted(x.name for x in files.iterdir())
    joined = " ".join(said)
    S.check("model remove takes the closed list off and leaves unknown plus licence names, named in the sentence",
            ok and left == ["LICENSE", "unknown.txt"] and "unknown.txt" in joined and "LICENSE" in joined,
            (left, said))
    S.check("model remove says where the local copy is and its size",
            any(str(local) in x and "GB" in x for x in said), said)
finally:
    phone.MODEL_JSON = real_json

S.finish()
