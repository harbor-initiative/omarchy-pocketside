# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Checks the curated docs/media tree without network: manifest schema 1, the 24 asset IDs and 16 option
mappings, coverage, every preview file (existence, bytes, SHA-256 and WebP dimensions via the stdlib header
parser), the total byte budget, non-empty alt/caption, embeds and their exact alt/caption text, no extra files
or symlinks, no video/audio/archive/executable outside the allowlist, and a privacy scan (home paths, emails,
IPs outside RFC 5737 documentation ranges, phone numbers outside 555-01xx, no EXIF/XMP/ICC metadata)."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE)]
import _lib as L  # noqa: E402

REPO = HERE.parent
MEDIA = REPO / "docs/media"
MANIFEST = MEDIA / "manifest.json"
SITE_BASE = "https://pocketside.porb.dev/media/v1"
CORE = ["core-bar-panel", "core-alerts", "core-mirror", "core-shortcuts", "core-files-options"]
SETUP = ["setup-onboarding", "setup-lan-qr"]
PRIVACY = ["privacy-lock-card"]
OPTION_NAMES = ["lock", "apps", "camera", "kit", "paper", "music", "quiet", "ring", "dial",
                "battery", "folio", "add", "search", "judge", "calls", "internet"]
EXPECTED_IDS = sorted(CORE + SETUP + PRIVACY + [f"option-{n}" for n in OPTION_NAMES])
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FORBIDDEN_MEDIA = {".mp4", ".webm", ".mov", ".mkv", ".avi", ".gif", ".mp3", ".wav", ".ogg", ".flac",
                   ".aac", ".zip", ".tar", ".gz", ".apk", ".dex", ".jar", ".class", ".so", ".exe",
                   ".dll", ".dylib", ".pyc"}


def webp_info(data):
    """(width, height, chunks) for a RIFF/WEBP file, or None if it is malformed."""
    if len(data) < 16 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunks = []
    dims = None
    off = 12
    while off + 8 <= len(data):
        fourcc = data[off:off + 4]
        size = int.from_bytes(data[off + 4:off + 8], "little")
        payload = data[off + 8:off + 8 + size]
        if len(payload) != size:
            return None
        chunks.append(fourcc)
        if fourcc == b"VP8X":
            if size < 10:
                return None
            w = 1 + int.from_bytes(payload[4:7], "little")
            h = 1 + int.from_bytes(payload[7:10], "little")
            dims = (w, h)
        elif fourcc == b"VP8L":
            if size < 5 or payload[0] != 0x2F:
                return None
            bits = int.from_bytes(payload[1:5], "little")
            dims = ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
        elif fourcc == b"VP8 ":
            if size < 10 or payload[3:6] != b"\x9d\x01\x2a":
                return None
            w = int.from_bytes(payload[6:8], "little") & 0x3FFF
            h = int.from_bytes(payload[8:10], "little") & 0x3FFF
            dims = (w, h)
        off += 8 + size + (size & 1)
    if dims is None:
        return None
    return dims[0], dims[1], chunks


def markdown_images(text):
    """(alt, src) for Markdown images and HTML <img> tags."""
    found = []
    for m in re.finditer(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[^)]*)?\)", text):
        found.append((m.group(1), m.group(2)))
    for m in re.finditer(r"<img\b[^>]*>", text, re.I):
        tag = m.group(0)
        alt = re.search(r'\balt\s*=\s*"([^"]*)"', tag, re.I)
        src = re.search(r'\bsrc\s*=\s*"([^"]*)"', tag, re.I)
        if alt and src:
            found.append((alt.group(1), src.group(1)))
    return found


def expected_embeds(asset_id):
    embeds = {"docs/media/README.md"}
    if asset_id in CORE or asset_id in SETUP or asset_id in PRIVACY:
        embeds.add("README.md")
    if asset_id in SETUP:
        embeds.add("docs/setup.md")
    if asset_id in PRIVACY:
        embeds.add("docs/privacy.md")
        embeds.add("docs/security.md")
    if asset_id.startswith("option-"):
        embeds.add("docs/options.md")
    return sorted(embeds)


def ref_for(embed, preview_path):
    if embed == "README.md":
        return "docs/media/" + preview_path
    if embed.startswith("docs/media/"):
        return preview_path
    return "media/" + preview_path


def scan_private(text):
    """Privacy problems found in text: home paths, emails, non-documentation IPv4, non-555-01xx phones."""
    problems = []
    for pat, label in ((r"/home/[A-Za-z0-9._-]+", "home path"),
                       (r"/Users/[A-Za-z0-9._-]+", "home path"),
                       (r"[A-Za-z]:\\\\Users\\\\", "home path")):
        if re.search(pat, text):
            problems.append(label)
    if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text):
        problems.append("email")
    doc_nets = ((192, 0, 2), (198, 51, 100), (203, 0, 113))
    for m in re.finditer(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", text):
        octets = [int(x) for x in m.group(0).split(".")]
        if any(x > 255 for x in octets):
            problems.append(f"bad IP {m.group(0)}")
            continue
        if not any(tuple(octets[:3]) == net for net in doc_nets):
            problems.append(f"non-documentation IP {m.group(0)}")
    for m in re.finditer(r"(?<![\w-])\+?\d{1,3}[ .-]?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?![\w-])", text):
        num = re.sub(r"[^\d]", "", m.group(0))
        if not (num.startswith("55501") or "55501" in num):
            problems.append(f"phone {m.group(0)}")
    return sorted(set(problems))


if not MANIFEST.is_file():
    L.check("docs/media/manifest.json exists", False)
    L.finish()

try:
    raw_manifest = MANIFEST.read_text(encoding="utf-8")
    manifest = json.loads(raw_manifest)
except (OSError, ValueError) as exc:
    L.check("docs/media/manifest.json parses", False, str(exc))
    L.finish()

L.check("manifest parses as schema-1 JSON", isinstance(manifest, dict) and manifest.get("schema") == 1)
L.check("manifest top-level fields", manifest.get("license") == "LicenseRef-MITNC-1.1"
        and manifest.get("site_base") == SITE_BASE and bool(DATE_RE.match(str(manifest.get("updated", ""))))
        and isinstance(manifest.get("budgets"), dict) and isinstance(manifest.get("coverage"), dict))
budgets = manifest.get("budgets") or {}
asset_list = manifest.get("assets") or []
L.check("manifest has a budget object with total <= 4 MiB",
        isinstance(budgets.get("media_total_bytes_max"), int)
        and 0 < budgets["media_total_bytes_max"] <= 4194304
        and isinstance(budgets.get("still_bytes_max"), int) and budgets["still_bytes_max"] > 0
        and isinstance(budgets.get("video_bytes_max"), int) and budgets["video_bytes_max"] > 0)
L.check("manifest has exactly 24 assets", isinstance(asset_list, list) and len(asset_list) == 24
        and all(isinstance(a, dict) for a in asset_list))

ids = [a.get("id") for a in asset_list if isinstance(a, dict)]
L.check("asset IDs are unique, sorted and the expected 24", ids == EXPECTED_IDS and len(set(ids)) == 24)
L.check("all asset IDs are kebab-case with a known prefix",
        all(isinstance(i, str) and ID_RE.match(i)
            and i.startswith(("core-", "setup-", "privacy-", "option-")) for i in ids))

coverage = manifest.get("coverage") or {}
covered_options = coverage.get("options") if isinstance(coverage, dict) else None
coverage_ok = (isinstance(coverage, dict)
               and coverage.get("core") == CORE and coverage.get("setup") == SETUP
               and coverage.get("privacy") == PRIVACY
               and isinstance(covered_options, dict)
               and sorted(covered_options) == sorted(OPTION_NAMES)
               and all(covered_options[n] == f"option-{n}" for n in OPTION_NAMES))
covered_ids = set(CORE + SETUP + PRIVACY + [f"option-{n}" for n in OPTION_NAMES])
L.check("coverage maps all 24 assets and all 16 options", coverage_ok and covered_ids == set(EXPECTED_IDS))

by_id = {a.get("id"): a for a in asset_list if isinstance(a, dict)}
preview_problems = []
preview_bytes = 0
expected_files = {"README.md", "manifest.json"}
media_chunks = []

for aid in EXPECTED_IDS:
    a = by_id.get(aid)
    if not isinstance(a, dict):
        preview_problems.append(f"{aid}: missing asset")
        continue
    required = {"id", "area", "title", "preview", "still", "video", "poster", "alt", "caption",
                "embeds", "demo_data", "captured"}
    if not required <= set(a):
        preview_problems.append(f"{aid}: missing fields {sorted(required - set(a))}")
        continue
    if a.get("demo_data") != "made-up" or not DATE_RE.match(str(a.get("captured", ""))):
        preview_problems.append(f"{aid}: demo_data/captured")
    if not (isinstance(a.get("alt"), str) and a["alt"].strip() and isinstance(a.get("caption"), str)
            and a["caption"].strip() and isinstance(a.get("title"), str) and a["title"].strip()):
        preview_problems.append(f"{aid}: empty title/alt/caption")
    if a.get("alt", "").lower().startswith(("image of", "screenshot of")):
        preview_problems.append(f"{aid}: alt starts with image/screenshot of")
    if a.get("still") is not None:
        preview_problems.append(f"{aid}: still must be null for still-only set")
    p = a.get("preview") if isinstance(a.get("preview"), dict) else {}
    expected_rel = (f"previews/options/option-{aid[7:]}.webp" if aid.startswith("option-")
                    else f"previews/{aid}.webp")
    if p.get("path") != expected_rel or p.get("format") != "webp":
        preview_problems.append(f"{aid}: preview path/format")
        continue
    if ".." in expected_rel or expected_rel.startswith("/"):
        preview_problems.append(f"{aid}: preview path traversal")
    path = MEDIA / expected_rel
    expected_files.add(expected_rel)
    if not path.is_file() or path.is_symlink():
        preview_problems.append(f"{aid}: missing preview {expected_rel}")
        continue
    data = path.read_bytes()
    if p.get("bytes") != len(data):
        preview_problems.append(f"{aid}: bytes mismatch {p.get('bytes')} != {len(data)}")
    if not HEX64.match(str(p.get("sha256", ""))) or hashlib.sha256(data).hexdigest() != p.get("sha256"):
        preview_problems.append(f"{aid}: sha256 mismatch")
    info = webp_info(data)
    if info is None:
        preview_problems.append(f"{aid}: malformed WebP")
    else:
        w, h, chunks = info
        media_chunks.extend((aid, c) for c in chunks)
        if (w, h) != (p.get("width"), p.get("height")):
            preview_problems.append(f"{aid}: dims {w}x{h} != {p.get('width')}x{p.get('height')}")
        if any(c in {b"EXIF", b"XMP ", b"ICCP"} for c in chunks):
            preview_problems.append(f"{aid}: metadata chunk present")
    if len(data) > budgets.get("still_bytes_max", 0):
        preview_problems.append(f"{aid}: preview over still hard cap")
    preview_bytes += len(data)

    v = a.get("video")
    if not isinstance(v, dict):
        preview_problems.append(f"{aid}: video missing")
    else:
        if v.get("url") != f"{SITE_BASE}/videos/{aid}.mp4" or not v["url"].endswith(".mp4") \
                or any(x in v["url"] for x in ("?", "#")):
            preview_problems.append(f"{aid}: video URL")
        if v.get("mirror_url") is not None and not isinstance(v.get("mirror_url"), str):
            preview_problems.append(f"{aid}: mirror_url")
        if not (isinstance(v.get("bytes"), int) and 0 < v["bytes"] <= budgets.get("video_bytes_max", 0)
                and isinstance(v.get("duration_s"), (int, float)) and 0 < v["duration_s"] <= 45
                and isinstance(v.get("width"), int) and isinstance(v.get("height"), int)
                and HEX64.match(str(v.get("sha256", ""))) and bool(v.get("codec"))):
            preview_problems.append(f"{aid}: video fields")
    po = a.get("poster")
    if not (isinstance(po, dict)
            and po.get("url") == f"{SITE_BASE}/posters/{aid}.webp"
            and isinstance(po.get("bytes"), int) and po["bytes"] > 0
            and HEX64.match(str(po.get("sha256", "")))):
        preview_problems.append(f"{aid}: poster fields")

    embeds = a.get("embeds")
    if not isinstance(embeds, list) or not all(isinstance(x, str) for x in embeds):
        preview_problems.append(f"{aid}: embeds not a list")
        continue
    if sorted(embeds) != expected_embeds(aid):
        preview_problems.append(f"{aid}: embeds {sorted(embeds)} != {expected_embeds(aid)}")
    seen = set()
    for embed in embeds:
        if embed in seen or ".." in embed or embed.startswith("/"):
            preview_problems.append(f"{aid}: bad embed entry {embed}")
            continue
        seen.add(embed)
        doc = REPO / embed
        if not doc.is_file():
            preview_problems.append(f"{aid}: embed file missing {embed}")
            continue
        text = doc.read_text(encoding="utf-8")
        ref = ref_for(embed, p["path"])
        if ref not in text:
            preview_problems.append(f"{aid}: {embed} does not reference {ref}")
            continue
        imgs = [(alt, src) for alt, src in markdown_images(text)
                if src == ref or src.endswith("/" + p["path"]) or src.endswith(p["path"])]
        if not imgs or not all(alt == a["alt"] for alt, _ in imgs):
            preview_problems.append(f"{aid}: {embed} alt does not match manifest alt")
        if a["caption"] not in text:
            preview_problems.append(f"{aid}: {embed} caption does not match manifest caption")

L.check("all 24 preview assets are complete and match the manifest", not preview_problems,
        "; ".join(preview_problems[:8]))
L.check("previews have no EXIF/XMP/ICC metadata chunks",
        not any(c in {b"EXIF", b"XMP ", b"ICCP"} for _, c in media_chunks))
L.check("preview total fits the 4 MiB budget",
        0 < preview_bytes <= budgets.get("media_total_bytes_max", 0) <= 4194304,
        f"{preview_bytes} bytes")

gallery = MEDIA / "README.md"
gallery_text = gallery.read_text(encoding="utf-8") if gallery.is_file() else ""
gallery_problems = []
if not gallery_text:
    gallery_problems.append("missing README.md")
for aid in EXPECTED_IDS:
    a = by_id.get(aid) or {}
    v = a.get("video") or {}
    if v.get("url") and v["url"] not in gallery_text:
        gallery_problems.append(f"{aid}: video URL not in gallery")
    if a.get("alt") and a["alt"] not in gallery_text:
        gallery_problems.append(f"{aid}: alt not in gallery")
    if a.get("caption") and a["caption"] not in gallery_text:
        gallery_problems.append(f"{aid}: caption not in gallery")
for needle in ("manifest.json", "Made-up data", "metadata stripped", "phone-screen demo", "1920",
               "tests/run docs_media_manifest", "Privacy checklist", "Coverage checklist"):
    if needle.lower() not in gallery_text.lower():
        gallery_problems.append(f"gallery missing {needle!r}")
L.check("docs/media/README.md covers all 24 assets and required guidance", not gallery_problems,
        "; ".join(gallery_problems[:8]))

# Exact file set, no symlinks, no unexpected files under docs/media.
actual_files = set()
extra_or_symlink = []
for root, dirs, files in os.walk(MEDIA):
    rootp = Path(root)
    for d in dirs:
        dp = rootp / d
        if dp.is_symlink():
            extra_or_symlink.append(f"symlink {dp.relative_to(MEDIA)}")
    for f in files:
        fp = rootp / f
        rel = fp.relative_to(MEDIA).as_posix()
        if fp.is_symlink():
            extra_or_symlink.append(f"symlink {rel}")
        actual_files.add(rel)
L.check("docs/media has only README.md, manifest.json and listed previews",
        actual_files == expected_files and not extra_or_symlink,
        f"extra={sorted(actual_files - expected_files)} missing={sorted(expected_files - actual_files)} "
        f"links={extra_or_symlink}")

# No video/audio/archive/executable binaries anywhere outside the allowlist.
bad_binaries = []
for root, dirs, files in os.walk(REPO):
    dirs[:] = [d for d in dirs if d not in {".git", "__pycache__"}]
    for f in files:
        fp = Path(root) / f
        rel = fp.relative_to(REPO).as_posix()
        if fp.suffix.lower() in FORBIDDEN_MEDIA and not rel.startswith("docs/media/previews/"):
            bad_binaries.append(rel)
L.check("no video/audio/archive/executable binaries outside the preview allowlist",
        not bad_binaries, "; ".join(bad_binaries[:8]))

# Privacy scan over manifest and gallery text (and its embedded captions/alts).
problems = scan_private(raw_manifest + "\n" + gallery_text)
L.check("privacy scan passes for manifest and gallery", not problems, "; ".join(problems[:8]))

L.finish()
