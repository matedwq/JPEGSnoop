#!/usr/bin/env python3
"""Inspect the exact retained ARM64 active-drop-stop failure; execute no project code.

The complete ZIP is bound by its API byte count/SHA256. Its complete central
directory is retained; only selected metadata are decompressed and checked
against their original CRC32 and SHA256. RGB, PNG, executable and output-blob
payloads are not read. This is not a replay or a replacement qualification.
The 512 MiB selected expansion cap is the same MAX_SELECTED_BYTES used by the
approved tests/P7UiEvidenceExtraction.py at f39ff012d5607e965f8488cd691f45aede4c8748.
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
SOURCE = "6a1120d8450ddd5f404ed5cfab4a6072c38a32d2"
SOURCE_TREE = "b58c5b20957e89604f33ff17404831a78bc77ccf"
RUN, JOB = 49881042943, 153728999199
JOB_NAME = "ordinary_ui (windows-11-arm, ARM64, arm64, arm64)"
ARTIFACT, ARTIFACT_NAME = 17044387178, "final-ui-ARM64"
ZIP_BYTES = 946570987
ZIP_SHA = "35eca0378961b5bd1e33cd545d4bd8f8e4f8f4a805754ec73abbc82adf1ada0a"
BRANCH = "P7_UI_Active_Drop_Inspection"
NEW_FILES = (".github/workflows/ui-active-drop-inspection.yml",
             "tests/P7UiActiveDropInspection.py")
ZIP_LIMIT, ENTRY_LIMIT = 1024**3, 20000  # Producer upload log reports 4202 files.
SELECTED_LIMIT = 512 * 1024**2
API_LIMIT, JSON_LIMIT, RAW_PRINT_LIMIT = 4 * 1024**2, 128 * 1024**2, 1024**2
PHASE = "active-drop-stop"
MODE = "batch-drop-stop"
CANDIDATE = {"bytes": 2358784, "sha256": "13bfda3f6f5707a3a10f5e5980c9162a4fc3766f5898ff400b2cb11cc783134f"}
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_ui_active_drop_inspection"
START = time.monotonic()
EMITTED = 0
FIXED_TARGETS = (
    "observe-active-drop-stop.log", "desktop-active-drop-stop.jsonl",
    "environment-active-drop-stop.json", "build.json", "candidate-selection.json",
    "shell-environment/owner.json",
)
EXPECTED_TARGETS = FIXED_TARGETS + tuple(
    name for role in ("original", "native") for name in (
        role + "/batch-drop-stop/report.json",
        role + "/batch-drop-stop/batch-drop/inventory.json",
        "shell-environment/roles/" + role + "/batch-drop-stop/role.json",
    )
)
METADATA_SUFFIXES = (".json", ".jsonl", ".log", ".txt", ".utf8")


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


def selected_name(name):
    if name in FIXED_TARGETS:
        return True
    if not name.endswith(METADATA_SUFFIXES):
        return False
    return any(name.startswith(prefix) for role in ("original", "native") for prefix in (
        role + "/batch-drop-stop/",
        "shell-environment/roles/" + role + "/batch-drop-stop/",
    ))


def inspect_zip(archive):
    entries = archive.infolist()
    expanded = sum(row.file_size for row in entries)
    require(0 < len(entries) <= ENTRY_LIMIT, "ZIP entry-count budget")
    names, folded, result = set(), set(), {}
    selected_bytes = 0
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
        require(0 <= row.header_offset < ZIP_BYTES and 0 <= row.compress_size <= ZIP_BYTES,
                "central-directory entry outside the bound archive")
        selected = not row.is_dir() and selected_name(row.filename)
        if selected:
            selected_bytes += row.file_size
        result[row.filename] = {
            "bytes": row.file_size, "compressed_bytes": row.compress_size,
            "crc32": f"{row.CRC:08x}", "directory": row.is_dir(), "selected": selected,
            "compression": row.compress_type, "header_offset": row.header_offset,
            "crc_checked": False,
        }
    save("zip-inventory.json", result)
    central = {
        "entries": len(entries), "expanded_bytes_reported_not_decompressed": expanded,
        "selected_members": sum(row["selected"] for row in result.values()),
        "selected_expanded_bytes": selected_bytes, "selected_limit": SELECTED_LIMIT,
        "expected_targets": {name: result.get(name) for name in EXPECTED_TARGETS},
        "all_member_crc_checked": False,
    }
    save("central-directory-summary.json", central)
    emit("central_directory", **central)
    require(0 < selected_bytes <= SELECTED_LIMIT, "selected metadata expansion budget; nothing truncated")
    require(all(name in result and result[name]["selected"]
                for name in ("observe-active-drop-stop.log", "build.json", "candidate-selection.json")),
            "primary log or source/candidate metadata is absent")
    return result, central


def copy_selected(archive, inventory):
    selected = {}
    for name, row in inventory.items():
        if not row["selected"]:
            continue
        target = OUT / "selected" / name
        require(target.resolve().is_relative_to(OUT / "selected"), "selected destination escaped")
        target.parent.mkdir(parents=True, exist_ok=True)
        count, crc, checksum = 0, 0, hashlib.sha256()
        with archive.open(name, "r") as source, target.open("xb") as output:
            while True:
                chunk = source.read(1024**2)
                if not chunk:
                    break
                count += len(chunk)
                require(count <= row["bytes"], "selected member exceeds declared size")
                crc = binascii.crc32(chunk, crc)
                checksum.update(chunk)
                output.write(chunk)
        require(count == row["bytes"] and f"{crc & 0xffffffff:08x}" == row["crc32"],
                "selected member CRC/byte mismatch: " + name)
        selected[name] = {"bytes": count, "sha256": checksum.hexdigest(), "crc32": row["crc32"],
                          "crc_checked": True}
    save("selected-identities.json", selected)
    return selected


def read_selected(name, identities, cap=JSON_LIMIT):
    require(name in identities and identities[name]["bytes"] <= cap, "selected read cap: " + name)
    raw = (OUT / "selected" / name).read_bytes()
    require(digest(raw) == {key: identities[name][key] for key in ("bytes", "sha256")},
            "selected bytes changed: " + name)
    return raw


def json_summary(value):
    # Exact files are retained separately. This is only a size-bounded projection,
    # not a qualification result or a replacement for any original comparison.
    if isinstance(value, dict):
        summary = {key: item for key, item in value.items() if not isinstance(item, (dict, list))}
        summary["all_keys"] = sorted(value)
        for key, item in value.items():
            if not isinstance(item, (dict, list)):
                continue
            encoded = json.dumps(item, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
            summary[key] = {"kind": type(item).__name__, "items": len(item), "canonical_json": digest(encoded)}
            if key == "states" and isinstance(item, dict):
                summary[key]["names"] = sorted(item)
            elif key == "batch_drop" and isinstance(item, dict):
                summary[key]["scalar_fields"] = {
                    k: v for k, v in item.items() if not isinstance(v, (dict, list))
                }
                summary[key]["all_keys"] = sorted(item)
        return summary
    return {"kind": type(value).__name__, "canonical_json":
            digest(json.dumps(value, ensure_ascii=True, sort_keys=True).encode("ascii"))}


def no_external_execution(event, args):
    if event == "subprocess.Popen" or event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn"):
        raise AssertionError("external process execution is forbidden in this retained metadata inspection: " + event)


def raw_log(name, raw):
    text = raw.decode("utf-8", errors="strict")
    chunks = max(1, (len(text) + 1999) // 2000)
    emit("raw_file", member=name, identity=digest(raw), encoding="UTF-8", chunks=chunks,
         reconstruction="concatenate raw_utf8 fields in chunk order; then UTF-8 encode")
    for index in range(chunks):
        emit("raw_chunk", member=name, chunk=index, raw_utf8=text[index * 2000:(index + 1) * 2000])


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
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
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
    require(tree["sha"] == SOURCE_TREE and tree["truncated"] is False, "complete pinned source tree")
    blobs = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(blobs) == 871 and len({row["path"] for row in blobs}) == 871, "original tracked source count")
    sources = {}
    for row in blobs:
        name = safe_name(row["path"])
        path = ROOT / name
        require(row["mode"] in ("100644", "100755") and name not in NEW_FILES
                and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                "source file path/mode binding")
        raw = path.read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == row["sha"],
                "checked-out original Git blob differs: " + name)
        sources[name] = digest(raw)
    save("api-binding.json", {"inspection_commit": commit, "comparison": comparison, "run": run,
                             "job": job, "artifact": artifact, "source_tree": tree})
    save("source-identities.json", sources)
    emit("api_binding", original_run=RUN, attempt=1, original_head=SOURCE, original_tree=SOURCE_TREE,
         job=JOB, artifact=artifact, inspection_head=controller, verified_source_files=len(sources),
         inspector_sources={name: digest((ROOT / name).read_bytes()) for name in NEW_FILES})
    zipped = download()
    with zipfile.ZipFile(OUT / "original-artifact.zip") as archive:
        inventory, central = inspect_zip(archive)
        identities = copy_selected(archive, inventory)
    # Print the retained primary error before optional metadata interpretation.
    phase_raw = read_selected("observe-active-drop-stop.log", identities, RAW_PRINT_LIMIT)
    raw_log("observe-active-drop-stop.log", phase_raw)
    build = parse(read_selected("build.json", identities))
    selection = parse(read_selected("candidate-selection.json", identities))
    require(build["candidate_commit"] == SOURCE and build["arch"] == "ARM64"
            and build["native"]["exe"] == CANDIDATE, "original build metadata source/candidate binding")
    require(selection["commit"] == SOURCE and selection["arch"] == "ARM64"
            and selection["exe"] == CANDIDATE and selection["release_ready"] is False,
            "original selected-candidate metadata binding")
    require(isinstance(build["support"], dict) and build["support"], "original support metadata absent")
    for name, identity in build["support"].items():
        require(name in sources and sources[name] == identity, "original UI support source identity: " + name)
    summaries = {}
    for name in EXPECTED_TARGETS:
        if name in identities and name.endswith(".json"):
            summaries[name] = json_summary(parse(read_selected(name, identities)))
    for name, identity in sources.items():
        require(digest((ROOT / name).read_bytes()) == identity, "inspection changed original source: " + name)
    result = {
        "status": "READ_ONLY_UI_METADATA_INSPECTION_COMPLETE",
        "release_ready": False, "original_failure_not_reclassified": True,
        "original_run": RUN, "original_attempt": 1, "original_head": SOURCE, "original_tree": SOURCE_TREE,
        "original_job": JOB, "original_job_result": job["conclusion"],
        "artifact_id": ARTIFACT, "artifact_name": ARTIFACT_NAME, "zip": zipped,
        "whole_zip_sha256_verified": True, "central_directory_entries": central["entries"],
        "total_expanded_bytes_reported_only": central["expanded_bytes_reported_not_decompressed"],
        "selected_files": len(identities), "selected_bytes": sum(row["bytes"] for row in identities.values()),
        "selected_crc_and_sha256_verified": True, "all_member_crc_checked": False,
        "source_files_verified_before_and_after": len(sources),
        "expected_targets_missing": [name for name in EXPECTED_TARGETS if name not in identities],
        "original_candidate_metadata": CANDIDATE,
        "candidate_PE_payload_read": False,
        "project_module_imports": 0, "product_executions": 0, "compiler_executions": 0,
        "qualification_or_replay_calls": 0, "external_process_executions": 0,
        "elapsed_seconds": time.monotonic() - START,
        "scope": "Retained primary phase log and metadata only; no UI, image comparison, product execution, or qualification",
        "summaries": summaries,
    }
    save("inspection.json", result)
    emit("inspection_result", report_file="_ui_active_drop_inspection/inspection.json", result=result)


def timeout(signum, frame):
    raise TimeoutError("fixed 480-second retained UI metadata inspection deadline")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=False)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    sys.addaudithook(no_external_execution)
    try:
        inspect()
    except Exception:
        failure = {"status": "FAIL_UI_METADATA_INSPECTION", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        signal.alarm(0)
