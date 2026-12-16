#!/usr/bin/env python3
"""Inspect pinned fifth-run UI failures without running products or replay gates.

The entire original ZIP is bound by API size/SHA256 and a complete safe, unique
central directory. Only bounded metadata, the six referenced raw RGB records,
their two unchanged PNGs, and four identity-only PE streams are decompressed.
No CRC claim is made for unstreamed members. Original qualification FAIL remains.
"""
import ast
import base64
import binascii
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import signal
import stat
import struct
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "matedwq/JPEGSnoop"
SOURCE = "0f83ffd4680fe9a2d3a77abad282a4c228295698"
SOURCE_TREE = "24ecbe4562467533f2b4671c4c00a2a0949f6533"
SOURCE_FILES = 877
RUN = 49914406714
BRANCH = "P7_Fifth_Ui_Evidence_Inspection"
NEW_FILES = (".github/workflows/fifth-ui-evidence-inspection.yml",
             "tests/P7FifthUiEvidenceInspection.py")
PINS = {
    "x64": {
        "job": 153847960476,
        "job_name": "ordinary_ui (windows-2025-vs2026, x64, amd64, x64)",
        "artifact": 17055508554, "artifact_name": "final-ui-x64",
        "zip_bytes": 949036844,
        "zip_sha256": "75bc2e045c120f2568fa65c5bb2acd3d263044cea33693254783aa82868672c3",
        "candidate": {"bytes": 2448896,
            "sha256": "a26c42cae6258791c604065c7f9dcf2db0e26f609ae14a7c278edb33e487eaaf"},
        "mode": "edit-open", "state": "open-2-initial",
    },
    "ARM64": {
        "job": 153847960431,
        "job_name": "ordinary_ui (windows-11-arm, ARM64, arm64, arm64)",
        "artifact": 17058283315, "artifact_name": "final-ui-ARM64",
        "zip_bytes": 665599684,
        "zip_sha256": "28342aa736428cfeccc7cfd18b7a84808a63b0de0f0f05937ac5ec5e5c8f2b3e",
        "candidate": {"bytes": 2534912,
            "sha256": "0693363ae098b44f40fdac02e50d3e5c99ae3b46625e93249f757fb96953c170"},
        "mode": "batch-drop-complete", "state": "open-2-initial",
    },
}
PHASES = {
    "startup-shell": ("first-run-decline", "first-run-accept", "shell-cold", "shell-preparation",
                      "shell-control-a", "shell-control-b"),
    "document-batch": ("document", "batch-complete", "batch-stop"),
    "dirty-new-open": ("edit-new", "edit-open"),
    "dirty-close-save": ("edit-close", "edit-save-as"),
    "direct-drop-admission": ("file-drop", "failed-open"),
    "dirty-modeless-owner": ("edit-modeless-owner",),
    "active-drop-complete": ("batch-drop-complete",),
    "active-drop-stop": ("batch-drop-stop",),
}
MODES = tuple(mode for modes in PHASES.values() for mode in modes)
SHELL_MODES = ("edit-new", "edit-open", "edit-close", "edit-save-as",
               "batch-drop-complete", "batch-drop-stop")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_fifth_ui_evidence_inspection"
ZIP_LIMIT, ENTRY_LIMIT = 1024**3, 20000
SELECTED_LIMIT = 512 * 1024**2  # Same approved retained-metadata expansion cap.
API_LIMIT, JSON_LIMIT = 4 * 1024**2, 128 * 1024**2
MEMBER_LIMIT = 20 + 8192 * 8192 * 3
PNG_PRINT_LIMIT, PRINT_LIMIT = 1024**2, 4 * 1024**2
START = time.monotonic()
EMITTED = 0
ROOT_METADATA = {"build.json", "candidate-selection.json", "comparison.json",
                 "shell-environment/verification.json"}
REQUIRED_METADATA = {"build.json", "candidate-selection.json",
    "shell-environment/verification.json", "shell-environment/owner.json",
    "caret-environment/before.json", "caret-environment/owner.json"}
for phase in PHASES:
    REQUIRED_METADATA.update(("observe-" + phase + ".log", "desktop-" + phase + ".jsonl",
                              "environment-" + phase + ".json"))
for role in ("original", "native"):
    REQUIRED_METADATA.update(role + "/" + mode + "/report.json" for mode in MODES)
    for mode in SHELL_MODES:
        REQUIRED_METADATA.add(role + "/" + mode + "/shell-preparation/report.json")
        REQUIRED_METADATA.add("shell-environment/roles/" + role + "/" + mode + "/role.json")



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


def selected_metadata(name):
    return (name in ROOT_METADATA or name in REQUIRED_METADATA
            or (name.startswith(("shell-environment/", "caret-environment/"))
                and name.endswith((".json", ".jsonl", ".log"))))


def inspect_zip(archive, arch, pin):
    entries = archive.infolist()
    require(0 < len(entries) <= ENTRY_LIMIT, "complete ZIP entry-count budget")
    names, folded, inventory = set(), set(), {}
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
        require(0 <= row.header_offset < pin["zip_bytes"] and 0 <= row.compress_size <= pin["zip_bytes"],
                "central-directory entry outside pinned ZIP")
        inventory[row.filename] = {"bytes": row.file_size, "compressed_bytes": row.compress_size,
            "crc32": f"{row.CRC:08x}", "directory": row.is_dir(),
            "compression": row.compress_type, "header_offset": row.header_offset,
            "metadata_selected": not row.is_dir() and selected_metadata(row.filename),
            "crc_checked": False}
    save(arch + "/zip-inventory.json", inventory)
    metadata_names = [name for name, row in inventory.items() if row["metadata_selected"]]
    total = sum(inventory[name]["bytes"] for name in metadata_names)
    summary = {"entries": len(inventory),
        "total_expanded_bytes_reported_not_decompressed": sum(row["bytes"] for row in inventory.values()),
        "selected_metadata_members": len(metadata_names), "selected_metadata_bytes": total,
        "streamed_limit_including_later_images_and_PE": SELECTED_LIMIT,
        "missing_required_metadata": sorted(REQUIRED_METADATA - set(metadata_names)),
        "all_member_crc_checked": False}
    save(arch + "/central-directory-summary.json", summary)
    emit("central_directory", architecture=arch, summary=summary)
    require(not summary["missing_required_metadata"], "required retained metadata absent")
    require(0 < total <= SELECTED_LIMIT, "selected expansion budget; never truncate")
    return inventory, summary


def read_member(archive, inventory, identities, arch, name, cap=JSON_LIMIT, retain=True):
    safe_name(name)
    require(name in inventory and not inventory[name]["directory"], "required member absent: " + name)
    row = inventory[name]
    require(row["bytes"] <= cap, "bounded selected member: " + name)
    if name in identities:
        require(identities[name]["retained"] and retain, "duplicate nonretained stream")
        raw = (OUT / arch / "selected" / name).read_bytes()
        require(digest(raw) == {key: identities[name][key] for key in ("bytes", "sha256")},
                "retained selected member changed")
        return raw
    require(sum(item["bytes"] for item in identities.values()) + row["bytes"] <= SELECTED_LIMIT,
            "total selected-stream expansion cap")
    pieces, count, crc, checksum = [], 0, 0, hashlib.sha256()
    with archive.open(name, "r") as source:
        while True:
            piece = source.read(1024**2)
            if not piece:
                break
            count += len(piece)
            require(count <= row["bytes"], "selected member exceeds declared size")
            checksum.update(piece); crc = binascii.crc32(piece, crc); pieces.append(piece)
    raw = b"".join(pieces)
    require(count == row["bytes"] and f"{crc & 0xffffffff:08x}" == row["crc32"],
            "selected original size/CRC mismatch: " + name)
    identities[name] = {"bytes": count, "sha256": checksum.hexdigest(),
                        "crc32": row["crc32"], "crc_checked": True, "retained": retain}
    if retain:
        target = OUT / arch / "selected" / name
        require(target.resolve().is_relative_to(OUT / arch / "selected"), "selected path escaped")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(raw)
    return raw


def literal_assignment(path, name):
    tree = ast.parse((ROOT / path).read_bytes(), filename=path)
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == name]
    require(len(values) == 1, "one published literal source declaration: " + name)
    return ast.literal_eval(values[0])


def verify_source():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "inspection repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "inspection branch/event")
    base = "/repos/" + REPO
    controller = os.environ["GITHUB_SHA"]
    commit = api(base + "/git/commits/" + controller)
    require([row["sha"] for row in commit["parents"]] == [SOURCE], "inspection direct parent changed")
    comparison = api(base + "/compare/" + SOURCE + "..." + controller)
    require(comparison["total_commits"] == 1 and comparison["status"] == "ahead", "inspection commit count")
    require({row["filename"]: row["status"] for row in comparison["files"]} == {name: "added" for name in NEW_FILES},
            "only two new support files may differ")
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(tree["sha"] == SOURCE_TREE and tree["truncated"] is False, "complete pinned source tree")
    rows = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(rows) == SOURCE_FILES and len({row["path"] for row in rows}) == SOURCE_FILES,
            "exact original tracked source count")
    sources = {}
    for row in rows:
        name = safe_name(row["path"]); path = ROOT / name
        require(row["mode"] in ("100644", "100755") and name not in NEW_FILES
                and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                "source path/mode binding")
        raw = path.read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == row["sha"],
                "checked-out original source blob differs: " + name)
        sources[name] = digest(raw)
    require(literal_assignment("tests/P7OrdinaryProductUi.py", "FINAL_PHASES") == PHASES
            and len(PHASES) == 8 and len(MODES) == 18, "literal unchanged phase/mode scope")
    require(literal_assignment("tests/P7ShellEnvironment.py", "MODES") == SHELL_MODES,
            "literal unchanged Shell scope")
    save("source-binding.json", {"inspection_commit": commit, "comparison": comparison,
        "original_tree": tree, "source_identities": sources,
        "inspector_sources": {name: digest((ROOT / name).read_bytes()) for name in NEW_FILES}})
    emit("source_binding", original_source=SOURCE, original_tree=SOURCE_TREE,
         original_files=len(sources), inspection_source=controller,
         source_receipt=digest((OUT / "source-binding.json").read_bytes()))
    return sources


def verify_api(arch, pin):
    base = "/repos/" + REPO
    run = api(base + "/actions/runs/" + str(RUN))
    job = api(base + "/actions/jobs/" + str(pin["job"]))
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_branch"] == "P7_Final_Candidate" and run["event"] == "push"
            and run["path"] == ".github/workflows/final-native-candidate.yml"
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original source/run/workflow binding")
    require(job["id"] == pin["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == pin["job_name"]
            and job["status"] == "completed" and job["conclusion"] == "failure",
            "only the exact completed original failed UI job")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == pin["artifact_name"]
            and artifact["size_in_bytes"] == pin["zip_bytes"]
            and artifact["digest"] == "sha256:" + pin["zip_sha256"] and artifact["expired"] is False,
            "artifact size/SHA/name binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
        "head_repository_id": 1445577784, "head_branch": "P7_Final_Candidate", "head_sha": SOURCE},
        "artifact producer source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base
            + "/actions/artifacts/" + str(pin["artifact"]) + "/zip", "artifact API route")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact job lifetime")
    save(arch + "/api-binding.json", {"run": run, "job": job, "artifact": artifact})
    emit("pinned_artifact", architecture=arch, job=pin["job"], artifact=pin["artifact"],
         bytes=pin["zip_bytes"], sha256=pin["zip_sha256"], source=SOURCE, attempt=1,
         producer_conclusion=job["conclusion"])
    return job



def pixels(left, right, state):
    require(left[:20] == right[:20], "same complete surface dimensions/flags before RGB statistics")
    width, height, flags = struct.unpack_from("<III", left, 8)
    changed, channels, absolute, maximum = 0, [0, 0, 0], [0, 0, 0], [0, 0, 0]
    box, pairs, overflow = None, Counter(), 0
    a, b = memoryview(left)[20:], memoryview(right)[20:]
    for position in range(0, len(a), 3):
        if a[position:position + 3] == b[position:position + 3]:
            continue
        changed += 1
        index = position // 3
        x, y = index % width, index // width
        box = [x, y, x + 1, y + 1] if box is None else [
            min(box[0], x), min(box[1], y), max(box[2], x + 1), max(box[3], y + 1)]
        pair = (tuple(a[position:position + 3]), tuple(b[position:position + 3]))
        if pair in pairs or len(pairs) < 4096:
            pairs[pair] += 1
        else:
            overflow += 1
        for channel in range(3):
            delta = abs(a[position + channel] - b[position + channel])
            channels[channel] += delta != 0
            absolute[channel] += delta
            maximum[channel] = max(maximum[channel], delta)
    require(sum(pairs.values()) + overflow == changed, "complete changed-pixel accounting")
    origin = state["desktop_surface"]["origin"]
    screen_box = None if box is None else [origin[0] + box[0], origin[1] + box[1],
                                           origin[0] + box[2], origin[1] + box[3]]
    return {"format": "complete RGB, three bytes per pixel; no reserved/alpha byte",
        "width": width, "height": height, "flags": flags, "pixels_examined": width * height,
        "different_pixels": changed, "different_channels_RGB": channels,
        "absolute_channel_sum_RGB": absolute, "maximum_channel_difference_RGB": maximum,
        "bbox_relative_half_open": box, "bbox_screen_half_open": screen_box,
        "colour_pairs": [{"original_RGB": key[0], "native_RGB": key[1], "pixels": count}
                         for key, count in pairs.most_common(32)],
        "colour_pair_tracking": "exact counts for first at most 4096 distinct pairs; show largest 32",
        "tracked_distinct_pairs": len(pairs), "untracked_pair_pixels": overflow,
        "all_pixels_compared": True, "masked_pixels": 0, "tolerance": 0}


def packet(kind, arch, value):
    raw = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
    count = max(1, (len(raw) + 5999) // 6000)
    emit("json_packet", packet_kind=kind, architecture=arch, identity=digest(raw.encode("ascii")),
         chunks=count, reconstruction="concatenate json_utf8 in chunk order, ASCII encode, check SHA, parse JSON")
    for index in range(count):
        emit("json_packet_chunk", packet_kind=kind, architecture=arch, chunk=index,
             json_utf8=raw[index * 6000:(index + 1) * 6000])


def png_packet(raw, name, arch, role):
    require(raw[:8] == b"\x89PNG\r\n\x1a\n", "existing whole PNG signature")
    require(len(raw) <= PNG_PRINT_LIMIT, "original PNG packet exceeds fixed one-MiB cap")
    encoded = base64.b64encode(raw).decode("ascii")
    count = max(1, (len(encoded) + 5999) // 6000)
    emit("literal_png", architecture=arch, role=role, member=name, identity=digest(raw), chunks=count,
         transformations="none; exact original whole PNG bytes, no crop, re-encoding, or overlay")
    for index in range(count):
        emit("literal_png_chunk", architecture=arch, role=role, member=name, chunk=index,
             base64=encoded[index * 6000:(index + 1) * 6000])
    return {"member": name, **digest(raw), "literal_base64_chunks": count, "transformations": 0,
            "pixel_statistics_source": "bound raw RGB; PNG bytes are preserved and not decoded by this inspector"}


def read_json(archive, inventory, identities, arch, name):
    return parse(read_member(archive, inventory, identities, arch, name))


def retained_bindings(archive, inventory, identities, arch, pin, sources):
    build = read_json(archive, inventory, identities, arch, "build.json")
    selection = read_json(archive, inventory, identities, arch, "candidate-selection.json")
    require(build["candidate_commit"] == SOURCE and build["arch"] == arch
            and build["native"]["exe"] == pin["candidate"], "retained build source/native identity")
    require(selection["commit"] == SOURCE and selection["arch"] == arch
            and selection["exe"] == pin["candidate"] and selection["release_ready"] is False,
            "retained selected candidate identity")
    support = set(literal_assignment("tests/P44NativeProductGui.py", "SUPPORT"))
    support.update(("tests/P7OrdinaryProductUi.py", "tests/P7ShellEnvironment.py", "tests/P7CaretEnvironment.py"))
    require(set(build["support"]) == support, "complete ordinary capture/owner support binding")
    for name, identity in build["support"].items():
        require(sources[name] == identity, "retained support source differs: " + name)
    pe_members = {
        "build/native/JPEGsnoop.exe": build["native"]["exe"],
        "build/original/product/JPEGsnoop.exe": build["original"]["exe"],
        "build/NativeUiDesktopRunner.exe": build["desktop_runner"],
        "build/P44FileDropSource.exe": build["file_drop_source"],
    }
    for name, expected in pe_members.items():
        raw = read_member(archive, inventory, identities, arch, name, 16 * 1024**2, retain=False)
        require(digest(raw) == expected and raw[:2] == b"MZ" and len(raw) >= 64,
                "identity-only retained executable stream differs")
        pe = struct.unpack_from("<I", raw, 60)[0]
        require(pe + 6 <= len(raw) and raw[pe:pe + 4] == b"PE\0\0"
                and struct.unpack_from("<H", raw, pe + 4)[0] == {"x64": 0x8664, "ARM64": 0xaa64}[arch],
                "retained executable architecture")
    return build, selection, pe_members


def caret_values(report):
    rows = report.get("external_capture_environment", [])
    scenes = report.get("desktop_capture_scenes", {})
    def counts(values):
        counter = Counter((type(value).__name__, json.dumps(value, ensure_ascii=True)) for value in values)
        return [{"type": kind, "value": json.loads(encoded), "count": count}
                for (kind, encoded), count in sorted(counter.items())]
    return {"initial": report.get("external_environment_preparation", []),
        "capture_preparations": len(rows), "scene_records": len(scenes),
        "caret_before": counts(row.get("caret_before") for row in rows),
        "caret_after": counts(row.get("caret_after") for row in rows),
        "setter_results": counts(row.get("set_succeeded") for row in rows),
        "focus_preserved": counts(row.get("focus_preserved") for row in rows),
        "scene_before": counts(row.get("before", {}).get("caret_interval") for row in scenes.values()),
        "scene_after": counts(row.get("after", {}).get("caret_interval") for row in scenes.values())}


def metadata_summary(archive, inventory, identities, arch, build):
    reports = []
    for role in ("original", "native"):
        for phase, modes in PHASES.items():
            for mode in modes:
                name = role + "/" + mode + "/report.json"
                value = read_json(archive, inventory, identities, arch, name)
                require(value["mode"] == mode and value["exe"] == build[role]["exe"],
                        "retained role/mode/executable metadata binding")
                reports.append({"member": name, "identity": {key: identities[name][key] for key in ("bytes", "sha256")},
                    "phase": phase, "role": role, "mode": mode, "recorded_status": value.get("status"),
                    "state_count": len(value.get("states", {})), "recorded_error": value.get("error"),
                    "getters": caret_values(value)})
    preparations = []
    for role in ("original", "native"):
        for mode in SHELL_MODES:
            name = role + "/" + mode + "/shell-preparation/report.json"
            value = read_json(archive, inventory, identities, arch, name)
            require(value["kind"] == "FIXED_PROCESS_SHELL_PREPARATION"
                    and value["role"] == role and value["editing_mode"] == mode
                    and value["exe"] == build[role]["exe"], "retained preparation identity")
            preparations.append({"member": name, "role": role, "mode": mode,
                "recorded_status": value.get("status"), "process": value["process"],
                "state_count": len(value.get("states", {})), "getters": caret_values(value)})
    environments = {phase: read_json(archive, inventory, identities, arch, "environment-" + phase + ".json")
                    for phase in PHASES}
    caret_owner = read_json(archive, inventory, identities, arch, "caret-environment/owner.json")
    shell_owner = read_json(archive, inventory, identities, arch, "shell-environment/owner.json")
    summary = {"ordinary_reports": reports, "shell_preparations": preparations,
        "ordinary_report_count": len(reports), "shell_preparation_count": len(preparations),
        "recorded_phase_environments": environments, "recorded_caret_owner": caret_owner,
        "recorded_shell_owner": {key: shell_owner.get(key) for key in
            ("schema", "status", "scope", "sid", "owner_pid", "host_restored", "current_phase",
             "phases", "modes", "canonical", "host_before", "host_after", "phase_results")},
        "scope": "descriptive retained metadata; original full UI and owner replay statuses are not replaced"}
    save(arch + "/metadata-summary.json", summary)
    packet("retained_metadata_summary", arch, summary)
    return summary


def offending_pair(archive, inventory, identities, arch, pin):
    images, records, scenes, raw_receipts, pngs = {}, {}, {}, {}, {}
    selected_names = set()
    for role in ("original", "native"):
        folder = role + "/" + pin["mode"] + "/shell-preparation"
        report = read_json(archive, inventory, identities, arch, folder + "/report.json")
        ordinary = read_json(archive, inventory, identities, arch, role + "/" + pin["mode"] + "/report.json")
        role_name = "shell-environment/roles/" + role + "/" + pin["mode"] + "/role.json"
        role_record = read_json(archive, inventory, identities, arch, role_name)
        link = ordinary["shell_process_preparation"]
        require(link == role_record["preparation"] and link["directory"] == "shell-preparation"
                and link["process"] == report["process"] == role_record["process"]
                and link["report"] == {key: identities[folder + "/report.json"][key] for key in ("bytes", "sha256")},
                "ordinary/Shell/process/preparation exact link")
        record = report["states"][pin["state"]]
        require(len(record["samples"]) == 3, "offending state has exactly three original samples")
        records[role], scenes[role], raw_receipts[role] = record, [], []
        first = None
        for sample in record["samples"]:
            relative = safe_name(sample["file"])
            match = re.fullmatch(r"records/p7-desktop-(\d{6})\.bin", relative)
            require(match is not None, "exact ordinary raw record path")
            name = folder + "/" + relative
            require(name not in selected_names, "six unique original raw paths")
            selected_names.add(name)
            raw = read_member(archive, inventory, identities, arch, name, MEMBER_LIMIT)
            require(digest(raw) == sample["raw"] and sample["before"] == sample["after"] == record["state"],
                    "offending raw/state identity")
            require(len(raw) >= 20 and raw[:8] == b"P7DSK001", "whole external desktop RGB header")
            width, height, flags = struct.unpack_from("<III", raw, 8)
            require(0 < width <= 8192 and 0 < height <= 8192 and flags == 0x10000003
                    and len(raw) == 20 + width * height * 3
                    and record["state"]["desktop_surface"]["extent"] == [width, height],
                    "complete whole-desktop RGB payload")
            if first is None:
                first = raw
            else:
                require(first == raw, "original within-role triples remain literally equal")
            sequence = str(int(match[1]))
            scene = report["desktop_capture_scenes"][sequence]
            preparation = [row for row in report["external_capture_environment"] if str(row["sequence"]) == sequence]
            require(len(preparation) == 1 and scene["before"] == scene["after"],
                    "one preparation and stable actual full scene per retained raw")
            prep = preparation[0]
            require(prep["pid"] == scene["before"]["process_pid"] == report["process"]["pid"]
                    and prep["target_hwnd"] == scene["before"]["target_hwnd"],
                    "raw scene/capture/process identity")
            action = [row for row in report["actions"] if row["index"] == 2]
            require(len(action) == 1 and action[0]["hwnd"] == scene["before"]["target_hwnd"],
                    "second ordinary Open action HWND")
            targets = [row for row in scene["before"]["visible_windows"] if row["hwnd"] == prep["target_hwnd"]]
            require(len(targets) == 1 and targets[0]["pid"] == prep["pid"]
                    and targets[0]["rect"] == record["state"]["window"]["rect"]
                    and targets[0]["class"] == record["state"]["window"]["class"],
                    "full control rectangle/class bound to sampled target")
            scenes[role].append({"sequence": sequence, "preparation": prep, "scene": scene})
            raw_receipts[role].append({"member": name, **digest(raw)})
        images[role] = first
        png_name = folder + "/" + pin["state"] + ".png"
        png = read_member(archive, inventory, identities, arch, png_name, PNG_PRINT_LIMIT)
        pngs[role] = png_packet(png, png_name, arch, role)
    require(len(selected_names) == 6, "fixed six raw records for the one original named pair")
    require(images["original"] != images["native"], "retained named original full-RGB mismatch")
    result = {"architecture": arch, "phase": next(name for name, modes in PHASES.items() if pin["mode"] in modes),
        "mode": pin["mode"], "state_name": pin["state"], "comparison_roles": ["original", "native"],
        "full_original_control_state": records["original"]["state"],
        "full_native_control_state": records["native"]["state"],
        "literal_control_state_equal": records["original"]["state"] == records["native"]["state"],
        "actual_full_scenes": scenes, "raw_records": raw_receipts, "original_pngs": pngs,
        "rgb_statistics": pixels(images["original"], images["native"], records["original"]["state"]),
        "scope": "one retained named A/B pair only; no writer, rendering-cause, or qualification inference"}
    save(arch + "/offending-full-rgb.json", result)
    packet("offending_full_rgb", arch, result)
    return result



def inspect_architecture(arch, pin, sources):
    directory = OUT / arch
    directory.mkdir()
    job = verify_api(arch, pin)
    zipped = download(arch, pin)
    save(arch + "/original-zip-identity.json", {"artifact": pin["artifact"], **zipped})
    identities = {}
    try:
        with zipfile.ZipFile(directory / "original-artifact.zip") as archive:
            inventory, central = inspect_zip(archive, arch, pin)
            for name, row in inventory.items():
                if row["metadata_selected"]:
                    read_member(archive, inventory, identities, arch, name)
            failure_name = "shell-environment/verification.json"
            failure = read_json(archive, inventory, identities, arch, failure_name)
            # Retain/print the original primary failure before optional interpretation.
            emit("original_shell_failure", architecture=arch, member=failure_name,
                 identity={key: identities[failure_name][key] for key in ("bytes", "sha256")},
                 original_record=failure)
            lines = [line for line in failure.get("error", "").splitlines() if line.startswith("AssertionError: ")]
            require(failure["status"] == "FAIL" and len(lines) == 1, "one retained original Shell assertion")
            actual_guard = ast.literal_eval(lines[0][len("AssertionError: "):])
            expected_guard = ("fixed preparation A/B full RGB differs", pin["mode"], pin["state"])
            require(actual_guard == expected_guard, "original named failure differs from completed job log")
            build, selection, pe = retained_bindings(archive, inventory, identities, arch, pin, sources)
            metadata = metadata_summary(archive, inventory, identities, arch, build)
            images = offending_pair(archive, inventory, identities, arch, pin)
            result = {"schema": "jpeg-snoop-p7-fifth-ui-evidence-inspection-v1",
                "status": "INSPECTED_ORIGINAL_UI_FAILURE_PRESERVED", "release_ready": False,
                "original_run": RUN, "original_attempt": 1, "original_source": SOURCE,
                "original_tree": SOURCE_TREE, "original_job": pin["job"],
                "original_job_result": job["conclusion"], "original_guard": actual_guard,
                "artifact": pin["artifact"], "artifact_name": pin["artifact_name"], "zip": zipped,
                "whole_zip_sha256_verified": True, "safe_unique_complete_central_inventory": True,
                "central_entries": central["entries"],
                "total_expanded_bytes_reported_only": central["total_expanded_bytes_reported_not_decompressed"],
                "streamed_members": len(identities),
                "streamed_bytes": sum(row["bytes"] for row in identities.values()),
                "streamed_member_crc_and_sha256_verified": True, "all_member_crc_checked": False,
                "identity_only_PE_payloads": pe, "PE_payloads_executed": 0,
                "candidate_selection_metadata": selection,
                "ordinary_report_count": metadata["ordinary_report_count"],
                "shell_preparation_count": metadata["shell_preparation_count"],
                "inspected_raw_RGB_records": 6, "inspected_original_PNGs": 2,
                "RGB_statistics": images["rgb_statistics"],
                "original_guards_not_reached": [
                    "P7OrdinaryProductUi.verify_caret_cohort after the failing Shell verifier",
                    "P44NativeProductGui.compare main cross-role comparisons",
                    "CI replay_ui job (skipped)"],
                "project_imports": 0, "product_executions": 0, "compiler_executions": 0,
                "qualification_or_controller_replay_calls": 0,
                "scope": "Read-only original metadata and one named whole-RGB pair; not a new PASS or cause attribution"}
            save(arch + "/inspection.json", result)
            emit("architecture_inspection", architecture=arch, result=result)
            return result
    finally:
        save(arch + "/selected-identities.json", identities)


def inspect():
    sources = verify_source()
    results = {}
    for arch, pin in PINS.items():
        results[arch] = inspect_architecture(arch, pin, sources)
    for name, identity in sources.items():
        require(digest((ROOT / name).read_bytes()) == identity, "read-only inspector changed original source: " + name)
    result = {"schema": "jpeg-snoop-p7-fifth-ui-evidence-inspection-v1",
        "status": "INSPECTION_COMPLETE_ORIGINAL_FAILURES_PRESERVED", "release_ready": False,
        "original_run": RUN, "original_attempt": 1, "original_source": SOURCE,
        "inspection_source": os.environ["GITHUB_SHA"], "verified_source_files_before_and_after": len(sources),
        "original_failure_not_reclassified": True, "results": results,
        "external_process_executions": 0, "project_imports": 0, "product_executions": 0,
        "compiler_executions": 0, "qualification_or_replay_calls": 0,
        "stdout_limit": PRINT_LIMIT, "original_PNG_print_limit": PNG_PRINT_LIMIT,
        "elapsed_seconds": time.monotonic() - START}
    save("inspection.json", result)
    emit("inspection_result", result=result)


def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                         "ctypes.dlopen", "winreg.")):
        raise AssertionError("process/Windows execution is outside this read-only inspector: " + event)


def timeout(signum, frame):
    raise TimeoutError("fixed 480-second retained UI inspection deadline")


if __name__ == "__main__":
    require(sys.platform.startswith("linux"), "read-only Linux inspector")
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    OUT.mkdir(exist_ok=False)
    try:
        inspect()
    except BaseException:
        failure = {"status": "FAIL_READ_ONLY_UI_INSPECTION", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        signal.alarm(0)
