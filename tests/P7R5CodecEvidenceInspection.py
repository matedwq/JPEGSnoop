#!/usr/bin/env python3
"""Read one pinned failed portable R5 codec artifact without executing project code.

Retain the original ZIP and all member identities, bind the original source and
report metadata, then print exact P53 stderr and its two producer reports.
This inspection cannot change the failed R5 result or qualify the candidate.
"""
import binascii
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import signal
import stat
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "matedwq/JPEGSnoop"
SOURCE = "6a1120d8450ddd5f404ed5cfab4a6072c38a32d2"
SOURCE_TREE = "b58c5b20957e89604f33ff17404831a78bc77ccf"
CONTROLLER_PARENT = "083e573342cf0d0c1290a81f972ec7f6e71a7280"
PINNED_EXPANDED_BYTES = 70022965  # Observed in failed inspection 49886379213.
RUN = 49881042943
JOB = 153716412251
JOB_NAME = "native_r5 / portable"
ARTIFACT = 17038177861
ARTIFACT_NAME = "native-r5-modules-portable"
ZIP_BYTES = 12650816
ZIP_SHA = "b87ae1160ac159cc018c3725690e56685bd0aad2e5e7d40dbaf3cde6b25198a0"
BRANCH = "P7_R5_Codec_Evidence_Inspection"
NEW_FILES = (".github/workflows/r5-codec-evidence-inspection.yml", "tests/P7R5CodecEvidenceInspection.py")
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 1024**3, 2 * 1024**3, 20000
API_LIMIT, RAW_PRINT_LIMIT = 4 * 1024**2, 1024**2
TARGETS = ("codecs/P53.log", "codecs/report.json", "qualification.json")
POLICY_FILES = (
    "tests/NativeApplicationIntegration.py", "tests/NativeCodecRevision.py",
    "tests/NativeCodecRevisionPreflight.py", "tests/P51NativeCodecs.py",
    "tests/P51FoundationEvidence.py", "tests/P52TiffPages.py", "tests/P53NativePsd.py",
    "tests/NativeR5ModuleQualification.py", "tests/P8CleanSource.py",
)
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_r5_codec_inspection"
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


def inspect():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "inspection repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "inspection branch/event")
    controller = os.environ["GITHUB_SHA"]
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + controller)
    require([row["sha"] for row in commit["parents"]] == [CONTROLLER_PARENT], "inspection parent changed")
    comparison = api(base + "/compare/" + SOURCE + "..." + controller)
    require(comparison["total_commits"] == 2 and comparison["status"] == "ahead", "inspection commit count")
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
        inventory = inspect_zip(archive)
        require(sum(row["bytes"] for row in inventory.values()) == PINNED_EXPANDED_BYTES,
                "exact original expanded size changed")
        emit("target_inventory", targets={name: inventory[name] for name in TARGETS})
        p53_raw = read_member(archive, inventory, "codecs/P53.log")
        require(len(p53_raw) <= RAW_PRINT_LIMIT, "P53 exact raw log cap")
        raw_log("codecs/P53.log", p53_raw)
        # The first inspection verified all CRCs, but its 4 MiB JSON read cap was
        # smaller than this retained report. Bound parsing by that exact ZIP's
        # observed total expanded size; this is not a qualification threshold.
        retained = {"codecs/P53.log": p53_raw,
                    "codecs/report.json": read_member(archive, inventory, "codecs/report.json",
                                                      cap=PINNED_EXPANDED_BYTES),
                    "qualification.json": read_member(archive, inventory, "qualification.json")}
        codecs = parse(retained["codecs/report.json"])
        qualification = parse(retained["qualification.json"])
        require(codecs["schema"] == 1 and codecs["phase"] == "independent-codecs"
                and codecs["source_revision"] == SOURCE and codecs["architecture"] == "x64"
                and codecs["platform"] == "Linux" and codecs["source_unchanged"] is True,
                "original portable codec report binding")
        extensions = (".cpp", ".h", ".hpp", ".inl", ".py", ".ps1", ".cmake")
        snapshot = {}
        for folder in ("source", "tests"):
            for path in sorted((ROOT / folder).rglob("*")):
                if (path.is_file() and "__pycache__" not in path.parts
                        and (path.suffix in extensions or path.name == "CMakeLists.txt")):
                    name = path.relative_to(ROOT).as_posix()
                    if name == NEW_FILES[1]:
                        continue
                    require(name in sources and not path.is_symlink(), "unexpected source snapshot member")
                    snapshot[name] = sources[name]["sha256"]
        require(codecs["tested_sources"] == snapshot, "original recursive tested_sources differ")
        current = codecs["current_codec_revision"]
        require(current["schema"] == 2 and current["source_revision"] == SOURCE
                and current["status"] == "CURRENT_SOURCE_TESTS_REQUIRED"
                and current["scope"] == "EXPLICIT_CURRENT_CODEC_REVISION_REQUIRING_FRESH_COMPONENT_TESTS",
                "current codec admission scope/source")
        require(set(current["policy_sources"]) == set(POLICY_FILES), "exact nine codec policy paths")
        for name in POLICY_FILES:
            require(current["policy_sources"][name] == snapshot[name], "policy source identity: " + name)
        require(current == qualification["current_codec_revision"], "codec/qualification revision mismatch")
        require(qualification["phase_report_sha256"]["codecs"] == digest(retained["codecs/report.json"])["sha256"],
                "qualified codec report SHA differs")
        require(qualification["architecture"] == "x64" and qualification["platform"] == "Linux",
                "qualification architecture/platform")
        require(set(codecs["cases"]) == {"P51", "P52", "P53"}, "fixed three codec components")
        for name, row in codecs["cases"].items():
            member = "codecs/" + name + ".log"
            require(row["log_sha256"] == inventory[member]["sha256"], "component actual log SHA: " + name)
        failed = codecs["cases"]["P53"]
        require(codecs["status"] == "FAIL" and failed["status"] == "FAIL" and failed["returncode"] != 0
                and codecs["cases"]["P51"]["status"] == codecs["cases"]["P52"]["status"] == "PASS",
                "retained component failure classification")
        require(qualification["status"] == "BLOCKED" and qualification["checks"]["codecs"] is False,
                "failed R5 qualification must remain blocked")
        require(len(p53_raw) + len(retained["qualification.json"]) <= RAW_PRINT_LIMIT,
                "small exact raw reports log cap")
        raw_log("qualification.json", retained["qualification.json"])
        summary = {name: {key: value for key, value in row.items() if key != "component_report"}
                   for name, row in codecs["cases"].items()}
        # The full large report remains byte-exact in the retained original ZIP.
        # These are selected parsed values, never a replacement raw report.
        emit("bound_codec_report_summary", member="codecs/report.json",
             identity=digest(retained["codecs/report.json"]), status=codecs["status"],
             source_revision=codecs["source_revision"], source_unchanged=codecs["source_unchanged"],
             tested_sources_count=len(snapshot),
             tested_sources_canonical_json=digest(json.dumps(codecs["tested_sources"],
                 sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")),
             current_revision_canonical_json=digest(json.dumps(current, sort_keys=True,
                 separators=(",", ":"), ensure_ascii=True).encode("ascii")),
             policy_sources=current["policy_sources"],
             component_statuses={name: row["status"] for name, row in codecs["cases"].items()},
             P53=summary["P53"], P53_component_report_present="component_report" in failed)
        result = {"status": "INSPECTION_COMPLETE_R5_FAILURE_PRESERVED", "release_ready": False,
            "product_executions": 0, "project_test_imports": 0, "compiler_executions": 0, "replay_executions": 0,
            "original_run": RUN, "original_attempt": 1, "original_source": SOURCE, "original_job": JOB,
            "inspection_head": controller, "artifact_id": ARTIFACT, "zip": zipped,
            "entries": len(inventory), "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
            "all_member_crc_and_sha256_verified": True, "extracted_members": 0,
            "inventory": digest((OUT / "zip-inventory.json").read_bytes()),
            "source_identities": digest((OUT / "source-identities.json").read_bytes()),
            "verified_source_files": len(sources), "verified_tested_sources": len(snapshot),
            "targets": {name: digest(raw) for name, raw in retained.items()},
            "original_results": {"job_conclusion": job["conclusion"], "codecs_status": codecs["status"],
                "qualification_status": qualification["status"], "qualification_checks": qualification["checks"],
                "components": summary, "P53_component_report_present": "component_report" in failed},
            "elapsed_seconds": time.monotonic() - START}
        save("inspection.json", result)
        emit("inspection_result", report_file="_r5_codec_inspection/inspection.json", result=result)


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
