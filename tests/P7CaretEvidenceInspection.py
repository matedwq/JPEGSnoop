#!/usr/bin/env python3
"""Read two immutable failed caret diagnostics; execute no project or Windows code."""
import base64
import binascii
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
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
SOURCE = "370942366f332fa22b550fac84cb7da5bf0dd734"
SOURCE_TREE = "b022df5747e1cc3b65a30d0372ff1ea541f28801"
RUN = 49906407170
BRANCH = "P7_Caret_Evidence_Inspection"
NEW_FILES = (".github/workflows/caret-evidence-inspection.yml", "tests/P7CaretEvidenceInspection.py")
PINS = {
    "x64": {"artifact": 17049666419, "bytes": 26816368,
        "sha256": "224e770e3601099d3920298acee285d5b7fc72d572a48972ee947bcc24d77560",
        "job": 153807488588, "job_name": "native (windows-2025-vs2026, x64, x64)"},
    "ARM64": {"artifact": 17050226984, "bytes": 18592987,
        "sha256": "9d9bbe5dd2b2b33469709120f3cd97a9119ccad1b6771f26b7983e44eda800e9",
        "job": 153807488669, "job_name": "native (windows-11-arm, ARM64, arm64)"},
}
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 64 * 1024**2, 6 * 1024**3, 20000
API_LIMIT, MEMBER_LIMIT, JSON_LIMIT = 4 * 1024**2, 256 * 1024**2, 16 * 1024**2
RAW_PRINT_LIMIT, PNG_PRINT_LIMIT = 1024**2, 128 * 1024
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_caret_evidence_inspection"
START, EMITTED = time.monotonic(), 0
TARGET_STATE = "editing-loaded-a-filename-initial"
MODE = "batch-drop-stop"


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
            require(int(length) == pin["bytes"], "archive HTTP size differs")
        while True:
            chunk = response.read(1024**2)
            if not chunk:
                break
            count += len(chunk)
            require(count <= pin["bytes"] <= ZIP_LIMIT, "archive download exceeds pinned size")
            output.write(chunk)
            checksum.update(chunk)
    require(count == pin["bytes"] and checksum.hexdigest() == pin["sha256"], "archive bytes/SHA256 differ")
    return {"bytes": count, "sha256": checksum.hexdigest()}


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
    raw = json.dumps(packet, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    count = max(1, (len(raw) + 5999) // 6000)
    emit("packet", packet_kind=kind, architecture=arch, identity=digest(raw), chunks=count,
         reconstruction="concatenate raw_ascii in chunk order, ASCII encode, verify SHA256, JSON decode")
    for index in range(count):
        emit("packet_chunk", packet_kind=kind, architecture=arch, chunk=index,
             raw_ascii=raw[index * 6000:(index + 1) * 6000].decode("ascii"))


def checked_json(archive, inventory, name, optional=False):
    if optional and name not in inventory:
        return None
    raw = read_member(archive, inventory, name)
    return parse(raw)


def verify_source():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("GITHUB_REF_NAME") == BRANCH
            and os.environ.get("GITHUB_EVENT_NAME") == "push", "single declared inspector source/run")
    base = "/repos/" + REPO
    current = os.environ["GITHUB_SHA"]
    commit = api(base + "/git/commits/" + current)
    comparison = api(base + "/compare/" + SOURCE + "..." + current)
    require([row["sha"] for row in commit["parents"]] == [SOURCE]
            and comparison["status"] == "ahead" and comparison["total_commits"] == 1, "direct inspector child")
    changes = {row["filename"]: row for row in comparison["files"]}
    require({name: row["status"] for name, row in changes.items()} == {name: "added" for name in NEW_FILES},
            "only the two read-only support files")
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(tree["sha"] == SOURCE_TREE and tree["truncated"] is False, "complete diagnostic source tree")
    blobs = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(blobs) == 876 and len({row["path"] for row in blobs}) == 876, "complete diagnostic source count")
    sources = {}
    for row in blobs + [{"path": name, "sha": changes[name]["sha"], "mode": "100644"} for name in NEW_FILES]:
        name = safe_name(row["path"])
        path = ROOT / name
        require(row["mode"] in ("100644", "100755") and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "literal source path")
        raw = path.read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == row["sha"],
                "actual inspected source Git blob: " + name)
        sources[name] = digest(raw)
    save("source-binding.json", {"commit": commit, "comparison": comparison, "tree": tree, "sources": sources})
    run = api(base + "/actions/runs/" + str(RUN))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["head_branch"] == "P7_Caret_Environment_Check"
            and run["event"] == "push" and run["path"] == ".github/workflows/caret-environment-check.yml"
            and run["status"] == "completed" and run["conclusion"] == "failure", "preserved completed diagnostic failure")
    save("producer-run.json", run)
    return sources


def verify_api(arch, pin):
    base = "/repos/" + REPO
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    job = api(base + "/actions/jobs/" + str(pin["job"]))
    require(job["id"] == pin["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == pin["job_name"]
            and job["status"] == "completed" and job["conclusion"] == "failure", "exact failed native producer")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == "caret-environment-" + arch
            and artifact["size_in_bytes"] == pin["bytes"] and artifact["digest"] == "sha256:" + pin["sha256"]
            and artifact["expired"] is False, "exact immutable failed evidence artifact")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
            "head_repository_id": 1445577784, "head_branch": "P7_Caret_Environment_Check", "head_sha": SOURCE},
            "artifact producer source/run")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact producer lifetime")
    save(arch + "/api-binding.json", {"job": job, "artifact": artifact})
    return artifact


def inspect_seal(archive, inventory, arch, sources):
    source = checked_json(archive, inventory, "source.json")
    context = source["context"]
    require(context["controller_sha"] == SOURCE and context["controller_tree"] == SOURCE_TREE
            and str(context["controller_run"]) == str(RUN) and context["controller_attempt"] == "1"
            and context["architecture"] == arch and context["scope"] == "SOURCE_AND_MEASUREMENT_SCOPE_DIAGNOSTIC_ONLY",
            "actual archived diagnostic source/context")
    require(source["current_sources"] == {name: row for name, row in sources.items() if name not in NEW_FILES},
            "all archived diagnostic source hashes match the exact producer source")
    seal = checked_json(archive, inventory, "seal.json")
    require(seal["context"] == context and seal["excluded"] == ["R/workspace", "P/workspace"]
            and seal["all_observation_records_retained"] is True, "exact diagnostic seal scope")
    actual = {name: {key: row[key] for key in ("bytes", "sha256")}
              for name, row in inventory.items() if not row["directory"] and name != "seal.json"}
    require(seal["files"] == actual, "complete actual ZIP bytes reproduce the native seal")
    failure = checked_json(archive, inventory, "failure.json")
    require(failure["status"] == "BLOCKED_DIAGNOSTIC" and failure["release_ready"] is False
            and failure["scope"] == context["scope"] and failure["source"] == context,
            "actual failure remains blocked")
    require("result.json" not in inventory, "failed diagnostic is not a positive native result")
    save(arch + "/failure.json", failure)
    return context, failure


def shortened_error(value):
    if value is None:
        return None
    require(type(value) is str, "error representation")
    raw = value.encode("utf-8")
    if len(raw) <= 32768:
        return {"complete_text": value, "identity": digest(raw)}
    return {"prefix_utf8": raw[:32768].decode("utf-8", errors="replace"),
            "identity": digest(raw), "full_text_retained_in_original_zip": True}


def role_projection(report, inventory, member):
    result = {key: report.get(key) for key in ("status", "mode", "exe", "exit_code",
        "profile_restored", "default_directory_restored", "schema", "scope")}
    result["member"], result["identity"] = member, {key: inventory[member][key] for key in ("bytes", "sha256")}
    result["error"] = shortened_error(report.get("error"))
    result["failure_windows_error"] = shortened_error(report.get("failure_windows_error"))
    result["initial_preparation"] = report.get("external_environment_preparation")
    result["capture_preparation"] = report.get("external_capture_environment")
    scenes = report.get("desktop_capture_scenes", {})
    result["scene_intervals"] = {name: {side: {key: row[side].get(key)
        for key in ("process_pid", "target_hwnd", "caret_interval")} for side in ("before", "after")}
        for name, row in scenes.items()}
    result["non_infinite_scenes"] = {name: row for name, row in scenes.items()
        if any(row[side].get("caret_interval") != 0xffffffff for side in ("before", "after"))}
    batch = report.get("batch_drop", {})
    result["batch"] = {key: batch.get(key) for key in ("status", "workers", "stop_requested", "batch_requested",
        "pre_drop_completed", "post_drop_completed", "completed_before_stop", "completed", "joined",
        "cleanup_quiescent", "cleanup_error", "failure_capture_error", "stop_elapsed_ms", "final_status")}
    result["state_names"] = list(report.get("states", {}))
    return result


def phases(archive, inventory, arch):
    reports, result = {}, {}
    for phase in ("R", "P"):
        owner_name = phase + "/caret-environment/owner.json"
        if owner_name not in inventory:
            result[phase] = {"present": False}
            continue
        result[phase] = {"present": True, "owner": checked_json(archive, inventory, owner_name),
            "baseline": checked_json(archive, inventory, phase + "/caret-environment/before.json"),
            "environment": checked_json(archive, inventory, phase + "/environment-active-drop-stop.json", True),
            "runner": checked_json(archive, inventory, phase + "/runner.json", True),
            "diagnostic_phase": checked_json(archive, inventory, phase + "/diagnostic-phase.json", True),
            "roles": {}}
        for role in ("original", "native"):
            name = phase + "/" + role + "/" + MODE + "/report.json"
            report = checked_json(archive, inventory, name, True)
            if report is None:
                result[phase]["roles"][role] = {"present": False}
                continue
            reports[phase, role] = report
            result[phase]["roles"][role] = role_projection(report, inventory, name)
    save(arch + "/phase-receipts.json", result)
    emit_packet("phase_receipts", arch, result)
    return reports, result


def raw_image(archive, inventory, folder, record):
    require(len(record["samples"]) == 3, "actual offending static state has three samples")
    first = None
    receipts = []
    for sample in record["samples"]:
        name = folder + "/" + safe_name(sample["file"])
        raw = read_member(archive, inventory, name, MEMBER_LIMIT)
        require(digest(raw) == sample["raw"] and sample["before"] == sample["after"] == record["state"],
                "offending state actual sample/state binding")
        require(raw[:8] == b"P7DSK001" and len(raw) >= 20, "complete external RGB header")
        width, height, flags = struct.unpack_from("<III", raw, 8)
        require(0 < width <= 8192 and 0 < height <= 8192 and flags == 0x10000003
                and len(raw) == 20 + width * height * 3, "complete whole-desktop RGB bytes")
        require(record["state"]["desktop_surface"]["extent"] == [width, height], "whole state/surface dimensions")
        if first is None:
            first = raw
        else:
            require(first == raw, "actual within-role triplicates must remain exact")
        receipts.append({"member": name, **digest(raw)})
    return first, receipts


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


def png_receipt(archive, inventory, name, arch, role):
    require(name in inventory, "existing offending PNG must be retained")
    identity = {key: inventory[name][key] for key in ("bytes", "sha256")}
    if identity["bytes"] > PNG_PRINT_LIMIT:
        return {"member": name, "identity": identity, "literal_base64_omitted": "above fixed 128 KiB cap"}
    raw = read_member(archive, inventory, name, PNG_PRINT_LIMIT)
    require(raw[:8] == b"\x89PNG\r\n\x1a\n", "existing literal PNG signature")
    encoded = base64.b64encode(raw).decode("ascii")
    count = max(1, (len(encoded) + 5999) // 6000)
    emit("literal_png", architecture=arch, role=role, member=name, identity=identity, chunks=count,
         transformations="none; original bytes, no crop or re-encoding")
    for index in range(count):
        emit("literal_png_chunk", architecture=arch, role=role, chunk=index,
             base64=encoded[index * 6000:(index + 1) * 6000])
    return {"member": name, "identity": identity, "literal_base64_chunks": count, "transformations": 0}


def inspect_rgb(archive, inventory, reports, arch):
    if arch != "ARM64":
        return None
    matches = []
    for phase in ("R", "P"):
        original, native = reports.get((phase, "original")), reports.get((phase, "native"))
        if original is None or native is None or not all(TARGET_STATE in report.get("states", {})
                                                        for report in (original, native)):
            continue
        folders = [phase + "/" + role + "/" + MODE for role in ("original", "native")]
        records = [report["states"][TARGET_STATE] for report in (original, native)]
        left, left_ids = raw_image(archive, inventory, folders[0], records[0])
        right, right_ids = raw_image(archive, inventory, folders[1], records[1])
        if left == right:
            continue
        scene_rows = {}
        for role, report, record in zip(("original", "native"), (original, native), records):
            scene_rows[role] = []
            for sample in record["samples"]:
                sequence = str(int(PurePosixPath(sample["file"]).stem.rsplit("-", 1)[1]))
                scene_rows[role].append({"sequence": sequence,
                    "preparation": next(row for row in report["external_capture_environment"] if str(row["sequence"]) == sequence),
                    "scene": report["desktop_capture_scenes"][sequence]})
        row = {"phase": phase, "state_name": TARGET_STATE, "original_raw": left_ids, "native_raw": right_ids,
            "full_actual_control_state_original": records[0]["state"],
            "full_actual_control_state_native": records[1]["state"], "actual_scenes": scene_rows,
            "rgb_statistics": pixels(left, right, records[0]["state"])}
        row["literal_pngs"] = [png_receipt(archive, inventory, folder + "/" + TARGET_STATE + ".png", arch, role)
                              for folder, role in zip(folders, ("original", "native"))]
        matches.append(row)
    require(len(matches) == 1, "identify the one actual ARM phase carrying the retained named RGB mismatch")
    save(arch + "/offending-rgb.json", matches[0])
    emit_packet("offending_full_rgb", arch, matches[0])
    return {"phase": matches[0]["phase"], "state_name": TARGET_STATE,
            "statistics": matches[0]["rgb_statistics"],
            "proof_scope": "literal retained pixels/states only; no claim about the writer or rendering cause"}


def inspect():
    sources = verify_source()
    results = {}
    for arch, pin in PINS.items():
        (OUT / arch).mkdir()
        artifact = verify_api(arch, pin)
        emit("pinned_artifact", architecture=arch, artifact=artifact, producer_source=SOURCE)
        zipped = download(arch, pin)
        with zipfile.ZipFile(OUT / arch / "original-artifact.zip") as archive:
            inventory = inspect_zip(archive, arch)
            context, failure = inspect_seal(archive, inventory, arch, sources)
            emit("original_failure", architecture=arch, failure=failure)
            reports, receipts = phases(archive, inventory, arch)
            rgb = inspect_rgb(archive, inventory, reports, arch)
            results[arch] = {"status": "INSPECTED_FAILURE_PRESERVED", "original_job": pin["job"],
                "original_artifact": pin["artifact"], "zip": zipped, "context": context,
                "all_member_crc_sha256_and_seal_verified": True, "entries": len(inventory),
                "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
                "phases_present": [name for name, row in receipts.items() if row["present"]], "rgb": rgb}
        save(arch + "/inspection.json", results[arch])
    require(all(digest((ROOT / name).read_bytes()) == row for name, row in sources.items()),
            "read-only inspection changed a source file")
    result = {"status": "INSPECTION_COMPLETE_ORIGINAL_DIAGNOSTIC_FAILURES_PRESERVED",
        "release_ready": False, "source": SOURCE, "original_run": RUN, "original_attempt": 1,
        "inspection_source": os.environ["GITHUB_SHA"], "verified_source_files": len(sources),
        "project_imports": 0, "product_executions": 0, "compiler_executions": 0,
        "windows_registry_or_gui_calls": 0, "controller_replay_executions": 0,
        "results": results, "elapsed_seconds": time.monotonic() - START}
    save("inspection.json", result)
    emit("inspection_result", result=result)
    return result


def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.posix_spawn", "ctypes.dlopen", "winreg.")):
        raise AssertionError("external/project/Windows execution is outside this read-only inspector: " + event)


def timeout(signum, frame):
    raise TimeoutError("fixed read-only inspection exceeded 480 seconds")


if __name__ == "__main__":
    require(sys.platform.startswith("linux"), "read-only Linux inspector")
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    OUT.mkdir(exist_ok=False)
    try:
        inspect()
    except BaseException:
        save("inspection-failure.json", {"status": "INSPECTION_FAILED", "release_ready": False,
            "error": traceback.format_exc(), "elapsed_seconds": time.monotonic() - START})
        raise
    finally:
        signal.alarm(0)
