#!/usr/bin/env python3
"""Check one fixed P7 corpus against both retained Windows input manifests.

Read exact original artifacts, verify their complete content and source identity,
then generate the current 49-case corpus once. This is fixture validation only:
no product, compiler, run_suite, or qualification replay is executed, and neither
the old Windows results nor the old failed replay are reclassified.
"""
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import signal
import stat
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "matedwq/JPEGSnoop"
SOURCE = "6a1120d8450ddd5f404ed5cfab4a6072c38a32d2"
SOURCE_TREE = "b58c5b20957e89604f33ff17404831a78bc77ccf"
RUN, REPLAY_JOB = 49881042943, 153732295673
BRANCH = "P7_Deterministic_Fixture_Correction"
DRIVER = "tests/P7ThreeWayProduct.py"
OLD_DRIVER_BLOB = "8a3ff28367e3d990c9375b297e3491bcdb2f052d"
OLD_DRIVER_SHA256 = "69ce0be3affdd06f8b65486a128ebac63c5b91fc074f1336a951522e99ef2ff6"
CURRENT_DRIVER_SHA256 = "a110f1b9091d8664aed0c2444dcf26a094a5d004c6d3b38d462f098546d46430"
NEW_FILES = (".github/workflows/deterministic-fixture-correction.yml",
             "tests/P7DeterministicFixtureCheck.py")
PINS = {
    "x64": {"job": 153728999326, "job_name": "ordinary_functional (windows-2025-vs2026, x64, x64)",
            "artifact": 17039463059, "artifact_name": "final-functional-x64", "zip_bytes": 25816376,
            "zip_sha256": "4d6aa3783f2bcdfd1469fa2c67cf66220e6b23123a6b271210f2e0afee2f3035"},
    "ARM64": {"job": 153728999180, "job_name": "ordinary_functional (windows-11-arm, ARM64, arm64)",
              "artifact": 17041076748, "artifact_name": "final-functional-ARM64", "zip_bytes": 25674138,
              "zip_sha256": "0c93a6a6712732272fadac4a39ab1c0da38409fbae0d2ebf4d534633f149de6b"},
}
PNG = {"bytes": 269, "sha256": "20b14c01edcc64d94486e968ffaaf11efb4f20725b6ac1b70e6089de24da4877"}
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 1024**3, 2 * 1024**3, 20000
API_LIMIT, REPORT_LIMIT, CASE_COUNT = 4 * 1024**2, 128 * 1024**2, 49
TARGETS = ("report.json", "source-identity.json", "product/JPEGsnoop.exe")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_deterministic_fixture_check"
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
    require(EMITTED <= 1024**2, "bounded readable log exceeded")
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


def download(pin, folder):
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
    with OPENER.open(request, timeout=30) as response, (folder / "original-artifact.zip").open("xb") as output:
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


def inspect_zip(archive, folder):
    entries = archive.infolist()
    expanded = sum(row.file_size for row in entries)
    emit("central_directory", arch=folder.name, entries=len(entries), expanded_bytes=expanded,
         limits={"entries": ENTRY_LIMIT, "zip_bytes": ZIP_LIMIT, "expanded_bytes": EXPANDED_LIMIT})
    require(0 < len(entries) <= ENTRY_LIMIT and expanded <= EXPANDED_LIMIT, "ZIP inventory bounds")
    selected = {name: [{"bytes": row.file_size, "compressed_bytes": row.compress_size}
                       for row in entries if row.filename == name] for name in TARGETS}
    emit("target_inventory_before_read", arch=folder.name, targets=selected, report_parse_cap=REPORT_LIMIT)
    require(all(len(rows) == 1 for rows in selected.values()), "required target is absent or duplicated")
    require(selected["report.json"][0]["bytes"] <= REPORT_LIMIT, "retained report exceeds fixed 128 MiB cap")
    require(selected["source-identity.json"][0]["bytes"] <= API_LIMIT, "source identity cap")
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
    save(folder.relative_to(OUT) / "zip-inventory.json", result)
    return result


def read_member(archive, inventory, name, cap=4 * 1024**2):
    require(name in inventory and not inventory[name]["directory"], "required member absent: " + name)
    require(inventory[name]["bytes"] <= cap, "selected text/JSON member cap: " + name)
    raw = archive.read(name)
    require(digest(raw) == {key: inventory[name][key] for key in ("bytes", "sha256")}, "member changed")
    return raw




def file_info(path):
    with path.open("rb") as stream:
        return {"bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def verify_manifest(value, inventory=None):
    require(isinstance(value, dict) and len(value) <= ENTRY_LIMIT, "input manifest shape/count")
    folded = set()
    for name, identity in value.items():
        safe_name(name)
        require(name.casefold() not in folded, "ambiguous input manifest paths")
        folded.add(name.casefold())
        require(isinstance(identity, dict) and set(identity) == {"bytes", "sha256"}
                and type(identity["bytes"]) is int and 0 <= identity["bytes"] <= EXPANDED_LIMIT
                and isinstance(identity["sha256"], str)
                and re.fullmatch("[0-9a-f]{64}", identity["sha256"]) is not None, "input identity shape")
        if inventory is not None:
            member = "blobs/" + identity["sha256"]
            require(member in inventory and not inventory[member]["directory"], "input blob missing")
            require({key: inventory[member][key] for key in ("bytes", "sha256")} == identity,
                    "input blob identity differs")


def no_external_execution(event, args):
    if event == "subprocess.Popen" or event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn"):
        raise AssertionError("external process execution is forbidden in the fixture-only check: " + event)


def bind_sources():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "fixture check repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "fixture check branch/event")
    controller = os.environ["GITHUB_SHA"]
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + controller)
    require([row["sha"] for row in commit["parents"]] == [SOURCE], "fixture check parent changed")
    comparison = api(base + "/compare/" + SOURCE + "..." + controller)
    require(comparison["total_commits"] == 1 and comparison["status"] == "ahead", "fixture check commit count")
    changes = {row["filename"]: row for row in comparison["files"]}
    require({name: row["status"] for name, row in changes.items()}
            == {DRIVER: "modified", **{name: "added" for name in NEW_FILES}},
            "only the current driver and the two focused support files may change")
    run = api(base + "/actions/runs/" + str(RUN))
    replay = api(base + "/actions/jobs/" + str(REPLAY_JOB))
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_branch"] == "P7_Final_Candidate" and run["event"] == "push"
            and run["path"] == ".github/workflows/final-native-candidate.yml", "original run/workflow binding")
    require(run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original tree/repository binding")
    require(replay["id"] == REPLAY_JOB and replay["run_id"] == RUN and replay["run_attempt"] == 1
            and replay["head_sha"] == SOURCE and replay["name"] == "replay_functional"
            and replay["status"] == "completed" and replay["conclusion"] == "failure",
            "original failed replay must remain explicitly bound")
    require(tree["sha"] == SOURCE_TREE and tree["truncated"] is False, "complete original source tree")
    blobs = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(blobs) == 871 and len({row["path"] for row in blobs}) == 871, "original tracked source count")
    original_driver_blob = api(base + "/git/blobs/" + OLD_DRIVER_BLOB)
    require(original_driver_blob["sha"] == OLD_DRIVER_BLOB and original_driver_blob["encoding"] == "base64",
            "original P7 driver Git blob binding")
    original_driver = base64.b64decode("".join(original_driver_blob["content"].splitlines()), validate=True)
    require(git_blob(original_driver) == OLD_DRIVER_BLOB
            and digest(original_driver)["sha256"] == OLD_DRIVER_SHA256
            and len(original_driver) == original_driver_blob["size"], "original P7 driver bytes")
    with (OUT / "historical-P7ThreeWayProduct.py").open("xb") as output:
        output.write(original_driver)
    historical, current = {}, {}
    for row in blobs:
        name = safe_name(row["path"])
        path = ROOT / name
        require(row["mode"] in ("100644", "100755") and name not in NEW_FILES
                and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                "source file path/mode binding")
        raw = path.read_bytes()
        current[name] = digest(raw)
        if name == DRIVER:
            require(row["sha"] == OLD_DRIVER_BLOB and current[name]["sha256"] == CURRENT_DRIVER_SHA256
                    and git_blob(raw) == changes[name]["sha"], "exact current P7 driver revision")
            historical[name] = digest(original_driver)
        else:
            require(git_blob(raw) == row["sha"], "unchanged original Git blob differs: " + name)
            historical[name] = current[name]
    for name in NEW_FILES:
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                "focused support file path")
        raw = path.read_bytes()
        require(git_blob(raw) == changes[name]["sha"], "focused support Git blob differs")
        current[name] = digest(raw)
    require(len(historical) == 871 and len(current) == 873, "complete historical/current source identities")
    save("source-binding.json", {"commit": commit, "comparison": comparison, "original_run": run,
                                "original_replay_job": replay, "original_tree": tree})
    save("historical-source-identities.json", historical)
    save("current-source-identities.json", current)
    emit("source_binding", original_run=RUN, original_attempt=1, original_source=SOURCE,
         original_tree=SOURCE_TREE, current_source=controller, original_replay_job=REPLAY_JOB,
         original_replay_conclusion=replay["conclusion"], original_files=len(historical),
         current_files=len(current), old_driver=historical[DRIVER], current_driver=current[DRIVER])
    return controller, historical, current


def retained_report(arch, pin, historical):
    folder = OUT / arch
    folder.mkdir()
    base = "/repos/" + REPO
    producer = api(base + "/actions/jobs/" + str(pin["job"]))
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    require(producer["id"] == pin["job"] and producer["run_id"] == RUN and producer["run_attempt"] == 1
            and producer["head_sha"] == SOURCE and producer["name"] == pin["job_name"]
            and producer["status"] == "completed" and producer["conclusion"] == "success",
            "completed original Windows producer binding")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == pin["artifact_name"]
            and artifact["size_in_bytes"] == pin["zip_bytes"]
            and artifact["digest"] == "sha256:" + pin["zip_sha256"]
            and artifact["expired"] is False, "artifact metadata binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
            "head_repository_id": 1445577784, "head_branch": "P7_Final_Candidate", "head_sha": SOURCE},
            "artifact original source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base + "/actions/artifacts/"
            + str(pin["artifact"]) + "/zip", "archive API route changed")
    require(producer["started_at"] <= artifact["created_at"] <= producer["completed_at"],
            "artifact outside completed producer lifetime")
    save(Path(arch) / "api-binding.json", {"job": producer, "artifact": artifact})
    zipped = download(pin, folder)
    with zipfile.ZipFile(folder / "original-artifact.zip") as archive:
        inventory = inspect_zip(archive, folder)
        raw_report = read_member(archive, inventory, "report.json", cap=REPORT_LIMIT)
        with (folder / "original-report.json").open("xb") as output:
            output.write(raw_report)
        report = parse(raw_report)
        require(parse(read_member(archive, inventory, "source-identity.json")) == historical,
                "original Windows source manifest differs from the exact 871 original Git blobs")
        require(report["status"] == "PASS_FUNCTIONAL_MATRIX" and report["release_ready"] is False
                and report["smoke_only"] is False and report["arch"] == arch
                and report["commit"] == SOURCE and report["failures"] == [],
                "retained Windows functional report binding")
        require(isinstance(report["cases"], dict) and len(report["cases"]) == CASE_COUNT, "full 49-case report")
        candidate = inventory["product/JPEGsnoop.exe"]
        require(report["executables"]["candidate"] == {key: candidate[key] for key in ("bytes", "sha256")},
                "original retained candidate PE identity")
        blob_count = 0
        for name, identity in inventory.items():
            if name.startswith("blobs/") and not identity["directory"]:
                require(re.fullmatch("blobs/[0-9a-f]{64}", name) is not None
                        and name[6:] == identity["sha256"], "content-addressed blob name differs from its bytes")
                blob_count += 1
        require(blob_count > 0, "retained blob inventory absent")
        for label, state in report["cases"].items():
            require(state["label"] == label and state["status"] == "PASS", "retained case label/status")
            verify_manifest(state["inputs"], inventory)
            require(set(state["runs"]) == {"1.8.6.6", "1.8.6.8", "candidate"}
                    and all(row["status"] == "PASS" for row in state["runs"].values()), "three retained actual products")
        receipt = {"arch": arch, "producer_job": pin["job"], "producer_conclusion": producer["conclusion"],
            "artifact_id": pin["artifact"], "zip": zipped, "report": digest(raw_report),
            "original_report_status": report["status"], "retained_candidate": report["executables"]["candidate"],
            "entries": len(inventory), "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
            "all_member_crc_and_sha256_verified": True, "verified_content_addressed_blobs": blob_count,
            "source_identity": inventory["source-identity.json"]}
        save(Path(arch) / "receipt.json", receipt)
        emit("retained_windows_artifact", receipt=receipt)
    return report, receipt


def check():
    controller, historical, sources = bind_sources()
    reports, receipts = {}, {}
    for arch, pin in PINS.items():
        reports[arch], receipts[arch] = retained_report(arch, pin, historical)
    # Current fixture generation only. Original controllers are imported as
    # dependencies, but any unexpected external execution is rejected.
    sys.addaudithook(no_external_execution)
    import PIL
    from PIL import features
    import P7ThreeWayProduct as current
    require(PIL.__version__ == "11.3.0", "exact Pillow version")
    require(Path(current.__file__).resolve() == ROOT / DRIVER and current.ROOT.resolve() == ROOT,
            "exact current fixture module")
    for arch, report in reports.items():
        require(report["reference_contract"] == {"version": current.contracts.CONTRACT_VERSION,
                "provenance": current.contracts.PROVENANCE}, "unchanged historical reference contract")
        for role in ("1.8.6.6", "1.8.6.8"):
            require(report["executables"][role] == current.REFERENCES[arch][role], "published reference identity")
    uname = os.uname()
    runtime = {"python": sys.version, "platform": sys.platform, "machine": uname.machine,
        "kernel": {"sysname": uname.sysname, "release": uname.release, "version": uname.version},
        "pillow": PIL.__version__, "pillow_features": {name: features.version(name) for name in features.get_supported()},
        "environment": {key: os.environ.get(key) for key in ("ImageOS", "ImageVersion", "RUNNER_OS", "RUNNER_ARCH")}}
    expected_records, checks, differences = {}, [], []
    with tempfile.TemporaryDirectory(prefix="fixed-fixtures-", dir=OUT) as temp:
        # One construction, shared by both complete original Windows comparisons.
        cases = current.fixtures(Path(temp), False)
        require(len(cases) == CASE_COUNT and len({case["label"] for case in cases}) == CASE_COUNT,
                "current full 49-case corpus")
        require(all(set(report["cases"]) == {case["label"] for case in cases} for report in reports.values()),
                "both original full case inventories")
        for index, case in enumerate(cases):
            label = case["label"]
            expected_inputs = current.manifest(case["source"])
            verify_manifest(expected_inputs)
            fields = json.loads(json.dumps({key: value for key, value in case.items() if key != "source"}))
            expected_records[label] = {"inputs": expected_inputs, "fields": fields}
            if case["kind"] == "video":
                require(len(expected_inputs) == 27 and expected_inputs["image.png"] == PNG,
                        "all 27 video inputs retain the exact verified negative PNG")
            row = {"index": index, "label": label, "input_count": len(expected_inputs),
                   "expected_manifest": digest(canonical(expected_inputs)), "architectures": {}}
            for arch, report in reports.items():
                state = report["cases"][label]
                unequal_inputs = [{"name": name, "retained": state["inputs"].get(name), "current": expected_inputs.get(name)}
                    for name in sorted(set(state["inputs"]) | set(expected_inputs))
                    if state["inputs"].get(name) != expected_inputs.get(name)]
                unequal_fields = [key for key, value in fields.items() if key not in state or state[key] != value]
                row["architectures"][arch] = {
                    "input_manifests_equal": state["inputs"] == expected_inputs,
                    "fixture_fields_equal": not unequal_fields, "input_count": len(state["inputs"]),
                    "retained_manifest": digest(canonical(state["inputs"]))}
                if unequal_inputs or unequal_fields:
                    differences.append({"arch": arch, "case": label, "input_differences": unequal_inputs,
                        "field_differences": unequal_fields,
                        "current_fields": digest(canonical(fields)),
                        "retained_fields": digest(canonical({key: state.get(key) for key in fields}))})
            row["original_architecture_inputs_equal"] = (
                reports["x64"]["cases"][label]["inputs"] == reports["ARM64"]["cases"][label]["inputs"])
            checks.append(row)
    imported = {}
    for name, module in list(sys.modules.items()):
        filename = getattr(module, "__file__", None)
        if not filename:
            continue
        path = Path(filename).resolve()
        if path.is_relative_to(ROOT) and path != Path(__file__).resolve():
            relative = path.relative_to(ROOT).as_posix()
            require(relative in sources and file_info(path) == sources[relative], "imported source differs")
            imported[name] = {"path": relative, **sources[relative]}
    require(imported and "P7ThreeWayProduct" in imported, "actual project imports recorded")
    require(all(file_info(ROOT / name) == identity for name, identity in sources.items()),
            "fixture check changed source bytes")
    save("current-fixtures.json", expected_records)
    save("project-imports.json", imported)
    result = {"status": "FAIL_FIXTURE_REPRODUCTION" if differences else "PASS_FIXTURE_REPRODUCTION_ONLY",
        "release_ready": False, "scope": "Fixed current input construction versus both original Windows corpora",
        "original_results_unchanged": True, "original_replay_job": REPLAY_JOB,
        "original_replay_conclusion": "failure", "original_run": RUN, "original_attempt": 1,
        "original_source": SOURCE, "current_source": controller, "historical_source_count": len(historical),
        "current_source_count_verified_before_and_after": len(sources),
        "product_executions": 0, "compiler_executions": 0, "external_process_executions": 0,
        "run_suite_calls": 0, "qualification_replay_calls": 0, "fixture_generation_calls": 1,
        "project_module_imports": len(imported), "case_count": len(checks),
        "complete_architecture_case_comparisons": sum(len(row["architectures"]) for row in checks),
        "canonical_negative_png": PNG, "retained_artifacts": receipts, "cases": checks, "differences": differences,
        "runtime": runtime, "current_fixtures": file_info(OUT / "current-fixtures.json"),
        "project_imports": file_info(OUT / "project-imports.json"), "elapsed_seconds": time.monotonic() - START}
    require(len(canonical(result)) <= 900 * 1024, "complete result must fit the fixed output budget")
    save("fixture-check.json", result)
    emit("fixture_check_result", result=result)
    require(not differences and all(row["original_architecture_inputs_equal"] for row in checks),
            "fixed current corpus does not exactly match both retained Windows corpora")


def timeout(signum, frame):
    raise TimeoutError("fixed 480-second retained fixture check deadline")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=False)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    try:
        check()
    except Exception:
        failure = {"status": "FAIL_FIXTURE_CHECK", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("fixture-check-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        signal.alarm(0)
