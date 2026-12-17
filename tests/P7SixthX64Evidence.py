#!/usr/bin/env python3
"""Read the retained sixth x64 comparison failure without executing any product.

The producer job remains failed. All original ZIP bytes and members are checked.
Literal diagnostic text is emitted with complete-file byte/SHA identities;
missing or unprinted files are recorded. No UI gate is replayed or reclassified.
"""
import argparse
import base64
import binascii
import hashlib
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
RUN = 49965373458
PRODUCER_BRANCH = "P7_Final_Candidate"
BRANCH = "P7_Sixth_X64_Evidence"
NEW_FILES = (".github/workflows/sixth-x64-evidence.yml",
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
    require([row["sha"] for row in commit["parents"]] == [SOURCE],
            "reader must be a direct child of the exact producer")
    comparison = api(base + "/compare/" + SOURCE + "..." + os.environ["GITHUB_SHA"])
    require(comparison["total_commits"] == 1 and comparison["status"] == "ahead",
            "reader commit count")
    require({row["filename"]: row["status"] for row in comparison["files"]}
            == {name: "added" for name in NEW_FILES},
            "only the two reader support files may differ")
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
        require(name not in NEW_FILES and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "source path binding")
        raw = path.read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
                == row["sha"], "checked-out producer blob differs: " + name)
        sources[name] = digest(raw)
    save("producer-source-before.json", sources)
    emit("source_verified", source=SOURCE, source_tree=SOURCE_TREE,
         files=len(sources), support_additions=list(NEW_FILES),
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
        target = OUT / "x64/selected" / name
        require(target.resolve().is_relative_to(OUT / "x64/selected"), "selected path escaped")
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


def inspect():
    sources = verify_source()
    (OUT / "x64").mkdir()
    job = verify_api()
    archive_identity = download("x64", PIN)
    archive_path = OUT / "x64/original-artifact.zip"
    with zipfile.ZipFile(archive_path) as archive:
        inventory = inspect_zip(archive)
        primary = [name for name in inventory
                   if PurePosixPath(name).name == "comparison.json"]
        require(len(primary) == 1, "one complete retained comparison.json")
        # The complete comparison is the first text payload. The full inventory
        # stays in the artifact so its thousands of rows cannot hide that payload.
        comparison_raw = read_member(archive, inventory, primary[0], retain=True)
        require(len(comparison_raw) <= TEXT_BUDGET, "complete comparison text budget")
        emit_literal_text(primary[0], comparison_raw)
        inventory_path = OUT / "x64/full-stream-inventory.json"
        emit("retained_full_member_inventory", architecture="x64",
             path="x64/full-stream-inventory.json", identity=digest(inventory_path.read_bytes()),
             entries=len(inventory), full_inventory_retained=True,
             inventory_rows_printed=False, reason="fixed stdout budget reserved for complete diagnostic texts")
        wanted = ("environment-startup-shell.json",
                  "shell-environment/owner.json",
                  "shell-environment/startup/admission.json",
                  "shell-environment/startup/seed.json",
                  "shell-environment/canonical.json",
                  "shell-environment/verification.json",
                  "caret-environment.json", "build.json", "candidate-selection.json")
        presence = {key: [name for name in inventory if name == key or name.endswith("/" + key)]
                    for key in wanted}
        packet("requested_receipt_presence", "x64", presence)

        def priority(name):
            if name == primary[0]:
                return (0, name)
            if PurePosixPath(name).name.startswith("observe-") and name.endswith(".log"):
                return (1, name)
            if any(name in paths for paths in presence.values()):
                return (2, name)
            if "/shell-environment/startup/" in "/" + name:
                return (3, name)
            if "caret" in name.lower() or "environment" in name.lower():
                return (4, name)
            if name.endswith(".log"):
                return (5, name)
            return (6, name)

        texts = sorted((name for name, row in inventory.items()
                        if not row["directory"] and PurePosixPath(name).suffix in (".log", ".json")),
                       key=priority)
        selected = {primary[0]: member_identity(inventory, primary[0])}
        omitted, spent = {}, len(comparison_raw)
        for name in texts:
            if name == primary[0]:
                continue
            identity = member_identity(inventory, name)
            if identity["bytes"] > JSON_LIMIT or spent + identity["bytes"] > TEXT_BUDGET:
                omitted[name] = {**identity, "reason": "fixed complete-file stdout byte budget",
                                 "retained_in_original_zip": True}
                continue
            raw = read_member(archive, inventory, name, retain=True)
            try:
                raw.decode("utf-8-sig", errors="strict")
            except UnicodeDecodeError:
                omitted[name] = {**identity, "reason": "not valid UTF-8",
                                 "retained_in_original_zip": True}
                continue
            emit_literal_text(name, raw)
            spent += len(raw)
            selected[name] = identity
        save("x64/text-emission.json", {"selected": selected, "omitted": omitted,
             "raw_text_bytes": spent, "budget": TEXT_BUDGET, "presence": presence})
        packet("text_emission_inventory", "x64", {"selected": selected, "omitted": omitted,
               "raw_text_bytes": spent, "budget": TEXT_BUDGET, "presence": presence})
    after = {}
    for name, expected in sources.items():
        path = ROOT / name
        require(path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "producer source path changed")
        after[name] = digest(path.read_bytes())
        require(after[name] == expected, "producer source mutated: " + name)
    save("producer-source-after.json", after)
    result = {"status": "READ_ONLY_X64_EVIDENCE_EXTRACTED", "release_ready": False,
        "producer_run": RUN, "producer_job": PIN["job"],
        "producer_job_conclusion": job["conclusion"], "source": SOURCE,
        "source_tree": SOURCE_TREE, "source_files_unchanged": len(after),
        "archive": archive_identity,
        "member_count": len(inventory), "complete_archive_crc_and_sha_verified": True,
        "literal_text_files": len(selected), "unprinted_text_files": len(omitted),
        "product_executions": 0, "gate_replays": 0, "original_failure_reclassified": False}
    save("inspection.json", result)
    emit("inspection", **result)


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
    try:
        inspect()
    except BaseException:
        failure = {"status": "FAIL_READ_ONLY_X64_EVIDENCE", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        save("selected-members-read.json", READ_MEMBERS)
        signal.alarm(0)
