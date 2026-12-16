#!/usr/bin/env python3
"""Read one pinned, already failed ARM64 artifact; never execute its contents.

20,000 entries is a storage bound, not a qualification threshold: the fixed
72 jpeg-1 calls and eight jpeg-128 warmups alone retain 10,320 per-input reports.
The original FAIL, bytes, counters and timing decisions are never changed.
"""
import binascii
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import signal
import stat
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "matedwq/JPEGSnoop"
SOURCE = "b262158942cc151bc7e8a87a53e591ad3aed1811"
SOURCE_TREE = "412f4761f8f2aa67419d77a26700bdc374461a67"
RUN = 49866208742
JOB = 153664151298
JOB_NAME = "profile (windows-11-arm, ARM64, arm64, arm64)"
ARTIFACT = 17031837713
ARTIFACT_NAME = "final-profile-ARM64"
ZIP_BYTES = 135261146
ZIP_SHA = "c30090a1132fdcc880378a682a1fcbe0096ffb9822c8e1c5e0eb6e490894d88b"
BRANCH = "P7_Final_Evidence_Inspection"
NEW_FILES = (".github/workflows/final-evidence-inspection.yml", "tests/P7FinalEvidenceInspection.py")
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 1024**3, 2 * 1024**3, 20000
API_LIMIT, RAW_PRINT_LIMIT = 4 * 1024**2, 1024**2
STEM = "timing/jpeg-128/b0-p0-s0"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_evidence_inspection"
START = time.monotonic()
EMITTED = 0


def require(condition, description):
    if not condition:
        raise AssertionError(description)


def digest(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def save(name, value):
    path = OUT / name
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")


def emit(kind, **value):
    global EMITTED
    raw = json.dumps({"kind": kind, **value}, ensure_ascii=True, separators=(",", ":"))
    EMITTED += len(raw)
    require(EMITTED <= 2 * 1024**2, "bounded readable log exceeded")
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


def download():
    route = "/repos/" + REPO + "/actions/artifacts/" + str(ARTIFACT) + "/zip"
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
    with OPENER.open(request, timeout=30) as response, (OUT / "original-artifact.zip").open("xb") as output:
        require(response.status == 200, "archive download status")
        length = response.headers.get("Content-Length")
        if length is not None:
            require(int(length) == ZIP_BYTES, "archive HTTP size differs")
        while True:
            chunk = response.read(1024**2)
            if not chunk:
                break
            count += len(chunk)
            require(count <= ZIP_BYTES <= ZIP_LIMIT, "archive download exceeds pinned size")
            output.write(chunk)
            checksum.update(chunk)
    require(count == ZIP_BYTES and checksum.hexdigest() == ZIP_SHA, "archive bytes/SHA256 differ")
    return {"bytes": count, "sha256": checksum.hexdigest()}


def inspect_zip(archive):
    entries = archive.infolist()
    expanded = sum(row.file_size for row in entries)
    emit("central_directory", entries=len(entries), expanded_bytes=expanded,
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
    save("zip-inventory.json", result)
    return result


def read_member(archive, inventory, name, cap=4 * 1024**2):
    require(name in inventory and not inventory[name]["directory"], "required member absent: " + name)
    require(inventory[name]["bytes"] <= cap, "selected text/JSON member cap: " + name)
    raw = archive.read(name)
    require(digest(raw) == {key: inventory[name][key] for key in ("bytes", "sha256")}, "member changed")
    return raw


def raw_log(name, raw):
    text = raw.decode("utf-8", errors="strict")
    chunks = max(1, (len(text) + 1999) // 2000)
    emit("raw_file", member=name, identity=digest(raw), encoding="UTF-8", chunks=chunks,
         reconstruction="concatenate raw_utf8 fields in chunk order; then UTF-8 encode")
    for index in range(chunks):
        emit("raw_chunk", member=name, chunk=index, raw_utf8=text[index * 2000:(index + 1) * 2000])


def summary_observation(value):
    keys = ("status", "exe", "workers", "repair", "instrumented_training", "completion_limit_seconds",
            "setup_closed_seconds", "start_observed_seconds", "measurement", "exit_code", "failure_exit_code",
            "profile_restored", "default_directory_restored", "failure_source_unchanged",
            "failure_database_unchanged", "error", "failure_log_error", "partial_evidence_error")
    result = {key: value[key] for key in keys if key in value}
    result["inventories"] = {key: {"present": key in value, "entries": len(value[key]) if key in value else None,
        "bytes": sum(row["bytes"] for row in value[key].values()) if key in value else None}
        for key in ("source", "exports", "logs", "partial_exports", "partial_logs")}
    return result


def inspect():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "inspection repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "inspection branch/event")
    controller = os.environ["GITHUB_SHA"]
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + controller)
    require([row["sha"] for row in commit["parents"]] == [SOURCE], "inspection parent changed")
    comparison = api(base + "/compare/" + SOURCE + "..." + controller)
    require(comparison["total_commits"] == 1 and comparison["status"] == "ahead", "inspection commit count")
    require({row["filename"]: row["status"] for row in comparison["files"]} == {name: "added" for name in NEW_FILES},
            "inspection changes more than its two support files")
    run = api(base + "/actions/runs/" + str(RUN))
    artifact = api(base + "/actions/artifacts/" + str(ARTIFACT))
    job = api(base + "/actions/jobs/" + str(JOB))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE, "original run binding")
    require(run["head_branch"] == "P7_Final_Candidate" and run["event"] == "push"
            and run["path"] == ".github/workflows/final-native-candidate.yml", "original workflow binding")
    require(run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original tree/repository binding")
    require(job["id"] == JOB and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == JOB_NAME, "original job binding")
    require(job["status"] == "completed" and job["conclusion"] == "failure", "inspect only completed failed job")
    require(artifact["id"] == ARTIFACT and artifact["name"] == ARTIFACT_NAME
            and artifact["size_in_bytes"] == ZIP_BYTES and artifact["digest"] == "sha256:" + ZIP_SHA
            and artifact["expired"] is False, "artifact metadata binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
            "head_repository_id": 1445577784, "head_branch": "P7_Final_Candidate", "head_sha": SOURCE},
            "artifact original source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base + "/actions/artifacts/" + str(ARTIFACT) + "/zip",
            "archive API route changed")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact outside completed job lifetime")
    save("api-binding.json", {"inspection_commit": commit, "comparison": comparison, "run": run, "job": job, "artifact": artifact})
    emit("api_binding", original_run=RUN, attempt=1, original_head=SOURCE, original_tree=SOURCE_TREE,
         job=JOB, artifact=artifact, inspection_head=controller,
         inspector_sources={name: digest((ROOT / name).read_bytes()) for name in NEW_FILES})
    zipped = download()
    with zipfile.ZipFile(OUT / "original-artifact.zip") as archive:
        inventory = inspect_zip(archive)
        report_raw = read_member(archive, inventory, "report.json")
        report = parse(report_raw)
        source_raw = read_member(archive, inventory, "sources.json")
        sources = parse(source_raw)
        require(len(sources) == 867, "original tracked source count")
        for name, expected in sources.items():
            safe_name(name)
            path = ROOT / name
            require(name not in NEW_FILES and path.is_file() and not path.is_symlink()
                    and path.resolve().is_relative_to(ROOT), "source path binding")
            require(digest(path.read_bytes()) == expected, "original source bytes differ: " + name)
        require(report["commit"] == SOURCE and report["arch"] == "ARM64" and report["release_ready"] is False
                and report["scope"] == "FRESH_UNMODIFIED_NATIVE_PRODUCT_PGO", "retained report source binding")
        observation_name = STEM + "/observation.json"
        observation = parse(read_member(archive, inventory, observation_name, RAW_PRINT_LIMIT))
        targets = [observation_name, STEM + ".job.json", STEM + ".controller.log", STEM + ".desktop.jsonl",
                   STEM + "/stdout.log", STEM + "/stderr.log"]
        optional = STEM + "/failure-log.txt"
        if optional in inventory:
            targets.append(optional)
        else:
            require(bool(observation.get("failure_log_error")), "missing failure log has no retained read error")
        require(sum(inventory[name]["bytes"] for name in targets if name in inventory) <= RAW_PRINT_LIMIT, "raw text log cap")
        for name in targets:
            raw_log(name, read_member(archive, inventory, name, RAW_PRINT_LIMIT))
        emit("optional_member", member=optional, present=optional in inventory,
             retained_error=observation.get("failure_log_error"))
        job_raw = parse(read_member(archive, inventory, STEM + ".job.json"))
        require(job_raw["workers"] == 128 and job_raw["repair"] is False
                and job_raw["training_diagnostics"] is False, "failed invocation parameters differ")
        require(observation["source"] == job_raw["fixture"]["inputs"], "failed invocation input identity")
        require(observation["exe"] == report["executables"]["reference"], "failed invocation was not reference")
        require(inventory["reference/JPEGsnoop.exe"]["sha256"] == observation["exe"]["sha256"]
                and inventory["reference/JPEGsnoop.exe"]["bytes"] == observation["exe"]["bytes"], "reference payload identity")
        warmup = []
        for position in range(4):
            for repeat in range(2):
                name = f"timing/jpeg-128/b-1-p{position}-s{repeat}/observation.json"
                value = parse(read_member(archive, inventory, name))
                warmup.append({"member": name, "identity": {key: inventory[name][key] for key in ("bytes", "sha256")},
                               "observation": summary_observation(value)})
        stages = {"status": report["status"], "error": report.get("error"),
            "training": {name: summary_observation(value) for name, value in report.get("training", {}).items()},
            "holdout": {name: {role: summary_observation(value) for role, value in roles.items()}
                        for name, roles in report.get("holdout", {}).items()},
            "timing": {name: {"status": value.get("status"), "saved_invocations": value["invocations"],
                "completed_blocks": len(value["blocks"]), "warmup_rows": len(value["warmup"])}
                for name, value in report.get("performance", {}).items()}}
        emit("report_stages", member="report.json", identity=digest(report_raw), stages=stages)
        emit("adjacent_warmup_metadata", observations=warmup)
        require(report["status"] == observation["status"] == "FAIL", "original failed status unexpectedly changed")
        require("('analysis view count', 0)" in observation["error"] and "full_analysis_text" in observation["error"],
                "raw cause differs from pinned completed-log finding")
        result = {"status": "INSPECTION_COMPLETE_ORIGINAL_FAILURE_PRESERVED", "release_ready": False,
            "product_executions": 0, "project_test_imports": 0, "replay_executions": 0, "compiler_executions": 0,
            "original_status": report["status"], "original_run": RUN, "original_attempt": 1, "original_head": SOURCE,
            "inspection_head": controller, "artifact_id": ARTIFACT, "zip": zipped,
            "entries": len(inventory), "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
            "all_member_crc_and_sha256_verified": True, "extracted_members": 0,
            "inventory": digest((OUT / "zip-inventory.json").read_bytes()),
            "original_sources": {"member": "sources.json", "identity": digest(source_raw), "verified_files": len(sources)},
            "failed_member": observation_name, "failed_observation": summary_observation(observation),
            "optional_failure_log_present": optional in inventory, "stages": stages, "warmup": warmup,
            "elapsed_seconds": time.monotonic() - START}
        save("inspection.json", result)
        emit("inspection_result", report_file="_evidence_inspection/inspection.json", result=result)


def timeout(signum, frame):
    raise TimeoutError("fixed 480-second evidence inspection deadline")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=False)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    try:
        inspect()
    except Exception:
        failure = {"status": "FAIL_EVIDENCE_INSPECTION", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        signal.alarm(0)
