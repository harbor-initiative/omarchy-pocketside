# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The phone's app as the build makes it (phone/build.sh): the unsigned APK in the archive, read with aapt2 and
compared with a fixed list: the permissions, the components and their intent filters, the minimum and target SDK,
the backup setting, and the version, which comes from manifest.json or, without one, phone/VERSION as build.sh reads
it. Skipped, and said so, without a JDK or an
Android SDK. PK_REPO names another copy of the repository, and PK_BUILD another build.sh, for the check that the
test notices a change."""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE / "_java")]
import _lib as L  # noqa: E402
import javalib as J  # noqa: E402

J.skip_without_jdk()



def heavy(cmd):
    """The command at a low priority. javalib holds the heavy-work lock for the whole test: taking it again here would
    wait for ever."""
    return ["nice", "-n", "15", *map(str, cmd)]
SDK = Path(os.environ.get("ANDROID_SDK", ""))
if not ((SDK / "build-tools").is_dir() and (SDK / "platforms").is_dir()):
    print("skipped: no Android SDK (ANDROID_SDK names no SDK here)", flush=True)
    sys.exit(0)

REPO = HERE.parent
ROOT = Path(os.environ.get("PK_REPO") or REPO)
BUILD = Path(os.environ.get("PK_BUILD") or ROOT / "phone/build.sh")
PACKAGE = "io.github.harbor_initiative.pocketside"
PERMISSIONS = {"INTERNET", "ACCESS_NETWORK_STATE", "ACCESS_LOCAL_NETWORK", "CHANGE_NETWORK_STATE",
               "WAKE_LOCK", "FOREGROUND_SERVICE", "FOREGROUND_SERVICE_SPECIAL_USE", "POST_NOTIFICATIONS"}
SPECIAL_USE = 0x40000000          # FOREGROUND_SERVICE_TYPE_SPECIAL_USE
LISTENER_PERMISSION = "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE"   # the system's, not a permission asked for


def build_tools():
    line = next(x for x in (ROOT / "phone/versions").read_text(encoding="utf-8").splitlines()
                if x.startswith("build-tools: "))
    return line.split(": ", 1)[1].strip()


def aapt2(*args):
    tool = SDK / "build-tools" / build_tools() / "aapt2"
    return subprocess.run([str(tool), *args], capture_output=True, text=True, timeout=120).stdout


def build_archive(out):
    """The archive that phone/build.sh makes for ROOT, in out."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    env = {**os.environ, "JAVA_HOME": str(J.jdk_bin().parent), "ANDROID_SDK": str(SDK)}
    p = subprocess.run(heavy(["bash", BUILD, "--root", ROOT, "--out", out]), capture_output=True, text=True,
                       env=env, timeout=600)
    ok = p.returncode == 0
    L.check("the phone's build makes the archive", ok, "" if ok else (p.stdout + p.stderr)[-400:].strip())
    if not ok:
        L.finish()
    return next(out.glob("pocketside-phone-*.zip"))


def version_of(root):
    """The version as build.sh reads it: manifest.json when there is one, else phone/VERSION."""
    if (root / "manifest.json").exists():
        return json.loads((root / "manifest.json").read_text(encoding="utf-8"))["version"]
    return (root / "phone/VERSION").read_text(encoding="utf-8").strip()


def version_code(version):
    major, minor, patch = (int(x) for x in version.split("."))
    return major * 10000 + minor * 100 + patch


def xmltree(apk):
    """The elements of the binary manifest as aapt2 prints it: (name, parent index, attributes)."""
    elements, stack = [], []
    for line in aapt2("dump", "xmltree", "--file", "AndroidManifest.xml", str(apk)).splitlines():
        e = re.match(r"^(\s*)E: (\S+)", line)
        if e:
            depth = len(e.group(1))
            while stack and elements[stack[-1]]["depth"] >= depth:
                stack.pop()
            elements.append({"name": e.group(2), "depth": depth, "parent": stack[-1] if stack else None,
                             "attrs": {}})
            stack.append(len(elements) - 1)
            continue
        a = re.match(r"^\s*A: (\S+?)(?:\(0x[0-9a-fA-F]+\))?=(.*)$", line)
        if a and stack:
            key = a.group(1).rsplit(":", 1)[-1]
            raw = re.search(r'\(Raw: "(.*)"\)$', a.group(2))
            value = raw.group(1) if raw else a.group(2).strip().strip('"')
            elements[stack[-1]]["attrs"][key] = value
    return elements


def children(elements, parent, name=None):
    return [i for i, e in enumerate(elements) if e["parent"] == parent and (name is None or e["name"] == name)]


def apk_classes(apk):
    """The class descriptors of the built APK, as dexdump prints them."""
    dex = apk.with_suffix(".classes.dex")
    with zipfile.ZipFile(apk) as z:
        dex.write_bytes(z.read("classes.dex"))
    tool = SDK / "build-tools" / build_tools() / "dexdump"
    out = subprocess.run([str(tool), "-f", str(dex)], capture_output=True, text=True, timeout=120).stdout
    names = set()
    for line in out.splitlines():
        if "Class descriptor" in line and "'" in line:
            names.add(line.split("'")[1])
    return names


def app_calls():
    """App.onCreate adds the hooks and start calls of the options, each after the one before it."""
    app = ROOT / "phone/app/src/io/github/harbor_initiative/pocketside/App.java"
    if not app.exists():
        L.check("App.java is there", False, str(app))
        return
    text = re.sub(r"/\\*.*?\\*/", "", app.read_text(encoding="utf-8"), flags=re.S)
    text = "\n".join(line.split("//")[0] for line in text.splitlines())
    body = text[text.index("onCreate"):]
    calls = ["new Alerts()", "new Door.Offer()", "new Filming()", "new Players()", "new Quiet.Riding()",
             "new Ring.Ringing()", "new Switches(", "Quiet.start(this)", "Filming.clearLeftover(this)",
             "Ring.restore(this)", "Link.start(this)"]
    where = [body.find(c) for c in calls]
    L.check("App.onCreate adds every option hook, then starts quiet, clears the camera notice, restores the ring "
            "volume and starts the link, in that order",
            all(x >= 0 for x in where) and where == sorted(where) and len(set(where)) == len(where), dict(zip(calls, where)))


def manifest_checks(apk):
    """The components, the permissions, the SDKs and the flags of the built manifest."""
    expected = version_of(ROOT)
    badging = aapt2("dump", "badging", str(apk))
    pkg = re.search(r"package: name='([^']*)' versionCode='(\d+)' versionName='([^']*)'", badging)
    L.check("the package name is ours", pkg is not None and pkg.group(1) == PACKAGE, pkg and pkg.group(1))
    L.check("the version code is the version's number (major*10000 + minor*100 + patch)",
            pkg is not None and int(pkg.group(2)) == version_code(expected), pkg and pkg.group(2))
    L.check("the version name is the repository's version", pkg is not None and pkg.group(3) == expected,
            pkg and pkg.group(3))
    L.check("the minimum SDK is 34", "minSdkVersion:'34'" in badging)
    L.check("the app's label is Pocketside", "application-label:'Pocketside'" in badging)

    perms = set(re.findall(r"uses-permission: name='android\.permission\.(\w+)'", aapt2("dump", "permissions",
                                                                                         str(apk))))
    L.check("the permissions are the fixed list, and nothing else", perms == PERMISSIONS,
            sorted(perms ^ PERMISSIONS))

    elements = xmltree(apk)
    manifest = next((i for i, e in enumerate(elements) if e["name"] == "manifest"), None)
    queries = [i for i, e in enumerate(elements) if e["name"] == "queries"]
    query_actions = {elements[i]["attrs"].get("name") for q in queries for i in children(elements, q, "intent")
                     for i in children(elements, i, "action")}
    L.check("the manifest asks only for the launcher query music needs",
            len(queries) == 1 and query_actions == {"android.intent.action.MAIN"}, query_actions)
    app = children(elements, manifest, "application")
    L.check("there is one application", len(app) == 1)
    if len(app) != 1:
        return
    app = app[0]
    attrs = elements[app]["attrs"]
    L.check("the application's class is App, which starts the connection with the process", attrs.get("name") == ".App",
            attrs.get("name"))
    L.check("the application does not back up its data", attrs.get("allowBackup") == "false", attrs.get("allowBackup"))
    sdk = children(elements, manifest, "uses-sdk")
    L.check("the uses-sdk has minimum 34", sdk and elements[sdk[0]]["attrs"].get("minSdkVersion") == "34")

    kinds = {}
    for i in children(elements, app):
        kinds.setdefault(elements[i]["name"], []).append(i)
    L.check("the application has two activities, three services, three receivers, one provider and nothing else",
            sorted(kinds) == ["activity", "provider", "receiver", "service"] and len(kinds["activity"]) == 2
            and len(kinds["service"]) == 3 and len(kinds["receiver"]) == 3 and len(kinds["provider"]) == 1,
            {k: len(v) for k, v in kinds.items()})
    activities = {elements[i]["attrs"].get("name"): i for i in kinds.get("activity", [])}
    services = {elements[i]["attrs"].get("name"): i for i in kinds.get("service", [])}
    receivers = {elements[i]["attrs"].get("name"): i for i in kinds.get("receiver", [])}
    providers = {elements[i]["attrs"].get("name"): i for i in kinds.get("provider", [])}
    if (set(activities) == {".Share", ".PairActivity"} and set(services) == {".Send", ".Listener", ".Ring"}
            and set(receivers) == {".Setup", ".Quiet", ".Filming$Stop"} and set(providers) == {".Door"}):
        share = elements[activities[".Share"]]
        L.check("the share entry is .Share and is seen from other apps",
                share["attrs"].get("name") == ".Share" and share["attrs"].get("exported") == "true", share["attrs"])
        filters = children(elements, activities[".Share"], "intent-filter")
        actions = {elements[i]["attrs"].get("name") for f in filters for i in children(elements, f, "action")}
        categories = {elements[i]["attrs"].get("name") for f in filters for i in children(elements, f, "category")}
        data = [elements[i]["attrs"].get("mimeType") for f in filters for i in children(elements, f, "data")]
        L.check("the share entry takes one share and many shares, of any type",
                actions == {"android.intent.action.SEND", "android.intent.action.SEND_MULTIPLE"}
                and categories == {"android.intent.category.DEFAULT"} and data == ["*/*"],
                (actions, categories, data))
        pair = elements[activities[".PairActivity"]]
        pair_filters = children(elements, activities[".PairActivity"], "intent-filter")
        pair_actions = {elements[i]["attrs"].get("name") for f in pair_filters
                        for i in children(elements, f, "action")}
        pair_categories = {elements[i]["attrs"].get("name") for f in pair_filters
                           for i in children(elements, f, "category")}
        pair_schemes = {elements[i]["attrs"].get("scheme") for f in pair_filters
                        for i in children(elements, f, "data")}
        pair_hosts = {elements[i]["attrs"].get("host") for f in pair_filters
                      for i in children(elements, f, "data")}
        L.check("the pairing entry is .PairActivity, seen from other apps, and takes pocketside://pair links",
                pair["attrs"].get("name") == ".PairActivity" and pair["attrs"].get("exported") == "true"
                and pair_actions == {"android.intent.action.VIEW"}
                and pair_categories == {"android.intent.category.DEFAULT", "android.intent.category.BROWSABLE"}
                and pair_schemes == {"pocketside"} and pair_hosts == {"pair"},
                (pair["attrs"], pair_actions, pair_categories, pair_schemes, pair_hosts))
        send = elements[services[".Send"]]
        L.check("the sending service is .Send, not seen from other apps, with the special-use type",
                send["attrs"].get("name") == ".Send" and send["attrs"].get("exported") == "false"
                and int(send["attrs"].get("foregroundServiceType", "0"), 16) == SPECIAL_USE, send["attrs"])
        listener = elements[services[".Listener"]]
        listener_filters = children(elements, services[".Listener"], "intent-filter")
        listener_actions = {elements[i]["attrs"].get("name") for f in listener_filters
                            for i in children(elements, f, "action")}
        L.check("the listener is .Listener, seen by the system only with the notification-listener right, and takes "
                "the notification listener's action",
                listener["attrs"].get("name") == ".Listener" and listener["attrs"].get("exported") == "true"
                and listener["attrs"].get("permission") == LISTENER_PERMISSION
                and listener_actions == {"android.service.notification.NotificationListenerService"},
                (listener["attrs"], listener_actions))
        setup = elements[receivers[".Setup"]]
        L.check("the setup receiver is .Setup, seen from the shell only (DUMP), not from other apps",
                setup["attrs"].get("name") == ".Setup" and setup["attrs"].get("exported") == "true"
                and setup["attrs"].get("permission") == "android.permission.DUMP", setup["attrs"])
        door = elements[providers[".Door"]]
        L.check("the door is .Door, off until apps is on, seen only with DUMP",
                door["attrs"].get("name") == ".Door" and door["attrs"].get("enabled") == "false"
                and door["attrs"].get("exported") == "true"
                and door["attrs"].get("permission") == "android.permission.DUMP"
                and door["attrs"].get("authorities") == PACKAGE + ".door", door["attrs"])
        ring = elements[services[".Ring"]]
        L.check("the ringing service is .Ring, off until ring is on, not seen from other apps, with the special-use type",
                ring["attrs"].get("name") == ".Ring" and ring["attrs"].get("enabled") == "false"
                and ring["attrs"].get("exported") == "false"
                and int(ring["attrs"].get("foregroundServiceType", "0"), 16) == SPECIAL_USE, ring["attrs"])
        for name in (".Quiet", ".Filming$Stop"):
            r = elements[receivers[name]]
            L.check(f"the {name} receiver is off until its option is on, and not seen from other apps",
                    r["attrs"].get("name") == name and r["attrs"].get("enabled") == "false"
                    and r["attrs"].get("exported") == "false", r["attrs"])
        classes = apk_classes(apk)
        missing = []
        for i in children(elements, app):
            if elements[i]["name"] not in ("application", "activity", "service", "receiver", "provider"):
                continue
            n = elements[i]["attrs"].get("name", "")
            full = PACKAGE + n if n.startswith(".") else n
            if "L" + full.replace(".", "/") + ";" not in classes:
                missing.append(n)
        L.check("every component named in the manifest is a class in the APK", not missing, missing)
        stand_ins = ["Door$Offer", "Filming", "Players", "Quiet$Riding", "Ring$Ringing", "Switches"]
        absent = [n for n in stand_ins if "L" + PACKAGE.replace(".", "/") + "/" + n + ";" not in classes]
        L.check("the stand-in classes and hooks are in the APK", not absent, absent)


def main():
    scratch = J.scratch() / "app-manifest"
    zip_path = build_archive(scratch / "out")
    with zipfile.ZipFile(zip_path) as z:
        apk = scratch / "app-unsigned.apk"
        apk.write_bytes(z.read("app-unsigned.apk"))
    L.check("the archive holds the app as an unsigned APK", apk.is_file() and zipfile.is_zipfile(apk))
    manifest_checks(apk)
    app_calls()


if __name__ == "__main__":
    main()
    L.finish()
