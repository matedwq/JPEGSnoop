#!/usr/bin/env python3
"""Inspect the retained Windows functional inputs against one Linux generation.

This diagnostic imports the exact original project generators and calls only
P7ThreeWayProduct.fixtures(temp, False), once. It runs no product, compiler,
run_suite, qualification, or replay. All original results remain unchanged.
"""
import binascii
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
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
import zlib

REPO = "matedwq/JPEGSnoop"
SOURCE = "6a1120d8450ddd5f404ed5cfab4a6072c38a32d2"
SOURCE_TREE = "b58c5b20957e89604f33ff17404831a78bc77ccf"
INSPECTION_PARENT = "e94e3eb8a50bc8611c4d0d6a4185874a389c663a"
RUN, PRODUCER_JOB, REPLAY_JOB = 49881042943, 153728999326, 153732295673
PRODUCER_NAME = "ordinary_functional (windows-2025-vs2026, x64, x64)"
ARTIFACT, ARTIFACT_NAME = 17039463059, "final-functional-x64"
ZIP_BYTES = 25816376
ZIP_SHA = "4d6aa3783f2bcdfd1469fa2c67cf66220e6b23123a6b271210f2e0afee2f3035"
BRANCH = "P7_Functional_Fixture_Inspection"
NEW_FILES = (".github/workflows/functional-fixture-inspection.yml",
             "tests/P7FunctionalFixtureInspection.py")
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 1024**3, 2 * 1024**3, 20000
API_LIMIT, REPORT_LIMIT = 4 * 1024**2, 128 * 1024**2
CASE_COUNT = 49
TARGETS = ("report.json", "source-identity.json", "product/JPEGsnoop.exe")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_functional_fixture_inspection"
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
    selected = {name: [{"bytes": row.file_size, "compressed_bytes": row.compress_size}
                       for row in entries if row.filename == name] for name in TARGETS}
    emit("target_inventory_before_read", targets=selected, report_parse_cap=REPORT_LIMIT)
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
    save("zip-inventory.json", result)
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


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def valid_info(value):
    return (isinstance(value, dict) and set(value) == {"bytes", "sha256"}
            and type(value["bytes"]) is int and 0 <= value["bytes"] <= EXPANDED_LIMIT
            and isinstance(value["sha256"], str) and re.fullmatch("[0-9a-f]{64}", value["sha256"]) is not None)


def verify_manifest(value, inventory=None):
    require(isinstance(value, dict) and len(value) <= ENTRY_LIMIT, "input manifest shape/count")
    folded = set()
    for name, identity in value.items():
        safe_name(name)
        require(name.casefold() not in folded, "ambiguous input manifest paths")
        folded.add(name.casefold())
        require(valid_info(identity), "input identity shape")
        if inventory is not None:
            member = "blobs/" + identity["sha256"]
            require(member in inventory and not inventory[member]["directory"], "input blob missing")
            require({key: inventory[member][key] for key in ("bytes", "sha256")} == identity,
                    "input blob identity differs")


def scalar_summary(value):
    if isinstance(value, (dict, list)) or (isinstance(value, str) and len(value) > 256):
        return {"type": type(value).__name__, "canonical_json": digest(canonical(value))}
    return value


def field_differences(retained, regenerated, path=()):
    # Match the original replay's Python equality before describing unequal values.
    if retained == regenerated:
        return []
    if type(retained) is not type(regenerated):
        return [{"path": list(path), "retained": scalar_summary(retained),
                 "regenerated": scalar_summary(regenerated), "reason": "type_or_value"}]
    result = []
    if isinstance(retained, dict):
        for key in sorted(set(retained) | set(regenerated)):
            if key not in retained or key not in regenerated:
                result.append({"path": [*path, key], "retained_present": key in retained,
                    "regenerated_present": key in regenerated,
                    "retained": scalar_summary(retained.get(key)),
                    "regenerated": scalar_summary(regenerated.get(key)), "reason": "missing_key"})
            else:
                result.extend(field_differences(retained[key], regenerated[key], (*path, key)))
    elif isinstance(retained, list):
        if len(retained) != len(regenerated):
            result.append({"path": list(path), "retained_length": len(retained),
                           "regenerated_length": len(regenerated), "reason": "list_length"})
        for index in range(min(len(retained), len(regenerated))):
            result.extend(field_differences(retained[index], regenerated[index], (*path, index)))
    elif retained != regenerated:
        result.append({"path": list(path), "retained": scalar_summary(retained),
                       "regenerated": scalar_summary(regenerated), "reason": "value"})
    return result


def first_bytes(archive, retained, path, regenerated):
    """Report the first literal byte/EOF difference, with at most 32 bytes per side."""
    if retained is None or regenerated is None:
        if retained is not None:
            with archive.open("blobs/" + retained["sha256"]) as old:
                old_prefix = old.read(32)
        else:
            old_prefix = b""
        if regenerated is not None:
            with path.open("rb") as new:
                new_prefix = new.read(32)
        else:
            new_prefix = b""
        return {"offset": 0, "window_start": 0, "retained_hex": old_prefix.hex(),
                "regenerated_hex": new_prefix.hex(), "reason": "missing_file"}
    offset = 0
    with archive.open("blobs/" + retained["sha256"]) as old, path.open("rb") as new:
        while True:
            left, right = old.read(64 * 1024), new.read(64 * 1024)
            if left != right:
                common = min(len(left), len(right))
                index = next((i for i in range(common) if left[i] != right[i]), common)
                offset += index
                start = max(0, offset - 16)
                old.seek(start); new.seek(start)
                return {"offset": offset, "window_start": start,
                        "retained_hex": old.read(32).hex(), "regenerated_hex": new.read(32).hex(),
                        "reason": "byte_or_eof"}
            require(left, "different identities unexpectedly have equal complete bytes")
            offset += len(left)



def png_evidence(raw, role):
    """Decode only the two exact retained diagnostic PNGs; never encode an image."""
    from PIL import Image
    require(len(raw) <= 1024 and raw[:8] == b"\x89PNG\r\n\x1a\n", "bounded PNG signature")
    at, chunks, idat = 8, [], []
    ihdr = (96).to_bytes(4, "big") * 2 + b"\x08\x02\x00\x00\x00"
    while at < len(raw):
        require(at + 12 <= len(raw), "truncated PNG chunk header")
        length = int.from_bytes(raw[at:at + 4], "big")
        tag = raw[at + 4:at + 8]
        require(length <= len(raw) - at - 12, "PNG chunk bounds")
        body = raw[at + 8:at + 8 + length]
        crc = int.from_bytes(raw[at + 8 + length:at + 12 + length], "big")
        require((binascii.crc32(tag + body) & 0xffffffff) == crc, "PNG chunk CRC")
        require(tag in (b"IHDR", b"IDAT", b"IEND"), "unexpected chunk in the exact plain RGB fixture")
        if not chunks:
            require(tag == b"IHDR" and body == ihdr, "exact 96x96 RGB8 noninterlaced IHDR")
        else:
            require(tag != b"IHDR", "duplicate IHDR")
        if tag == b"IDAT":
            idat.append(body)
        if tag == b"IEND":
            require(length == 0 and at + 12 == len(raw), "exact terminal IEND")
        chunks.append({"type": tag.decode("ascii"), "offset": at, "data_bytes": length,
                       "data_sha256": digest(body)["sha256"], "crc32": f"{crc:08x}"})
        at += length + 12
    require(chunks[-1]["type"] == "IEND" and idat, "complete PNG with IDAT and IEND")
    compressed = b"".join(idat)
    decoder = zlib.decompressobj()
    filtered = decoder.decompress(compressed, 96 * (1 + 96 * 3) + 1)
    require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
            and len(filtered) == 96 * (1 + 96 * 3), "bounded complete zlib RGB scanlines")
    filters = [filtered[row * (1 + 96 * 3)] for row in range(96)]
    require(all(value in range(5) for value in filters), "PNG row filter range")
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        require(image.format == "PNG" and image.mode == "RGB" and image.size == (96, 96)
                and image.n_frames == 1, "exact decoded PNG representation")
        pixels = image.tobytes()
    require(pixels == b"\xff\xba\x28" * (96 * 96), "decoded pixels differ from the historical generator color")
    with (OUT / (role + "-filtered-scanlines.bin")).open("xb") as output:
        output.write(filtered)
    return {"role": role, "identity": digest(raw), "raw_hex": raw.hex(),
            "all_chunk_crc_verified": True, "chunks": chunks, "idat": digest(compressed),
            "filtered_scanlines": digest(filtered), "filter_counts": {str(value): filters.count(value) for value in range(5)},
            "decoded": {"mode": "RGB", "width": 96, "height": 96, "frames": 1,
                        "pixels": digest(pixels), "all_pixels_equal_rgb_hex": "ffba28"},
            "stdlib_zlib_runtime": zlib.ZLIB_RUNTIME_VERSION}, filtered, pixels


def video_png_evidence(archive, inventory, report, regenerated_cases):
    retained = {"bytes": 269, "sha256": "20b14c01edcc64d94486e968ffaaf11efb4f20725b6ac1b70e6089de24da4877"}
    regenerated = {"bytes": 272, "sha256": "807fdad966cec5da3f207a5330addb812f010c967815f7156a537cb876b34e2b"}
    labels = [label for label, case in report["cases"].items() if case["kind"] == "video"]
    require(len(labels) == 3, "three original video cases")
    for label in labels:
        require(report["cases"][label]["inputs"]["image.png"] == retained
                and regenerated_cases[label]["inputs"]["image.png"] == regenerated,
                "observed original and regenerated video PNG identities")
    old_raw = read_member(archive, inventory, "blobs/" + retained["sha256"], cap=1024)
    new_path = OUT / "regenerated-mismatch-blobs" / regenerated["sha256"]
    require(file_info(new_path) == regenerated, "retained regenerated PNG identity")
    new_raw = new_path.read_bytes()
    require(digest(old_raw) == retained and digest(new_raw) == regenerated, "exact two small PNG bytes")
    old, old_filtered, old_pixels = png_evidence(old_raw, "windows-retained")
    new, new_filtered, new_pixels = png_evidence(new_raw, "linux-regenerated")
    require(old_pixels == new_pixels, "two literal decoded pixel arrays differ")
    result = {"scope": "Diagnostic PNG representation comparison; no input or qualification normalization",
              "video_cases": labels, "pngs": [old, new], "decoded_pixels_equal": old_pixels == new_pixels,
              "filtered_scanlines_equal": old_filtered == new_filtered,
              "original_generator": "tests/P12HistoricalVideoPerformance.py::video_fixture",
              "original_generator_color_rgb_hex": "ffba28", "image_encoding_calls_added": 0}
    save("video-png-evidence.json", result)
    return result


def no_external_execution(event, args):
    if event == "subprocess.Popen" or event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn"):
        raise AssertionError("external process execution is forbidden in this fixture inspection: " + event)


def inspect():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "inspection repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "inspection branch/event")
    controller = os.environ["GITHUB_SHA"]
    base = "/repos/" + REPO
    commit = api(base + "/git/commits/" + controller)
    require([row["sha"] for row in commit["parents"]] == [INSPECTION_PARENT], "inspection parent changed")
    comparison = api(base + "/compare/" + SOURCE + "..." + controller)
    require(comparison["total_commits"] == 2 and comparison["status"] == "ahead", "inspection commit count")
    require({row["filename"]: row["status"] for row in comparison["files"]}
            == {name: "added" for name in NEW_FILES}, "only the two diagnostic support files may change")
    run = api(base + "/actions/runs/" + str(RUN))
    artifact = api(base + "/actions/artifacts/" + str(ARTIFACT))
    producer = api(base + "/actions/jobs/" + str(PRODUCER_JOB))
    replay = api(base + "/actions/jobs/" + str(REPLAY_JOB))
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE, "original run binding")
    require(run["head_branch"] == "P7_Final_Candidate" and run["event"] == "push"
            and run["path"] == ".github/workflows/final-native-candidate.yml", "original workflow binding")
    require(run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original tree/repository binding")
    for job, job_id, name, conclusion in ((producer, PRODUCER_JOB, PRODUCER_NAME, "success"),
            (replay, REPLAY_JOB, "replay_functional", "failure")):
        require(job["id"] == job_id and job["run_id"] == RUN and job["run_attempt"] == 1
                and job["head_sha"] == SOURCE and job["name"] == name, "original job binding")
        require(job["status"] == "completed" and job["conclusion"] == conclusion, "original job result differs")
    require(artifact["id"] == ARTIFACT and artifact["name"] == ARTIFACT_NAME
            and artifact["size_in_bytes"] == ZIP_BYTES and artifact["digest"] == "sha256:" + ZIP_SHA
            and artifact["expired"] is False, "artifact metadata binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
            "head_repository_id": 1445577784, "head_branch": "P7_Final_Candidate", "head_sha": SOURCE},
            "artifact original source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base + "/actions/artifacts/"
            + str(ARTIFACT) + "/zip", "archive API route changed")
    require(producer["started_at"] <= artifact["created_at"] <= producer["completed_at"],
            "artifact outside completed producer lifetime")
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
         "producer_job": producer, "replay_job": replay, "artifact": artifact, "source_tree": tree})
    save("source-identities.json", sources)
    emit("api_binding", original_run=RUN, attempt=1, original_head=SOURCE, original_tree=SOURCE_TREE,
         producer_job=PRODUCER_JOB, producer_result=producer["conclusion"], replay_job=REPLAY_JOB,
         replay_result=replay["conclusion"], artifact=artifact, inspection_head=controller,
         verified_source_files=len(sources),
         inspector_sources={name: digest((ROOT / name).read_bytes()) for name in NEW_FILES})
    zipped = download()
    with zipfile.ZipFile(OUT / "original-artifact.zip") as archive:
        inventory = inspect_zip(archive)
        raw_report = read_member(archive, inventory, "report.json", cap=REPORT_LIMIT)
        with (OUT / "original-report.json").open("xb") as output:
            output.write(raw_report)
        report = parse(raw_report)
        source_identity = parse(read_member(archive, inventory, "source-identity.json"))
        require(source_identity == sources, "original report source manifest differs from the exact 871 Git blobs")
        require(report["status"] == "PASS_FUNCTIONAL_MATRIX" and report["release_ready"] is False
                and report["smoke_only"] is False and report["arch"] == "x64"
                and report["commit"] == SOURCE and report["failures"] == [], "retained functional report binding")
        require(isinstance(report["cases"], dict) and len(report["cases"]) == CASE_COUNT, "exact full 49-case report")
        candidate = inventory["product/JPEGsnoop.exe"]
        require(report["executables"]["candidate"] == {key: candidate[key] for key in ("bytes", "sha256")},
                "candidate retained PE identity")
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
                    and all(row["status"] == "PASS" for row in state["runs"].values()), "retained three actual products")
        # Fail closed if an original generator unexpectedly attempts any external
        # process. This does not monkeypatch any original project function.
        sys.addaudithook(no_external_execution)
        import PIL
        from PIL import features
        import P7ThreeWayProduct as original
        require(PIL.__version__ == "11.3.0", "exact Pillow version")
        require(Path(original.__file__).resolve() == ROOT / "tests/P7ThreeWayProduct.py"
                and original.ROOT.resolve() == ROOT, "exact original fixture module")
        require(report["reference_contract"] == {"version": original.contracts.CONTRACT_VERSION,
                "provenance": original.contracts.PROVENANCE}, "unchanged historical reference contract")
        for role in ("1.8.6.6", "1.8.6.8"):
            require(report["executables"][role] == original.REFERENCES["x64"][role], "published reference identity")
        uname = os.uname()  # Direct syscall; platform.platform() may spawn uname -p.
        runtime = {"python": sys.version, "platform": sys.platform, "machine": uname.machine,
                   "kernel": {"sysname": uname.sysname, "release": uname.release, "version": uname.version},
                   "pillow": PIL.__version__,
                   "pillow_features": {name: features.version(name) for name in features.get_supported()},
                   "environment": {key: os.environ.get(key) for key in
                        ("ImageOS", "ImageVersion", "RUNNER_OS", "RUNNER_ARCH")}}
        save("generator-runtime.json", runtime)
        mismatches, cases_summary, regenerated_cases = [], [], {}
        first_manifest_failure = None
        first_replay_equivalence_failure = None
        saved_generated, saved_generated_bytes, byte_cache = {}, 0, {}
        (OUT / "regenerated-mismatch-blobs").mkdir()
        with tempfile.TemporaryDirectory(prefix="single-generation-", dir=OUT) as temp:
            # The only fixture generation call in this inspector.
            cases = original.fixtures(Path(temp), False)
            require(len(cases) == CASE_COUNT and len({case["label"] for case in cases}) == CASE_COUNT
                    and set(report["cases"]) == {case["label"] for case in cases}, "original 49-case fixture labels")
            for index, expected in enumerate(cases):
                label = expected["label"]
                state = report["cases"][label]
                current = original.manifest(expected["source"])
                verify_manifest(current)
                descriptor = json.loads(json.dumps({key: value for key, value in expected.items() if key != "source"}))
                regenerated_cases[label] = {"inputs": current, "fields": descriptor}
                manifest_equal = state["inputs"] == current
                differing_fields = []
                for key, value in descriptor.items():
                    require(key in state, "retained required fixture field absent")
                    differing_fields.extend(field_differences(state[key], value, (key,)))
                case_mismatches = []
                if not manifest_equal and first_manifest_failure is None:
                    first_manifest_failure = {"index": index, "label": label, "original_assertion_line": 443}
                if first_replay_equivalence_failure is None and (not manifest_equal or differing_fields):
                    first_replay_equivalence_failure = {"index": index, "label": label,
                        "original_assertion_line": 443 if not manifest_equal else 445}
                for name in sorted(set(state["inputs"]) | set(current)):
                    retained, regenerated = state["inputs"].get(name), current.get(name)
                    if retained == regenerated:
                        continue
                    path = expected["source"] / name
                    pair = ((retained or {}).get("sha256"), (regenerated or {}).get("sha256"))
                    if pair not in byte_cache:
                        byte_cache[pair] = first_bytes(archive, retained, path, regenerated)
                    row = {"case": label, "name": name, "retained": retained, "regenerated": regenerated,
                           "first_difference": byte_cache[pair]}
                    case_mismatches.append(row)
                    mismatches.append(row)
                    if regenerated is not None and regenerated["sha256"] not in saved_generated:
                        target = OUT / "regenerated-mismatch-blobs" / regenerated["sha256"]
                        saved_generated_bytes += regenerated["bytes"]
                        require(saved_generated_bytes <= EXPANDED_LIMIT, "regenerated evidence expanded-byte cap")
                        shutil.copyfile(path, target)
                        require(file_info(target) == regenerated, "regenerated evidence copy differs")
                        saved_generated[regenerated["sha256"]] = regenerated
                cases_summary.append({"index": index, "label": label, "kind": expected["kind"],
                    "retained_inputs": len(state["inputs"]), "regenerated_inputs": len(current),
                    "input_manifests_equal": manifest_equal, "differing_inputs": len(case_mismatches),
                    "retained_manifest_canonical_json": digest(canonical(state["inputs"])),
                    "regenerated_manifest_canonical_json": digest(canonical(current)),
                    "fixture_fields_equal": not differing_fields, "differing_fields": differing_fields})
        imported = {}
        for name, module in list(sys.modules.items()):
            filename = getattr(module, "__file__", None)
            if not filename:
                continue
            path = Path(filename).resolve()
            if path.is_relative_to(ROOT) and path != Path(__file__).resolve():
                relative = path.relative_to(ROOT).as_posix()
                require(relative in sources and file_info(path) == sources[relative],
                        "imported project source is not the pinned original: " + relative)
                imported[name] = {"path": relative, **sources[relative]}
        require(imported and "P7ThreeWayProduct" in imported, "actual project generator imports are recorded")
        require(all(file_info(ROOT / name) == identity for name, identity in sources.items()),
                "fixture generation changed original source")
        save("regenerated-cases.json", regenerated_cases)
        save("project-imports.json", imported)
        png_comparison = video_png_evidence(archive, inventory, report, regenerated_cases)
        result = {"status": "DIAGNOSTIC_ONLY_FIXTURE_COMPARISON_COMPLETE", "release_ready": False,
            "original_result_unchanged": True, "original_producer_conclusion": producer["conclusion"],
            "original_replay_conclusion": replay["conclusion"], "product_executions": 0,
            "compiler_executions": 0, "external_process_executions": 0, "run_suite_calls": 0,
            "qualification_replay_calls": 0, "fixture_generation_calls": 1,
            "project_module_imports": len(imported), "original_run": RUN, "original_attempt": 1,
            "original_source": SOURCE, "original_tree": SOURCE_TREE, "inspection_head": controller,
            "producer_job": PRODUCER_JOB, "replay_job": REPLAY_JOB, "artifact_id": ARTIFACT,
            "zip": zipped, "entries": len(inventory),
            "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
            "all_member_crc_and_sha256_verified": True, "all_content_addressed_blobs_verified": blob_count,
            "source_files_verified_before_and_after_generation": len(sources),
            "original_report": digest(raw_report), "retained_candidate": report["executables"]["candidate"],
            "regenerated_cases": file_info(OUT / "regenerated-cases.json"),
            "project_imports": file_info(OUT / "project-imports.json"), "runtime": runtime,
            "cases": cases_summary, "input_mismatches": mismatches,
            "first_replay_manifest_failure": first_manifest_failure,
            "first_replay_equivalence_failure": first_replay_equivalence_failure,
            "regenerated_mismatch_blob_count": len(saved_generated),
            "regenerated_mismatch_blob_bytes": saved_generated_bytes,
            "elapsed_seconds": time.monotonic() - START,
            "video_png_evidence": png_comparison,
            "scope": "Exact retained Windows inputs versus one Linux generation; no correction or qualification"}
        require(len(canonical(result)) <= 900 * 1024, "complete mismatch result must fit the fixed readable output budget")
        save("inspection.json", result)
        emit("inspection_result", report_file="_functional_fixture_inspection/inspection.json", result=result)


def timeout(signum, frame):
    raise TimeoutError("fixed 480-second fixture inspection deadline")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=False)
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(480)
    try:
        inspect()
    except Exception:
        failure = {"status": "FAIL_FIXTURE_INSPECTION", "release_ready": False,
                   "original_failure_not_reclassified": True, "error": traceback.format_exc()}
        save("inspection-failure.json", failure)
        print(json.dumps(failure, ensure_ascii=True), flush=True)
        raise
    finally:
        signal.alarm(0)
