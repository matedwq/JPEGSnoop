#!/usr/bin/env python3
"""Read the fixed failed DIB archive and analyze retained observations only.

The producer and its original native/Linux FAIL reports remain unchanged.
This reader never calls producer.replay()/binding(), alters GITHUB_* values,
runs a product/compiler, or takes a new capture. Pure retained-byte validators
are imported from the genuine detached producer checkout.
"""
import argparse
import ast
import base64
import binascii
import ctypes  # Preload Python's own ctypes module; no Windows APIs are used.
import hashlib
import importlib.util
import itertools
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import signal
import stat
import struct
import sys
import tarfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from PIL import Image, ImageChops

sys.dont_write_bytecode = True
REPO = "matedwq/JPEGSnoop"
SOURCE = "d26d6bb8d16bb2ec6d5cb09a343c682278b90324"
SOURCE_TREE = "2989ef606e20c3127072d8d6d4844a6c51f42e49"
SOURCE_PARENT = "b9cd2d337f6834ee56255e5386bdd645b9597b70"
SOURCE_FILES = 883
ORIGINAL_PIN = "a3b71686340c479512bf4e1a47ba5fc873fcc6d7"
RUN = 49945961907
PRODUCER_BRANCH = "P7_Shell_Borrowed_Dib_Observation"
PRODUCER_WORKFLOW = ".github/workflows/shell-icon-boundary-diagnostic.yml"
BRANCH = "P7_Borrowed_Dib_Retained_Analysis"
NEW_FILES = (".github/workflows/borrowed-dib-retained-analysis.yml",
             "tests/P7BorrowedDibRetainedAnalysis.py")
CONTROLLER = "tests/ShellIconBoundaryDiagnostic.py"
CONTROLLER_IDENTITY = {"bytes": 139650,
    "sha256": "2055eebdd49a1cb45a25d2e3bdd941d775ef424e2373320384da37d4e0e699bc"}
PINS = {
    "native": {"job": 153945622824, "job_name": "fixed_x64_observation", "conclusion": "failure",
        "artifact": 17067433831, "artifact_name": "shell-icon-boundary-x64", "zip_bytes": 13275469,
        "zip_sha256": "119532934ced35685025a779c8aaa6278b02762ddb113a44e485a9e940c498f6"},
    "linux": {"job": 153948796673, "job_name": "independent_replay", "conclusion": "failure",
        "artifact": 17066354795, "artifact_name": "shell-icon-boundary-linux-replay", "zip_bytes": 891,
        "zip_sha256": "4911cb632030281af4a86cc9d2411e68cfcfe36e55167224b8bdf4d43b36c3a9"},
    "guards": {"job": 153945622824, "job_name": "fixed_x64_observation", "conclusion": "failure",
        "artifact": 17067607738, "artifact_name": "shell-icon-boundary-preflight", "zip_bytes": 4717,
        "zip_sha256": "39ffceecac8d35f3c512756e1f996612d3539db77cd148ead3308c57f5fa6737"},
}
EXPECTED_EXES = {
    "A": {"bytes": 4721664, "sha256": "c6ae03fcc4d78bdde528e306d66020014f925b6bca8d9f314a412b1dc36e8d8a"},
    "B": {"bytes": 2583552, "sha256": "da5116f46011d81983edc85a6cc2eb0a563d6cfaf2598cc6cc07eb0fc3bb05ba"},
}
ORDER = (("A1", "A"), ("B1", "B"), ("B2", "B"), ("A2", "A"))
STATES = ("frame-before", "open-1-initial", "open-2-initial", "open-2-after-diagnostic", "frame-after")
SCOPE = "SCOPED_RETAINED_OBSERVATION_ANALYSIS"
ROOT = Path(__file__).resolve().parents[1]
OUT = None
PRODUCER = None
API_LIMIT = 4 * 1024**2
JSON_LIMIT = 64 * 1024**2
ZIP_LIMIT = 32 * 1024**2
ENTRY_LIMIT = 2048
PRINT_LIMIT = 2 * 1024**2
PACKET_LIMIT = 131072
PACKETS_LIMIT = 1048576
START = time.monotonic()
EMITTED = 0
CONTEXT_KEYS = ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT",
                "GITHUB_REF_NAME", "GITHUB_EVENT_NAME", "GITHUB_WORKSPACE")
GITHUB_CONTEXT = {key: os.environ.get(key) for key in CONTEXT_KEYS}
MODULE = None
STATE = {"schema": "borrowed-dib-retained-analysis-v1", "scope": SCOPE,
    "status": "SCOPED_ANALYSIS_NOT_STARTED", "release_ready": False,
    "producer_outcome_not_reclassified": True, "full_replay_invocations": 0,
    "product_executions": 0, "compiler_executions": 0, "new_captures": 0,
    "original_helper_unchanged": True, "roles": {}, "pairs": []}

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


def identity(path):
    return digest(path.read_bytes())

def producer_binding():
    # Data from the independently verified original API, never a fake runtime binding.
    return {"repository": REPO, "controller_commit": SOURCE, "controller_tree": SOURCE_TREE,
            "run_id": RUN, "run_attempt": 1, "arch": "x64"}

def literal_assignment(path, name):
    tree = ast.parse(path.read_bytes(), filename=str(path))
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == name]
    require(len(values) == 1, "one source literal: " + name)
    return ast.literal_eval(values[0])

def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()

def tree_rows(tree, expected_count=None):
    require(tree["truncated"] is False, "complete Git tree")
    require(all(row["type"] in ("tree", "blob") for row in tree["tree"]), "no unbound gitlinks")
    rows = {}
    for row in tree["tree"]:
        if row["type"] != "blob":
            continue
        name = safe_name(row["path"])
        require(name not in rows and row["mode"] in ("100644", "100755"), "unique regular source")
        rows[name] = row
    if expected_count is not None:
        require(len(rows) == expected_count, "exact tracked source count")
    return rows

def verify_sources():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "reader repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "reader branch/event")
    require(ROOT != PRODUCER and not OUT.is_relative_to(PRODUCER)
            and not PRODUCER.is_relative_to(OUT), "separate immutable source and evidence")
    reader_sha = os.environ["GITHUB_SHA"]
    require((ROOT / ".git/HEAD").read_text().strip() == reader_sha, "actual detached reader checkout")
    require((PRODUCER / ".git/HEAD").read_text().strip() == SOURCE, "actual detached producer checkout")
    base = "/repos/" + REPO
    reader_commit = api(base + "/git/commits/" + reader_sha)
    require([row["sha"] for row in reader_commit["parents"]] == [SOURCE], "two-file reader direct parent")
    commit = api(base + "/git/commits/" + SOURCE)
    require(commit["sha"] == SOURCE and commit["tree"]["sha"] == SOURCE_TREE
            and [row["sha"] for row in commit["parents"]] == [SOURCE_PARENT], "exact original producer commit")
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    rows = tree_rows(tree, SOURCE_FILES)
    current_tree = api(base + "/git/trees/" + reader_commit["tree"]["sha"] + "?recursive=1")
    current = tree_rows(current_tree, SOURCE_FILES + 2)
    require(set(current) == set(rows) | set(NEW_FILES), "exact two support additions")
    for name, row in rows.items():
        require(all(current[name][key] == row[key] for key in ("sha", "mode", "size")),
                "reader changed an inherited source: " + name)
    sources = {}
    for name, row in rows.items():
        path = PRODUCER / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(PRODUCER),
                "real producer source path")
        raw = path.read_bytes()
        require(len(raw) == row["size"] and git_blob(raw) == row["sha"], "actual producer source: " + name)
        sources[name] = digest(raw)
    for name in NEW_FILES:
        raw = (ROOT / name).read_bytes()
        require(git_blob(raw) == current[name]["sha"] and len(raw) == current[name]["size"],
                "actual reader source bytes")
    require(sources[CONTROLLER] == CONTROLLER_IDENTITY, "exact unchanged producer controller")
    script = PRODUCER / CONTROLLER
    require(literal_assignment(script, "ORDER") == ORDER and literal_assignment(script, "STATE_NAMES") == STATES
            and literal_assignment(script, "PHASE_SECONDS") == 180, "fixed inherited protocol")
    text = script.read_text()
    require(text.count("started=time.monotonic();deadline=started+PHASE_SECONDS") == 1,
            "actual producer addition expression")
    require(text.count("assert phase_record['deadline_monotonic']-phase_record['started_monotonic']==180") == 1,
            "actual original failing subtraction predicate remains unchanged")
    old_commit = api(base + "/git/commits/" + ORIGINAL_PIN)
    require(old_commit["sha"] == ORIGINAL_PIN, "frozen original source revision")
    old_tree = api(base + "/git/trees/" + old_commit["tree"]["sha"] + "?recursive=1")
    old_rows = tree_rows(old_tree)
    changed_original = {}
    for name in ("source/JPEGsnoop.cpp", "source/snoop.h", "source/JPEGsnoop.rc"):
        row = old_rows[name]
        blob = api(base + "/git/blobs/" + row["sha"])
        require(blob["sha"] == row["sha"] and blob["encoding"] == "base64", "original Git blob declaration")
        raw = base64.b64decode("".join(blob["content"].split()), validate=True)
        require(len(raw) == blob["size"] == row["size"] and git_blob(raw) == row["sha"],
                "literal frozen original modified source")
        changed_original[name] = raw
        target = OUT / "original-source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    receipt = {"reader_context": GITHUB_CONTEXT, "reader_commit": reader_commit, "reader_tree": current_tree,
        "producer_commit": commit, "producer_tree": tree, "source_identities": sources,
        "original_commit": old_commit, "original_tree": old_tree,
        "original_changed_sources": {name: digest(raw) for name, raw in changed_original.items()},
        "reader_files": {name: identity(ROOT / name) for name in NEW_FILES},
        "producer_runtime_binding_was_not_invoked": True, "environment_substitution": False}
    save("source-binding.json", receipt)
    emit("source_binding", source=SOURCE, tree=SOURCE_TREE, source_files=len(rows),
         reader=reader_sha, reader_files=len(current), receipt=identity(OUT / "source-binding.json"))
    return sources, rows, old_rows, changed_original

def import_producer():
    sys.path.insert(0, str(PRODUCER / "tests"))
    spec = importlib.util.spec_from_file_location("_retained_d26d_shell_dib", PRODUCER / CONTROLLER)
    require(spec is not None and spec.loader is not None, "producer import specification")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    require(module.ROOT == PRODUCER and module.ORDER == ORDER and module.STATE_NAMES == STATES,
            "pure functions retain actual source root and protocol")
    require(module.ui.PIN == ORIGINAL_PIN, "frozen original pin")
    for item in (module.ordinary, module.shell, module.caret_environment, module.ui):
        require(Path(item.__file__).resolve().is_relative_to(PRODUCER / "tests"),
                "all imported producer helpers come from the genuine detached checkout")
    require(identity(PRODUCER / CONTROLLER) == CONTROLLER_IDENTITY, "producer source unchanged after import")
    return module

def verify_api(arch, pin):
    base = "/repos/" + REPO
    run = api(base + "/actions/runs/" + str(RUN))
    job = api(base + "/actions/jobs/" + str(pin["job"]))
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    require(run["status"] == "completed" and run["conclusion"] == "failure"
            and run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_branch"] == PRODUCER_BRANCH and run["event"] == "push"
            and run["path"] == PRODUCER_WORKFLOW
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original source/run/workflow binding")
    require(job["id"] == pin["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == pin["job_name"]
            and job["status"] == "completed" and job["conclusion"] == pin["conclusion"],
            "only the exact completed original diagnostic job")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == pin["artifact_name"]
            and artifact["size_in_bytes"] == pin["zip_bytes"]
            and artifact["digest"] == "sha256:" + pin["zip_sha256"] and artifact["expired"] is False,
            "artifact size/SHA/name binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
        "head_repository_id": 1445577784, "head_branch": PRODUCER_BRANCH, "head_sha": SOURCE},
        "artifact producer source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base
            + "/actions/artifacts/" + str(pin["artifact"]) + "/zip", "artifact API route")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact job lifetime")
    save(arch + "/api-binding.json", {"run": run, "job": job, "artifact": artifact})
    emit("pinned_artifact", architecture=arch, job=pin["job"], artifact=pin["artifact"],
         bytes=pin["zip_bytes"], sha256=pin["zip_sha256"], source=SOURCE, attempt=1,
         producer_conclusion=job["conclusion"])
    return job




def extract_all(channel, pin):
    folder = OUT / channel
    folder.mkdir()
    verify_api(channel, pin)
    archive_identity = download(channel, pin)
    destination = folder / "extracted"
    destination.mkdir()
    inventory, identities = {}, {}
    with zipfile.ZipFile(folder / "original-artifact.zip") as archive:
        entries = archive.infolist()
        require(0 < len(entries) <= ENTRY_LIMIT, "complete ZIP entry cap")
        names, folded = set(), set()
        for entry in entries:
            require(entry.orig_filename == entry.filename, "ZIP filename normalization")
            name = safe_name(entry.filename, entry.is_dir())
            require(name not in names and name.casefold() not in folded, "unique safe ZIP names")
            names.add(name); folded.add(name.casefold())
            mode = stat.S_IFMT(entry.external_attr >> 16)
            require(mode in (0, stat.S_IFREG, stat.S_IFDIR), "no ZIP symlinks or special files")
            require(not (entry.flag_bits & 1) and entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    "unencrypted supported ZIP compression")
            require(0 <= entry.file_size <= JSON_LIMIT and (not entry.is_dir() or entry.file_size == 0),
                    "original per-member bound")
            require(0 <= entry.header_offset < pin["zip_bytes"]
                    and 0 <= entry.compress_size <= pin["zip_bytes"], "central archive bounds")
            inventory[name] = {"archive_name": entry.filename, "bytes": entry.file_size,
                "compressed_bytes": entry.compress_size, "crc32": f"{entry.CRC:08x}",
                "directory": entry.is_dir(), "compression": entry.compress_type,
                "header_offset": entry.header_offset, "crc_checked": False}
        files = {name: row for name, row in inventory.items() if not row["directory"]}
        require(len(files) <= (514 if channel == "native" else 1), "fixed producer file-count bound")
        expanded = sum(row["bytes"] for row in files.values())
        # Original producer seal caps payload at 512 MiB; its seal and replay are additional metadata.
        require(expanded <= (640 * 1024**2 if channel == "native" else JSON_LIMIT), "fixed expansion bound")
        for name in inventory:
            require(all(str(parent) not in files for parent in PurePosixPath(name).parents
                        if str(parent) != "."), "ZIP file/directory prefix collision")
        save(channel + "/central-inventory.json", inventory)
        for name, row in inventory.items():
            target = destination / name
            require(target.resolve().is_relative_to(destination), "bounded extraction target")
            crc, count, checksum = 0, 0, hashlib.sha256()
            if row["directory"]:
                target.mkdir(parents=True, exist_ok=True)
                with archive.open(row["archive_name"]) as stream:
                    require(stream.read(1) == b"", "directory is empty")
                require(row["crc32"] == "00000000", "empty directory CRC")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(row["archive_name"]) as stream, target.open("xb") as output:
                    while True:
                        piece = stream.read(1024**2)
                        if not piece:
                            break
                        count += len(piece)
                        require(count <= row["bytes"], "member exceeds central size")
                        checksum.update(piece); crc = binascii.crc32(piece, crc)
                        output.write(piece)
                require(count == row["bytes"] and f"{crc & 0xffffffff:08x}" == row["crc32"],
                        "exact member size and CRC: " + name)
                identities[name] = {"bytes": count, "sha256": checksum.hexdigest(),
                    "crc32": row["crc32"], "crc_checked": True}
            row["crc_checked"] = True
    proof = {"archive": archive_identity, "entries": len(inventory), "files": len(identities),
        "expanded_bytes": expanded, "all_member_crc_checked": True, "inventory": inventory,
        "files_identity": identities, "full_original_zip_retained": True}
    save(channel + "/archive-integrity.json", proof)
    emit("archive_integrity", channel=channel, archive=archive_identity, entries=len(inventory),
         files=len(identities), expanded_bytes=expanded, all_member_crc_checked=True,
         proof=identity(folder / "archive-integrity.json"))
    return destination, identities

def read_json(path):
    return parse(path.read_bytes())

def raw_packet(path, maximum=65536):
    raw = path.read_bytes()
    require(len(raw) <= maximum, "literal small-payload cap: " + path.name)
    return {"identity": digest(raw), "encoding": "base64", "base64": base64.b64encode(raw).decode("ascii")}

def preserve_original_results(paths):
    native_path = paths["native"] / "replay-native.json"
    linux_path = paths["linux"] / "_shell_icon_replay.json"
    expected = {
        "native": {"bytes": 1314, "sha256": "6f4817ad21786daf57ccdfa048ef117afcf43defeb2a4b9ecd7b48ced49919ee"},
        "linux": {"bytes": 1290, "sha256": "8c9871e104446aa74e7a396326a7ee2739a5cee4d5ea7f02abcbb674c2aac452"},
    }
    records = {}
    for channel, path in (("native", native_path), ("linux", linux_path)):
        require(identity(path) == expected[channel], "literal original replay outcome")
        value = read_json(path)
        require(value["status"] == "FAIL_DIAGNOSTIC_REPLAY" and value["release_ready"] is False,
                "original failed outcome must remain failed")
        require(value["binding"] == producer_binding() and value["executables"] == EXPECTED_EXES,
                "old replay binding and EXEs")
        require("phase_record['deadline_monotonic']-phase_record['started_monotonic']==180" in value["error"]
                and "AssertionError" in value["error"], "original exact failed predicate")
        records[channel] = {"member": path.name, "raw": raw_packet(path),
            "status": value["status"], "error": value["error"], "binding": value["binding"]}
    guards = read_json(paths["guards"] / "_shell_icon_preflight.json")
    require(guards["status"] == "PASS_PORTABLE_PROTOCOL_ONLY" and guards["case_count"] == 131
            and len(guards["checks"]) == 131 and guards["release_ready"] is False,
            "actual retained 131 portable controls")
    require(all(row["result"] in ("PASS", "REJECTED") for row in guards["checks"]), "retained guard results")
    STATE["original_reports"] = records
    STATE["original_guard_report"] = {"identity": identity(paths["guards"] / "_shell_icon_preflight.json"),
        "status": guards["status"], "case_count": guards["case_count"]}
    save("original-outcomes.json", {"native": records["native"], "linux": records["linux"],
        "guards": STATE["original_guard_report"], "producer_outcome_not_reclassified": True})

def describe_phase(out):
    path = out / "phase.json"
    phase = read_json(path)
    fields = ("started_monotonic", "deadline_monotonic", "finished_monotonic")
    numbers = {}
    valid = True
    for name in fields:
        value = phase.get(name)
        admitted = type(value) is float and math.isfinite(value)
        valid = valid and admitted
        numbers[name] = {"python_type": type(value).__name__, "repr": repr(value),
            "float_hex": value.hex() if type(value) is float else None, "finite_float": admitted}
    details = {"raw": raw_packet(path), "numbers": numbers,
        "old_subtraction_equals_180": None, "producer_sum_equals_deadline": None,
        "started_strictly_before_deadline": None, "finished_within_original_deadline": None,
        "no_tolerance": True, "original_failed_predicate_not_removed": True}
    if valid:
        started, deadline, finished = (phase[name] for name in fields)
        difference = deadline - started
        computed = started + 180
        details.update(old_subtraction_equals_180=difference == 180,
            producer_sum_equals_deadline=deadline == computed,
            started_strictly_before_deadline=started < deadline,
            finished_within_original_deadline=started <= finished <= deadline,
            subtraction={"repr": repr(difference), "float_hex": difference.hex()},
            exact_producer_sum={"repr": repr(computed), "float_hex": computed.hex()})
    STATE["phase_deadline_observation"] = details
    save("phase-deadline-observation.json", details)
    emit("phase_deadline_observation", observation=details)
    # Inspect actual producer arithmetic only; do not silently relax the old replay.
    require(valid, "finite actual float start/deadline/finish; bool and nonfinite are inadmissible")
    require(details["old_subtraction_equals_180"] is False, "retained original subtraction failure must reproduce")
    require(details["producer_sum_equals_deadline"] is True and details["started_strictly_before_deadline"] is True,
            "literal producer addition relation, no tolerance")
    require(details["finished_within_original_deadline"] is True, "unchanged original finish/deadline bound")
    return phase


def validate_seal(m, out, sources, archive_files):
    plan = m.check_plan(read_json(m.PLAN))
    require({name: sources[name] for name in plan["baseline_files"]} == plan["baseline_files"],
            "literal 877-file current baseline")
    require(set(sources) == set(plan["baseline_files"]) | set(m.NEW_FILES), "fixed six support files")
    sealed = read_json(out / "sealed.json")
    require(sealed["schema"] == m.SCHEMA and sealed["scope"] == m.SCOPE
            and sealed["release_ready"] is False and sealed["never_release_product"] is True, "original seal scope")
    require(sealed["binding"] == producer_binding() and sealed["plan"] == identity(m.PLAN),
            "original sealed producer binding")
    require(sealed["support"] == {name: sources[name] for name in m.NEW_FILES}, "exact support bytes")
    limits = plan["artifact_limits"]
    require(sealed["limits"] == limits, "unchanged original artifact bounds")
    files = sealed["files"]
    require(0 < len(files) <= limits["files"] and sum(row["bytes"] for row in files.values()) <= limits["bytes"],
            "original sealed inventory bounds")
    require(set(archive_files) == set(files) | {"sealed.json", "replay-native.json"},
            "all archived raw files covered by seal; exact two extra reports")
    for name, expected in files.items():
        safe_name(name)
        require(set(expected) == {"bytes", "sha256"} and 0 <= expected["bytes"] <= limits["file_bytes"],
                "exact sealed file identity")
        require({key: archive_files[name][key] for key in ("bytes", "sha256")} == expected,
                "all retained raw bytes equal original seal: " + name)
    return sealed, plan

def validate_build(m, out, sources, original_rows, original_changed):
    """Independent source/PE receipt adapter; original binding() is never invoked."""
    row = read_json(out / "build.json")
    require(row["scope"] == m.SCOPE and row["release_ready"] is False and row["never_release_product"] is True,
            "retained diagnostic build scope")
    require(row["status"] == "BUILT_DIAGNOSTIC_OBSERVER_PRODUCTS"
            and row["binding"] == producer_binding() and row["controller_before"] == sources
            and row["plan"] == identity(m.PLAN), "build exact producer/source identity")
    require(set(row["roles"]) == {"A", "B"}, "two actual observer products")
    for role in ("A", "B"):
        base = out / "build" / role
        record = row["roles"][role]
        require(record["revision"] == (ORIGINAL_PIN if role == "A" else SOURCE),
                "actual source revision per observer role")
        require(record["observer_additions"] is True and record["ordinary_release_executable"] is False
                and record["never_release_product"] is True, "observer binary is never a release product")
        require(record["exe_path"] == "build/" + role + "/JPEGsnoop.exe"
                and record["exe"] == identity(base / "JPEGsnoop.exe") == EXPECTED_EXES[role],
                "actual retained PE bytes")
        pe_raw = (base / "JPEGsnoop.exe").read_bytes()
        require(len(pe_raw) >= 64 and pe_raw[:2] == b"MZ", "retained PE header")
        pe = struct.unpack_from("<I", pe_raw, 0x3c)[0]
        require(pe + 6 <= len(pe_raw) and pe_raw[pe:pe + 4] == b"PE\0\0"
                and struct.unpack_from("<H", pe_raw, pe + 4)[0] == 0x8664, "retained x64 PE machine")
        m.ordinary.verify_version(base / "JPEGsnoop.exe", "1.8.6.9")
        for field, filename in (("source_manifest", "source-manifest.json"),
                ("source_archive", "observed-source.tar"), ("observed_source_manifest", "observed-source-manifest.json"),
                ("build_log", "build.log")):
            require(record[field] == identity(base / filename), "retained build report member identity")
        manifest = read_json(base / "source-manifest.json")
        expected_names = set(original_rows) if role == "A" else set(sources)
        require(set(manifest) == expected_names, "complete source manifest")
        observed = read_json(base / "observed-source-manifest.json")
        header_name = "tests/ShellIconBoundaryObserver.h"
        require(set(observed) == expected_names | {header_name}, "complete observer source manifest")
        changed_name, include, anchor, call, scope = m.additions(role == "A")
        baseline_changed = original_changed[changed_name] if role == "A" else (PRODUCER / changed_name).read_bytes()
        before = m.expected_version(baseline_changed, changed_name) if role == "A" else baseline_changed
        newline = b"\r\n" if b"\r\n" in before else b"\n"
        include_bytes = include.encode() + newline
        inserted = newline + call.encode()
        require(before.count(scope.encode()) == 1 and before.count(anchor.encode()) == 1,
                "single inherited observer injection site")
        expected_changed = before.replace(scope.encode(), include_bytes + scope.encode(), 1).replace(
            anchor.encode(), anchor.encode() + inserted, 1)
        expected_observer = {"file": changed_name, "before": digest(before), "after": digest(expected_changed),
            "include": include_bytes.decode(), "insertion": inserted.decode(), "observer_header": identity(m.HEADER),
            "same_ui_thread_attach_only": True}
        require(read_json(base / "observer-additions.json") == record["observer"] == expected_observer,
                "literal approved observer injection")
        versions = {}
        if role == "A":
            for name in ("source/snoop.h", "source/JPEGsnoop.rc"):
                versions[name] = {"before": digest(original_changed[name]),
                    "after": digest(m.expected_version(original_changed[name], name)), "from": "1.8.6.8", "to": "1.8.6.9"}
        require(read_json(base / "version-only-patch.json") == record["versions"] == versions,
                "only inherited exact reference version alignment")
        baselines = {}
        with tarfile.open(base / "observed-source.tar", "r:") as archive:
            members = archive.getmembers()
            require(len(members) == len(observed) and all(member.isfile() for member in members),
                    "regular complete observed-source tar")
            require(len({member.name for member in members}) == len(members)
                    and {member.name for member in members} == set(observed), "unique exact tar source names")
            for member in members:
                safe_name(member.name)
                require(0 <= member.size <= JSON_LIMIT, "source tar per-member bound")
                with archive.extractfile(member) as stream:
                    raw = stream.read(member.size + 1)
                require(len(raw) == member.size and digest(raw) == observed[member.name],
                        "exact observed source bytes")
                if member.name == header_name:
                    require(raw == m.HEADER.read_bytes(), "actual reviewed observer header")
                    if role == "B":
                        baselines[member.name] = raw
                        require(manifest[member.name] == sources[member.name], "current header source manifest")
                    continue
                if role == "A":
                    baseline = original_changed.get(member.name, raw)
                    require(git_blob(baseline) == original_rows[member.name]["sha"]
                            and len(baseline) == original_rows[member.name]["size"],
                            "frozen original tree bytes: " + member.name)
                else:
                    baseline = (PRODUCER / member.name).read_bytes()
                    require(digest(baseline) == sources[member.name], "actual current source bytes")
                require(digest(baseline) == manifest[member.name], "literal source manifest digest")
                wanted = expected_changed if member.name == changed_name else (
                    m.expected_version(baseline, member.name) if role == "A" else baseline)
                require(raw == wanted, "undeclared observer source difference: " + member.name)
                baselines[member.name] = baseline
        require(set(baselines) == expected_names, "all actual baseline bytes accounted")
        require(record["message_inventory"] == m.message_inventory(manifest, lambda name: baselines[name]),
                "inherited message inventory")
        command = record["build_command"]
        if role == "A":
            require(command[0] == "msbuild" and "/p:Configuration=Release" in command
                    and "/p:Platform=x64" in command and record["configure_command"] == [],
                    "original observer declared build command")
        else:
            require(command[:2] == ["cmake", "--build"]
                    and command[-5:] == ["--target", "JPEGsnoopNativeGUI", "--parallel", "3", "--verbose"],
                    "native observer declared build command")
            configure = record["configure_command"]
            require(configure[:4] == ["cmake", "-G", "Ninja", "-S"] and configure[5] == "-B"
                    and len(configure) == 9
                    and configure[-2:] == ["-DCMAKE_BUILD_TYPE=Release", "-DJPEGSNOOP_PGO_MODE=OFF"],
                    "native observer declared configure command")
    require(row["runner"] == identity(out / "build/NativeUiDesktopRunner.exe")
            and row["runner_build_log"] == identity(out / "build/runner-build.log"), "retained desktop runner")
    return row

def validate_cleanup(m, out, sources):
    result = read_json(out / "native.json")
    require(result["binding"] == producer_binding() and result["controller_after"] == sources,
            "original cleanup producer/source binding")
    require(result["status"] == "COMPLETE_FIXED_DIAGNOSTIC_EXECUTION"
            and result["release_ready"] is False and result["never_release_product"] is True,
            "retained four-launch diagnostic completed before original replay failure")
    require(result["application_profile_before"] is None
            and "cleanup_error" not in result and "cleanup_proof_error" not in result, "no concealed cleanup failure")
    host = read_json(out / "environment/host-before.json")
    require(result["launch_attempted"] is True, "actual original launch")
    context = {"scope": m.SCOPE, "schema": m.SCHEMA, "binding": producer_binding(),
        "base_commit": m.BASE_COMMIT, "phase": "one_fixed_ABBA_observer_phase",
        "order": [list(row) for row in ORDER], "ordinary_full_18_mode_qualification": False,
        "policy": "persisted-and-runtime"}
    require(result["caret_context"] == context and result["caret_owner"] == identity(out / "environment/caret/owner.json"),
            "real original caret ownership context")
    proof = m.diagnostic_runner_proof(out, result)
    receipt = m.caret_environment.verify_receipt(out / "environment/caret", "persisted-and-runtime", context, proof)
    require(receipt["sid"] == host["sid"] and result["host_restored"] is True, "caret/host identity and restoration")
    m.verify_restoration(out / "environment/host-cleanup", host, result["registry_cleanup"])
    require(not result.get("unproved_launch") and not result.get("outer_forced_runner_exit"),
            "no uncertain launch or forced runner exit")
    require(result["runner_dead"]["identity"] == result["runner_identity"]
            and result["runner_dead"]["wait"] == "WAIT_OBJECT_0"
            and result["runner_dead"]["exit_code"] == result["runner_return_code"] == 0,
            "actual held-runner dead receipt")
    require(result["desktop"] == identity(out / "desktop.jsonl"), "literal original desktop log")
    desktop = m.shell.desktop_cleanup(out / "desktop.jsonl", result["runner_identity"], successful=True)
    require(result["profile_restored"] and result["default_directory_restored"]
            and result["profile_cleanup_after"] is None
            and result["default_directory_before"] == result["default_directory_after"],
            "profile and default directory exact restoration")
    STATE["cleanup"] = {"scope": "independently_bound_actual_producer_receipts",
        "native_identity": identity(out / "native.json"), "caret_owner_identity": result["caret_owner"],
        "runner_proof": proof, "desktop": desktop, "caret_status": receipt["status"],
        "host_restored": True, "profile_restored": True, "default_directory_restored": True}
    return result, host, desktop


def analyze_observations(m, out, sources, original_rows, original_changed, archive_files, phase):
    sealed, plan = validate_seal(m, out, sources, archive_files)
    built = validate_build(m, out, sources, original_rows, original_changed)
    native, host, desktop = validate_cleanup(m, out, sources)
    require(phase["binding"] == producer_binding() and phase["status"] == "COMPLETE_FIXED_DIAGNOSTIC_PHASE",
            "actual original completed phase binding")
    require(phase["order"] == [list(row) for row in ORDER] and phase["failures"] == []
            and len(phase["results"]) == 4, "complete original fixed cohort")
    require(phase["caret_restored"] and phase["cursor_restored"], "phase caret/cursor restoration")
    require(type(phase["caret_before"]) is int and type(phase["caret_end"]) is int
            and phase["caret_before"] == phase["caret_end"] == m.caret_environment.INFINITE,
            "actual initial/end caret remains strict")
    require({path.name for path in (out / "observations").iterdir()} == {name for name, _ in ORDER},
            "exact four retained roles")
    profile = read_json(out / "environment/accepted-profile.json")
    data = read_json(out / "environment/data-before.json")
    fixture = read_json(out / "environment/fixture.json")
    require(not data["outputs"] and set(data["inputs"]) == {"p44-fixture.jpg", "p44-concatenated.jpg"},
            "original fixed fixture inventory")
    require(data["inputs"]["p44-fixture.jpg"]["sha256"] == m.ui.JPEG_SHA, "actual known JPEG")
    for key, name in (("jpeg", "p44-fixture.jpg"), ("concatenated", "p44-concatenated.jpg")):
        require(identity(out / "workspace/inputs" / name) == fixture[key]
                and {k: v for k, v in data["inputs"][name].items() if k != "mtime_ns"} == fixture[key],
                "literal original input bytes")
    require(data["database"] == identity(out / "workspace/database/JPEGsnoop_db.dat")
            and not list((out / "workspace/outputs").glob("*")), "database and unchanged outputs")
    records = {}
    previous = phase["started_monotonic"]
    identities = set()
    for index, (label, role) in enumerate(ORDER):
        # This is the unchanged published pure retained-evidence validator.
        verified = m.verify_role(out, label, role, built, host, profile, data)
        report = verified["report"]
        require(report["external_capture"]["desktop"] == desktop["created"], "actual owned desktop")
        require(PureWindowsPath(report["cwd"]) == PureWindowsPath(native["out_path"]) / "workspace/inputs",
                "original retained role working directory")
        require(phase["results"][index] == {"label": label, "role": role,
            "report": identity(out / "observations" / label / "report.json"), "process": report["process"]},
            "phase-to-role full report and process binding")
        require(previous <= report["started_monotonic"] <= report["finished_monotonic"] <= phase["deadline_monotonic"]
                and report["phase_deadline_monotonic"] == phase["deadline_monotonic"],
                "unchanged role chronology/deadline")
        previous = report["finished_monotonic"]
        token = (report["process"]["pid"], report["process"]["creation_filetime"])
        require(token not in identities, "four distinct actual process identities")
        identities.add(token)
        records[label] = verified
        STATE["roles"][label] = verified["facts"]
        STATE.setdefault("role_report_identities", {})[label] = identity(out / "observations" / label / "report.json")
    require(len({json.dumps(row["report"]["profile_after"], sort_keys=True) for row in records.values()}) == 1,
            "all roles leave the same application profile")
    STATE["executables"] = {role: built["roles"][role]["exe"] for role in ("A", "B")}
    STATE["sealed_identity"] = identity(out / "sealed.json")
    STATE["build_identity"] = identity(out / "build.json")
    STATE["counts"] = {"launches": 4, "ordinary_Open_Cancel": 8, "states": 20,
        "full_RGB_samples": 60, "full_BGRX_samples": 60, "source_RPC": 4, "GetPixel_points": 1040,
        "passive_external_packets": 40, "passive_RPC_packets": 8, "passive_WM_QUERYUISTATE": 144,
        "passive_SPI_GETKEYBOARDCUES": 48, "caret_owner_applications": 1, "caret_owner_boundaries": 2}
    STATE["borrowed_color_counts"] = {
        "reached_snapshots": sum(row["source"]["borrowed_color_dib"][side]["status"] != "NOT_REACHED"
            for row in records.values() for side in ("before", "after")),
        "available_snapshots": sum(row["facts"]["borrowed_color_dib"][side]["available"]
            for row in records.values() for side in ("before", "after")),
        "new_UI_thread_flush_calls": sum(row["source"]["borrowed_color_dib"]["new_UI_thread_flush_calls"]
            for row in records.values())}
    for first, second in itertools.combinations(records, 2):
        left, right = records[first], records[second]
        pair = {"first": first, "second": second, "states": {}, "derived_representations": {},
            "folder_view_registry_start_equal": all(left["restored"]["trees"][key] == right["restored"]["trees"][key]
                                                    for key in m.shell.VIEWS),
            "source_representation_is_not_cache_truth": True}
        for name in STATES:
            a = left["report"]["states"][name]["state"]
            b = right["report"]["states"][name]["state"]
            pair["states"][name] = {"controls_equal": m.ui.contract(a, left["report"]["role"] == "A")
                == m.ui.contract(b, right["report"]["role"] == "A"),
                "full_RGB": m.pixel_difference(left["raw"][name][20:], right["raw"][name][20:], 1024, 768)}
        a, b = left["source"], right["source"]
        if a["status"] == b["status"] == "OBSERVED_API_DERIVED_ICON" and (
                a["icon_width"], a["icon_height"]) == (b["icon_width"], b["icon_height"]):
            for name in ("owned-color.bgrx", "render-black.bgrx", "render-white.bgrx"):
                one = (out / "observations" / first / "source" / name).read_bytes()
                two = (out / "observations" / second / "source" / name).read_bytes()
                pair["derived_representations"][name] = m.representation_difference(one, two, a["icon_width"], a["icon_height"])
            one = (out / "observations" / first / "source/owned-mask.bits").read_bytes()
            two = (out / "observations" / second / "source/owned-mask.bits").read_bytes()
            pair["owned_masks"] = {"literal_equal": one == two, "first": digest(one), "second": digest(two)}
        pair["borrowed_color_dib"] = {}
        for side in ("before", "after"):
            one = left["facts"]["borrowed_color_dib"][side]
            two = right["facts"]["borrowed_color_dib"][side]
            current = {"first_status": one["status"], "second_status": two["status"],
                "first_reason": one["reason"], "second_reason": two["reason"],
                "atomic_snapshot_proved": False, "cache_origin_or_writer_proved": False}
            if one["available"] and two["available"] and (a["icon_width"], a["icon_height"]) == (b["icon_width"], b["icon_height"]):
                one_raw = (out / "observations" / first / "source" / m.DIB_FILES[side]).read_bytes()
                two_raw = (out / "observations" / second / "source" / m.DIB_FILES[side]).read_bytes()
                current["literal_whole_icon"] = m.representation_difference(one_raw, two_raw, a["icon_width"], a["icon_height"])
            pair["borrowed_color_dib"][side] = current
        STATE["pairs"].append(pair)
    require(sum(row["facts"]["capture_samples"] for row in records.values()) == 60, "all literal full-frame triples")
    STATE["observed_conditions"] = {
        "variation_in_Open_surfaces": any(pair["states"][name]["full_RGB"]["pixels"]
            for pair in STATE["pairs"] for name in ("open-1-initial", "open-2-initial")),
        "observer_changed_scene": any(row["facts"]["observer_changed_controls"]
            or row["facts"]["observer_changed_full_RGB"]["pixels"] for row in records.values()),
        "any_API_derived_unavailable": any(row["source"]["status"] != "OBSERVED_API_DERIVED_ICON" for row in records.values()),
        "all_borrowed_endpoints_available": all(row["facts"]["borrowed_color_dib"]["available_both"] for row in records.values()),
        "atomic_snapshot_proved": False, "cache_origin_or_writer_proved": False}
    STATE["status"] = "SCOPED_RETAINED_OBSERVATION_ANALYSIS_COMPLETE"
    STATE["original_d26d_native_and_linux_remain_FAILED"] = True

def emitted_packets(out, m):
    common = {"schema": "borrowed-dib-retained-facts-v1", "scope": SCOPE,
        "producer_commit": SOURCE, "producer_run": RUN, "producer_attempt": 1,
        "original_producer_outcome": "FAIL_DIAGNOSTIC_REPLAY", "original_outcome_not_reclassified": True,
        "release_ready": False, "full_replay_invocations": 0, "product_executions": 0,
        "compiled_or_captured_again": False, "atomic_snapshot_proved": False,
        "cache_origin_or_writer_proved": False, "scoped_analysis_identity": identity(OUT / "scoped-analysis.json")}
    summary = {**common, **{key: STATE[key] for key in (
        "status", "error", "phase_deadline_observation", "original_reports", "original_guard_report",
        "cleanup", "executables", "counts", "borrowed_color_counts", "observed_conditions",
        "sealed_identity", "build_identity") if key in STATE}}
    values = [("summary", summary)]
    for label, role in ORDER:
        row = {**common, "label": label, "role": role, "role_verifier_completed": label in STATE["roles"]}
        folder = out / "observations" / label / "source" if out is not None else None
        if folder is not None and (folder / "source.json").is_file():
            row["original_source_json"] = raw_packet(folder / "source.json")
            row["verified_facts"] = STATE["roles"].get(label)
            row["role_report_identity"] = STATE.get("role_report_identities", {}).get(label)
            payloads = {}
            for name in ("borrowed-color-before.bits", "borrowed-color-after.bits", "owned-color.bgrx",
                         "owned-mask.bits", "render-black.bgrx", "render-white.bgrx"):
                path = folder / name
                payloads[name] = {"available": path.is_file()}
                if path.is_file():
                    payloads[name].update(raw_packet(path, 16384))
            row["literal_pixel_payloads"] = payloads
        else:
            row["source_packet_available"] = False
            row["reason"] = "source_not_reached_or_archive_not_verified"
        values.append(("role_" + label, row))
    for first, second in itertools.combinations([label for label, _ in ORDER], 2):
        matches = [row for row in STATE["pairs"] if (row["first"], row["second"]) == (first, second)]
        require(len(matches) <= 1, "unique fixed pair")
        values.append(("pair_" + first + "_" + second, {**common, "first": first, "second": second,
            "comparison_available": bool(matches),
            **({"facts": matches[0]} if matches else {"reason": "scoped_comparison_not_reached"})}))
    require(len(values) == 11, "fixed complete bounded packet set")
    lines = []
    for kind, value in values:
        omissions = []
        projected = m.compact_dib_projection(value, omissions=omissions) if m is not None else value
        projected["stdout_projection"] = {"changed_tuple_prefix_limit": 64, "omissions": omissions,
            "no_unreported_truncation": True, "full_analysis_and_original_raw_retained": True}
        body = json.dumps(projected, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        raw = body.encode("ascii")
        require(len(raw) <= PACKET_LIMIT, "fixed scoped packet cap: " + kind)
        lines.append(json.dumps({"event": "borrowed_dib_retained_facts", "kind": kind,
            "packet_identity": digest(raw), "packet_json": body}, sort_keys=True, separators=(",", ":")))
    require(sum(len(line.encode("ascii")) + 1 for line in lines) <= PACKETS_LIMIT,
            "complete fixed 11-packet stdout cap")
    return lines

def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                         "ctypes.dlopen", "winreg.")):
        raise AssertionError("process/Windows execution outside retained-byte analysis: " + event)

def timeout(signum, frame):
    raise TimeoutError("fixed 900-second retained-evidence analysis deadline")

def main():
    global OUT, PRODUCER, MODULE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    PRODUCER = args.source_root.resolve()
    OUT = args.out.resolve()
    require(sys.platform.startswith("linux"), "read-only Linux analysis")
    require(OUT != ROOT and not ROOT.is_relative_to(OUT) and OUT.is_relative_to(ROOT),
            "fresh evidence directory beneath reader workspace")
    OUT.mkdir(exist_ok=False)
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(900)
    sources = None
    native = None
    try:
        sources, source_rows, original_rows, original_changed = verify_sources()
        STATE["reader_context"] = GITHUB_CONTEXT
        STATE["source_binding"] = identity(OUT / "source-binding.json")
        paths, inventories = {}, {}
        for channel, pin in PINS.items():
            paths[channel], inventories[channel] = extract_all(channel, pin)
        native = paths["native"]
        preserve_original_results(paths)
        phase = describe_phase(native)
        MODULE = import_producer()
        guard_report = read_json(paths["guards"] / "_shell_icon_preflight.json")
        require(guard_report["inputs"] == {name: sources[name] for name in MODULE.NEW_FILES},
                "actual 131 guard report tied to the same six support files")
        analyze_observations(MODULE, native, sources, original_rows, original_changed, inventories["native"], phase)
    except BaseException:
        STATE["status"] = "FAIL_SCOPED_RETAINED_ANALYSIS"
        STATE["error"] = traceback.format_exc()
    finally:
        try:
            require({key: os.environ.get(key) for key in CONTEXT_KEYS} == GITHUB_CONTEXT,
                    "actual reader GitHub context unchanged")
            if sources is not None:
                require({name: identity(PRODUCER / name) for name in sources} == sources,
                        "all original source bytes unchanged by read-only import and analysis")
                require((PRODUCER / ".git/HEAD").read_text().strip() == SOURCE, "actual detached source remains fixed")
                require(not list(PRODUCER.rglob("__pycache__")), "no import caches written into producer source")
        except BaseException:
            STATE["status"] = "FAIL_SCOPED_RETAINED_ANALYSIS"
            STATE["final_source_or_context_error"] = traceback.format_exc()
        STATE["elapsed_seconds"] = time.monotonic() - START
        save("scoped-analysis.json", STATE)
        try:
            for line in emitted_packets(native, MODULE):
                print(line, flush=True)
        except BaseException:
            readout_error = {"status": "FAIL_BOUNDED_ANALYSIS_READOUT", "error": traceback.format_exc(),
                "original_producer_outcome_not_reclassified": True, "release_ready": False}
            save("readout-error.json", readout_error)
            print(json.dumps(readout_error, separators=(",", ":")), flush=True)
            signal.alarm(0)
            return 1
        signal.alarm(0)
    return 0 if STATE["status"] == "SCOPED_RETAINED_OBSERVATION_ANALYSIS_COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
