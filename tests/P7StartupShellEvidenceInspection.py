#!/usr/bin/env python3
"""Read the exact failed startup Shell evidence; never execute a product or gate.

All original ZIP members are streamed through size/CRC/SHA checks and bound to
the producer seal. Eight saved Shell runs and every retained triple/readiness/
scene are inspected. The complete 28-pair state matrix is descriptive evidence.
The original A/A failure is preserved; no current or historical gate is waived.
"""
import argparse
import ast
import base64
import binascii
from collections import Counter
import hashlib
import io
import itertools
import json
import math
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
SOURCE = "80a3052a3fe78f26feffbcf6e61107f1fdbcccaf"
SOURCE_TREE = "5c4fb852cd897d04f4e0faa0f3d96e046e6579f1"
SOURCE_FILES = 882
PRODUCT_SOURCE = "0f83ffd4680fe9a2d3a77abad282a4c228295698"
PRODUCT_TREE = "24ecbe4562467533f2b4671c4c00a2a0949f6533"
RUN = 49958015791
PRODUCER_BRANCH = "P7_ARM_Cue_Mouse_Precondition"
BRANCH = "P7_Startup_Shell_Evidence_Inspection"
NEW_FILES = (".github/workflows/startup-shell-evidence-inspection.yml",
             "tests/P7StartupShellEvidenceInspection.py")
PIN = {
    "job": 153986094680, "job_name": "native",
    "artifact": 17072958852, "artifact_name": "arm-cue-history-ARM64",
    "zip_bytes": 30016219,
    "zip_sha256": "00a4ab24006531cf4a6ffb1c1b5adf23469e936b69679561658f93e1143b0916",
}
SEAL_IDENTITY = {"bytes": 547298,
    "sha256": "6973416ff59354290c142b3231d1836c45c41549872ec1dd311df002651442bf"}
DIAG_SCHEMA = "jpegsnoop-arm-cue-mouse-precondition-diagnostic-v2"
DIAG_SCOPE = "DIAGNOSTIC_ONLY_CURRENT_MOUSE_INPUT_RETAINED_ARM64_COMPLETE_HISTORY"
SHELL_RUNS = ("shell-cold", "shell-preparation", "shell-control-a", "shell-control-b")
ROLES = ("original", "native")
FAILED_ROLE, FAILED_STATE = "original", "control-load-initial"
FAILED_GUARD = ("fixed same-input Shell A/A pixels differ", FAILED_ROLE, FAILED_STATE)
MAGIC, FLAGS = b"P7DSK001", 0x10000003
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_startup_shell_inspection"
ZIP_LIMIT, ENTRY_LIMIT = 64 * 1024**2, 12000
EXPANDED_LIMIT, MEMBER_LIMIT = 12 * 1024**3, 128 * 1024**2
API_LIMIT, JSON_LIMIT = 4 * 1024**2, 16 * 1024**2
PNG_PRINT_LIMIT, PRINT_LIMIT = 1024**2, 4 * 1024**2
CACHE_LIMIT, DIFF_FILE_LIMIT = 512 * 1024**2, 96 * 1024**2
START, EMITTED = time.monotonic(), 0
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
            "pixel_statistics_source": "bound raw RGB; every original PNG is decoded with Pillow and checked against its complete raw RGB before emission"}


def class_kind(row, legacy):
    name, identifier = row['class'], row['id']
    replacements = {0: 'JPEGsnoop.Native.MainFrame', 0xe900: 'JPEGsnoop.Native.Splitter',
                    0xe910: 'JPEGsnoop.NativeImageView', 0xe81b: 'JPEGsnoop.Native.DockBar',
                    0xe81c: 'JPEGsnoop.Native.DockBar', 0xe81d: 'JPEGsnoop.Native.DockBar',
                    0xe81e: 'JPEGsnoop.Native.DockBar'}
    if legacy and name.startswith('Afx'):
        assert identifier in replacements, ('unmapped replaced framework window', identifier, name)
        return replacements[identifier]
    if not legacy and name.startswith('JPEGsnoop.'):
        assert name == replacements.get(identifier), ('unexpected native owner class', identifier, name)
    return name


def contract(state, legacy):
    # Framework owner class names change by design. Every other observed
    # property, child order, text, position, font, selection and flag remains.
    value = json.loads(json.dumps(state))
    for row in [value['window'], *value['children']]: row['class'] = class_kind(row, legacy)
    return value


def is_shell_dialog(state):
    return state['window']['class'] == '#32770' and any(row['class'] == 'SHELLDLL_DefView' for row in state['children'])


def decode(raw):
    assert len(raw) >= 20 and raw[:8] == MAGIC
    width, height, flags = struct.unpack_from('<III', raw, 8)
    assert 0 < width <= 8192 and 0 < height <= 8192 and flags == FLAGS
    assert len(raw) == 20 + width * height * 3
    return width, height, flags


def verify_surface(raw, state):
    width, height, flags = decode(raw)
    surface = state['desktop_surface']
    assert surface['method'] == 'BitBlt whole active owned desktop'
    assert [width, height] == surface['extent'] and flags == FLAGS
    assert len(surface['origin']) == 2
    x, y = surface['origin']
    left, top, right, bottom = state['window']['rect']
    # A minimized frame is retained in the live Batch records. Its icon rect
    # may lie outside the visible surface; no image crop is substituted.
    if not state['window']['style'] & 0x20000000:
        assert x <= left < right <= x + width and y <= top < bottom <= y + height



def literal_assignment(path, name):
    tree = ast.parse((ROOT / path).read_bytes(), filename=path)
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == name]
    require(len(values) == 1, "one published literal source declaration: " + name)
    return ast.literal_eval(values[0])


def exact_source_expression(path, name, expression):
    tree = ast.parse((ROOT / path).read_bytes(), filename=path)
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == name]
    require(len(values) == 1, "one exact source expression: " + name)
    return ast.dump(values[0], include_attributes=False) == ast.dump(
        ast.parse(expression, mode="eval").body, include_attributes=False)


def function_bytes(path, name):
    raw = (ROOT / path).read_text(encoding="utf-8")
    nodes = [node for node in ast.parse(raw).body if isinstance(node, ast.FunctionDef) and node.name == name]
    require(len(nodes) == 1, "one actual source function: " + name)
    return ast.get_source_segment(raw, nodes[0]).encode("utf-8")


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
    phases = literal_assignment("tests/P7OrdinaryProductUi.py", "FINAL_PHASES")
    require(phases["startup-shell"] == ("first-run-decline", "first-run-accept", *SHELL_RUNS),
            "unchanged complete startup schedule")
    require(literal_assignment("tests/P44NativeProductGui.py", "SHELL_PREPARATIONS") == SHELL_RUNS[:2]
            and literal_assignment("tests/P44NativeProductGui.py", "SHELL_CONTROLS") == SHELL_RUNS[2:],
            "literal historical descriptive/hot roles")
    require(literal_assignment("tests/P7ArmCueDiagnostic.py", "SOURCE") == PRODUCT_SOURCE
            and literal_assignment("tests/P7ArmCueDiagnostic.py", "SOURCE_TREE") == PRODUCT_TREE
            and literal_assignment("tests/P7ArmCueDiagnostic.py", "DIAG_SCHEMA") == DIAG_SCHEMA
            and exact_source_expression("tests/P7ArmCueDiagnostic.py", "EVIDENCE_LIMITS",
                "{'files': 12000, 'bytes': 12 * 1024**3, 'file_bytes': 128 * 1024**2}"),
            "actual producer, original product, and unchanged expansion limits")
    copied = {}
    for path, names in (("tests/P44NativeProductGui.py", ("class_kind", "contract", "is_shell_dialog")),
                        ("tests/P7OrdinaryProductUi.py", ("decode", "verify_surface"))):
        for name in names:
            actual = function_bytes(path, name)
            require(actual == function_bytes(NEW_FILES[1], name), "literal pure function changed: " + name)
            copied[path + ":" + name] = digest(actual)
    save("source-binding.json", {"inspection_commit": commit, "comparison": comparison,
        "producer_tree": tree, "source_identities": sources, "literal_pure_functions": copied,
        "inspector_sources": {name: digest((ROOT / name).read_bytes()) for name in NEW_FILES}})
    emit("source_binding", producer_source=SOURCE, producer_tree=SOURCE_TREE, original_product_source=PRODUCT_SOURCE,
         original_files=len(sources), inspection_source=controller,
         source_receipt=digest((OUT / "source-binding.json").read_bytes()))
    return sources


def verify_api():
    base = "/repos/" + REPO
    run = api(base + "/actions/runs/" + str(RUN))
    job = api(base + "/actions/jobs/" + str(PIN["job"]))
    artifact = api(base + "/actions/artifacts/" + str(PIN["artifact"]))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_branch"] == PRODUCER_BRANCH and run["event"] == "push"
            and run["path"] == ".github/workflows/arm-cue-history-diagnostic.yml"
            and run["status"] == "completed" and run["conclusion"] == "failure"
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original source/run/workflow failure binding")
    require(job["id"] == PIN["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == PIN["job_name"]
            and job["status"] == "completed" and job["conclusion"] == "failure",
            "only the exact completed original failed native job")
    require(artifact["id"] == PIN["artifact"] and artifact["name"] == PIN["artifact_name"]
            and artifact["size_in_bytes"] == PIN["zip_bytes"]
            and artifact["digest"] == "sha256:" + PIN["zip_sha256"] and artifact["expired"] is False,
            "artifact size/SHA/name binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
        "head_repository_id": 1445577784, "head_branch": PRODUCER_BRANCH, "head_sha": SOURCE},
        "artifact producer source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base
            + "/actions/artifacts/" + str(PIN["artifact"]) + "/zip", "artifact API route")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact job lifetime")
    save("ARM64/api-binding.json", {"run": run, "job": job, "artifact": artifact})
    emit("pinned_artifact", architecture="ARM64", job=PIN["job"], artifact=PIN["artifact"],
         bytes=PIN["zip_bytes"], sha256=PIN["zip_sha256"], source=SOURCE, attempt=1,
         producer_conclusion=job["conclusion"])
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
    save("ARM64/central-inventory.json", inventory)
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
    save("ARM64/full-stream-inventory.json", inventory)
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
        target = OUT / "ARM64/selected" / name
        require(target.resolve().is_relative_to(OUT / "ARM64/selected"), "selected path escaped")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists(): require(target.read_bytes() == raw, "retained member changed")
        else:
            with target.open("xb") as stream: stream.write(raw)
    return raw


def read_json(archive, inventory, name):
    return parse(read_member(archive, inventory, name, retain=True))


def retained_bindings(archive, inventory, sources):
    require(member_identity(inventory, "sealed.json") == SEAL_IDENTITY, "exact original complete seal")
    sealed = read_json(archive, inventory, "sealed.json")
    context = read_json(archive, inventory, "provenance/source-binding.json")
    native = read_json(archive, inventory, "diagnostic-native.json")
    replay = read_json(archive, inventory, "diagnostic-replay-native.json")
    # Retain and print the actual primary error BEFORE diagnostic assertions.
    packet("original_failure", "ARM64", {
        "native_identity": member_identity(inventory, "diagnostic-native.json"),
        "native_status": native.get("status"), "native_error": native.get("error"),
        "final_identity_error": native.get("final_identity_error"),
        "native_replay_identity": member_identity(inventory, "diagnostic-replay-native.json"),
        "native_replay": {key: value for key, value in replay.items() if key != "binding"},
        "original_failure_preserved": True})
    require(sealed["schema"] == native["schema"] == replay["schema"] == DIAG_SCHEMA
            and sealed["scope"] == native["scope"] == replay["scope"] == DIAG_SCOPE,
            "exact diagnostic schemas")
    require(sealed["binding"] == context == native["binding"] == native["source_after"] == replay["binding"],
            "producer source before/after and saved replay bindings")
    require(context["repository"] == REPO and context["controller_commit"] == context["support_commit"] == SOURCE
            and context["controller_tree"] == context["support_tree"] == SOURCE_TREE
            and context["run_id"] == RUN and context["run_attempt"] == 1 and context["arch"] == "ARM64"
            and context["controller_source"] == context["support_source"] == sources
            and context["retained_product_source"] == PRODUCT_SOURCE
            and context["retained_source_tree"] == PRODUCT_TREE, "actual producer/source/run identity")
    original = context["retained_support_source"]
    added = set(literal_assignment("tests/P7ArmCueDiagnostic.py", "NEW_FILES"))
    revised = literal_assignment("tests/P7ArmCueDiagnostic.py", "SUPPORT_REVISIONS")
    require(len(original) == 877 and set(sources) == set(original) | added
            and not (set(original) & added)
            and {name for name in original if sources[name] != original[name]} == set(revised),
            "retained 877 versus current 882 complete source inventory")
    for name, row in revised.items():
        require(original[name] == row["before"] and sources[name] == row["after"],
                "exact two current support changes")
    excluded = {"sealed.json", "diagnostic-replay-native.json"}
    actual = {name: member_identity(inventory, name) for name, row in inventory.items()
              if not row["directory"] and name not in excluded}
    require(sealed["files"] == actual and sealed["release_ready"] is False
            and sealed["limits"] == {"files": ENTRY_LIMIT, "bytes": EXPANDED_LIMIT, "file_bytes": MEMBER_LIMIT},
            "entire original seal equals actual full ZIP member identities")
    require(native["status"] == "FAIL_DIAGNOSTIC_ROUTE" and not native.get("route_completed", False)
            and replay["status"] == "FAIL_DIAGNOSTIC_ROUTE_RETAINED"
            and native.get("final_identity_error") is None and native["release_ready"] is False
            and replay["release_ready"] is False, "original failed route must remain failed")
    lines = [line for line in native["error"].splitlines() if line.startswith("AssertionError: ")]
    require(len(lines) == 1 and ast.literal_eval(lines[0][len("AssertionError: "):]) == FAILED_GUARD,
            "exact original named startup A/A failure")
    build = read_json(archive, inventory, "build.json")
    selection = read_json(archive, inventory, "candidate-selection.json")
    old_pin = literal_assignment("tests/P7ArmCueDiagnostic.py", "PIN")
    expected_pe = literal_assignment("tests/P7ArmCueDiagnostic.py", "EXECUTABLES")
    require(member_identity(inventory, "build.json") == old_pin["build"]
            and native["producer"] == old_pin and native["executables_after"] == expected_pe,
            "retained fifth build and actual post-route identities")
    require(build["candidate_commit"] == PRODUCT_SOURCE and build["arch"] == "ARM64"
            and build["version"] == "1.8.6.9" and selection["commit"] == PRODUCT_SOURCE
            and selection["arch"] == "ARM64" and selection["mode"] == "LTCG"
            and selection["release_ready"] is False
            and selection["exe"] == expected_pe["build/native/JPEGsnoop.exe"], "literal retained product/selection")
    support = set(literal_assignment("tests/P44NativeProductGui.py", "SUPPORT"))
    support.update(("tests/P7OrdinaryProductUi.py", "tests/P7ShellEnvironment.py", "tests/P7CaretEnvironment.py"))
    require(build["support"] == {name: original[name] for name in support},
            "old ordinary support bytes distinct from current mouse support")
    declared = {"build/original/product/JPEGsnoop.exe": build["original"]["exe"],
                "build/native/JPEGsnoop.exe": build["native"]["exe"],
                "build/NativeUiDesktopRunner.exe": build["desktop_runner"],
                "build/P44FileDropSource.exe": build["file_drop_source"]}
    require(declared == expected_pe, "four expected ordinary retained PE identities")
    for name, identity in expected_pe.items():
        raw = read_member(archive, inventory, name, 16 * 1024**2)
        require(digest(raw) == identity and raw[:2] == b"MZ" and len(raw) >= 64, "actual retained PE bytes")
        pe = struct.unpack_from("<I", raw, 60)[0]
        require(pe + 24 <= len(raw) and raw[pe:pe + 4] == b"PE\0\0"
                and struct.unpack_from("<H", raw, pe + 4)[0] == 0xaa64, "actual retained ARM64 PE")
    for role in ROLES:
        require(build[role]["ordinary_executable"] is True and build[role]["observer_additions"] is False,
                "ordinary EXE without diagnostic observer")
    save("ARM64/retained-bindings.json", {"context": context, "seal": SEAL_IDENTITY,
        "whole_original_seal_verified": True, "build": build, "selection": selection,
        "actual_PE_identities": expected_pe, "product_execution": False,
        "resource_or_version_parser_reexecuted": False})
    return context, native, build




def canonical_identity(value):
    return digest(json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii"))


def collect_captures(report):
    captures = {}
    def visit(value):
        if isinstance(value, dict):
            name = value.get("file")
            if isinstance(name, str) and name.startswith("records/p7-desktop-"):
                match = re.fullmatch(r"records/p7-desktop-(\d{6})\.bin", name)
                require(match is not None and "raw" in value, "actual retained raw reference")
                sequence = str(int(match[1]))
                require(sequence not in captures or captures[sequence] == value, "ambiguous retained sequence")
                captures[sequence] = value
            for item in value.values(): visit(item)
        elif isinstance(value, list):
            for item in value: visit(item)
    visit(report)
    return captures


def surface_metadata(header, state, check):
    surface = state["desktop_surface"]
    width, height = header["width"], header["height"]
    check(surface["method"] == "BitBlt whole active owned desktop"
            and surface["extent"] == [width, height] and len(surface["origin"]) == 2,
            "retained whole desktop surface")
    x, y = surface["origin"]; left, top, right, bottom = state["window"]["rect"]
    if not state["window"]["style"] & 0x20000000:
        check(x <= left < right <= x + width and y <= top < bottom <= y + height,
                "retained visible window lies inside whole desktop")


def validate_report(archive, inventory, role, mode, build, desktop):
    from PIL import Image
    folder = role + "/" + mode
    name = folder + "/report.json"
    report = read_json(archive, inventory, name)
    validation_errors = []
    def check(condition, description):
        if not condition:
            validation_errors.append({"report": name, "predicate": description})
        return bool(condition)
    require(report["schema"] == literal_assignment("tests/P7OrdinaryProductUi.py", "SCHEMA")
            and report["scope"] == literal_assignment("tests/P7OrdinaryProductUi.py", "SCOPE")
            and report["mode"] == mode and report["status"] == "OBSERVED"
            and report["exe"] == build[role]["exe"] and report["exit_code"] == 0
            and report["profile_restored"] is True and report["default_directory_restored"] is True,
            "completed original ordinary Shell observation")
    expected = {"frame-at-test-viewport", "control-load-initial", "control-load-filename", "control-loaded"}
    expected.update(f"control-{action}-{index}-initial" for action in ("open", "save") for index in range(3))
    require(set(report["states"]) == expected and len(expected) == 10, "all ten unchanged startup Shell states")
    check(report["actual_dpi_required"] == 96 and report["database_before"] == report["database_after"]
            and report["outputs"] == {}, "unchanged fixed input/data/DPI route")
    backend = report["external_capture"]
    check(backend["backend"] == report["scope"] and backend["no_product_observer"] is True
            and backend["no_PrintWindow"] is True and backend["raw_flags"] == FLAGS
            and backend["desktop"] == desktop["created"]
            and backend["static_postpaint_settle_seconds"] ==
                literal_assignment("tests/P7OrdinaryProductUi.py", "STATIC_POSTPAINT_SETTLE_SECONDS"),
            "retained external whole-desktop backend")
    captures = collect_captures(report)
    scenes = report["desktop_capture_scenes"]
    preparation_rows = report["external_capture_environment"]
    preparations = {str(row["sequence"]): row for row in preparation_rows}
    require(captures and len(preparations) == len(preparation_rows)
            and captures.keys() == scenes.keys() == preparations.keys(), "all raw/scene/getter sequences")
    present_raw = {path[len(folder) + 1:] for path in inventory
                   if path.startswith(folder + "/records/") and not inventory[path]["directory"]}
    require(present_raw == {row["file"] for row in captures.values()}, "no orphan or missing raw capture")
    stable = {sample["file"] for state in report["states"].values() for sample in state["samples"]}
    repainted = set(stable)
    readiness = report.get("common_dialog_readiness", {})
    for attempts in readiness.values():
        require(len(attempts) >= 3, "at least three retained readiness records")
        stable.update(row["file"] for row in attempts[-3:])
        repainted.update(row["file"] for row in attempts)
    require(len(readiness) == 8 and set(readiness) == expected - {"frame-at-test-viewport", "control-loaded"},
            "all eight unchanged common-dialog readiness sequences")
    for sequence, sample in captures.items():
        path = folder + "/" + safe_name(sample["file"])
        require(member_identity(inventory, path) == sample["raw"] and "p7_surface" in inventory[path],
                "full streamed raw identity/format")
        scene, prep = scenes[sequence], preparations[sequence]
        check(type(prep["caret_before"]) is int and type(prep["caret_after"]) is int
                and prep["caret_before"] == prep["caret_after"] == 0xffffffff
                and prep["set_succeeded"] is True and prep["focus_preserved"] is True,
                "unchanged strict per-capture caret getters")
        check(prep["phase"] == ("static_after_redraw" if sample["file"] in repainted else "live_without_redraw")
                and prep["pid"] == scene["before"]["process_pid"]
                and prep["target_hwnd"] == scene["before"]["target_hwnd"], "capture/scene/preparation link")
        if sample["file"] in stable: check(scene["before"] == scene["after"], "stable full owned scene")
        for side in ("before", "after"):
            observed = scene[side]; pid, target = observed["process_pid"], observed["target_hwnd"]
            check(type(pid) is int and pid > 0 and type(target) is int and target > 0
                    and pid == scene["before"]["process_pid"] and target == scene["before"]["target_hwnd"]
                    and observed["caret_interval"] == 0xffffffff, "scene process/target/caret identity")
            windows = observed["visible_windows"]
            check(windows and len({row["hwnd"] for row in windows}) == len(windows)
                    and all(row["pid"] == pid and row["thread"] > 0 for row in windows),
                    "all visible windows belong to retained process")
            targets = [row for row in windows if row["hwnd"] == target]
            check(len(targets) == 1 and targets[0]["minimized"] == observed["observed_minimized"],
                    "one actual target in full visible scene")
            check((observed["observed_minimized"] and not observed["foreground"]["hwnd"])
                    or observed["foreground"].get("pid") == pid, "actual foreground ownership")
            if side in sample:
                state = sample[side]
                surface_metadata(inventory[path]["p7_surface"], state, check)
                check(len(targets) == 1 and targets[0]["rect"] == state["window"]["rect"]
                        and targets[0]["class"] == state["window"]["class"], "full control/scene target link")
    initial = report["external_environment_preparation"]
    require(len(initial) == 1, "one original startup initial-focus record")
    row = initial[0]; viewport = report["states"]["frame-at-test-viewport"]
    pids = {scenes[str(int(re.fullmatch(r"records/p7-desktop-(\d{6})\.bin", s["file"])[1]))]
            ["before"]["process_pid"] for s in viewport["samples"]}
    check(type(row["pid"]) is int and pids == {row["pid"]}
            and row["window_class"] == viewport["state"]["window"]["class"]
            and row["phase"] == "ordinary_initial_focus_only"
            and row["ordinary_pane_cycle"] is True and row["focus_preserved"] is True
            and type(row["caret_before"]) is int and type(row["caret_after"]) is int
            and row["caret_before"] == row["caret_after"] == 0xffffffff, "literal initial pane/caret readback")
    images, pngs, summaries = {}, {}, {}
    for state_name, record in report["states"].items():
        require(len(record["samples"]) == 3, "every original state has three raw samples")
        raw_values = []
        for sample in record["samples"]:
            path = folder + "/" + sample["file"]
            keep = role == FAILED_ROLE and mode in SHELL_RUNS[2:] and state_name == FAILED_STATE
            raw = read_member(archive, inventory, path, MEMBER_LIMIT, retain=keep)
            require(digest(raw) == sample["raw"], "literal sample/raw identity")
            check(sample["before"] == sample["after"] == record["state"], "literal sample/full-control-state binding")
            decode(raw)  # Format/length corruption remains a hard failure.
            try:
                verify_surface(raw, record["state"])  # Literal inherited pure validator.
            except AssertionError as error:
                validation_errors.append({"report": name, "predicate": "inherited verify_surface",
                                          "sample": sample["file"], "assertion_args_repr": repr(error.args)})
            raw_values.append(raw)
        check(raw_values[0] == raw_values[1] == raw_values[2], "every full within-state triple literally equal")
        images[state_name] = raw_values[0]
        width, height, _ = decode(raw_values[0])
        png_name = folder + "/" + safe_name(state_name + ".png")
        png = read_member(archive, inventory, png_name, PNG_PRINT_LIMIT, retain=True)
        with Image.open(io.BytesIO(png)) as image:
            require(image.format == "PNG" and image.mode == "RGB" and image.size == (width, height),
                    "original PNG format/dimensions")
            check(image.tobytes() == raw_values[0][20:], "original complete PNG equals retained whole RGB")
        pngs[state_name] = {"member": png_name, **digest(png)}
        summaries[state_name] = {"raw": digest(raw_values[0]), "state": canonical_identity(record["state"]),
            "normalized_state": canonical_identity(contract(record["state"], role == "original")),
            "is_Shell_dialog": is_shell_dialog(record["state"]), "triple_files": [s["file"] for s in record["samples"]],
            "PNG": pngs[state_name]}
    readiness_summary = {}
    for state_name, attempts in readiness.items():
        rows = []
        for sample in attempts[-3:]:
            raw = read_member(archive, inventory, folder + "/" + sample["file"], MEMBER_LIMIT)
            require(digest(raw) == sample["raw"], "last-three readiness exact bytes")
            rows.append((sample["before"], raw, sample["after"]))
        check(rows[0] == rows[1] == rows[2] and rows[0][0] == rows[0][2], "literal readiness terminal triple")
        readiness_summary[state_name] = {"attempts": len(attempts),
            "terminal_triple_equal": rows[0] == rows[1] == rows[2] and rows[0][0] == rows[0][2],
            "all_rows": [{"file": r["file"], "raw": r["raw"],
                          "before": canonical_identity(r["before"]), "after": canonical_identity(r["after"])}
                         for r in attempts]}
    summary = {"role": role, "mode": mode, "report_member": name, "report_identity": member_identity(inventory, name),
        "status": report["status"], "exe": report["exe"], "exit_code": report["exit_code"],
        "initial": initial, "activation_attempts": report.get("activation_attempts", []),
        "inputs": report["inputs"], "profile_before": report["profile_before"], "profile_after": report["profile_after"],
        "database_before": report["database_before"], "database_after": report["database_after"],
        "actual_dpi_required": report["actual_dpi_required"], "external_capture": backend,
        "capture_count": len(captures), "state_count": len(images),
        "retained_validation_checks_passed": not validation_errors, "validation_errors": validation_errors,
        "all_raw_identities_and_formats_verified": True, "states": summaries, "readiness": readiness_summary,
        "passive_UISTATE_not_measured_in_startup": True,
        "full_original_report_retained": "ARM64/selected/" + name}
    save("ARM64/analysis/" + role + "-" + mode + ".json", summary)
    # No full repeated before/after control trees are printed here.
    packet("startup_report_" + role + "_" + mode, "ARM64", summary)
    return {"role": role, "mode": mode, "report": report, "images": images, "pngs": pngs, "summary": summary}




def pixel_statistics(left, right, state):
    from PIL import Image, ImageChops
    require(left[:20] == right[:20], "same complete raw dimensions/flags for pixel statistics")
    width, height, flags = decode(left)
    different, channel_counts, sums, maxima, box = 0, [0, 0, 0], [0, 0, 0], [0, 0, 0], None
    if left != right:
        a = Image.frombytes("RGB", (width, height), left[20:])
        b = Image.frombytes("RGB", (width, height), right[20:])
        delta = ImageChops.difference(a, b)
        channels = delta.split()
        combined = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
        hist = combined.histogram()
        different = width * height - hist[0]
        box = list(combined.getbbox()) if different else None
        for index, channel in enumerate(channels):
            values = channel.histogram()
            channel_counts[index] = width * height - values[0]
            sums[index] = sum(i * count for i, count in enumerate(values))
            maxima[index] = max(i for i, count in enumerate(values) if count)
    origin = state["desktop_surface"]["origin"]
    screen_box = None if box is None else [origin[0] + box[0], origin[1] + box[1],
                                           origin[0] + box[2], origin[1] + box[3]]
    require((different == 0) == (left == right), "complete byte/pixel equality agrees")
    return {"width": width, "height": height, "flags": flags, "pixels_examined": width * height,
        "different_pixels": different, "different_channels_RGB": channel_counts,
        "absolute_channel_sum_RGB": sums, "maximum_channel_difference_RGB": maxima,
        "bbox_relative_half_open": box, "bbox_screen_half_open": screen_box,
        "all_pixels_compared": True, "masked_pixels": 0, "tolerance": 0,
        "format": "complete RGB, three bytes per pixel; no alpha or reserved byte"}


def gate_membership(first, second, name):
    roles = {first["role"], second["role"]}
    modes = {first["mode"], second["mode"]}
    left = first["report"]["states"][name]["state"]
    right = second["report"]["states"][name]["state"]
    if len(roles) == 1 and modes == set(SHELL_RUNS[2:]) and is_shell_dialog(left):
        return "existing startup original A/A" if first["role"] == "original" else "existing startup native B/B"
    if roles == set(ROLES) and len(modes) == 1 and first["mode"] in SHELL_RUNS[2:]:
        return "existing startup hot A/B"
    return "descriptive additional pair; not an added or reclassified qualification gate"


def matrix(runs, validation_errors):
    pairs = []
    for first, second in itertools.combinations(runs, 2):
        require(set(first["images"]) == set(second["images"]), "same unchanged ten-state schedule in every Shell run")
        states = {}
        for name in first["images"]:
            a, b = first["report"]["states"][name], second["report"]["states"][name]
            states[name] = {"left_raw": digest(first["images"][name]), "right_raw": digest(second["images"][name]),
                "literal_control_state_equal": a["state"] == b["state"],
                "inherited_control_contract_equal": contract(a["state"], first["role"] == "original") ==
                                                   contract(b["state"], second["role"] == "original"),
                "left_controls": canonical_identity(a["state"]), "right_controls": canonical_identity(b["state"]),
                "RGB": pixel_statistics(first["images"][name], second["images"][name], a["state"]),
                "existing_check_membership": gate_membership(first, second, name)}
        pair = {"left": first["role"] + "/" + first["mode"], "right": second["role"] + "/" + second["mode"],
                "states": states,
                "left_validation_errors": first["summary"]["validation_errors"],
                "right_validation_errors": second["summary"]["validation_errors"]}
        pairs.append(pair)
    require(len(pairs) == 28 and all(len(row["states"]) == 10 for row in pairs), "complete eight-run/28-pair/280-state matrix")
    required_counts = {"existing startup original A/A": 8, "existing startup native B/B": 8,
                       "existing startup hot A/B": 20}
    actual_counts = {kind: sum(row["existing_check_membership"] == kind
        for pair in pairs for row in pair["states"].values()) for kind in required_counts}
    if actual_counts != required_counts:
        validation_errors.append({"report": "startup-full-pair-matrix",
            "predicate": "actual inherited startup gate coverage", "expected": required_counts, "actual": actual_counts})
    value = {"role_order": [r["role"] + "/" + r["mode"] for r in runs], "pairs": pairs,
        "inherited_required_check_counts": required_counts, "actual_inherited_check_counts": actual_counts,
        "pair_count": 28, "state_pair_count": 280, "strict_differences_described_without_early_abort": True,
        "old_first_failure": list(FAILED_GUARD), "no_new_qualification_verdict": True}
    save("ARM64/startup-full-pair-matrix.json", value)
    packet("startup_full_pair_matrix", "ARM64", value)
    return value


def changed_pixels(left, right, state):
    width, height, _ = decode(left)
    require(left[:20] == right[:20], "failed pair same complete surface")
    path = OUT / "ARM64/failed-AA-changed-pixels.jsonl"
    count, size, checksum, small = 0, 0, hashlib.sha256(), []
    colours = Counter()
    x0, y0 = state["desktop_surface"]["origin"]
    with path.open("xb") as stream:
        for offset in range(20, len(left), 3):
            a, b = left[offset:offset + 3], right[offset:offset + 3]
            if a == b: continue
            index = (offset - 20) // 3
            row = {"x": index % width, "y": index // width,
                   "screen_x": x0 + index % width, "screen_y": y0 + index // width,
                   "left_RGB": list(a), "right_RGB": list(b)}
            raw = (json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")
            size += len(raw); require(size <= DIFF_FILE_LIMIT, "complete failed-pair tuple-file cap")
            checksum.update(raw); stream.write(raw); count += 1
            if count <= 256: small.append(row)
            colours[(tuple(a), tuple(b))] += 1
    return {"changed_pixel_count": count,
        "complete_tuple_file": {"path": path.relative_to(OUT).as_posix(), "bytes": size, "sha256": checksum.hexdigest()},
        "tuples": small if count <= 256 else {"not_printed": True, "count": count,
            "reason": "more than 256 tuples; complete literal JSONL is retained with exact identity above"},
        "colour_pairs": [{"left_RGB": list(a), "right_RGB": list(b), "pixels": n}
                         for (a, b), n in colours.most_common(32)],
        "colour_pairs_total": len(colours), "colour_pairs_printed": min(32, len(colours)),
        "colour_pairs_projection": len(colours) > 32, "total_changed_colour_pixels": sum(colours.values())}


def failed_pair(archive, inventory, runs):
    sides = [next(r for r in runs if r["role"] == FAILED_ROLE and r["mode"] == mode) for mode in SHELL_RUNS[2:]]
    a, b = (r["images"][FAILED_STATE] for r in sides)
    require(a != b, "named original A/A raw failure must reproduce on retained bytes")
    result = {"role": FAILED_ROLE, "state": FAILED_STATE, "original_failure": list(FAILED_GUARD),
        "RGB": pixel_statistics(a, b, sides[0]["report"]["states"][FAILED_STATE]["state"]),
        "changed_pixels": changed_pixels(a, b, sides[0]["report"]["states"][FAILED_STATE]["state"]),
        "sides": [], "full_original_reports_retained": True,
        "scope": "retained original A/A facts only; no product/fixture/cause verdict"}
    for run in sides:
        report = run["report"]; record = report["states"][FAILED_STATE]
        captures = []
        for sample in record["samples"]:
            sequence = str(int(re.fullmatch(r"records/p7-desktop-(\d{6})\.bin", sample["file"])[1]))
            prep = [row for row in report["external_capture_environment"] if str(row["sequence"]) == sequence]
            require(len(prep) == 1, "one actual failing-sample caret getter")
            captures.append({"file": sample["file"], "raw": sample["raw"],
                "before_control_identity": canonical_identity(sample["before"]),
                "after_control_identity": canonical_identity(sample["after"]),
                "before_equals_record_state": sample["before"] == record["state"],
                "after_equals_record_state": sample["after"] == record["state"],
                "scene": report["desktop_capture_scenes"][sequence], "caret_preparation": prep[0]})
        result["sides"].append({"run": run["role"] + "/" + run["mode"],
            "report_identity": run["summary"]["report_identity"],
            "full_control_state": record["state"], "actual_triple": captures,
            "initial": report["external_environment_preparation"], "observed_startup": report["observed_startup"],
            "activation_attempts": report.get("activation_attempts", []),
            "readiness": run["summary"]["readiness"][FAILED_STATE],
            "PNG": run["pngs"][FAILED_STATE],
            "validation_errors": run["summary"]["validation_errors"],
            "projection": "sample before/after trees identified exactly; equality to the printed record state is explicit; all original trees remain in the identified report"})
    result["literal_control_state_equal"] = result["sides"][0]["full_control_state"] == result["sides"][1]["full_control_state"]
    result["inherited_control_contract_equal"] = contract(result["sides"][0]["full_control_state"], True) == contract(result["sides"][1]["full_control_state"], True)
    require(result["RGB"]["different_pixels"] == result["changed_pixels"]["changed_pixel_count"], "independent C/Python changed-pixel counts")
    save("ARM64/failed-AA-full-evidence.json", result)
    packet("failed_original_AA_full_evidence", "ARM64", result)
    for run in sides:
        name = run["pngs"][FAILED_STATE]["member"]
        raw = read_member(archive, inventory, name, PNG_PRINT_LIMIT, retain=True)
        png_packet(raw, name, "ARM64", run["role"] + "/" + run["mode"])
    return result




def retained_environment(archive, inventory):
    shell = read_json(archive, inventory, "shell-environment/owner.json")
    caret = read_json(archive, inventory, "caret-environment/owner.json")
    environment = read_json(archive, inventory, "environment-startup-shell.json")
    raw = read_member(archive, inventory, "desktop-startup-shell.jsonl", JSON_LIMIT, retain=True)
    desktop = {}
    for line in raw.decode("utf-8-sig").splitlines():
        row = parse(line.encode("utf-8"))
        require(isinstance(row, dict) and len(row) == 1 and not (set(row) & set(desktop)), "literal unique desktop facts")
        desktop.update(row)
    phases = shell["phase_results"]
    require(len(phases) == 1 and phases[0]["phase"] == "startup-shell", "failed before all later phases")
    row = phases[0]
    require(row["joined"] is True and row["launch_attempted"] is True
            and row["runner_return_code"] == row["runner_dead"]["exit_code"] == 0
            and row["runner_dead"]["wait"] == "WAIT_OBJECT_0"
            and row["runner_dead"]["identity"] == row["runner_identity"]
            and row["desktop"] == member_identity(inventory, "desktop-startup-shell.jsonl"),
            "retained held-runner successful exit/desktop binding")
    require(re.fullmatch(r"JPEGsnoopNativeUi_" + str(row["runner_identity"]["pid"]) + r"_\d+", desktop["created"])
            and desktop["input_active"] == desktop["created"]
            and desktop["input_restored"] == desktop["input_before"]
            and all(desktop[key] == "0" for key in ("observer_exit", "owned_processes_remaining",
                "owned_cleanup_terminated", "owned_cleanup_processes_remaining", "owned_cleanup_error", "cleanup_error")),
            "actual retained isolated desktop has zero descendants and restored input")
    require(shell["status"] == "FAIL" and shell["host_restored"] is True
            and caret["status"] == "FAILED_OPERATION_RESTORED"
            and caret["cleanup"]["restored"] is True and caret["cleanup"]["errors"] == []
            and caret["cleanup"]["after"] == caret["baseline"]
            and caret["cleanup"]["proof"]["runner_identity"] == row["runner_identity"]
            and caret["cleanup"]["proof"]["runner_dead"] == row["runner_dead"]
            and caret["cleanup"]["proof"]["desktop_cleanup"] == desktop
            and caret["cleanup"]["proof"]["desktop"] == row["desktop"],
            "retained operation FAIL and exact reported restoration stay distinct")
    require(environment["phase"] == "startup-shell" and environment["arch"] == "ARM64"
            and not environment["failures"] and environment["caret_restored"] is True
            and environment["cursor_restored"] is True, "completed startup phase before outer A/A assertion")
    mouse_modes = literal_assignment("tests/P7ShellEnvironment.py", "MODES")
    planned = [role + "/" + mode + "/shell-preparation/report.json" for role in ROLES for mode in mouse_modes]
    actual = [name for name in planned if name in inventory]
    require(actual == [], "new mouse precondition not reached by this exact failed run")
    phase_log = read_member(archive, inventory, "observe-startup-shell.log", JSON_LIMIT, retain=True)
    activation = []
    for index, line in enumerate(phase_log.decode("utf-8-sig").splitlines(), 1):
        if line.startswith("Foreground activation "):
            text = line[len("Foreground activation "):]
            activation.append({"line": index, "literal_record": parse(text.encode("utf-8")),
                               "record_text_identity": digest(text.encode("utf-8"))})
    value = {"shell_owner": shell, "caret_owner": caret, "phase_environment": environment,
        "desktop": desktop, "activation_events": activation,
        "activation_log": member_identity(inventory, "observe-startup-shell.log"),
        "planned_mouse_preparations": len(planned), "actual_mouse_preparations": len(actual),
        "actual_caption_precondition_calls": 0, "later_phase_reports_not_fabricated": True,
        "qualification_result": "ORIGINAL_FAIL_PRESERVED",
        "restoration_scope": "literal original receipts and bound desktop facts; no Win32 calls in inspector"}
    save("ARM64/environment-and-history.json", value)
    packet("retained_environment_and_history", "ARM64", value)
    return desktop, value


def inspect():
    sources = verify_source()
    job = verify_api()
    (OUT / "ARM64").mkdir(exist_ok=True)
    zipped = download("ARM64", PIN)
    with zipfile.ZipFile(OUT / "ARM64/original-artifact.zip") as archive:
        inventory = inspect_zip(archive)
        context, native, build = retained_bindings(archive, inventory, sources)
        desktop, environment = retained_environment(archive, inventory)
        actual_order = [(role, mode) for mode in SHELL_RUNS for role in ROLES]
        first = [(FAILED_ROLE, mode) for mode in SHELL_RUNS[2:]]
        read_order = first + [key for key in actual_order if key not in first]
        by_key, memory, validation_errors, named = {}, 0, [], None
        for role, mode in read_order:
            run = validate_report(archive, inventory, role, mode, build, desktop)
            memory += sum(len(raw) for raw in run["images"].values())
            require(memory <= CACHE_LIMIT, "bounded first-sample matrix cache; never drop a state")
            by_key[(role, mode)] = run
            validation_errors.extend(run["summary"]["validation_errors"])
            if len(by_key) == 2:
                # Print the named pair before unrelated later report validation.
                named = failed_pair(archive, inventory, [by_key[key] for key in first])
        runs = [by_key[key] for key in actual_order]
        require(named is not None, "named retained A/A evidence emitted")
        full_matrix = matrix(runs, validation_errors)
        data_keys = ("inputs", "profile_before", "database_before", "actual_dpi_required")
        data_matrix = [{"left": a["role"] + "/" + a["mode"], "right": b["role"] + "/" + b["mode"],
            "literal_field_equal": {key: a["report"][key] == b["report"][key] for key in data_keys}}
            for a, b in itertools.combinations(runs, 2)]
        save("ARM64/input-profile-pair-matrix.json", data_matrix)
        packet("startup_input_profile_pair_matrix", "ARM64", data_matrix)
        result = {"schema": "jpegsnoop-startup-shell-retained-inspection-v1",
            "status": ("FAIL_RETAINED_OBSERVATION_VALIDATION" if validation_errors
                       else "INSPECTED_ORIGINAL_AA_FAILURE_PRESERVED"), "release_ready": False,
            "qualification_claim": False, "producer_run": RUN, "producer_attempt": 1,
            "producer_head": SOURCE, "producer_tree": SOURCE_TREE, "producer_job": PIN["job"],
            "producer_job_conclusion": job["conclusion"], "retained_product_source": PRODUCT_SOURCE,
            "artifact": PIN["artifact"], "zip": zipped, "entries": len(inventory),
            "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
            "whole_zip_SHA256_and_all_member_CRC_SHA256_verified": True,
            "entire_original_seal_verified": True, "Shell_reports": len(runs),
            "states": sum(len(run["images"]) for run in runs),
            "within_state_triples": sum(len(run["images"]) for run in runs),
            "actual_raw_capture_count": sum(run["summary"]["capture_count"] for run in runs),
            "retained_observation_validation_passed": not validation_errors,
            "retained_observation_validation_errors": validation_errors,
            "all_28_pairs_280_states_described": True,
            "existing_startup_mandatory_pair_results": [
                {"left": pair["left"], "right": pair["right"],
                 "states": {name: {"raw_equal": row["RGB"]["different_pixels"] == 0,
                                  "inherited_control_contract_equal": row["inherited_control_contract_equal"],
                                  "existing_check_membership": row["existing_check_membership"]}
                            for name, row in pair["states"].items()
                            if row["existing_check_membership"].startswith("existing startup")}}
                for pair in full_matrix["pairs"] if any(row["existing_check_membership"].startswith("existing startup")
                                                       for row in pair["states"].values())],
            "original_failed_pair_RGB": named["RGB"],
            "original_failed_pair_literal_controls_equal": named["literal_control_state_equal"],
            "actual_new_mouse_preparations": 0,
            "original_failure_not_reclassified": True,
            "old_gate_or_product_executions": 0, "compiler_executions": 0, "project_imports": 0,
            "cause_not_established_by_inspection_status": True}
    for name, identity in sources.items():
        require(digest((ROOT / name).read_bytes()) == identity, "read-only inspector changed producer source: " + name)
    result["verified_producer_files_before_and_after"] = len(sources)
    result["elapsed_seconds"] = time.monotonic() - START
    result["stdout_cap"] = PRINT_LIMIT
    save("inspection.json", result)
    packet("startup_inspection_summary", "ARM64", result)
    require(not result["retained_observation_validation_errors"],
            "retained observation validation failed; complete available matrix/images already emitted")


def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                         "ctypes.dlopen", "winreg.")):
        raise AssertionError("process/Windows execution is outside this read-only inspector: " + event)


def timeout(signum, frame):
    raise TimeoutError("fixed 900-second read-only startup inspection deadline")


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
        failure = {"status": "FAIL_READ_ONLY_STARTUP_INSPECTION", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        save("selected-members-read.json", READ_MEMBERS)
        signal.alarm(0)

