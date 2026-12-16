#!/usr/bin/env python3
"""Exercise the actual P44 replay validator at the Windows NTFS link limit.

Constructed outputs are an owned replay fixture, not product-generated evidence.
The unchanged JPEG generator and unchanged validate_outputs enforce the complete
512-log / 2048-export inventory. No application, desktop, or native compiler runs.
"""
import ast
import base64
from collections import Counter, defaultdict
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import time
import traceback
import urllib.request

REPO = "matedwq/JPEGSnoop"
BASE = "6a1120d8450ddd5f404ed5cfab4a6072c38a32d2"
BRANCH = "P7_Hardlink_Replay_Correction"
DRIVER = "tests/P44ProductBatchDrop.py"
OLD_BLOB = "8f74af7f465808cd597931efc25a2e01a1b85554"
OLD_SHA256 = "d4dbd08e88f3e01e2f6d4d404a1b00ec2c35772c609ae7b7474d5c570372180a"
NEW_SHA256 = "65e1cd1a47be913361381ae4e4b7bed2148ee38a0908def0dcfca0e67814e85a"
NEW_FILES = ("tests/P44HardlinkReplayCheck.py", ".github/workflows/hardlink-replay-correction.yml")
DEPENDENCIES = {
    "tests/P44ProductBatch.py": ("d7b213fc4589ddf9545658585773033fccbc952b",
        "f722337b2ecde0f754263925dd131e9ae53a8e6f2117f47d0be10f2da7b4a467"),
    "tests/P44ProductEditing.py": ("b84f134186406b135a9360685f8c32c27606cb8a",
        "6c25df49f446b948e606d8573b163c4ff4ba0434a858904dd7cfcee12131eae9"),
}
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_p44_hardlink_replay"
EVIDENCE = OUT / "evidence"
WORK = OUT / "work"
START = time.monotonic()
AUDIT = {"phase": None, "artifact": None, "events": [], "snapshots": {}, "errors": []}


def require(value, why):
    if not value:
        raise AssertionError(why)


def deadline():
    require(time.monotonic() - START <= 300, "fixed 300-second focused filesystem check budget")


def identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def file_identity(path):
    with path.open("rb") as stream:
        return {"bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def save(name, value):
    path = EVIDENCE / name
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate API JSON key")
        result[key] = value
    return result


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


def api(route):
    require(route.startswith("/repos/" + REPO + "/"), "API repository boundary")
    request = urllib.request.Request("https://api.github.com" + route, headers={
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        require(response.status == 200, "GitHub source API status")
        raw = response.read(4 * 1024**2 + 1)
    require(len(raw) <= 4 * 1024**2, "source API response bound")
    return json.loads(raw, object_pairs_hook=unique)


def source_binding():
    require(os.name == "nt" and __debug__, "Windows with Python assertions enabled is required")
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_REF_NAME") == BRANCH
            and os.environ.get("GITHUB_EVENT_NAME") == "push"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1", "focused source/workflow identity")
    current = os.environ["GITHUB_SHA"]
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + current)
    require([row["sha"] for row in commit["parents"]] == [BASE], "exact source parent")
    comparison = api(base + "/compare/" + BASE + "..." + current)
    require(comparison["status"] == "ahead" and comparison["total_commits"] == 1, "single scoped source commit")
    changes = {row["filename"]: row for row in comparison["files"]}
    require({name: row["status"] for name, row in changes.items()}
            == {DRIVER: "modified", **{name: "added" for name in NEW_FILES}}, "three-file scope")
    original_blob = api(base + "/git/blobs/" + OLD_BLOB)
    require(original_blob["sha"] == OLD_BLOB and original_blob["encoding"] == "base64", "original Git blob")
    original = base64.b64decode("".join(original_blob["content"].splitlines()), validate=True)
    require(blob_sha(original) == OLD_BLOB and identity(original)["sha256"] == OLD_SHA256
            and len(original) == original_blob["size"], "exact historical driver bytes")
    sources = {}
    for name in (DRIVER, *NEW_FILES, *DEPENDENCIES):
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                "owned checked-out source path")
        raw = path.read_bytes()
        sources[name] = identity(raw)
        expected_blob = changes[name]["sha"] if name in changes else DEPENDENCIES[name][0]
        require(blob_sha(raw) == expected_blob, "current/dependency Git blob mismatch: " + name)
        if name in DEPENDENCIES:
            require(sources[name]["sha256"] == DEPENDENCIES[name][1], "unchanged validator/generator dependency")
    require(sources[DRIVER]["sha256"] == NEW_SHA256, "exact reviewed current driver")
    (EVIDENCE / "historical-P44ProductBatchDrop.py").write_bytes(original)
    save("source-binding.json", {"base": BASE, "current": current, "commit": commit,
        "comparison": comparison, "original": identity(original), "sources": sources})
    return original, sources


def audit(event, args):
    if event == "subprocess.Popen" or event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn"):
        raise AssertionError("external processes are forbidden in the focused filesystem check")
    phase, artifact = AUDIT["phase"], AUDIT["artifact"]
    if phase is None:
        return
    if event in ("os.link", "shutil.copyfile"):
        deadline()
        require(len(AUDIT["events"]) < 6000, "bounded filesystem audit event count")
        source, target = Path(args[0]).resolve(), Path(args[1]).resolve()
        require(source.is_relative_to(artifact) and target.is_relative_to(artifact), "owned filesystem operations")
        AUDIT["events"].append({"phase": phase, "event": event,
            "source": source.relative_to(artifact).as_posix(),
            "target": target.relative_to(artifact).as_posix(), "source_bytes": source.stat().st_size})
    elif event == "shutil.rmtree":
        path = Path(args[0]).resolve()
        if path.parent == artifact and path.name.startswith("replay-output-"):
            # Read-only observation immediately before TemporaryDirectory removes
            # its completed/partial tree. No validator or filesystem API is replaced.
            try:
                require(phase not in AUDIT["snapshots"], "one owned replay tree per test phase")
                files = {}
                for child in sorted(path.rglob("*")):
                    require(not child.is_symlink(), "replay tree contains a symlink")
                    if child.is_file():
                        row = child.stat()
                        files[child.relative_to(path).as_posix()] = {
                            "device": row.st_dev, "inode": row.st_ino,
                            "links": row.st_nlink, "bytes": row.st_size}
                AUDIT["snapshots"][phase] = {"root": path.name, "files": files}
            except Exception:
                # Let owned cleanup continue; this error still fails the check.
                AUDIT["errors"].append({"phase": phase, "error": traceback.format_exc()})


def error_record(error):
    return {"type": type(error).__name__, "errno": error.errno,
            "winerror": getattr(error, "winerror", None), "message": str(error)}


def invoke(function, artifact, fixture, completed, files, phase):
    require(AUDIT["phase"] is None, "one active filesystem check")
    require(not list(artifact.glob("replay-output-*")), "no prior materialization tree")
    AUDIT["phase"], AUDIT["artifact"] = phase, artifact.resolve()
    try:
        return function(artifact, fixture, completed, files)
    finally:
        AUDIT["phase"], AUDIT["artifact"] = None, None
        require(not list(artifact.glob("replay-output-*")), "owned replay tree was not cleaned")
        require(all(path.stat().st_nlink == 1 for path in (artifact / "blobs").iterdir()),
                "canonical blobs retained unexpected hard links after cleanup")


def check():
    original, sources = source_binding()
    sys.addaudithook(audit)
    import PIL
    import P44ProductBatchDrop as current
    from P44ProductBatch import create_fixture, fingerprint, STOP_JPEG
    require(PIL.__version__ == "11.3.0", "exact Pillow fixture encoder version")
    require(Path(current.__file__).resolve() == ROOT / DRIVER, "actual reviewed P44 module")
    historical_ast = ast.parse(original, filename=str(EVIDENCE / "historical-P44ProductBatchDrop.py"))
    functions = [node for node in historical_ast.body
                 if isinstance(node, ast.FunctionDef) and node.name == "validate_preserved_outputs"]
    require(len(functions) == 1, "one historical validator definition")
    namespace = dict(vars(current))
    exec(compile(ast.Module(body=functions, type_ignores=[]),
                 str(EVIDENCE / "historical-P44ProductBatchDrop.py"), "exec"), namespace)
    historical = namespace["validate_preserved_outputs"]
    require(historical is not current.validate_preserved_outputs, "independent historical/current functions")
    fixture = create_fixture(WORK / "fixture", True, 512)
    raw = (WORK / "fixture/payload-0.jpg").read_bytes()
    require(fingerprint(raw) == STOP_JPEG and STOP_JPEG["bytes"] == 1471187, "actual pinned STOP JPEG")
    artifact = WORK / "retained"
    blobs = artifact / "blobs"
    blobs.mkdir(parents=True)
    (blobs / STOP_JPEG["sha256"]).write_bytes(raw)
    log = b"Input size: 2942377 bytes\nsize=1024x768\nComplete=2 Truncated=0\n"
    log_identity = fingerprint(log)
    (blobs / log_identity["sha256"]).write_bytes(log)
    log_files, exports = {}, {}
    for ordinal, (name, item) in enumerate(sorted(fixture["files"].items())):
        require(item["input"]["bytes"] == len(raw) * 2 + 3 and item["jpeg"] == STOP_JPEG
                and item["images"] == 2 and (item["width"], item["height"]) == (1024, 768),
                "unchanged complete two-stream JPEG fixture")
        log_files["logs/" + name + "_report.txt"] = log_identity
        short = PurePosixPath(name).name
        for engine in ("carver", "legacy"):
            for number in (0, 1):
                exports[f"recovered/JPG/{ordinal:04d}_{short}.{engine}.export.{number}.jpg"] = STOP_JPEG
    files = {**log_files, **exports}
    require(len(log_files) == 512 and len(exports) == 2048 and len(files) == 2560, "fixed full replay inventory")
    (artifact / "output-files.json").write_text(json.dumps(files, ensure_ascii=True, indent=2) + "\n")
    save("fixture.json", fixture)
    save("constructed-output-files.json", files)
    expected = {"logs": {name.removeprefix("logs/"): row for name, row in log_files.items()},
                "exports": {name.removeprefix("recovered/"): row for name, row in exports.items()},
                "completed_sources": sorted(PurePosixPath(name).name for name in fixture["files"])}
    deadline()
    try:
        invoke(historical, artifact, fixture, 512, files, "historical")
    except OSError as error:
        old_error = error_record(error)
        require(error.winerror == 1142, "historical validator must reproduce actual ERROR_TOO_MANY_LINKS")
    else:
        raise AssertionError("historical validator did not reach the real Windows hard-link limit")
    deadline()
    actual = invoke(current.validate_preserved_outputs, artifact, fixture, 512, files, "current")
    require(actual == expected, "complete unchanged validate_outputs result differs")
    deadline()
    current_physical = AUDIT["snapshots"]["current"]["files"]
    require(set(current_physical) == set(files), "all actual materialized output names")
    groups = defaultdict(list)
    for name, row in current_physical.items():
        require(row["bytes"] == files[name]["bytes"] and row["inode"] > 0 and row["links"] > 0,
                "actual file identity/size metadata")
        if name.startswith("recovered/"):
            groups[(row["device"], row["inode"])].append((name, row))
    require(sorted(len(group) for group in groups.values()) == [1, 1023, 1024],
            "2048 exports must use three bounded physical JPEG groups on NTFS")
    require(sorted({row["links"] for _, row in group}.pop() for group in groups.values()) == [1, 1024, 1024]
            and all(len({row["links"] for _, row in group}) == 1 for group in groups.values()),
            "observed actual link counts for all three JPEG groups")
    copies = [event for event in AUDIT["events"] if event["phase"] == "current" and event["event"] == "shutil.copyfile"]
    require(len(copies) == 2 and all(event["source"] == "blobs/" + STOP_JPEG["sha256"]
                                   and event["source_bytes"] == STOP_JPEG["bytes"] for event in copies),
            "only two fresh JPEG anchors may be copied")
    require(not [event for event in AUDIT["events"] if event["phase"] == "historical"
                 and event["event"] == "shutil.copyfile"], "historical validator made a copy")
    # A real case-insensitive NTFS destination collision, not a mocked exception.
    collision = WORK / "collision"
    (collision / "blobs").mkdir(parents=True)
    (collision / "blobs" / log_identity["sha256"]).write_bytes(log)
    collision_files = {"logs/collision_report.txt": log_identity, "logs/COLLISION_report.txt": log_identity}
    (collision / "output-files.json").write_text(json.dumps(collision_files) + "\n")
    try:
        invoke(current.validate_preserved_outputs, collision, fixture, 512, collision_files, "collision")
    except OSError as error:
        collision_error = error_record(error)
        require(error.errno == errno.EEXIST or getattr(error, "winerror", None) in (80, 183),
                "real unrelated destination-exists error must propagate")
    else:
        raise AssertionError("real destination collision was swallowed")
    require(not [event for event in AUDIT["events"] if event["phase"] == "collision"
                 and event["event"] == "shutil.copyfile"], "unrelated failure must not trigger a copy")
    require(not AUDIT["errors"] and set(AUDIT["snapshots"]) == {"historical", "current", "collision"},
            "all passive pre-cleanup snapshots complete")
    require(all(file_identity(ROOT / name) == row for name, row in sources.items()), "tracked sources changed")
    deadline()
    save("filesystem-events.json", AUDIT["events"])
    save("physical-before-cleanup.json", AUDIT["snapshots"])
    save("validated-output-inventory.json", actual)
    result = {"status": "PASS_WINDOWS_REPLAY_MATERIALIZATION_ONLY", "release_ready": False,
        "scope": "Actual NTFS links and unchanged P44 output validation on a constructed owned fixture",
        "current_source": os.environ["GITHUB_SHA"], "base_source": BASE, "driver": sources[DRIVER],
        "fixture_source_count": 512, "expected_logs": 512, "expected_jpeg_exports": 2048,
        "jpeg_identity": STOP_JPEG, "all_output_names_and_hashes_validated": actual == expected,
        "historical_error": old_error, "unrelated_error": collision_error,
        "copied_fresh_anchors": len(copies), "additional_copied_jpeg_bytes": sum(row["source_bytes"] for row in copies),
        "jpeg_physical_groups": sorted(len(group) for group in groups.values()),
        "filesystem_event_count": len(AUDIT["events"]), "owned_replay_trees_removed": True,
        "canonical_blob_links_after_cleanup": 1, "product_executions": 0, "gui_executions": 0,
        "native_compiler_executions": 0, "external_process_executions": 0,
        "historical_python_function_definitions_compiled": 1, "validator_replacements": 0,
        "output_origin": "constructed replay fixture, not a product execution",
        "runtime": {"python": sys.version, "platform": sys.platform, "pillow": PIL.__version__,
                    "runner_arch": os.environ.get("RUNNER_ARCH"), "image_version": os.environ.get("ImageVersion")},
        "elapsed_seconds": time.monotonic() - START,
        "ntfs_limit_reference": "https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createhardlinkw"}
    return result


if __name__ == "__main__":
    OUT.mkdir(exist_ok=False)
    EVIDENCE.mkdir()
    WORK.mkdir()
    result = None
    try:
        result = check()
    except Exception:
        save("failure.json", {"status": "FAIL_WINDOWS_REPLAY_MATERIALIZATION", "release_ready": False,
                             "error": traceback.format_exc(), "audit_errors": AUDIT["errors"]})
        if not (EVIDENCE / "filesystem-events.json").exists():
            save("filesystem-events.json", AUDIT["events"])
        if not (EVIDENCE / "physical-before-cleanup.json").exists():
            save("physical-before-cleanup.json", AUDIT["snapshots"])
        raise
    finally:
        AUDIT["phase"], AUDIT["artifact"] = None, None
        shutil.rmtree(WORK)
        require(not WORK.exists(), "owned large logical fixture was not removed")
    deadline()
    result["elapsed_seconds"] = time.monotonic() - START
    save("report.json", result)
    print(json.dumps(result, ensure_ascii=True), flush=True)
