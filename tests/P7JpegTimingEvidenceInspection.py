#!/usr/bin/env python3
"""Inspect only two retained failed JPEG timing artifacts from full run 49914406714.

No project imports, fixture generation, product/compiler/controller/benchmark
execution or Windows APIs. All calculations describe immutable original data.
The original 8 primary plus 4 prescribed confirmations and both 1.05 criteria
are reproduced, never replaced by an inner-wall or duration verdict.
20,000 entries/2 GiB expanded per ZIP bound the existing ~70 MB ownership
archives; these are reading capacities, not qualification thresholds.
"""
import binascii
import calendar
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import signal
import stat
import statistics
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
RUN = 49914406714
BRANCH = "P7_Jpeg_Timing_Evidence_Inspection"
NEW_FILES = (".github/workflows/jpeg-timing-evidence-inspection.yml",
             "tests/P7JpegTimingEvidenceInspection.py")
PINS = {
    "x64": {"artifact": 17053638649, "bytes": 70909520,
        "sha256": "8099243f831c1588376c376d5a1ad3069b7d4b468369dccdb51b9172079935fc",
        "job": 153836290674,
        "job_name": "native_ownership / native (windows-2025-vs2026, x64, x64, amd64)",
        "log_bytes": 274285,
        "log_sha256": "1f8d4da301fd61e23e3d091122578a96d367a03d8c90e57f0cb34c2425d53c84"},
    "ARM64": {"artifact": 17054244425, "bytes": 70869534,
        "sha256": "ea49d6d1e8b4d84fa27ebb217526ae672e51f6e538591d2a0889b5e4891d08f7",
        "job": 153836290601,
        "job_name": "native_ownership / native (windows-11-arm, ARM64, arm64, arm64)",
        "log_bytes": 269264,
        "log_sha256": "b774340ada64182c79707bf6c46efff1b6f1ff00cf5084ce9382dd4ada550206"},
}
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 1024**3, 2 * 1024**3, 20000
API_LIMIT, MEMBER_LIMIT, JSON_LIMIT = 4 * 1024**2, 256 * 1024**2, 32 * 1024**2
LOG_LIMIT, PACKET_LIMIT, RAW_PRINT_LIMIT = 2 * 1024**2, 1024**2, 4 * 1024**2
RETAINED_LIMIT = 128 * 1024**2
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "_jpeg_timing_inspection"
OUT, DOWNLOADS = BASE / "artifact", BASE / "downloads"
START, EMITTED, RETAINED_BYTES = time.monotonic(), 0, 0
ROLES = ("reference", "candidate")
CASES = tuple((f"repair{int(repair)}-w{workers}-{size}-input", repair, workers, size)
              for repair, workers in ((False, 1), (False, 4), (False, 16), (True, 4))
              for size in (24, 96))
CONFIRMATIONS = ("repair0-w1-24-input", "repair0-w4-24-input",
                 "repair0-w16-24-input", "repair0-w16-96-input")
DETAILS = {
    "x64": (("cases", "repair0-w4-96-input"),),
    "ARM64": (("longer_confirmations", "repair0-w4-24-input"),
              ("cases", "repair0-w4-24-input")),
}
REFERENCE_PIN = "a3b71686340c479512bf4e1a47ba5fc873fcc6d7"


def require(condition, description):
    if not condition:
        raise AssertionError(description)


def digest(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def write_retained(name, raw):
    global RETAINED_BYTES
    safe_name(name)
    require(isinstance(raw, bytes), "retained bytes type")
    require(RETAINED_BYTES + len(raw) <= RETAINED_LIMIT, "retained selected output cap")
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
    RETAINED_BYTES += len(raw)


def save(name, value):
    write_retained(name, (json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("ascii"))


def emit(kind, **value):
    global EMITTED
    raw = json.dumps({"kind": kind, **value}, ensure_ascii=True, separators=(",", ":"))
    EMITTED += len(raw)
    require(EMITTED <= RAW_PRINT_LIMIT, "bounded readable log exceeded")
    print(raw, flush=True)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=lambda value: require(False, "nonfinite JSON constant"))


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


def download_to(route, target_path, expected, cap):
    require(expected["bytes"] <= cap, "pinned download cap")
    try:
        response = OPENER.open(request_api(route), timeout=30)
    except urllib.error.HTTPError as error:
        require(error.code == 302, "one authenticated API redirect required")
        location = error.headers.get("Location", "")
        error.close()
    else:
        response.close()
        raise AssertionError("download endpoint did not return its expected redirect")
    target = urllib.parse.urlsplit(location)
    require(target.scheme == "https" and target.hostname and not target.username and not target.password,
            "download redirect HTTPS without credentials")
    require(not target.fragment and target.port in (None, 443), "download redirect authority")
    # No API authorization/cookies on the signed storage request; no URL is logged.
    request = urllib.request.Request(location, headers={"Accept": "application/octet-stream"})
    count, checksum = 0, hashlib.sha256()
    with OPENER.open(request, timeout=30) as response, target_path.open("xb") as output:
        require(response.status == 200, "download status")
        length = response.headers.get("Content-Length")
        if length is not None:
            require(int(length) == expected["bytes"], "download Content-Length")
        while True:
            chunk = response.read(1024**2)
            if not chunk:
                break
            count += len(chunk)
            require(count <= expected["bytes"], "download exceeds exact pinned bytes")
            output.write(chunk)
            checksum.update(chunk)
    actual = {"bytes": count, "sha256": checksum.hexdigest()}
    require(actual == expected, "download size/SHA256 differs")
    return actual


def inspect_zip(archive, arch):
    entries = archive.infolist()
    expanded = sum(row.file_size for row in entries)
    emit("central_directory", architecture=arch, entries=len(entries), expanded_bytes=expanded,
         limits={"entries": ENTRY_LIMIT, "zip_bytes": ZIP_LIMIT, "expanded_bytes": EXPANDED_LIMIT})
    require(0 < len(entries) <= ENTRY_LIMIT and expanded <= EXPANDED_LIMIT, "ZIP inventory bounds")
    names, folded, result = set(), set(), {}
    for row in entries:
        require(row.orig_filename == row.filename, "ZIP name was truncated or normalized")
        normalized = safe_name(row.filename, row.is_dir())
        require(normalized not in names and normalized.casefold() not in folded, "duplicate/ambiguous ZIP path")
        names.add(normalized)
        folded.add(normalized.casefold())
        mode = stat.S_IFMT(row.external_attr >> 16)
        require(mode in (0, stat.S_IFREG, stat.S_IFDIR), "ZIP special file/symlink")
        require(not (row.flag_bits & 1) and row.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                "encrypted/unsupported ZIP member")
        require(not row.is_dir() or row.file_size == 0, "directory with payload")
        require(0 <= row.file_size <= MEMBER_LIMIT, "bounded individual member")
        crc, count, sha = 0, 0, hashlib.sha256()
        with archive.open(row, "r") as source:
            while True:
                chunk = source.read(1024**2)
                if not chunk:
                    break
                count += len(chunk)
                require(count <= row.file_size, "member exceeds declared expanded size")
                sha.update(chunk)
                crc = binascii.crc32(chunk, crc)
        require(count == row.file_size and (crc & 0xffffffff) == row.CRC, "member CRC/size mismatch")
        result[row.filename] = {"bytes": count, "sha256": sha.hexdigest(), "crc32": f"{row.CRC:08x}",
                                "compressed_bytes": row.compress_size, "directory": row.is_dir()}
    save(arch + "/zip-inventory.json", result)
    return result


def read_member(archive, inventory, name, cap=JSON_LIMIT):
    require(name in inventory and not inventory[name]["directory"], "required member absent: " + name)
    require(inventory[name]["bytes"] <= cap, "selected text/JSON member cap: " + name)
    raw = archive.read(name)
    require(digest(raw) == {key: inventory[name][key] for key in ("bytes", "sha256")}, "member changed")
    return raw



def emit_packet(kind, arch, packet):
    raw = json.dumps(packet, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    require(len(raw) <= PACKET_LIMIT, "bounded detailed packet")
    write_retained(arch + "/" + kind + ".json", raw + b"\n")
    count = max(1, (len(raw) + 5999) // 6000)
    emit("packet", packet_kind=kind, architecture=arch, identity=digest(raw), chunks=count,
         reconstruction="concatenate raw_ascii in chunk order, ASCII encode, verify SHA256, JSON decode")
    for index in range(count):
        emit("packet_chunk", packet_kind=kind, architecture=arch, chunk=index,
             raw_ascii=raw[index * 6000:(index + 1) * 6000].decode("ascii"))


def verify_source():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("GITHUB_REF_NAME") == BRANCH
            and os.environ.get("GITHUB_EVENT_NAME") == "push", "single declared inspector run")
    base, current = "/repos/" + REPO, os.environ["GITHUB_SHA"]
    commit = api(base + "/git/commits/" + current)
    comparison = api(base + "/compare/" + SOURCE + "..." + current)
    require(commit["sha"] == current and [row["sha"] for row in commit["parents"]] == [SOURCE]
            and comparison["status"] == "ahead" and comparison["total_commits"] == 1, "direct inspector child")
    changes = {row["filename"]: row for row in comparison["files"]}
    require(len(comparison["files"]) == 2
            and {name: row["status"] for name, row in changes.items()} == {name: "added" for name in NEW_FILES},
            "only the two declared support additions")
    base_tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    current_tree = api(base + "/git/trees/" + commit["tree"]["sha"] + "?recursive=1")
    require(base_tree["sha"] == SOURCE_TREE and base_tree["truncated"] is False
            and current_tree["sha"] == commit["tree"]["sha"] and current_tree["truncated"] is False,
            "complete source trees")
    base_blobs = {row["path"]: row for row in base_tree["tree"] if row["type"] == "blob"}
    current_blobs = {row["path"]: row for row in current_tree["tree"] if row["type"] == "blob"}
    require(len(base_blobs) == 877 and len(current_blobs) == 879
            and set(current_blobs) == set(base_blobs) | set(NEW_FILES), "877 original and two inspector sources")
    require(all(current_blobs[name] == row for name, row in base_blobs.items()), "all original Git entries unchanged")
    require(all(current_blobs[name]["sha"] == changes[name]["sha"] for name in NEW_FILES), "new blob identities")
    sources = {}
    for name, row in current_blobs.items():
        safe_name(name)
        path = ROOT / name
        require(row["mode"] in ("100644", "100755") and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "literal source path")
        raw = path.read_bytes()
        require(len(raw) == row["size"]
                and hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == row["sha"],
                "actual checked-out source blob: " + name)
        sources[name] = digest(raw)
    save("source-binding.json", {"commit": commit, "comparison": comparison,
         "original_tree": base_tree, "inspector_tree": current_tree, "sources": sources})
    run = api(base + "/actions/runs/" + str(RUN))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["head_branch"] == "P7_Final_Candidate"
            and run["event"] == "push" and run["path"] == ".github/workflows/final-native-candidate.yml",
            "original whole run identity, regardless of unrelated pending jobs")
    save("producer-run.json", run)
    return sources


def verify_api(arch, pin):
    base = "/repos/" + REPO
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    job = api(base + "/actions/jobs/" + str(pin["job"]))
    require(job["id"] == pin["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == pin["job_name"]
            and job["status"] == "completed" and job["conclusion"] == "failure", "exact completed failed native job")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == "native-application-ownership-" + arch
            and artifact["size_in_bytes"] == pin["bytes"] and artifact["digest"] == "sha256:" + pin["sha256"]
            and artifact["expired"] is False, "exact retained native artifact")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
            "head_repository_id": 1445577784, "head_branch": "P7_Final_Candidate", "head_sha": SOURCE},
            "artifact producer context")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact job lifetime")
    save(arch + "/api-binding.json", {"job": job, "artifact": artifact})
    return artifact


def member_identity(inventory, name):
    safe_name(name)
    require(name in inventory and not inventory[name]["directory"], "bound member absent: " + name)
    return {key: inventory[name][key] for key in ("bytes", "sha256")}


def bind_reports(archive, inventory, arch, sources):
    names = ("qualification/before.json", "qualification/after.json", "evidence/report.json", "timing-control.json")
    raw = {name: read_member(archive, inventory, name) for name in names}
    for name, value in raw.items():
        write_retained(arch + "/raw/" + name, value)
    before, after, ownership, report = (parse(raw[name]) for name in names)
    context = {"source_sha": SOURCE, "repository": REPO, "run_id": str(RUN), "run_attempt": "1"}
    expected_sources = {name: row for name, row in sources.items() if name not in NEW_FILES}
    require(before["schema"] == 1 and before["status"] == "BOUND_BEFORE_BUILD"
            and after["schema"] == 2 and after["status"] == "BLOCKED"
            and before["lane"] == after["lane"] == arch, "original failed lane remains blocked")
    require(before["context"] == after["context"] == context
            and before["sources"] == after["sources"] == expected_sources, "actual source/run before and after binding")
    require(type(before["time_ns"]) is int and type(after["time_ns"]) is int
            and 0 < before["time_ns"] < after["time_ns"], "actual before/after order")
    require(after["before"] == digest(raw["qualification/before.json"])
            and after["previous_job_status"] == "failure", "raw before identity and preserved failure")
    require([row["check"] for row in after["errors"]] == ["previous_job_status", "required_reports"]
            and after["errors"][0]["value"] == "failure", "preserved JPEG failure without a source/binary binding failure")
    for name, identity in after["files"].items():
        require(member_identity(inventory, name) == identity, "all retained after.files identities: " + name)
    require(after["files"]["timing-control.json"] == digest(raw["timing-control.json"])
            and after["files"]["evidence/report.json"] == digest(raw["evidence/report.json"]),
            "selected raw report identities")
    for name, row in after["binaries"].items():
        require(member_identity(inventory, row["retained_path"]) == row["identity"], "retained actual binary: " + name)
    binaries = {}
    for role, name, expected_path in (
            ("reference", "LegacyForensic", "evidence/reference/LegacyForensic.exe"),
            ("candidate", "NativeApplicationBatchCli", "build/NativeApplicationBatchCli.exe")):
        row = after["binaries"][name]
        require(row["compiled_path"] == row["retained_path"] == expected_path, "actual timed executable path")
        with archive.open(expected_path) as stream:
            prefix = stream.read(4096)
        require(prefix[:2] == b"MZ" and len(prefix) >= 64, "actual PE header")
        offset = struct.unpack_from("<I", prefix, 60)[0]
        require(64 <= offset <= len(prefix) - 24 and prefix[offset:offset + 4] == b"PE\0\0"
                and struct.unpack_from("<H", prefix, offset + 4)[0] == {"x64": 0x8664, "ARM64": 0xaa64}[arch],
                "actual timed binary architecture")
        binaries[role] = row["identity"]
    native = ownership["native_windows"]
    require(ownership["status"] == "PASS" and ownership["release_ready"] is False
            and native["reference"]["pin"] == REFERENCE_PIN
            and native["reference"]["exe"] == binaries["reference"]
            and native["binary"]["architecture"] == arch
            and {key: native["binary"][key] for key in ("bytes", "sha256")} == binaries["candidate"],
            "behavior report to actual timed binaries")
    require(report["architecture"] == arch and report["status"] == "REVIEW"
            and report["reference_pin"] == REFERENCE_PIN
            and report["harnesses"] == {role: row["sha256"] for role, row in binaries.items()}
            and report["ownership_report_sha256"] == digest(raw["evidence/report.json"])["sha256"]
            and report["methodology_sha256"] == sources["tests/P12HistoricalTimingControl.py"]["sha256"],
            "actual timing report provenance")
    receipt = {"context": context, "before_identity": digest(raw[names[0]]),
        "after_identity": digest(raw[names[1]]), "timing_identity": digest(raw[names[3]]),
        "ownership_identity": digest(raw[names[2]]), "source_count": len(expected_sources),
        "binaries": binaries, "original_after_status": after["status"], "original_errors": after["errors"],
        "timing_driver": sources["tests/NativeApplicationTiming.py"],
        "invoke_driver": sources["tests/WindowsNativeBatchRegression.py"],
        "qualification_driver": sources["tests/NativeApplicationQualification.py"]}
    save(arch + "/raw-binding.json", receipt)
    return report, receipt


def plan(index):
    first, second = ROLES if index % 2 == 0 else ROLES[::-1]
    return (first, second, second, first)


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def analyze(blocks):
    require(len(blocks) == 8, "eight scored blocks")
    samples = {role: [] for role in ROLES}
    controls = {role: [] for role in ROLES}
    ratios = []
    for index, block in enumerate(blocks):
        require([row["role"] for row in block] == list(plan(index)), "fixed ABBA/BAAB")
        values = {role: [row["seconds"] for row in block if row["role"] == role] for role in ROLES}
        for role, rows in values.items():
            require(len(rows) == 2 and all(positive(value) for value in rows), "finite positive raw timing pairs")
            samples[role].extend(rows)
            controls[role].append(rows[1] / rows[0])
        ratios.append(sum(values["candidate"]) / sum(values["reference"]))
    medians = {role: statistics.median(values) for role, values in samples.items()}
    ratio = medians["candidate"] / medians["reference"]
    pair = statistics.median(ratios)
    spread = {role: statistics.median([max(value, 1 / value) for value in values])
              for role, values in controls.items()}
    drift = {role: statistics.median(values) for role, values in controls.items()}
    control_bad = max(spread.values()) > 1.05
    slowdown = max(ratio, pair) > 1.05
    return {"status": "REVIEW_CONTROL_BIAS" if control_bad else "REVIEW_SLOWDOWN" if slowdown else "PASS",
        "slowdown_gate_pass": not slowdown, "control_gate_pass": not control_bad,
        "median_seconds": medians, "candidate_over_reference": ratio, "median_block_ratio": pair,
        "block_ratios": ratios, "same_binary_second_over_first": controls,
        "same_binary_median_drift": drift, "same_binary_median_spread": spread}


def qualify(original, longer):
    result = {}
    for key, row in original.items():
        if key not in CONFIRMATIONS:
            result[key] = "PASS" if row["status"] == "PASS" else "REVIEW"
        elif longer.get(key, {}).get("status") != "PASS" or not row["slowdown_gate_pass"]:
            result[key] = "REVIEW"
        elif row["status"] == "PASS":
            result[key] = "PASS"
        elif row["status"] == "REVIEW_CONTROL_BIAS":
            result[key] = "PASS_LONGER_CONFIRMATION"
        else:
            result[key] = "REVIEW"
    return result


def statistics_only(values):
    require(values and all(type(value) in (int, float) and math.isfinite(value) for value in values),
            "finite descriptive distribution")
    return {"count": len(values), "minimum": min(values), "median": statistics.median(values),
            "maximum": max(values), "sum": sum(values)}


def control_rows(analysis):
    result = []
    for block in range(8):
        result.append({"block": block, "order": list(plan(block)), "roles": {
            role: {"signed_second_over_first": analysis["same_binary_second_over_first"][role][block],
                "absolute_spread": max(analysis["same_binary_second_over_first"][role][block],
                                       1 / analysis["same_binary_second_over_first"][role][block]),
                "exceeds_existing_1_05": max(analysis["same_binary_second_over_first"][role][block],
                                       1 / analysis["same_binary_second_over_first"][role][block]) > 1.05}
            for role in ROLES}})
    return {"blocks": result, "pairs_exceeding_existing_1_05": {
        role: sum(row["roles"][role]["exceeds_existing_1_05"] for row in result) for role in ROLES}}


def descriptive_process_analysis(blocks):
    inner = analyze([[{"role": row["role"], "seconds": row["process_seconds"]} for row in block] for block in blocks])
    return {"scope": "DESCRIPTIVE_PROCESS_WALL_ONLY_NOT_QUALIFICATION",
        "metrics": {key: value for key, value in inner.items()
                    if key not in ("status", "slowdown_gate_pass", "control_gate_pass")},
        "repeat_pairs": control_rows(inner)}


def verify_case(case, repair, workers, count, repeats):
    require(type(case["repair"]) is bool and case["repair"] == repair and case["workers"] == workers
            and case["complete_processes_per_observation"] == repeats, "original case settings")
    inputs = case["inputs"]
    require(isinstance(inputs, dict) and len(inputs) == count
            and case["input_bytes"] == sum(row["bytes"] for row in inputs.values()), "retained input manifest count/bytes")
    for name, row in inputs.items():
        safe_name(name)
        require(type(row["bytes"]) is int and row["bytes"] > 0
                and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is not None, "retained fixture identity")
    require(len(case["blocks"]) == 8 and len(case["files"]) == count * 4, "original scored blocks and output manifest")
    calls_seen, raw_rows = 0, []
    for block, rows in [(-1, case["warmup"]), *enumerate(case["blocks"])]:
        require(len(rows) == 4 and [row["role"] for row in rows] == list(plan(block))
                and [row["position"] for row in rows] == list(range(4)), "complete fixed observation order including warmup")
        for row in rows:
            calls = row["invocations"]
            require(len(calls) == repeats and row["seconds"] == sum(one["seconds"] for one in calls)
                    and row["process_seconds"] == sum(one["process_seconds"] for one in calls), "literal per-call sums/count")
            projected = []
            for ordinal, one in enumerate(calls):
                require(positive(one["seconds"]) and positive(one["process_seconds"])
                        and one["exact_outputs_checked"] is True and one["outputs"] == len(case["files"]),
                        "original finite timings and exact-output flags")
                memory = one["memory"]
                require(set(memory) == {"samples", "peak_private_bytes", "peak_working_set_bytes",
                    "peak_pagefile_bytes", "private_limit_bytes", "elapsed_seconds"}
                    and type(memory["samples"]) is int and memory["samples"] > 0
                    and memory["elapsed_seconds"] == one["process_seconds"]
                    and memory["private_limit_bytes"] == 768 * 1024**2, "actual stored memory metrics only")
                for key in ("peak_private_bytes", "peak_working_set_bytes", "peak_pagefile_bytes"):
                    require(type(memory[key]) is int and memory[key] >= 0, "stored peak counter")
                require(isinstance(one["summary"], list) and all(isinstance(value, str) for value in one["summary"])
                        and any(value.startswith("Batch summary:") for value in one["summary"]), "retained process summary")
                projected.append({"ordinal": ordinal, "raw": one,
                    "outer_minus_process_wall_seconds": one["seconds"] - one["process_seconds"],
                    "absolute_process_start_end": None,
                    "timestamp_absence_reason": "not recorded by this pinned producer"})
                calls_seen += 1
            raw_rows.append({"block": block, "position": row["position"], "role": row["role"],
                "seconds": row["seconds"], "process_seconds": row["process_seconds"],
                "outer_minus_process_wall_seconds": row["seconds"] - row["process_seconds"],
                "invocations": projected})
    actual = analyze(case["blocks"])
    require(all(case[key] == value for key, value in actual.items()), "outer analysis differs from all raw scored blocks")
    return actual, raw_rows, calls_seen


def reference_durations(raw_rows, repeats):
    reference = [row for row in raw_rows if row["role"] == "reference"]
    scored = [row for row in reference if row["block"] >= 0]
    warmup = [row for row in reference if row["block"] == -1]
    require(len(scored) == 16 and len(warmup) == 2, "reference-only fixed observation count")
    calls = [one["raw"] for row in scored for one in row["invocations"]]
    return {"scope": "DESCRIPTIVE_REFERENCE_ONLY_NO_JPEG_DURATION_FLOOR",
        "complete_processes_per_observation": repeats, "scored_complete_processes": len(calls),
        "warmup_observations": [{key: row[key] for key in ("position", "seconds", "process_seconds")} for row in warmup],
        "scored_observations": [{key: row[key] for key in ("block", "position", "seconds", "process_seconds",
            "outer_minus_process_wall_seconds")} for row in scored],
        "outer_observation_seconds": statistics_only([row["seconds"] for row in scored]),
        "process_wall_observation_seconds": statistics_only([row["process_seconds"] for row in scored]),
        "outer_single_call_seconds": statistics_only([one["seconds"] for one in calls]),
        "process_single_call_wall_seconds": statistics_only([one["process_seconds"] for one in calls]),
        "single_call_outer_minus_process_wall_seconds": statistics_only(
            [one["seconds"] - one["process_seconds"] for one in calls]),
        "negative_remainders": sum(one["seconds"] < one["process_seconds"] for one in calls)}


def inspect_timings(report, arch):
    require(set(report["cases"]) == {name for name, *_ in CASES}
            and set(report["longer_confirmations"]) == set(CONFIRMATIONS)
            and report["confirmation_plan"]["cases"] == list(CONFIRMATIONS)
            and report["confirmation_plan"]["complete_processes_per_observation"] == 4, "original eight plus four plan")
    originals, longer, details, summaries, manifests = {}, {}, {}, [], {}
    total_calls = 0
    for name, repair, workers, count in CASES:
        for collection, destination, repeats in (("cases", originals, 1), ("longer_confirmations", longer, 4)):
            if collection == "longer_confirmations" and name not in CONFIRMATIONS:
                continue
            case = report[collection][name]
            actual, rows, calls = verify_case(case, repair, workers, count, repeats)
            destination[name] = actual
            total_calls += calls
            previous = manifests.setdefault(count, case["inputs"])
            require(case["inputs"] == previous, "same input bytes across every prescribed case")
            summary = {"collection": collection, "case": name, "outer_analysis": actual,
                "outer_repeat_pairs": control_rows(actual), "process_wall": descriptive_process_analysis(case["blocks"]),
                "reference_only": reference_durations(rows, repeats)}
            summaries.append(summary)
            if (collection, name) in DETAILS[arch]:
                details[collection + "/" + name] = {"collection": collection, "case": name,
                    "original_case_status": case["status"], "complete_processes_per_observation": repeats,
                    "input_manifest": case["inputs"], "output_manifest_identity": digest(
                        json.dumps(case["files"], sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")),
                    "summary": summary, "raw_observations": rows,
                    "original_report_preserved": True,
                    "timing_scope": "outer invoke wall and nested monitor/communicate wall; neither is child CPU",
                    "unrecorded_fields": ["per-call absolute start/end", "CPU time", "PageFaultCount", "per-sample memory timeline"],
                    "untimed_work": "photo_outputs/input_manifest validation and shutil.rmtree occur outside each outer timer"}
    require(total_calls == 864 and len(summaries) == 12, "all original 864 calls per architecture, no extra cases")
    require(manifests[96] == {f"block{index}-{name}": row for index in range(4)
                             for name, row in manifests[24].items()}, "literal four-copy 96-file fixture")
    decision = qualify(originals, longer)
    require(decision == report["qualification"] and report["status"] ==
            ("PASS" if all(value.startswith("PASS") for value in decision.values()) else "REVIEW"),
            "unchanged original qualification")
    expected_failed = "repair0-w4-96-input" if arch == "x64" else "repair0-w4-24-input"
    require([key for key, value in decision.items() if value == "REVIEW"] == [expected_failed],
            "exact observed original failure remains")
    return {"status": "RAW_RECOMPUTATION_COMPLETE_ORIGINAL_REVIEW_PRESERVED",
        "original_status": report["status"], "original_qualification": decision,
        "scored_blocks_per_case": 8, "warmup_blocks_per_case": 1,
        "primary_cases": 8, "prescribed_confirmations": 4, "observations": 432, "complete_processes": total_calls,
        "cases": summaries}, details, manifests


def timestamp_ns(value):
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\.(\d{1,9})Z", value)
    require(match is not None, "actual UTC log timestamp format")
    parts = [int(part) for part in match.groups()[:6]]
    return calendar.timegm((*parts, 0, 0, 0)) * 10**9 + int(match.group(7).ljust(9, "0"))


def bind_log(raw, report):
    observations, summaries = {}, {}
    previous = None
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        match = re.match(r"^(\d{4}-\d\d-\d\dT\S+Z) (.*)$", line)
        if match is None:
            continue
        stamp, text = match.groups()
        found = re.fullmatch(r"Native application timing (cases|longer_confirmations) (\S+) (-?\d+) (\d+) (reference|candidate) ([0-9.eE+-]+)", text)
        if found:
            collection, name, block, position, role, rounded = found.groups()
            block, position = int(block), int(position)
            require(collection in report and name in report[collection] and -1 <= block < 8 and 0 <= position < 4,
                    "printed observation identity")
            rows = report[collection][name]["warmup"] if block == -1 else report[collection][name]["blocks"][block]
            row = rows[position]
            require(row["role"] == role and row["position"] == position
                    and float(rounded) == round(row["seconds"], 5), "actual log to raw timed row")
            key = (collection, name, block, position)
            require(key not in observations, "duplicate printed observation")
            clock = timestamp_ns(stamp)
            observations[key] = {"line": number, "printed_timestamp_utc": stamp, "printed_timestamp_ns": str(clock),
                "printed_seconds_rounded": float(rounded),
                "timestamp_scope": "print after complete observation including untimed verification/cleanup",
                "previous_jpeg_print": None if previous is None else previous["key"],
                "previous_jpeg_print_gap_ns": None if previous is None else clock - previous["clock"],
                "gap_is_not_measured_process_or_cpu_duration": True}
            previous = {"key": list(key), "clock": clock}
        elif text.startswith("Native application timing summary "):
            row = parse(text[len("Native application timing summary "):].encode("utf-8"))
            key = (row["collection"], row["case"])
            require(key not in summaries and key[0] in report and key[1] in report[key[0]],
                    "unique actual summary")
            case = report[key[0]][key[1]]
            expected = {"collection": key[0], "case": key[1],
                **{name: value for name, value in case.items() if name not in ("inputs", "files", "blocks", "warmup")}}
            require(row == expected, "full printed summary equals actual raw report")
            summaries[key] = {"line": number, "timestamp_utc": stamp}
    require(len(observations) == 432 and len(summaries) == 12, "all original JPEG observations/summaries in completed log")
    require(set(summaries) == {(collection, name) for collection in ("cases", "longer_confirmations")
                              for name in report[collection]}, "complete printed case inventory")
    return observations, {"observations": len(observations), "summaries": len(summaries),
        "source": "pinned completed job log", "absolute_invocation_times": "UNAVAILABLE_IN_PRODUCER",
        "CPU_and_PageFaultCount": "NOT_RECORDED", "samples_field": "memory sample count only, not a timeline"}


def inspect():
    sources = verify_source()
    results, fixture_manifests, detailed_calls = {}, {}, 0
    for arch, pin in PINS.items():
        (OUT / arch).mkdir()
        artifact = verify_api(arch, pin)
        emit("pinned_artifact", architecture=arch, artifact_id=artifact["id"],
             bytes=pin["bytes"], sha256=pin["sha256"], producer_source=SOURCE)
        expected_zip = {key: pin[key] for key in ("bytes", "sha256")}
        zipped = download_to("/repos/" + REPO + "/actions/artifacts/" + str(pin["artifact"]) + "/zip",
                             DOWNLOADS / (arch + ".zip"), expected_zip, ZIP_LIMIT)
        expected_log = {"bytes": pin["log_bytes"], "sha256": pin["log_sha256"]}
        download_to("/repos/" + REPO + "/actions/jobs/" + str(pin["job"]) + "/logs",
                    DOWNLOADS / (arch + "-completed.log"), expected_log, LOG_LIMIT)
        log_raw = (DOWNLOADS / (arch + "-completed.log")).read_bytes()
        write_retained(arch + "/completed-producer.log", log_raw)
        with zipfile.ZipFile(DOWNLOADS / (arch + ".zip")) as archive:
            inventory = inspect_zip(archive, arch)
            report, binding = bind_reports(archive, inventory, arch, sources)
            analysis, details, manifests = inspect_timings(report, arch)
            clocks, log_binding = bind_log(log_raw, report)
            fixture_manifests[arch] = manifests
            for collection, name in DETAILS[arch]:
                packet = details[collection + "/" + name]
                for row in packet["raw_observations"]:
                    row["completed_log"] = clocks[(collection, name, row["block"], row["position"])]
                    detailed_calls += len(row["invocations"])
                packet["bindings"] = {"timing": binding["timing_identity"], "completed_log": expected_log,
                    "producer_source": SOURCE, "producer_run": RUN, "producer_attempt": 1, "binaries": binding["binaries"]}
                packet["original_qualification"] = report["qualification"][name]
                emit_packet(collection + "-" + name, arch, packet)
            save(arch + "/all-case-analysis.json", analysis)
            save(arch + "/completed-log-binding.json", log_binding)
            compact = [{"collection": row["collection"], "case": row["case"],
                "original_outer_status": row["outer_analysis"]["status"],
                "ratio": row["outer_analysis"]["candidate_over_reference"],
                "block_ratio": row["outer_analysis"]["median_block_ratio"],
                "outer_spread": row["outer_analysis"]["same_binary_median_spread"],
                "inner_wall_spread_descriptive": row["process_wall"]["metrics"]["same_binary_median_spread"],
                "reference_only_outer_observation": row["reference_only"]["outer_observation_seconds"],
                "reference_only_process_observation": row["reference_only"]["process_wall_observation_seconds"],
                "complete_processes_per_observation": row["reference_only"]["complete_processes_per_observation"]}
                for row in analysis["cases"]]
            results[arch] = {"status": "INSPECTED_ORIGINAL_REVIEW_PRESERVED", "release_ready": False,
                "job": pin["job"], "artifact": pin["artifact"], "zip": zipped, "completed_log": expected_log,
                "all_member_crc_sha256_verified": True, "entries": len(inventory),
                "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
                "inventory": digest((OUT / arch / "zip-inventory.json").read_bytes()),
                "raw_report": binding["timing_identity"], "binaries": binding["binaries"],
                "qualification": report["qualification"], "observations": analysis["observations"],
                "complete_processes": analysis["complete_processes"], "reference_duration_has_no_JPEG_floor": True,
                "cases": compact}
        save(arch + "/inspection.json", results[arch])
        emit("architecture_summary", architecture=arch, result=results[arch])
    require(fixture_manifests["x64"] == fixture_manifests["ARM64"], "both actual timing fixture manifests identical")
    require(detailed_calls == 216, "exact three detail packets preserve all 216 calls")
    require(all(digest((ROOT / name).read_bytes()) == row for name, row in sources.items()),
            "read-only inspection changed source bytes")
    result = {"status": "INSPECTION_COMPLETE_ORIGINAL_OWNERSHIP_FAILURES_PRESERVED", "release_ready": False,
        "original_source": SOURCE, "original_tree": SOURCE_TREE, "original_run": RUN, "original_attempt": 1,
        "inspector_source": os.environ["GITHUB_SHA"], "verified_source_files": len(sources),
        "original_source_files": len(sources) - len(NEW_FILES), "results": results,
        "all_raw_JPEG_calls_recomputed": 1728, "detailed_packets": 3, "detailed_calls": detailed_calls,
        "project_imports": 0, "product_executions": 0, "compiler_executions": 0, "timing_executions": 0,
        "Windows_or_registry_calls": 0, "absolute_invocation_timestamps": "UNAVAILABLE_IN_PINNED_PRODUCER",
        "CPU_and_PageFaultCount": "NOT_RECORDED", "new_duration_thresholds": 0,
        "outer_minus_inner_scope": "nested wall interval remainder including process creation and wrapper work, not CPU",
        "untimed_log_gaps": "include output/input verification and cleanup; never added to measured intervals",
        "elapsed_seconds": time.monotonic() - START}
    save("inspection.json", result)
    emit("inspection_result", result=result)


def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.fork", "os.posix_spawn", "ctypes.dlopen", "winreg.")):
        raise AssertionError("external/project/Windows execution is outside the read-only inspector: " + event)


def timeout(signum, frame):
    raise TimeoutError("fixed read-only inspection exceeded 480 seconds")


if __name__ == "__main__":
    require(sys.platform.startswith("linux"), "read-only Linux inspector")
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    OUT.mkdir(parents=True, exist_ok=False)
    DOWNLOADS.mkdir()
    try:
        inspect()
    except BaseException as error:
        # Do not print signed redirect URLs or HTTP exception objects.
        failure = {"status": "INSPECTION_FAILED", "release_ready": False,
            "error_type": type(error).__name__,
            "message": str(error) if isinstance(error, AssertionError) else "read-only inspection failed; no URL logged",
            "frames": [{"file": Path(row.filename).name, "line": row.lineno, "function": row.name}
                       for row in traceback.extract_tb(error.__traceback__)],
            "elapsed_seconds": time.monotonic() - START}
        save("inspection-failure.json", failure)
        emit("inspection_failure", failure=failure)
        sys.exit(1)
    finally:
        signal.alarm(0)
