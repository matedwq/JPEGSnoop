#!/usr/bin/env python3
"""Package complete retained frames for the nine sixth-run x64 RGB differences.

The producer remains failed. The whole source ZIP is streamed and verified;
only exact selected bytes and provenance metadata enter the small handoff ZIP.
No product, producer module or qualification replay is executed.
"""
import argparse
import base64
import binascii
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import signal
import stat
import struct
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "matedwq/JPEGSnoop"
SOURCE = "0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda"
SOURCE_TREE = "6fea73e6283cb9074a65166f165d3b9d4ae674a7"
SOURCE_FILES = 880
READER_PARENT = "0cff286dbaebe8ad2e0fcec981e4a6215ccb9144"
READER_PARENT_TREE = "495641be2cfe0b53d163d8271c9840d0b37eb94b"
RUN = 49965373458
PRODUCER_BRANCH = "P7_Final_Candidate"
BRANCH = "P7_Sixth_X64_Evidence"
READER_FILES = (".github/workflows/sixth-x64-evidence.yml",
             "tests/P7SixthX64Evidence.py")
PIN = {
    "job": 154018171033,
    "job_name": "ordinary_ui (windows-2025-vs2026, x64, amd64, x64)",
    "artifact": 17079667088, "artifact_name": "final-ui-x64",
    "zip_bytes": 562514092,
    "zip_sha256": "cab83a034f91fb71f1bcfa278e324d64e403cc58e52ffc8c39f9dee8da274c90",
}
MAGIC, FLAGS = b"P7DSK001", 0x10000003
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_sixth_x64_evidence"
ZIP_LIMIT, ENTRY_LIMIT = 640 * 1024**2, 12000
EXPANDED_LIMIT, MEMBER_LIMIT = 24 * 1024**3, 128 * 1024**2
API_LIMIT, JSON_LIMIT = 4 * 1024**2, 16 * 1024**2
PRINT_LIMIT, TEXT_BUDGET = 4 * 1024**2, 2 * 1024**2
COMPARISON = {"bytes": 8301, "sha256": "d2063c24331a0d2c7e36dc1216b2e67e033f8cc8acaaf50aa3db64d226a0dddc"}
FULL_INVENTORY = {"bytes": 1673039, "sha256": "5a3dc64b91cb33f49bc7194874d7d82d55f06037698080e55a349500b6f85d27"}
ORIGINAL_MEMBERS, ORIGINAL_EXPANDED = 4335, 6984751897
MODES = ("batch-complete", "batch-drop-complete", "batch-stop", "file-drop")
ROLES = ("original", "native")
PILLOW_VERSION = "11.3.0"
SELECTED_LIMIT, PACKAGE_LIMIT = 256 * 1024**2, 24 * 1024**2
REPORTS = {
    "original/batch-complete/report.json": {
        "bytes": 1907225,
        "sha256": "3da8675c66a4bae47b03e0d4429769ff2fce926426e5fef297d5d81036f8c6f8"
    },
    "native/batch-complete/report.json": {
        "bytes": 1903658,
        "sha256": "5e56656539a67360b57f8f778c473a4b7c8ebe677382160e6a27c92e971c2c41"
    },
    "original/batch-stop/report.json": {
        "bytes": 2365018,
        "sha256": "675ac82e43ed936b2e9451b2f8db9addd1c086ef48a58c31d40de71e37fb47d0"
    },
    "native/batch-stop/report.json": {
        "bytes": 2365676,
        "sha256": "8261ce201443ba7251803a272adc9faafcaddab2ebffbcbb3cc290e5d1c1fa26"
    },
    "original/file-drop/report.json": {
        "bytes": 3276661,
        "sha256": "dab88a47f89d5a0f2e701697895a404d62636b261c12d9ae15ab8760f43046c7"
    },
    "native/file-drop/report.json": {
        "bytes": 3270054,
        "sha256": "afa5e2c5a37d0c65e1cb766dbe0153112d4d019152ee9c9230387c29671695eb"
    },
    "original/batch-drop-complete/report.json": {
        "bytes": 4622999,
        "sha256": "4f0b335b5abd1b1c76dc0da324a74afa892be6897016c8ff3fca627f94f3ef4c"
    },
    "native/batch-drop-complete/report.json": {
        "bytes": 4615914,
        "sha256": "92459f1cc7010775efa1d81533574605aa8676d47fc291f98fb33c6ad0e62c4d"
    }
}
EMITTED = 0
READ_MEMBERS = {}

def require(condition, description):
    if not condition:
        raise AssertionError(description)

def digest(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")

def emit(kind, **value):
    global EMITTED
    raw = json.dumps({"kind": kind, **value}, ensure_ascii=True, separators=(",", ":"))
    EMITTED += len(raw.encode("ascii")) + 1
    require(EMITTED <= PRINT_LIMIT, "bounded readable log exceeded")
    print(raw, flush=True)

def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result

def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)

def safe_name(name, directory=False):
    require(isinstance(name, str) and name and "\0" not in name and "\\" not in name, "unsafe member name")
    require(len(name) <= 1024 and not any(ord(c) < 32 for c in name), "unbounded/control member name")
    value = name[:-1] if directory and name.endswith("/") else name
    posix, windows = PurePosixPath(value), PureWindowsPath(value)
    require(not posix.is_absolute() and not windows.drive and not windows.root, "absolute/drive member")
    require(str(posix) == value and all(p not in ("", ".", "..") for p in value.split("/")), "noncanonical member")
    require(":" not in value, "member alternate stream")
    return value

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


OPENER = urllib.request.build_opener(NoRedirect())

def request_api(route):
    require(route.startswith("/repos/" + REPO + "/"), "API route outside pinned repository")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "Authorization": "Bearer " + os.environ["GH_TOKEN"]}
    return urllib.request.Request("https://api.github.com" + route, headers=headers)

def api(route):
    with OPENER.open(request_api(route), timeout=30) as response:
        require(response.status == 200, "unexpected JSON API status")
        raw = response.read(API_LIMIT + 1)
    require(len(raw) <= API_LIMIT, "API payload cap")
    return parse(raw)

def download(arch, pin):
    route = "/repos/" + REPO + "/actions/artifacts/" + str(pin["artifact"]) + "/zip"
    try:
        response = OPENER.open(request_api(route), timeout=30)
    except urllib.error.HTTPError as error:
        require(error.code == 302, "artifact API must return one authenticated redirect")
        location = error.headers.get("Location", "")
        error.close()
    else:
        response.close()
        raise AssertionError("artifact archive endpoint did not return its expected redirect")
    target = urllib.parse.urlsplit(location)
    require(target.scheme == "https" and target.hostname and not target.username and not target.password,
            "artifact redirect must be HTTPS without credentials")
    require(not target.fragment and target.port in (None, 443), "unexpected archive redirect authority")
    # The API token is sent only to api.github.com, never to its signed redirect.
    request = urllib.request.Request(location, headers={"Accept": "application/octet-stream"})
    count = 0
    checksum = hashlib.sha256()
    with OPENER.open(request, timeout=30) as response, (OUT / arch / "original-artifact.zip").open("xb") as output:
        require(response.status == 200, "archive download status")
        length = response.headers.get("Content-Length")
        if length is not None:
            require(int(length) == pin["zip_bytes"], "archive HTTP size differs")
        while True:
            chunk = response.read(1024**2)
            if not chunk:
                break
            count += len(chunk)
            require(count <= pin["zip_bytes"] <= ZIP_LIMIT, "archive download exceeds pinned size")
            output.write(chunk)
            checksum.update(chunk)
    require(count == pin["zip_bytes"] and checksum.hexdigest() == pin["zip_sha256"], "archive bytes/SHA256 differ")
    return {"bytes": count, "sha256": checksum.hexdigest()}

def packet(kind, arch, value):
    raw = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
    count = max(1, (len(raw) + 5999) // 6000)
    emit("json_packet", packet_kind=kind, architecture=arch, identity=digest(raw.encode("ascii")),
         chunks=count, reconstruction="concatenate json_utf8 in chunk order, ASCII encode, check SHA, parse JSON")
    for index in range(count):
        emit("json_packet_chunk", packet_kind=kind, architecture=arch, chunk=index,
             json_utf8=raw[index * 6000:(index + 1) * 6000])

def verify_source():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("GITHUB_REF_NAME") == BRANCH
            and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "reader repository/attempt/branch/event")
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + os.environ["GITHUB_SHA"])
    require([row["sha"] for row in commit["parents"]] == [READER_PARENT],
            "selected reader must be a direct child of the pinned first reader")
    parent = api(base + "/git/commits/" + READER_PARENT)
    require(parent["sha"] == READER_PARENT and parent["tree"]["sha"] == READER_PARENT_TREE
            and [row["sha"] for row in parent["parents"]] == [SOURCE],
            "reader-parent and original-producer identities stay separate")
    comparison = api(base + "/compare/" + READER_PARENT + "..." + os.environ["GITHUB_SHA"])
    require(comparison["total_commits"] == 1 and comparison["status"] == "ahead",
            "reader commit count")
    require({row["filename"]: row["status"] for row in comparison["files"]}
            == {name: "modified" for name in READER_FILES},
            "only the two existing reader support files may be modified")
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(tree["sha"] == SOURCE_TREE and tree["truncated"] is False,
            "complete exact producer source tree")
    require(all(row["type"] == "tree" and row["mode"] == "040000"
                or row["type"] == "blob" and row["mode"] in ("100644", "100755")
                for row in tree["tree"]), "regular producer tree")
    rows = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(rows) == SOURCE_FILES and len({row["path"] for row in rows}) == SOURCE_FILES,
            "producer source count")
    sources = {}
    for row in rows:
        name = safe_name(row["path"])
        path = ROOT / name
        require(name not in READER_FILES and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "source path binding")
        raw = path.read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
                == row["sha"], "checked-out producer blob differs: " + name)
        sources[name] = digest(raw)
    save("producer-source-before.json", sources)
    emit("source_verified", source=SOURCE, source_tree=SOURCE_TREE,
         files=len(sources), reader_parent=READER_PARENT, support_modifications=list(READER_FILES),
         product_execution=False, gate_replay=False)
    return sources


def verify_api():
    base = "/repos/" + REPO
    run = api(base + "/actions/runs/" + str(RUN))
    job = api(base + "/actions/jobs/" + str(PIN["job"]))
    artifact = api(base + "/actions/artifacts/" + str(PIN["artifact"]))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_branch"] == PRODUCER_BRANCH and run["event"] == "push"
            and run["path"] == ".github/workflows/final-native-candidate.yml"
            and run["workflow_id"] == 456216375
            and run["head_commit"]["tree_id"] == SOURCE_TREE
            and run["repository"]["id"] == 1445577784, "exact producer run/source/workflow")
    # Other independent jobs may still be running. Only this completed failed job
    # supplies the archive; the whole-run status is retained literally, not promoted.
    require(job["id"] == PIN["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == PIN["job_name"]
            and job["status"] == "completed" and job["conclusion"] == "failure",
            "exact completed failed x64 UI job")
    require(artifact["id"] == PIN["artifact"] and artifact["name"] == PIN["artifact_name"]
            and artifact["size_in_bytes"] == PIN["zip_bytes"]
            and artifact["digest"] == "sha256:" + PIN["zip_sha256"]
            and artifact["expired"] is False, "archive API size/SHA/name binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
        "head_repository_id": 1445577784, "head_branch": PRODUCER_BRANCH, "head_sha": SOURCE},
        "archive producer binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base
            + "/actions/artifacts/" + str(PIN["artifact"]) + "/zip", "archive API route")
    require(job["started_at"] <= artifact["created_at"] <= artifact["updated_at"]
            <= job["completed_at"], "archive lifetime lies within completed job")
    save("x64/api-binding.json", {"run": run, "job": job, "artifact": artifact})
    emit("pinned_artifact", architecture="x64", job=PIN["job"],
         artifact=PIN["artifact"], bytes=PIN["zip_bytes"], sha256=PIN["zip_sha256"],
         source=SOURCE, attempt=1, producer_job_conclusion=job["conclusion"],
         whole_run_status=run["status"], whole_run_conclusion=run["conclusion"])
    return job


def inspect_zip(archive):
    entries = archive.infolist()
    require(0 < len(entries) <= ENTRY_LIMIT, "complete ZIP entry-count budget")
    names, folded, inventory = set(), set(), {}
    total = 0
    for row in entries:
        require(row.orig_filename == row.filename, "ZIP name truncated or normalized")
        name = safe_name(row.filename, row.is_dir())
        require(name not in names and name.casefold() not in folded, "duplicate/ambiguous ZIP path")
        names.add(name); folded.add(name.casefold())
        mode = stat.S_IFMT(row.external_attr >> 16)
        require(mode in (0, stat.S_IFREG, stat.S_IFDIR), "ZIP special file/symlink")
        require(not (row.flag_bits & 1) and row.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                "encrypted/unsupported ZIP member")
        require(not row.is_dir() or row.file_size == 0, "directory with payload")
        require(0 <= row.header_offset < PIN["zip_bytes"] and 0 <= row.compress_size <= PIN["zip_bytes"]
                and 0 <= row.file_size <= MEMBER_LIMIT, "central entry/per-file producer bounds")
        total += row.file_size
        require(total <= EXPANDED_LIMIT, "original producer complete expanded bound")
        inventory[row.filename] = {"bytes": row.file_size, "compressed_bytes": row.compress_size,
            "crc32": f"{row.CRC:08x}", "directory": row.is_dir(),
            "compression": row.compress_type, "header_offset": row.header_offset, "crc_checked": False}
    save("x64/central-inventory.json", inventory)
    emit("central_directory", entries=len(entries), expanded_bytes=total,
         producer_expanded_cap=EXPANDED_LIMIT, decompression_not_yet_complete=True)
    # Stream EVERY file, including unselected raw frames and PE images; no extraction.
    for name, row in inventory.items():
        checksum, crc, count, prefix = hashlib.sha256(), 0, 0, b""
        with archive.open(name) as stream:
            for chunk in iter(lambda: stream.read(1024**2), b""):
                count += len(chunk)
                require(count <= row["bytes"], "full-member streaming bound")
                checksum.update(chunk); crc = binascii.crc32(chunk, crc)
                if len(prefix) < 20: prefix += chunk[:20 - len(prefix)]
        require(count == row["bytes"] and f"{crc & 0xffffffff:08x}" == row["crc32"],
                "whole ZIP member size/CRC differs: " + name)
        row.update(sha256=checksum.hexdigest(), crc_checked=True)
        if re.search(r"/records/p7-desktop-\d{6}\.bin$", name):
            require(len(prefix) == 20 and prefix[:8] == MAGIC, "actual P7 raw header")
            width, height, flags = struct.unpack_from("<III", prefix, 8)
            require(0 < width <= 8192 and 0 < height <= 8192 and flags == FLAGS
                    and count == 20 + width * height * 3, "whole P7 RGB payload length/flags")
            row["p7_surface"] = {"width": width, "height": height, "flags": flags}
    save("x64/full-stream-inventory.json", inventory)
    emit("all_member_integrity", entries=len(entries), expanded_bytes=total,
         all_member_crc_and_sha256_checked=True, full_extract=False)
    return inventory

def member_identity(inventory, name):
    require(name in inventory and not inventory[name]["directory"], "required member missing: " + name)
    return {key: inventory[name][key] for key in ("bytes", "sha256")}

def read_member(archive, inventory, name, cap=JSON_LIMIT, retain=False):
    safe_name(name)
    identity = member_identity(inventory, name)
    require(identity["bytes"] <= cap, "selected member cap: " + name)
    raw = archive.read(name)
    require(digest(raw) == identity, "selected bytes differ from full stream: " + name)
    READ_MEMBERS[name] = identity
    if retain:
        target = OUT / "selected-evidence/retained" / name
        require(target.resolve().is_relative_to(OUT / "selected-evidence/retained"), "selected path escaped")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists(): require(target.read_bytes() == raw, "retained member changed")
        else:
            with target.open("xb") as stream: stream.write(raw)
    return raw

def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                         "ctypes.dlopen", "winreg.")):
        raise AssertionError("process/Windows execution is outside this read-only inspector: " + event)

def emit_literal_text(name, raw):
    raw.decode("utf-8-sig", errors="strict")
    encoded = base64.b64encode(raw).decode("ascii")
    count = max(1, (len(encoded) + 5999) // 6000)
    emit("literal_text", architecture="x64", member=name,
         identity=digest(raw), chunks=count, encoding="base64 of complete original bytes",
         transformations=0)
    for index in range(count):
        emit("literal_text_chunk", architecture="x64", member=name, chunk=index,
             base64=encoded[index * 6000:(index + 1) * 6000])


def decode_raw(raw):
    require(len(raw) >= 20 and raw[:8] == MAGIC, "selected P7 full-frame magic")
    width, height, flags = struct.unpack_from("<III", raw, 8)
    require(0 < width <= 8192 and 0 < height <= 8192 and flags == FLAGS,
            "selected full-frame dimensions/flags")
    require(len(raw) == 20 + width * height * 3, "selected complete RGB length")
    return width, height


def select_targets(comparison):
    require(comparison["schema"] == "jpeg-snoop-p7-ordinary-desktop-ui-v1"
            and comparison["scope"] == "EXACT_ORDINARY_PRODUCT_WITH_EXTERNAL_FULL_DESKTOP_CAPTURE"
            and comparison["arch"] == "x64" and comparison["actual_dpi"] == 96
            and comparison["status"] == "FAIL", "exact retained failed comparison schema")
    rows = comparison["differences"]
    require(type(rows) is list and len(rows) == 9, "all nine difference records")
    keys = []
    for row in rows:
        require(set(row) == {"mode", "state", "property", "original", "native"}
                and row["property"] == "complete-RGB", "all selected differences are complete RGB")
        require(row["mode"] in MODES and re.fullmatch(r"[a-z0-9-]+", row["state"]),
                "bounded mode/state target")
        keys.append((row["mode"], row["state"]))
        for role in ROLES:
            value = row[role]
            require(set(value) == {"bytes", "sha256"} and type(value["bytes"]) is int
                    and value["bytes"] == 2359316
                    and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]),
                    "pinned comparison full-frame identity")
    require(len(set(keys)) == 9 and {mode for mode, _ in keys} == set(MODES),
            "nine distinct states across exactly four modes")
    return rows


def verify_png(raw, rgb, size):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as image:
        require(image.format == "PNG" and image.mode == "RGB"
                and image.size == size and image.n_frames == 1, "literal complete PNG format/size")
        image.verify()
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        require(image.mode == "RGB" and image.size == size and image.tobytes() == rgb,
                "whole PNG RGB equals the complete retained raw frame")


def extract_selected(archive, inventory):
    import PIL
    require(PIL.__version__ == PILLOW_VERSION, "exact read-only PNG decoder version")
    comparison_raw = read_member(archive, inventory, "comparison.json", retain=True)
    require(digest(comparison_raw) == COMPARISON, "literal complete comparison identity")
    comparison = parse(comparison_raw)
    targets = select_targets(comparison)
    reports = {}
    for mode in MODES:
        for role in ROLES:
            name = f"{role}/{mode}/report.json"
            raw = read_member(archive, inventory, name, retain=True)
            require(digest(raw) == REPORTS[name], "exact complete underlying report identity: " + name)
            report = parse(raw)
            require(report["schema"] == comparison["schema"] and report["scope"] == comparison["scope"]
                    and report["mode"] == mode and report["status"] == "OBSERVED"
                    and type(report["exit_code"]) is int and report["exit_code"] == 0
                    and report["actual_dpi_required"] == 96 and report["profile_restored"] is True
                    and report["default_directory_restored"] is True,
                    "retained report identity/status binding: " + name)
            reports[(role, mode)] = report
    records, raw_names, png_names = [], set(), set()
    for pair_index, difference in enumerate(targets):
        mode, state_name = difference["mode"], difference["state"]
        pair = {"index": pair_index, "mode": mode, "state": state_name,
                "property": difference["property"], "roles": {}}
        for role in ROLES:
            report_name = f"{role}/{mode}/report.json"
            record = reports[(role, mode)]["states"][state_name]
            require(type(record["samples"]) is list and len(record["samples"]) == 3,
                    "complete selected triple")
            samples, first_raw, size = [], None, None
            for sample in record["samples"]:
                relative = safe_name(sample["file"])
                require(re.fullmatch(r"records/p7-desktop-[0-9]{6}\.bin", relative),
                        "actual retained frame reference")
                name = f"{role}/{mode}/{relative}"
                require(name not in raw_names, "one distinct retained filename per sample")
                raw_names.add(name)
                raw = read_member(archive, inventory, name, retain=True)
                current_size = decode_raw(raw)
                require(digest(raw) == sample["raw"] == difference[role],
                        "raw/report/comparison complete-byte identity")
                require(sample["before"] == sample["after"] == record["state"],
                        "complete selected controls stayed equal within sample")
                if first_raw is None:
                    first_raw, size = raw, current_size
                else:
                    require(raw == first_raw and current_size == size, "all three complete frames are literal equal")
                samples.append({"member": name, **digest(raw)})
            png_name = f"{role}/{mode}/{state_name}.png"
            safe_name(png_name)
            require(png_name not in png_names, "one original PNG per selected state/role")
            png_names.add(png_name)
            png = read_member(archive, inventory, png_name, retain=True)
            verify_png(png, first_raw[20:], size)
            pair["roles"][role] = {"report": {"member": report_name, **REPORTS[report_name]},
                "record_pointer": ["states", state_name], "png": {"member": png_name, **digest(png)},
                "samples": samples, "size": list(size), "whole_PNG_equals_raw_RGB": True,
                "three_complete_raw_frames_equal": True, "complete_sample_controls_equal": True}
        records.append(pair)
        emit("selected_pair", index=pair_index, mode=mode, state=state_name,
             original_png=pair["roles"]["original"]["png"], native_png=pair["roles"]["native"]["png"],
             raw_triples_verified=True, original_failure_reclassified=False)
    require(len(records) == 9 and len(raw_names) == 54 and len(png_names) == 18
            and len(reports) == 8, "exact selected evidence counts")
    expected = {"comparison.json", *REPORTS, *raw_names, *png_names}
    require(set(READ_MEMBERS) == expected and len(expected) == 81, "only requested retained payload files")
    total = sum(READ_MEMBERS[name]["bytes"] for name in expected)
    require(total <= SELECTED_LIMIT, "selected complete-byte payload bound")
    manifest = {"schema": "jpegsnoop-sixth-x64-selected-evidence-v1",
        "status": "EXACT_RETAINED_FRAMES_EXTRACTED", "release_ready": False,
        "producer": {"source": SOURCE, "tree": SOURCE_TREE, "run": RUN, "attempt": 1,
                     "job": PIN["job"], "artifact": PIN["artifact"],
                     "archive": {"bytes": PIN["zip_bytes"], "sha256": PIN["zip_sha256"]},
                     "job_conclusion": "failure"},
        "reader": {"source": os.environ["GITHUB_SHA"], "parent": READER_PARENT,
                   "run": os.environ["GITHUB_RUN_ID"], "attempt": 1, "Pillow": PIL.__version__},
        "comparison": {"member": "comparison.json", **COMPARISON}, "pairs": records,
        "counts": {"differences": 9, "roles_per_difference": 2, "whole_PNG_files": 18,
                   "whole_raw_frames": 54, "complete_reports": 8, "retained_payload_files": 81},
        "selected_payload_bytes": total, "files": dict(sorted(READ_MEMBERS.items())),
        "image_transformations": 0, "cropping": False, "image_reencoding": False,
        "product_executions": 0, "gate_replays": 0, "original_failure_reclassified": False,
        "selection_rule": "Every actual comparison difference, both roles, original PNG and all three actual report-referenced raw files; complete eight reports."}
    save("selected-evidence/evidence-manifest.json", manifest)
    return manifest


def source_after(sources):
    after = {}
    for name, expected in sources.items():
        path = ROOT / name
        require(path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "producer source path changed")
        after[name] = digest(path.read_bytes())
        require(after[name] == expected, "producer source mutated: " + name)
    save("producer-source-after.json", after)


def inspect():
    sources = verify_source()
    try:
        (OUT / "x64").mkdir()
        job = verify_api()
        archive_identity = download("x64", PIN)
        with zipfile.ZipFile(OUT / "x64/original-artifact.zip") as archive:
            inventory = inspect_zip(archive)
            require(len(inventory) == ORIGINAL_MEMBERS
                    and sum(row["bytes"] for row in inventory.values()) == ORIGINAL_EXPANDED,
                    "exact retained full inventory counts")
            require(digest((OUT / "x64/full-stream-inventory.json").read_bytes()) == FULL_INVENTORY,
                    "full streaming inventory matches the independently retained first-reader identity")
            manifest = extract_selected(archive, inventory)
        result = {"status": "READ_ONLY_SELECTED_X64_EVIDENCE_EXTRACTED", "release_ready": False,
            "producer_run": RUN, "producer_job": PIN["job"], "producer_job_conclusion": job["conclusion"],
            "source": SOURCE, "reader_parent": READER_PARENT, "source_tree": SOURCE_TREE,
            "archive": archive_identity, "member_count": len(inventory),
            "complete_archive_crc_and_sha_verified": True, "selected_counts": manifest["counts"],
            "product_executions": 0, "gate_replays": 0, "original_failure_reclassified": False}
        save("inspection.json", result)
        emit("inspection", **result)
    finally:
        source_after(sources)


def package_output():
    selected = OUT / "selected-evidence"
    selected.mkdir(exist_ok=True)
    metadata_names = ("producer-source-before.json", "producer-source-after.json",
        "x64/api-binding.json", "x64/central-inventory.json", "x64/full-stream-inventory.json",
        "inspection.json", "inspection-failure.json", "selected-members-read.json")
    absent = []
    for name in metadata_names:
        source = OUT / name
        if not source.is_file():
            absent.append(name)
            continue
        target = selected / "metadata" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(source.read_bytes())
    save("selected-evidence/metadata-presence.json", {
        "absent": absent, "original_large_ZIP_excluded": True,
        "original_large_ZIP_retained_by": {"producer_artifact": PIN["artifact"],
                                         "first_reader_source": READER_PARENT}})
    files = {}
    total = 0
    for path in sorted(selected.rglob("*")):
        require(not path.is_symlink(), "no packaged symlink")
        if not path.is_file():
            continue
        name = safe_name(path.relative_to(selected).as_posix())
        require(path.resolve().is_relative_to(selected), "package path containment")
        raw = path.read_bytes()
        total += len(raw)
        require(total <= SELECTED_LIMIT and len(files) < 128, "small handoff expanded/count bound")
        files[name] = digest(raw)
    handoff = OUT / "handoff"
    handoff.mkdir(exist_ok=True)
    temporary = OUT / "sixth-x64-selected.partial.zip"
    with zipfile.ZipFile(temporary, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as archive:
        for name in files:
            archive.write(selected / name, arcname=name)
    require(temporary.stat().st_size <= PACKAGE_LIMIT, "small complete handoff ZIP cap")
    with zipfile.ZipFile(temporary) as archive:
        require(archive.namelist() == list(files), "exact packaged member list")
        for name, expected in files.items():
            checksum, count = hashlib.sha256(), 0
            with archive.open(name) as stream:
                for chunk in iter(lambda: stream.read(1024**2), b""):
                    count += len(chunk); checksum.update(chunk)
            require({"bytes": count, "sha256": checksum.hexdigest()} == expected,
                    "packaged complete member bytes/CRC/SHA differ")
    package = handoff / "sixth-x64-selected.zip"
    temporary.replace(package)
    receipt = {"schema": 1, "status": "SMALL_RETAINED_EVIDENCE_PACKAGE",
        "package": {"file": package.name, **digest(package.read_bytes())},
        "member_count": len(files), "expanded_bytes": total, "members": files,
        "original_large_ZIP_excluded": True, "producer_artifact": PIN["artifact"],
        "original_failure_reclassified": False, "release_ready": False,
        "reader_inspection_succeeded": (OUT / "inspection.json").is_file()
                                      and not (OUT / "inspection-failure.json").exists()}
    save("handoff/package-manifest.json", receipt)
    emit("small_package", package=receipt["package"], member_count=len(files),
         expanded_bytes=total, original_large_ZIP_excluded=True,
         reader_inspection_succeeded=receipt["reader_inspection_succeeded"], release_ready=False)


def timeout(signum, frame):
    raise TimeoutError("fixed 900-second read-only evidence deadline")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    OUT = args.out.resolve()
    require(sys.platform.startswith("linux") and not OUT.exists() and OUT != ROOT,
            "Linux read-only inspector with fresh output")
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(900)
    OUT.mkdir(parents=True)
    result_code = 0
    try:
        inspect()
    except BaseException:
        result_code = 1
        failure = {"status": "FAIL_READ_ONLY_SELECTED_X64_EVIDENCE", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
    finally:
        save("selected-members-read.json", READ_MEMBERS)
        try:
            package_output()
        except BaseException:
            result_code = 1
            failure = {"status": "FAIL_SMALL_EVIDENCE_PACKAGE", "release_ready": False,
                       "original_failure_not_reclassified": True, "error": traceback.format_exc()}
            save("handoff/package-failure.json", failure)
            print(json.dumps(failure, ensure_ascii=True), flush=True)
        signal.alarm(0)
    raise SystemExit(result_code)
