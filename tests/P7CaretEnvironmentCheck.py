#!/usr/bin/env python3
"""Fixed runtime-only / persistent caret experiment on retained ordinary EXEs.

Four ordinary launches per architecture, one existing active-drop-stop pair
per policy. No product/compiler rebuild, capture retry, pixel substitution,
full UI qualification, or claim about the historical 530-ms writer.
"""
from __future__ import annotations
import argparse
import base64
import binascii
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import P7CaretEnvironment as caret
import P7OrdinaryProductUi as ordinary
import P7ShellEnvironment as shell
from P44ProductBatch import manifest as batch_manifest
from P44ProductBatchDrop import verify_batch_drop

ui, ROOT = ordinary.ui, ordinary.ROOT
REPO = "matedwq/JPEGSnoop"
SOURCE = "6a1120d8450ddd5f404ed5cfab4a6072c38a32d2"
SOURCE_TREE = "b58c5b20957e89604f33ff17404831a78bc77ccf"
PRODUCER_RUN = 49881042943
BRANCH = "P7_Caret_Environment_Check"
WORKFLOW = ".github/workflows/caret-environment-check.yml"
DRIVER = "tests/P44ProductBatchDrop.py"
DRIVER_SHA = "65e1cd1a47be913361381ae4e4b7bed2148ee38a0908def0dcfca0e67814e85a"
ADDED = ("tests/P7CaretEnvironment.py", "tests/P7CaretEnvironmentCheck.py",
         "tests/P7CaretEnvironmentGuards.py", WORKFLOW, "docs/P7_CARET_ENVIRONMENT_CHECK.md")
MODE, PHASE = "batch-drop-stop", "active-drop-stop"
SCOPE = "SOURCE_AND_MEASUREMENT_SCOPE_DIAGNOSTIC_ONLY"
POLICIES = (("R", "runtime-only"), ("P", "persisted-and-runtime"))
PINS = {
    "x64": {"artifact": 17040944910, "bytes": 871290097,
        "sha256": "69d6c7402982bedf96b07781793611d1875f586744186022f2051ca18e32ad06",
        "job": 153728999333, "job_name": "ordinary_ui (windows-2025-vs2026, x64, amd64, x64)",
        "candidate": {"bytes": 2448896, "sha256": "1a4f514618cdb0a250e09e08cd40ad285163999f38bac72d9c764d35c4cd6137"}},
    "ARM64": {"artifact": 17044387178, "bytes": 946570987,
        "sha256": "35eca0378961b5bd1e33cd545d4bd8f8e4f8f4a805754ec73abbc82adf1ada0a",
        "job": 153728999199, "job_name": "ordinary_ui (windows-11-arm, ARM64, arm64, arm64)",
        "candidate": {"bytes": 2358784, "sha256": "13bfda3f6f5707a3a10f5e5980c9162a4fc3766f5898ff400b2cb11cc783134f"}},
}
SELECTED = ("build.json", "candidate-selection.json",
    "build/original/product/JPEGsnoop.exe", "build/native/JPEGsnoop.exe",
    "build/NativeUiDesktopRunner.exe", "build/P44FileDropSource.exe",
    "build/original/source-manifest.json", "build/original/version-only-patch.json",
    "build/original/version-only-source.tar")
API_LIMIT, SELECTED_LIMIT, ENTRY_LIMIT = 4 * 1024**2, 256 * 1024**2, 20000
MEMBER_LIMIT = 128 * 1024**2


def require(value, message):
    if not value:
        raise AssertionError(message)


def digest(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def file_info(path):
    with Path(path).open("rb") as stream:
        return {"bytes": Path(path).stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=True, allow_nan=False, indent=2)
        stream.write("\n")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)


def load(path, cap=MEMBER_LIMIT):
    require(Path(path).stat().st_size <= cap, "bounded JSON file")
    return parse(Path(path).read_bytes())


def safe_name(name, directory=False):
    require(isinstance(name, str) and name and "\0" not in name and "\\" not in name, "unsafe path")
    require(len(name) <= 1024 and not any(ord(c) < 32 for c in name), "path size/control character")
    value = name[:-1] if directory and name.endswith("/") else name
    posix, windows = PurePosixPath(value), PureWindowsPath(value)
    require(not posix.is_absolute() and not windows.drive and not windows.root, "absolute/drive path")
    require(str(posix) == value and all(part not in ("", ".", "..") for part in value.split("/"))
            and ":" not in value, "noncanonical path")
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


OPENER = urllib.request.build_opener(NoRedirect())


def api_request(route):
    require(route.startswith("/repos/" + REPO + "/"), "API repository boundary")
    return urllib.request.Request("https://api.github.com" + route, headers={
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": "Bearer " + os.environ["GH_TOKEN"]})


def api(route):
    with OPENER.open(api_request(route), timeout=30) as response:
        require(response.status == 200, "API status")
        raw = response.read(API_LIMIT + 1)
    require(len(raw) <= API_LIMIT, "API JSON cap")
    return parse(raw)


def source_binding(arch):
    require(__debug__ and arch in PINS, "assertions and declared native architecture")
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF_NAME") == BRANCH
            and os.environ.get("GITHUB_EVENT_NAME") == "push" and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "diagnostic workflow/attempt")
    current = os.environ["GITHUB_SHA"]
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + current)
    comparison = api(base + "/compare/" + SOURCE + "..." + current)
    require([row["sha"] for row in commit["parents"]] == [SOURCE], "direct diagnostic parent")
    require(comparison["status"] == "ahead" and comparison["total_commits"] == 1, "one reviewed source commit")
    changes = {row["filename"]: row for row in comparison["files"]}
    require({name: row["status"] for name, row in changes.items()}
            == {DRIVER: "modified", **{name: "added" for name in ADDED}}, "six-file scope")
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(tree["sha"] == SOURCE_TREE and not tree["truncated"], "complete producer source tree")
    blobs = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(blobs) == 871 and len({row["path"] for row in blobs}) == 871, "producer source count")
    producer_sources, current_sources = {}, {}
    for row in blobs:
        name = safe_name(row["path"])
        path = ROOT / name
        require(row["mode"] in ("100644", "100755") and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), "source path/mode")
        raw = path.read_bytes()
        current_sources[name] = digest(raw)
        if name == DRIVER:
            require(current_sources[name]["sha256"] == DRIVER_SHA and git_blob(raw) == changes[name]["sha"],
                    "only accepted anchor implementation")
            old = api(base + "/git/blobs/" + row["sha"])
            require(old["encoding"] == "base64" and old["sha"] == row["sha"], "historical replay source")
            prior = base64.b64decode("".join(old["content"].splitlines()), validate=True)
            require(git_blob(prior) == row["sha"] and len(prior) == old["size"], "historical source bytes")
            producer_sources[name] = digest(prior)
        else:
            require(git_blob(raw) == row["sha"], "unchanged producer source: " + name)
            producer_sources[name] = current_sources[name]
    for name in ADDED:
        raw = (ROOT / name).read_bytes()
        require(git_blob(raw) == changes[name]["sha"], "new reviewed source blob: " + name)
        current_sources[name] = digest(raw)
    context = {"controller_sha": current, "controller_tree": commit["tree"]["sha"],
        "controller_run": os.environ["GITHUB_RUN_ID"], "controller_attempt": "1",
        "producer_sha": SOURCE, "producer_tree": SOURCE_TREE, "producer_run": PRODUCER_RUN,
        "producer_attempt": 1, "architecture": arch, "scope": SCOPE}
    return {"context": context, "commit": commit, "comparison": comparison, "producer_tree": tree,
            "producer_sources": producer_sources, "current_sources": current_sources}


def verify_current_sources(receipt):
    context = receipt["context"]
    require(context["controller_sha"] == os.environ["GITHUB_SHA"]
            and context["controller_run"] == os.environ["GITHUB_RUN_ID"]
            and context["controller_attempt"] == os.environ["GITHUB_RUN_ATTEMPT"] == "1",
            "same diagnostic source/run/attempt")
    require(context["producer_sha"] == SOURCE and context["producer_tree"] == SOURCE_TREE
            and context["producer_run"] == PRODUCER_RUN and context["producer_attempt"] == 1
            and context["scope"] == SCOPE and context["architecture"] in PINS, "fixed producer scope")
    commit, comparison, tree = receipt["commit"], receipt["comparison"], receipt["producer_tree"]
    require(commit["sha"] == context["controller_sha"] and commit["tree"]["sha"] == context["controller_tree"]
            and [row["sha"] for row in commit["parents"]] == [SOURCE], "direct diagnostic commit binding")
    require(comparison["status"] == "ahead" and comparison["total_commits"] == 1, "single reviewed diagnostic delta")
    changes = {row["filename"]: row for row in comparison["files"]}
    require({name: row["status"] for name, row in changes.items()}
            == {DRIVER: "modified", **{name: "added" for name in ADDED}}, "exact six-file replay scope")
    require(tree["sha"] == SOURCE_TREE and not tree["truncated"], "complete original source identity")
    blobs = {row["path"]: row for row in tree["tree"] if row["type"] == "blob"}
    require(len(blobs) == 871 and set(receipt["producer_sources"]) == set(blobs)
            and set(receipt["current_sources"]) == set(blobs) | set(ADDED), "all source entries are bound")
    for name, expected in receipt["current_sources"].items():
        safe_name(name)
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT)
                and file_info(path) == expected, "current source byte identity: " + name)
        raw = path.read_bytes()
        require(git_blob(raw) == (changes[name]["sha"] if name in changes else blobs[name]["sha"]),
                "actual current Git blob: " + name)
        if name in blobs and name != DRIVER:
            require(receipt["producer_sources"][name] == expected, "unchanged source also binds producer")
    require(receipt["current_sources"][DRIVER]["sha256"] == DRIVER_SHA
            and receipt["producer_sources"][DRIVER] == {"bytes": 23053,
                "sha256": "d4dbd08e88f3e01e2f6d4d404a1b00ec2c35772c609ae7b7474d5c570372180a"},
            "qualified hardlink delta and literal historical replay driver")


def producer_metadata(arch):
    pin, base = PINS[arch], "/repos/" + REPO
    run = api(base + "/actions/runs/" + str(PRODUCER_RUN))
    job = api(base + "/actions/jobs/" + str(pin["job"]))
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    require(run["id"] == PRODUCER_RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["head_branch"] == "P7_Final_Candidate"
            and run["event"] == "push" and run["path"] == ".github/workflows/final-native-candidate.yml",
            "exact failed producer run")
    require(job["id"] == pin["job"] and job["run_id"] == PRODUCER_RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == pin["job_name"]
            and job["status"] == "completed" and job["conclusion"] == "failure", "completed original UI job")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == "final-ui-" + arch
            and artifact["size_in_bytes"] == pin["bytes"] and artifact["digest"] == "sha256:" + pin["sha256"]
            and artifact["expired"] is False, "whole original artifact identity")
    require(artifact["workflow_run"] == {"id": PRODUCER_RUN, "repository_id": 1445577784,
        "head_repository_id": 1445577784, "head_branch": "P7_Final_Candidate", "head_sha": SOURCE},
        "original artifact producer identity")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact producer lifetime")
    return {"run": run, "job": job, "artifact": artifact}


def download(path, pin):
    route = "/repos/" + REPO + "/actions/artifacts/" + str(pin["artifact"]) + "/zip"
    try:
        response = OPENER.open(api_request(route), timeout=30)
    except urllib.error.HTTPError as error:
        require(error.code == 302, "single authenticated archive redirect")
        location = error.headers.get("Location", "")
        error.close()
    else:
        response.close()
        raise AssertionError("archive endpoint did not redirect")
    url = urllib.parse.urlsplit(location)
    require(url.scheme == "https" and url.hostname and not url.username and not url.password
            and not url.fragment and url.port in (None, 443), "signed HTTPS archive authority")
    request = urllib.request.Request(location, headers={"Accept": "application/octet-stream"})
    count, checksum = 0, hashlib.sha256()
    deadline = time.monotonic() + 480
    with OPENER.open(request, timeout=30) as response, path.open("xb") as target:
        require(response.status == 200, "archive HTTP status")
        if response.headers.get("Content-Length") is not None:
            require(int(response.headers["Content-Length"]) == pin["bytes"], "archive HTTP length")
        while True:
            require(time.monotonic() <= deadline, "fixed archive transfer budget")
            raw = response.read(1024**2)
            if not raw:
                break
            count += len(raw)
            require(count <= pin["bytes"] <= 1024**3, "pinned ZIP length bound")
            target.write(raw)
            checksum.update(raw)
    require(count == pin["bytes"] and checksum.hexdigest() == pin["sha256"], "entire ZIP bytes/SHA256")
    return {"bytes": count, "sha256": checksum.hexdigest(), "signed_url_recorded": False}


def selected_inputs(path, directory, pin):
    directory.mkdir()
    inventory, names, folded = {}, set(), set()
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        require(0 < len(entries) <= ENTRY_LIMIT, "original ZIP entry cap")
        for row in entries:
            require(row.orig_filename == row.filename, "original ZIP name truncation")
            name = safe_name(row.filename, row.is_dir())
            require(name not in names and name.casefold() not in folded, "ambiguous original ZIP paths")
            names.add(name); folded.add(name.casefold())
            require(stat.S_IFMT(row.external_attr >> 16) in (0, stat.S_IFREG, stat.S_IFDIR)
                    and not row.flag_bits & 1
                    and row.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    and (not row.is_dir() or row.file_size == 0), "ZIP special/encrypted member")
            require(0 <= row.header_offset < pin["bytes"] and 0 <= row.compress_size <= pin["bytes"],
                    "ZIP member outside archive")
            inventory[name] = {"bytes": row.file_size, "crc32": f"{row.CRC:08x}",
                "compressed_bytes": row.compress_size, "selected": name in SELECTED, "directory": row.is_dir()}
        require(all(name in inventory and not inventory[name]["directory"] for name in SELECTED), "complete retained inputs")
        require(sum(inventory[name]["bytes"] for name in SELECTED) <= SELECTED_LIMIT
                and all(inventory[name]["bytes"] <= MEMBER_LIMIT for name in SELECTED), "selected input expansion bounds")
        identities = {}
        for name in SELECTED:
            target = directory / name
            require(target.resolve().is_relative_to(directory.resolve()), "retained destination ownership")
            target.parent.mkdir(parents=True, exist_ok=True)
            count, crc, checksum = 0, 0, hashlib.sha256()
            with archive.open(name) as source, target.open("xb") as output:
                while True:
                    data = source.read(1024**2)
                    if not data:
                        break
                    count += len(data)
                    require(count <= inventory[name]["bytes"], "selected member expansion")
                    output.write(data); checksum.update(data); crc = binascii.crc32(data, crc)
            require(count == inventory[name]["bytes"] and f"{crc & 0xffffffff:08x}" == inventory[name]["crc32"],
                    "selected CRC/size")
            identities[name] = {"bytes": count, "sha256": checksum.hexdigest(), "crc32": inventory[name]["crc32"]}
    return {"inventory": inventory, "selected": identities, "all_member_crc_checked": False,
            "selected_crc_checked": True, "whole_zip_sha256_verified": True}


def verify_pe(path, arch, identity, product=False):
    require(file_info(path) == identity, "retained executable identity")
    raw = path.read_bytes()
    require(raw[:2] == b"MZ" and len(raw) >= 64, "retained PE header")
    offset = struct.unpack_from("<I", raw, 60)[0]
    require(offset + 24 <= len(raw) and raw[offset:offset + 4] == b"PE\0\0"
            and struct.unpack_from("<H", raw, offset + 4)[0] == {"x64": 0x8664, "ARM64": 0xaa64}[arch], "native PE machine")
    if product:
        ordinary.verify_version(path, "1.8.6.9")


def verify_retained(directory, arch, source, frozen_tree):
    build, selection = load(directory / "build.json"), load(directory / "candidate-selection.json")
    require(build["candidate_commit"] == SOURCE and build["original_commit"] == ui.PIN
            and build["version"] == "1.8.6.9" and build["arch"] == arch, "retained product/source metadata")
    require(selection["commit"] == SOURCE and selection["arch"] == arch
            and selection["exe"] == build["native"]["exe"] == PINS[arch]["candidate"]
            and selection["release_ready"] is False, "retained selected ordinary candidate")
    require(build["support"] and all(source["producer_sources"].get(name) == row
                                    for name, row in build["support"].items()), "retained producer support bytes")
    for role, name in (("original", "build/original/product/JPEGsnoop.exe"),
                       ("native", "build/native/JPEGsnoop.exe")):
        require(build[role]["ordinary_executable"] is True and build[role]["observer_additions"] is False,
                "ordinary product, no observer addition")
        verify_pe(directory / name, arch, build[role]["exe"], product=True)
    for key, name in (("desktop_runner", "build/NativeUiDesktopRunner.exe"),
                      ("file_drop_source", "build/P44FileDropSource.exe")):
        verify_pe(directory / name, arch, build[key])
    manifest_path = directory / "build/original/source-manifest.json"
    archive_path = directory / "build/original/version-only-source.tar"
    require(file_info(manifest_path) == build["original"]["source_manifest"]
            and file_info(archive_path) == build["original"]["source_archive"], "version-only provenance files")
    manifest = load(manifest_path)
    expected = {row["path"]: row for row in frozen_tree["tree"] if row["type"] == "blob"}
    require(not frozen_tree["truncated"] and set(expected) == set(manifest), "complete frozen oracle inventory")
    seen, adapted = set(), {}
    with tarfile.open(archive_path, "r:") as archive:
        for row in archive:
            name = safe_name(row.name)
            require(row.isfile() and name in expected and name not in seen and row.size <= MEMBER_LIMIT,
                    "version-only tar member")
            seen.add(name)
            raw = archive.extractfile(row).read()
            require(len(raw) == row.size, "version-only tar exact member size")
            original = raw
            if name == "source/snoop.h":
                needle = b'#define VERSION_STR _T("1.8.6.9")'
                require(raw.count(needle) == 1, "one declared original version macro")
                original = raw.replace(needle, b'#define VERSION_STR _T("1.8.6.8")', 1)
                adapted[name] = {"before": digest(original), "after": digest(raw)}
            elif name == "source/JPEGsnoop.rc":
                original = raw.replace(b"1,8,6,9", b"1,8,6,8").replace(b"1.8.6.9", b"1.8.6.8")
                require(original != raw, "original version resource changed")
                adapted[name] = {"before": digest(original), "after": digest(raw)}
            require(git_blob(original) == expected[name]["sha"] and digest(original) == manifest[name],
                    "oracle source changed outside the exact version declaration: " + name)
    require(seen == set(expected) and set(adapted) == {"source/snoop.h", "source/JPEGsnoop.rc"}, "complete version-only archive")
    patches = load(directory / "build/original/version-only-patch.json")
    require(patches == build["original"]["patches"] and set(patches) == set(adapted), "declared version patch ledger")
    for name in adapted:
        require(patches[name]["before"] == adapted[name]["before"] and patches[name]["after"] == adapted[name]["after"],
                "version patch byte identities")
    return build

class PhaseGate:
    """One real desktop-runner handle; no profile/ComDlg32 registry mutation."""
    def __init__(self, directory):
        self.directory = directory
        self.registry = shell.Registry()
        self.sid, self.safe, self.record = self.registry.sid, True, None

    def proof(self):
        if self.record is None or self.safe and self.record["launch_attempted"] is False:
            return {"state": "NO_LAUNCH_ATTEMPTED"}
        require(self.safe and self.record["joined"], "owned runner has not drained")
        row = self.record
        proof = {key: row[key] for key in ("launch_attempted", "joined", "runner_identity",
                 "runner_dead", "runner_return_code", "desktop", "desktop_cleanup",
                 "outer_forced_runner_exit")}
        proof["state"] = "DRAINED"
        return caret.validate_runner_proof(proof)

    def flush(self):
        (self.directory / "runner.json").write_text(
            json.dumps(self.record, ensure_ascii=True, allow_nan=False, indent=2) + "\n", encoding="utf-8")

    def run(self, runner, original, native, arch):
        require(self.record is None and self.safe, "one unchanged phase invocation")
        desktop = self.directory / "desktop-active-drop-stop.jsonl"
        command = [str(runner), str(desktop), "600", "--", sys.executable,
            str(ROOT / "tests/P7OrdinaryProductUi.py"), "--observe-pair", str(original), str(native),
            "--out", str(self.directory), "--arch", arch, "--phase", PHASE]
        self.record = {"phase": PHASE, "command": command, "phase_seconds": 600,
            "launch_attempted": False, "joined": False, "outer_forced_runner_exit": False}
        self.flush()
        process = None
        try:
            with (self.directory / "observe-active-drop-stop.log").open("xb") as stream:
                self.safe = False
                self.record["launch_attempted"] = True
                self.flush()
                process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT)
                self.record["runner_identity"] = self.registry.process(process)
                self.flush()
                self.record["runner_return_code"] = process.wait(timeout=630)
        except BaseException:
            self.record["execution_error"] = traceback.format_exc()
            raise
        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=15)
                        self.record["outer_forced_runner_exit"] = True
                    self.record["runner_return_code"] = process.returncode
                    self.record["runner_dead"] = self.registry.dead(process)
                    require(self.record["runner_dead"]["identity"] == self.record["runner_identity"],
                            "same held runner creation identity before/after join")
                    self.record["desktop_cleanup"] = shell.desktop_cleanup(
                        desktop, self.record["runner_identity"], successful=False)
                    self.record["desktop"] = file_info(desktop)
                    self.record["joined"] = self.safe = True
                    self.proof()
                else:
                    self.record["unproved_launch"] = self.record["launch_attempted"]
            except BaseException:
                self.record["cleanup_proof_error"] = traceback.format_exc()
                self.safe = False
                raise
            finally:
                self.flush()
        return self.record


def verify_runner(directory, retained, arch):
    row = load(directory / "runner.json")
    require(row["phase"] == PHASE and row["phase_seconds"] == 600, "unchanged phase/deadline")
    require(not any(key in row for key in ("execution_error", "cleanup_proof_error", "unproved_launch"))
            and row["outer_forced_runner_exit"] is False, "no hidden runner failure")
    command = row["command"]
    require(len(command) == 15 and command[2:4] == ["600", "--"]
            and PureWindowsPath(command[0]).name == "NativeUiDesktopRunner.exe"
            and PureWindowsPath(command[1]).name == "desktop-active-drop-stop.jsonl"
            and PureWindowsPath(command[5]).name == "P7OrdinaryProductUi.py"
            and command[6] == "--observe-pair" and command[9] == "--out"
            and command[11:] == ["--arch", arch, "--phase", PHASE], "unchanged direct ordinary phase command")
    require(PureWindowsPath(command[7]).parts[-4:] == ("build", "original", "product", "JPEGsnoop.exe")
            and PureWindowsPath(command[8]).parts[-3:] == ("build", "native", "JPEGsnoop.exe"),
            "retained ordinary paths")
    desktop = directory / "desktop-active-drop-stop.jsonl"
    require(file_info(desktop) == row["desktop"], "retained actual cleanup log")
    require(shell.desktop_cleanup(desktop, row["runner_identity"], successful=False) == row["desktop_cleanup"],
            "replayed owned desktop drain")
    proof = {key: row[key] for key in ("launch_attempted", "joined", "runner_identity",
            "runner_dead", "runner_return_code", "desktop", "desktop_cleanup", "outer_forced_runner_exit")}
    proof["state"] = "DRAINED"
    caret.validate_runner_proof(proof)
    require(file_info(directory / "build/P44FileDropSource.exe") == retained["file_drop_source"],
            "actual per-phase drop helper")
    return row, proof


def scene_owner(scene):
    for side in ("before", "after"):
        value = scene[side]
        pid, target = value["process_pid"], value["target_hwnd"]
        require(type(value["caret_interval"]) is int and 0 < value["caret_interval"] <= caret.INFINITE,
                "a nonzero runtime reading, not an API failure or malformed interval")
        require(type(pid) is int and pid > 0 and type(target) is int and target > 0
                and pid == scene["before"]["process_pid"] and target == scene["before"]["target_hwnd"],
                "actual captured owner identity")
        windows = value["visible_windows"]
        require(windows and len({row["hwnd"] for row in windows}) == len(windows)
                and all(row["pid"] == pid and row["thread"] > 0 for row in windows),
                "no foreign visible window in partial caret evidence")
        targets = [row for row in windows if row["hwnd"] == target]
        require(len(targets) == 1 and targets[0]["minimized"] == value["observed_minimized"],
                "partial captured target")
        foreground = value["foreground"]
        require((value["observed_minimized"] and not foreground["hwnd"]) or foreground.get("pid") == pid,
                "partial capture foreground owner")


def initial_and_preset(report, persistent):
    rows = report["external_environment_preparation"]
    require(len(rows) == 1 and rows[0]["phase"] == "ordinary_initial_focus_only"
            and rows[0]["ordinary_pane_cycle"] is True and rows[0]["focus_preserved"] is True,
            "one unchanged initial main-frame pane cycle")
    values = [rows[0]["caret_before"], rows[0]["caret_after"]]
    require(all(type(value) is int and 0 < value <= caret.INFINITE for value in values),
            "actual initial caret getters")
    preparations = report["external_capture_environment"]
    require(preparations and all(row["pid"] == rows[0]["pid"] for row in preparations),
            "same actual product PID in all preparations")
    values.extend(row["caret_before"] for row in preparations)
    require(all(type(value) is int and 0 < value <= caret.INFINITE for value in values),
            "actual pre-set caret getters")
    if persistent:
        require(all(value == caret.INFINITE for value in values),
                "persistent fixture still reset before an existing capture setter")
    return {"pid": rows[0]["pid"], "initial_pane_before": rows[0]["caret_before"],
            "initial_pane_after": rows[0]["caret_after"], "capture_presets": [
                {"sequence": row["sequence"], "value": row["caret_before"]} for row in preparations],
            "all_initial_and_presets_infinite": all(value == caret.INFINITE for value in values)}


def verify_backend(report, desktop):
    require(report["schema"] == ordinary.SCHEMA and report["scope"] == ordinary.SCOPE
            and report["mode"] == MODE and report["actual_dpi_required"] == 96,
            "unchanged ordinary observation identity")
    backend = report["external_capture"]
    require(backend["backend"] == ordinary.SCOPE and backend["desktop"] == desktop["created"]
            and backend["no_product_observer"] is True and backend["no_PrintWindow"] is True
            and backend["raw_flags"] == ordinary.FLAGS
            and backend["static_postpaint_settle_seconds"] == ordinary.STATIC_POSTPAINT_SETTLE_SECONDS,
            "unchanged complete external desktop capture")
    for record in report["states"].values():
        require(record["state"]["desktop_surface"] == backend["surface"], "whole desktop surface extent")
    require(report["profile_restored"] is True and report["default_directory_restored"] is True,
            "unchanged product profile/default-directory cleanup")
    require("failure_windows_error" not in report, "secondary observation error is not waived")


def verify_observed_role(folder, report, build, role, desktop, persistent):
    verify_backend(report, desktop)
    require(report["exe"] == build[role]["exe"] and report["status"] == "OBSERVED"
            and report["exit_code"] == 0 and "error" not in report, "ordinary role completed normally")
    require(not (folder / "stdout.log").read_bytes() and not (folder / "stderr.log").read_bytes(),
            "actual ordinary product output streams")
    images = shell.verify_captures(ordinary, folder, report)
    state = verify_batch_drop(folder, report, build["file_drop_source"], check_capture=ordinary.verify_surface)
    getters = initial_and_preset(report, persistent)
    return {"status": "OBSERVED", "getters": getters, "completed": state["completed"],
            "stop_elapsed_ms": state["stop_elapsed_ms"],
            "complete_static_surfaces": {name: digest(raw) for name, raw in images.items()}}, images


def caret_error(error):
    require(type(error) is str and len(error.encode("utf-8")) <= 4 * 1024**2, "bounded retained failure")
    lines = error.rstrip().splitlines()
    require(lines and lines[-1].startswith("AssertionError: ('actual capture caret interval changed', ")
            and "P7OrdinaryProductUi.py" in error and "in read_raw_capture" in error,
            "only the existing named actual caret guard may continue from R")
    require("During handling of the above exception" not in error
            and "The above exception was the direct cause" not in error, "no secondary failure waiver")
    import ast
    value = ast.literal_eval(lines[-1].removeprefix("AssertionError: "))
    require(type(value) is tuple and len(value) == 4 and value[0] == "actual capture caret interval changed"
            and type(value[1]) is int and value[1] >= 0, "literal named guard arguments")
    return value


def verify_caret_failure(folder, report, build, role, desktop, failure):
    """Classify a retained failure; never pass the partial role as observed."""
    verify_backend(report, desktop)
    require(report["status"] == "FAIL" and report["exe"] == build[role]["exe"]
            and failure["mode"] == MODE and failure["variant"] == role,
            "runtime-only failure identity")
    require(caret_error(report["error"]) == caret_error(failure["error"]), "same retained caret exception")
    require(not (folder / "stdout.log").read_bytes() and not (folder / "stderr.log").read_bytes(),
            "no hidden product failure output")
    scenes, preparations = report["desktop_capture_scenes"], report["external_capture_environment"]
    require(scenes and len(scenes) <= 1024 and set(scenes) == {str(row["sequence"]) for row in preparations}
            and len(scenes) == len(preparations), "one actual preparation per partial surface")
    indexes = sorted(map(int, scenes))
    require(indexes == list(range(indexes[-1] + 1)), "continuous original surface sequence")
    records = folder / "records"
    require({path.name for path in records.iterdir()} == {
        f"p7-desktop-{index:06d}.bin" for index in indexes}, "retain every partial surface, including failed last")
    table = {str(row["sequence"]): row for row in preparations}
    failures = []
    for index in indexes:
        scene, preparation = scenes[str(index)], table[str(index)]
        scene_owner(scene)
        raw = (records / f"p7-desktop-{index:06d}.bin").read_bytes()
        width, height, _ = ordinary.decode(raw)
        require([width, height] == report["external_capture"]["surface"]["extent"], "complete failed surface extent")
        require(preparation["pid"] == scene["before"]["process_pid"]
                and preparation["target_hwnd"] == scene["before"]["target_hwnd"]
                and preparation["phase"] in ("static_after_redraw", "live_without_redraw")
                and preparation["set_succeeded"] is True and preparation["caret_after"] == caret.INFINITE
                and preparation["focus_preserved"] is True, "unchanged setter/owner before failed capture")
        if any(scene[side]["caret_interval"] != caret.INFINITE for side in ("before", "after")):
            failures.append(index)
    require(failures == [indexes[-1]], "exactly the final failed caret surface, no earlier waiver")
    argument = caret_error(report["error"])
    require(argument[1] == indexes[-1] and argument[2] == scenes[str(indexes[-1])]["before"]
            and argument[3] == scenes[str(indexes[-1])]["after"], "exception bound to exact retained final scene")
    references = {}
    def visit(value):
        if isinstance(value, dict):
            name = value.get("file")
            if isinstance(name, str) and name.startswith("records/p7-desktop-"):
                require(name not in references or references[name] == value, "unique partial capture reference")
                references[name] = value
            for child in value.values(): visit(child)
        elif isinstance(value, list):
            for child in value: visit(child)
    visit(report)
    referenced = set()
    readiness = report.get("common_dialog_readiness", {})
    incomplete_readiness = (next(reversed(readiness)) if readiness
                            and "in settle_common_dialog" in report["error"] else None)
    stable = {sample["file"] for state in report["states"].values() for sample in state["samples"]}
    repainted = set(stable)
    for name, attempts in readiness.items():
        repainted.update(sample["file"] for sample in attempts)
        if name != incomplete_readiness:
            require(len(attempts) >= 3, "completed readiness has its strict final triple")
            rows = [(sample["before"], (folder / safe_name(sample["file"])).read_bytes(), sample["after"])
                    for sample in attempts[-3:]]
            require(rows[0] == rows[1] == rows[2] and rows[0][0] == rows[0][2],
                    "completed readiness prefix retains literal full surfaces and states")
            stable.update(sample["file"] for sample in attempts[-3:])
    for name, sample in references.items():
        match = re.fullmatch(r"records/p7-desktop-(\d{6})\.bin", safe_name(name))
        require(match and "raw" in sample, "partial raw reference shape")
        index = int(match[1]); referenced.add(index)
        require(index in indexes and index != indexes[-1]
                and file_info(folder / name) == sample["raw"], "earlier returned raw binding")
        scene, preparation = scenes[str(index)], table[str(index)]
        require(preparation["phase"] == ("static_after_redraw" if name in repainted else "live_without_redraw"),
                "existing referenced surface preparation phase")
        if name in stable:
            require(scene["before"] == scene["after"], "completed stable scene remains exact")
        for side in ("before", "after"):
            if side in sample:
                ordinary.verify_surface((folder / name).read_bytes(), sample[side])
                targets = [row for row in scene[side]["visible_windows"]
                           if row["hwnd"] == scene[side]["target_hwnd"]]
                require(targets[0]["rect"] == sample[side]["window"]["rect"]
                        and targets[0]["class"] == sample[side]["window"]["class"],
                        "partial-prefix scene bound to its actual returned state")
    pending = sorted(set(indexes) - referenced)
    require(pending == list(range(pending[0], indexes[-1] + 1)) and 1 <= len(pending) <= 3,
            "only current unreturned live read or incomplete static triple")
    if len(pending) > 1:
        require(all(table[str(index)]["phase"] == "static_after_redraw" for index in pending),
                "multiple pending reads only in one interrupted static triple")
    # Completed static triples remain strict. The final failed raw remains
    # unreferenced because the unchanged collector raises before returning it.
    from PIL import Image
    for name, record in report["states"].items():
        require(len(record["samples"]) == 3, "complete retained static triple")
        raws = []
        for sample in record["samples"]:
            relative = safe_name(sample["file"])
            raw = (folder / relative).read_bytes()
            require(digest(raw) == sample["raw"] and sample["before"] == sample["after"] == record["state"],
                    "strict completed static state/bytes")
            ordinary.verify_surface(raw, record["state"])
            sequence = str(int(re.fullmatch(r"records/p7-desktop-(\d{6})\.bin", relative)[1]))
            require(scenes[sequence]["before"] == scenes[sequence]["after"], "stable completed scene")
            raws.append(raw)
        require(raws[0] == raws[1] == raws[2], "strict full RGB triple before failure")
        width, height, _ = ordinary.decode(raws[0])
        with Image.open(folder / (name + ".png")) as image:
            require(image.mode == "RGB" and image.size == (width, height)
                    and image.tobytes() == raws[0][20:], "retained complete PNG/raw identity")
    if "batch_drop" in report:
        from P44ProductBatchDrop import validate_preserved_outputs
        state = report["batch_drop"]
        require(state["cleanup_quiescent"] is True and "cleanup_error" not in state
                and "failure_capture_error" not in state, "failed role's active workers actually drained")
        artifact = folder / "batch-drop"
        require(load(artifact / "inventory.json") == state, "literal failed batch inventory")
        files = state["preserved_output_files"]
        completed = sum(name.startswith("logs/") for name in files)
        validate_preserved_outputs(artifact, state["fixture"], completed, files)
    stage = "static_or_common_dialog" if table[str(indexes[-1])]["phase"] == "static_after_redraw" else "live"
    if "batch_drop" in report and stage == "live":
        state = report["batch_drop"]
        names = set(state["dynamic_observations"])
        if names == set():
            require("pre_drop_completed" in state and "physical_file_drops" not in report,
                    "before-drop failure precedes a physical drop")
            stage = "before-drop"
        elif names == {"before-drop"}:
            event = report["physical_file_drops"]["batch-active-document-drop"]
            require(set(report["physical_file_drops"]) == {"batch-active-document-drop"}
                    and event["inputs_before"] == event["inputs_after"] == [state["dropped_document"]["bytes"]]
                    and event["helper"] == build["file_drop_source"] and event["exit_code"] == 0
                    and event["files"] == [state["dropped_document"]["path"]], "actual joined drop before failed after-drop read")
            evidence = (folder / safe_name(event["evidence"])).read_bytes()
            require(digest(evidence) == event["raw"], "physical drop raw identity")
            actual = parse(evidence)
            require(actual["method"] == "physical OLE CF_HDROP" and actual["files"] == event["files"]
                    and actual["button_down_received"] and actual["release_on_owned_target"]
                    and actual["hresult"] == 0x40100 and actual["effect"] == 1
                    and actual["query_continue_calls"] > 0, "actual external drop completed")
            require(0 < state["pre_drop_completed"] <= state["post_drop_completed"] < 512
                    and state["blocked_commands"] == [], "after-drop failure precedes blocked command checks")
            text = (folder / "batch-drop/after-drop.utf8").read_bytes()
            require(digest(text) == state["after-drop_log"]
                    and state["dropped_document"]["path"] in text.decode("utf-8")
                    and "Marker: EOI" in text.decode("utf-8"), "retained after-drop document/log")
            stage = "after-drop"
        else:
            require(names == {"before-drop", "after-drop"}, "last live capture failure stage")
            stage = "final"
    getters = initial_and_preset(report, False)
    return {"status": "RETAINED_CARET_GUARD_FAILURE", "actual_failure_stage": stage, "failed_sequence": indexes[-1],
            "failed_scene": scenes[str(indexes[-1])], "getters": getters,
            "failed_raw": file_info(records / f"p7-desktop-{indexes[-1]:06d}.bin"),
            "partial_role_not_qualified": True}

def verify_phase(directory, build, arch, persistent):
    runner, proof = verify_runner(directory, build, arch)
    environment = load(directory / ("environment-" + PHASE + ".json"))
    require(environment["arch"] == arch and environment["expected_dpi"] == 96
            and environment["phase"] == PHASE and environment["modes"] == [MODE],
            "exact fixed ordinary pair")
    require(environment["caret_before"] == environment["caret_requested"] == environment["caret_during"]
            == environment["caret_restored_value"] == caret.INFINITE
            and environment["caret_set_succeeded"] is True and environment["caret_restored"] is True
            and environment["cursor_restored"] is True, "existing inner runtime/cursor lifecycle")
    require(type(environment["caret_end"]) is int and 0 < environment["caret_end"] <= caret.INFINITE,
            "actual inner pre-restoration getter")
    if persistent:
        require(environment["caret_end"] == caret.INFINITE,
                "persistent environment reset before the existing inner restoration setter")
    failures = environment["failures"]
    require(type(failures) is list and len(failures) <= 2
            and len({row["variant"] for row in failures}) == len(failures)
            and all(row["mode"] == MODE and row["variant"] in ("original", "native") for row in failures),
            "one actual result per declared ordinary role")
    by_role = {row["variant"]: row for row in failures}
    if persistent or not failures:
        require(runner["runner_return_code"] == 0 and not failures, "successful phase has no waived failures")
        shell.desktop_cleanup(directory / "desktop-active-drop-stop.jsonl", runner["runner_identity"], successful=True)
        ui.verify_desktop(directory / "desktop-active-drop-stop.jsonl")
    else:
        require(runner["runner_return_code"] == 1 and runner["desktop_cleanup"]["observer_exit"] == "1",
                "only normal Python guard exit from runtime-only phase")
    summaries, reports, images = {}, {}, {}
    for role in ("original", "native"):
        folder = directory / role / MODE
        report = reports[role] = load(folder / "report.json")
        require(report["inputs"] == environment["fixtures"], "same ordinary fixture descriptor")
        if role in by_role:
            require(not persistent, "persistent phase cannot waive a role failure")
            summaries[role] = verify_caret_failure(
                folder, report, build, role, runner["desktop_cleanup"], by_role[role])
        else:
            summaries[role], images[role] = verify_observed_role(
                folder, report, build, role, runner["desktop_cleanup"], persistent)
    inputs = load(directory / "input-manifests.json")
    require(set(inputs) == {"batch", "common", "payload", "dropped_document", "database"}, "retained phase input receipt")
    from P44ProductBatch import STOP_JPEG, fingerprint
    payload = (directory / "input-payload.jpg").read_bytes()
    require(fingerprint(payload) == inputs["payload"] == STOP_JPEG, "unchanged exact 512-file payload")
    joined = fingerprint(payload + b"GAP" + payload)
    expected = {("nested_\u0422\u0435\u0441\u0442" if number % 2 else "nested_\u6570\u636e")
                + f"/stop{number:04d}.bin": joined for number in range(512)}
    require(inputs["batch"] == expected, "all 512 actual source filenames and complete bytes preserved")
    require(inputs["common"] == {"p44-fixture.jpg": environment["fixtures"]["jpeg"],
            "p44-concatenated.jpg": environment["fixtures"]["concatenated"]},
            "unchanged common ordinary source bytes")
    for role, report in reports.items():
        require(inputs["database"] == report["database_before"], "product database preserved after pair")
        if "batch_drop" in report:
            state = report["batch_drop"]
            require(state["fixture"]["input_manifest"] == inputs["batch"], "actual batch fixture binding")
            require(inputs["dropped_document"] == STOP_JPEG, "dropped source preserved after pair")
    cross = {"compared": not failures, "dynamic_pixels_compared": False,
             "stop_completion_counts_required_equal": False}
    if not failures:
        left, right = reports["original"], reports["native"]
        require(set(left["states"]) == set(right["states"]), "same observed static state names")
        for key in ("exit_code", "inputs", "actual_dpi_required", "profile_before", "profile_after",
                    "outputs", "database_before", "database_after", "application_results"):
            require(left[key] == right[key], "scoped original/native property: " + key)
        cross["states"] = {}
        for name in left["states"]:
            a, b = left["states"][name]["state"], right["states"][name]["state"]
            require(ui.contract(a, True) == ui.contract(b, False), "scoped complete static control state: " + name)
            require(images["original"][name] == images["native"][name], "scoped complete static RGB: " + name)
            cross["states"][name] = {"control_state_equal": True, "whole_rgb_equal": True,
                                     "raw": digest(images["original"][name])}
        for key in ("fixture", "workers", "stop_requested", "input_directory", "title_before", "final_status",
                    "dropped_document", "dropped_document_after", "database_before", "database_after"):
            require(left["batch_drop"][key] == right["batch_drop"][key], "scoped Batch/Stop semantic field: " + key)
    return {"status": "OBSERVED" if not failures else "RETAINED_RUNTIME_ONLY_CARET_FAILURE",
            "original": summaries["original"], "native": summaries["native"],
            "cross": cross, "runner_proof": proof,
            "ordinary_roles_observed": 2, "full_ui_qualification": False}


def retain_inputs(directory):
    work = directory / "workspace"
    from P44ProductBatch import STOP_JPEG
    payload = work / MODE / "payload-0.jpg"
    require(file_info(payload) == STOP_JPEG, "actual immutable batch payload")
    shutil.copyfile(payload, directory / "input-payload.jpg")
    dropped = work / "batch-drop-documents/document-b.jpg"
    save(directory / "input-manifests.json", {
        "batch": batch_manifest(work / MODE / "input"),
        "common": batch_manifest(work / "inputs"),
        "payload": file_info(payload),
        "dropped_document": file_info(dropped) if dropped.exists() else None,
        "database": file_info(work / "database/JPEGsnoop_db.dat")})


def run_policy(directory, policy, retained, build, arch, context, expected_baseline=None):
    directory.mkdir()
    (directory / "build").mkdir()
    shutil.copyfile(retained / "build/P44FileDropSource.exe", directory / "build/P44FileDropSource.exe")
    gate = PhaseGate(directory)
    owner = caret.CaretEnvironmentOwner(directory / "caret-environment", policy, gate, context)
    require(expected_baseline is None or owner.before == expected_baseline,
            "host baseline changed between fixed R and P; no second treatment/launch")
    result = None
    with owner:
        owner.apply()
        owner.boundary("before-phase")
        try:
            gate.run(retained / "build/NativeUiDesktopRunner.exe",
                retained / "build/original/product/JPEGsnoop.exe", retained / "build/native/JPEGsnoop.exe", arch)
        finally:
            if gate.safe and gate.record is not None:
                owner.boundary("after-phase")
        retain_inputs(directory)
        result = verify_phase(directory, build, arch, policy == "persisted-and-runtime")
    receipt = caret.verify_receipt(directory / "caret-environment", policy, context, result["runner_proof"])
    result["caret_owner"] = {"baseline": receipt["baseline"], "applied": receipt["apply"],
                             "status": receipt["status"], "host_restored": receipt["cleanup"]["restored"]}
    save(directory / "diagnostic-phase.json", result)
    return result


def file_inventory(directory):
    rows, total = {}, 0
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), "no evidence symlink")
        if not path.is_file():
            continue
        name = safe_name(path.relative_to(directory).as_posix())
        if name == "seal.json" or name.split("/")[0] in ("R", "P") and "/workspace/" in "/" + name:
            continue
        row = file_info(path)
        require(row["bytes"] <= 256 * 1024**2, "retained evidence member cap")
        rows[name] = row
        total += row["bytes"]
        require(len(rows) <= 20000 and total <= 6 * 1024**3, "complete retained diagnostic cap")
    return rows


def seal(directory, source):
    save(directory / "seal.json", {"context": source["context"], "files": file_inventory(directory),
        "excluded": ["R/workspace", "P/workspace"], "all_observation_records_retained": True})


def verify_seal(directory, source):
    record = load(directory / "seal.json")
    require(record["context"] == source["context"] and record["excluded"] == ["R/workspace", "P/workspace"]
            and record["all_observation_records_retained"] is True, "diagnostic seal scope")
    require(record["files"] == file_inventory(directory), "all retained raw/code/source/receipt bytes")


def verify_metadata(receipt, arch):
    pin = PINS[arch]
    metadata, transfer = receipt["api"], receipt["transfer"]
    require(transfer == {"bytes": pin["bytes"], "sha256": pin["sha256"], "signed_url_recorded": False},
            "whole old ZIP native transfer receipt")
    artifact, job, run = metadata["artifact"], metadata["job"], metadata["run"]
    require(artifact["id"] == pin["artifact"] and artifact["name"] == "final-ui-" + arch
            and artifact["size_in_bytes"] == pin["bytes"] and artifact["digest"] == "sha256:" + pin["sha256"],
            "retained archive API identity")
    require(job["id"] == pin["job"] and job["name"] == pin["job_name"] and job["run_id"] == PRODUCER_RUN
            and job["head_sha"] == SOURCE and job["run_attempt"] == 1 and job["status"] == "completed"
            and job["conclusion"] == "failure", "unchanged producer failure")
    require(run["id"] == PRODUCER_RUN and run["head_sha"] == SOURCE and run["head_commit"]["tree_id"] == SOURCE_TREE
            and run["run_attempt"] == 1, "producer source/run/attempt")
    extracted = receipt["selected"]
    require(extracted["all_member_crc_checked"] is False and extracted["selected_crc_checked"] is True
            and extracted["whole_zip_sha256_verified"] is True and set(extracted["selected"]) == set(SELECTED),
            "truthful selected-CRC versus whole-ZIP SHA scope")
    return extracted


def verify_extraction(directory, extracted):
    require({path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file()}
            == set(SELECTED), "exact selected original member set")
    for name, expected in extracted["selected"].items():
        path = directory / safe_name(name)
        require(file_info(path) == {key: expected[key] for key in ("bytes", "sha256")},
                "actual retained original member bytes: " + name)
        crc = 0
        with path.open("rb") as stream:
            while raw := stream.read(1024**2):
                crc = binascii.crc32(raw, crc)
        require(f"{crc & 0xffffffff:08x}" == expected["crc32"]
                == extracted["inventory"][name]["crc32"], "retained selected CRC")


def summarize(phases, source, arch):
    runtime, persistent = phases["R"], phases["P"]
    baseline = runtime["caret_owner"]["baseline"]
    require(persistent["caret_owner"]["baseline"] == baseline, "literal host baseline restored between fixed R and P")
    contrast = runtime["caret_owner"]["applied"]["after"]["value"] != caret.TARGET
    reproduced = runtime["status"] == "RETAINED_RUNTIME_ONLY_CARET_FAILURE"
    return {"scope": SCOPE, "status": "DIAGNOSTIC_ONLY", "release_ready": False,
        "context": source["context"], "architecture": arch, "fixed_policies": list(POLICIES),
        "planned_product_launches": 4, "actual_ordinary_roles": 4, "phase_seconds": 600,
        "distinct_persistent_treatment": contrast, "runtime_only_named_guard_reproduced": reproduced,
        "persistent_strict_observations_completed": persistent["status"] == "OBSERVED",
        "conclusion": ("INCONCLUSIVE_NO_DISTINCT_REGISTRY_TREATMENT" if not contrast else
            "PROSPECTIVE_FIXTURE_OBSERVED_NOT_QUALIFIED" if reproduced else "INCONCLUSIVE_BASELINE_RACE_NOT_REPRODUCED"),
        "historical_failure_unchanged": {"run": PRODUCER_RUN, "head": SOURCE, "status": "FAIL"},
        "claims": {"registry_storage_contract_proved": False, "writer_of_530_identified": False,
            "full_ui_qualified": False, "production_rebuilt": False, "profiles_or_pixels_substituted": False},
        "R": {key: runtime[key] for key in ("status", "original", "native")},
        "P": {key: persistent[key] for key in ("status", "original", "native")}}


def replay(evidence, arch, require_native_result=True):
    ordinary.configure()
    source = load(evidence / "source.json")
    verify_current_sources(source)
    require(source["context"]["architecture"] == arch, "same native/replay architecture")
    verify_seal(evidence, source)
    receipt = load(evidence / "retained-source.json")
    extracted = verify_metadata(receipt, arch)
    retained = evidence / "retained"
    verify_extraction(retained, extracted)
    frozen_tree = load(evidence / "frozen-original-tree.json")
    frozen_commit = load(evidence / "frozen-original-commit.json")
    require(frozen_commit["sha"] == ui.PIN and frozen_tree["sha"] == frozen_commit["tree"]["sha"],
            "frozen original commit/tree on portable replay")
    build = verify_retained(retained, arch, source, frozen_tree)
    phases = {}
    for label, policy in POLICIES:
        directory = evidence / label
        observed = verify_phase(directory, build, arch, policy == "persisted-and-runtime")
        owner = caret.verify_receipt(directory / "caret-environment", policy, source["context"], observed["runner_proof"])
        observed["caret_owner"] = {"baseline": owner["baseline"], "applied": owner["apply"],
                                 "status": owner["status"], "host_restored": owner["cleanup"]["restored"]}
        require(observed == load(directory / "diagnostic-phase.json"), "literal independent scoped replay: " + label)
        phases[label] = observed
    require(load(evidence / "executable-readback.json") == {
        role: file_info(retained / name) for role, name in (
            ("original", "build/original/product/JPEGsnoop.exe"), ("native", "build/native/JPEGsnoop.exe"),
            ("desktop_runner", "build/NativeUiDesktopRunner.exe"), ("file_drop_source", "build/P44FileDropSource.exe"))},
            "final exact retained executable readback")
    result = summarize(phases, source, arch)
    if require_native_result:
        require(load(evidence / "result.json") == result, "native/portable diagnostic result equality")
    return {"status": "VERIFIED_DIAGNOSTIC_ONLY", "release_ready": False, "result": result,
            "old_whole_zip_rehashed_in_linux": False, "all_selected_inputs_and_new_raw_rehashed": True}


def native(out, arch):
    require(os.name == "nt" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "disposable native Windows only")
    ordinary.configure()
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    evidence = out / "evidence"
    evidence.mkdir()
    source, result = None, None
    try:
        source = source_binding(arch)
        save(evidence / "source.json", source)
        metadata = producer_metadata(arch)
        transfer = download(out / "retained-ui.zip", PINS[arch])
        extracted = selected_inputs(out / "retained-ui.zip", evidence / "retained", PINS[arch])
        save(evidence / "retained-source.json", {"api": metadata, "transfer": transfer, "selected": extracted})
        frozen_commit = api("/repos/" + REPO + "/git/commits/" + ui.PIN)
        frozen_tree = api("/repos/" + REPO + "/git/trees/" + frozen_commit["tree"]["sha"] + "?recursive=1")
        require(frozen_commit["sha"] == ui.PIN and frozen_tree["sha"] == frozen_commit["tree"]["sha"],
                "exact frozen original Git tree")
        save(evidence / "frozen-original-commit.json", frozen_commit)
        save(evidence / "frozen-original-tree.json", frozen_tree)
        build = verify_retained(evidence / "retained", arch, source, frozen_tree)
        phases = {}
        for label, policy in POLICIES:
            phases[label] = run_policy(evidence / label, policy, evidence / "retained", build, arch,
                source["context"], phases["R"]["caret_owner"]["baseline"] if label == "P" else None)
        verify_current_sources(source)
        readback = {role: file_info(evidence / "retained" / name) for role, name in (
            ("original", "build/original/product/JPEGsnoop.exe"), ("native", "build/native/JPEGsnoop.exe"),
            ("desktop_runner", "build/NativeUiDesktopRunner.exe"), ("file_drop_source", "build/P44FileDropSource.exe"))}
        require(readback == {"original": build["original"]["exe"], "native": build["native"]["exe"],
                            "desktop_runner": build["desktop_runner"], "file_drop_source": build["file_drop_source"]},
                "all exact executable identities unchanged after four ordinary roles")
        save(evidence / "executable-readback.json", readback)
        result = summarize(phases, source, arch)
        save(evidence / "result.json", result)
    except BaseException:
        save(evidence / "failure.json", {"status": "BLOCKED_DIAGNOSTIC", "release_ready": False,
            "scope": SCOPE, "error": traceback.format_exc(), "source": source["context"] if source else None})
        raise
    finally:
        if source is not None:
            seal(evidence, source)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("native", "replay"))
    parser.add_argument("--arch", required=True, choices=tuple(PINS))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.command == "native":
        value = native(args.out, args.arch)
    else:
        value = replay(args.out.resolve(), args.arch)
    if args.report:
        save(args.report, value)
    print(json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2))
