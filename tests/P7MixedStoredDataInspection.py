#!/usr/bin/env python3
"""Inspect the actual PNG/zlib bytes in one pinned failed x64 ownership artifact.

Read-only evidence inspection; no project imports, product or compiler execution.
The unchanged native timing verdicts are retained. Reading stored DEFLATE bytes
does not measure decoder cost or establish the cause of a timing difference.
"""
import binascii
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import signal
import stat
import struct
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

REPO = "matedwq/JPEGSnoop"
SOURCE = "b262158942cc151bc7e8a87a53e591ad3aed1811"
SOURCE_TREE = "412f4761f8f2aa67419d77a26700bdc374461a67"
CONTROLLER_PARENT = "5ec4f08d304a359827fb317a4694b1d211b562dc"
RUN = 49866208742
JOB = 153663980518
JOB_NAME = "native_ownership / native (windows-2025-vs2026, x64, x64, amd64)"
ARTIFACT = 17032928303
ARTIFACT_NAME = "native-application-ownership-x64"
ZIP_BYTES = 70905604
ZIP_SHA = "d2aae5928b518c2b9bc19ac48ff80276d315a9038d0fc68ed342f06d687306f4"
BRANCH = "P7_Mixed_Stored_Data_Inspection"
NEW_FILES = (".github/workflows/mixed-stored-data-inspection.yml", "tests/P7MixedStoredDataInspection.py")
ZIP_LIMIT, EXPANDED_LIMIT, ENTRY_LIMIT = 1024**3, 2 * 1024**3, 20000
API_LIMIT, RAW_PRINT_LIMIT = 4 * 1024**2, 1024**2
PNG_BYTES = 23188
PNG_SHA = "4e6547170eb0fd3e65082cafed1e0ec5d6855653bb2bba5346a8a04b1b20189e"
PROFILES = ("png", "webp", "tiff_graph_complete", "bmp", "gif", "psd_complete", "psb_complete",
            "psd_partial", "tiff_graph_partial")
CODEC_SOURCES = {
    "source/native_codecs/Validation.cpp": "f97295eae6dbcf1b38a023e7ee1dc62756399a986a2732ec456843fb6b1a5cc1",
    "source/native_codecs/upstream/png.cpp": "9a4427ff5b68c5bfaa385ae29d52638b6bd477e374c2db611e14271c21c7acba",
    "source/native_codecs/PROVENANCE.json": "d8aa91b6284caa0dbb30dcba311fdccf4c967b405cf4fc27677f6fc475e15989",
}
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_mixed_data_inspection"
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



def png_structure(payload):
    require(digest(payload) == {"bytes": PNG_BYTES, "sha256": PNG_SHA}, "actual timing PNG identity")
    require(payload[:8] == b"\x89PNG\r\n\x1a\n", "PNG signature")
    chunks, compressed = [], bytearray()
    offset, ihdr, ended = 8, None, False
    while offset < len(payload):
        require(len(chunks) < 64 and offset + 12 <= len(payload), "PNG chunk bounds/count")
        length = int.from_bytes(payload[offset:offset + 4], "big")
        kind = payload[offset + 4:offset + 8]
        stop = offset + 8 + length
        require(stop + 4 <= len(payload) and all(65 <= c <= 90 or 97 <= c <= 122 for c in kind),
                "PNG chunk length/type")
        data = payload[offset + 8:stop]
        saved_crc = int.from_bytes(payload[stop:stop + 4], "big")
        actual_crc = binascii.crc32(kind + data) & 0xffffffff
        require(saved_crc == actual_crc, "PNG chunk CRC")
        row = {"offset": offset, "type": kind.decode("ascii"), "data_offset": offset + 8,
               "length": length, "crc32": f"{actual_crc:08x}", "data": digest(data)}
        if kind == b"IHDR":
            require(ihdr is None and not chunks and length == 13, "PNG IHDR")
            values = struct.unpack(">IIBBBBB", data)
            ihdr = dict(zip(("width", "height", "bit_depth", "color_type", "compression", "filter", "interlace"), values))
        elif kind == b"IDAT":
            require(ihdr is not None and not ended, "PNG IDAT ordering")
            row["concatenated_offset"] = len(compressed)
            compressed.extend(data)
        elif kind == b"IEND":
            require(length == 0 and stop + 4 == len(payload), "PNG IEND/trailing bytes")
            ended = True
        chunks.append(row)
        offset = stop + 4
    require(ihdr is not None and ended and compressed and chunks[-1]["type"] == "IEND", "incomplete PNG")
    require(ihdr["compression"] == ihdr["filter"] == ihdr["interlace"] == 0, "unsupported PNG scanline layout")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    require(ihdr["color_type"] in channels and ihdr["bit_depth"] in (1, 2, 4, 8, 16), "PNG sample layout")
    require(0 < ihdr["width"] <= 4096 and 0 < ihdr["height"] <= 4096, "PNG dimensions cap")
    scanline = 1 + (ihdr["width"] * channels[ihdr["color_type"]] * ihdr["bit_depth"] + 7) // 8
    expected_decoded = scanline * ihdr["height"]
    require(expected_decoded <= 1024**2 and len(compressed) >= 6, "zlib bounds")
    encoded = bytes(compressed)
    cmf, flags = encoded[0], encoded[1]
    require(cmf & 15 == 8 and cmf >> 4 <= 7 and ((cmf << 8) | flags) % 31 == 0, "zlib header")
    require(not (flags & 0x20), "zlib preset dictionary not part of this fixture")
    decoder = zlib.decompressobj()
    decoded = decoder.decompress(encoded, expected_decoded + 1)
    require(len(decoded) == expected_decoded and decoder.eof and not decoder.unused_data
            and not decoder.unconsumed_tail, "bounded stdlib zlib output/end")
    adler = zlib.adler32(decoded) & 0xffffffff
    require(adler == int.from_bytes(encoded[-4:], "big"), "zlib Adler-32")
    deflate = encoded[2:-4]
    bit = 0
    def bits(count):
        nonlocal bit
        require(0 <= count <= 16 and bit + count <= len(deflate) * 8, "DEFLATE bit bounds")
        value = 0
        for index in range(count):
            value |= ((deflate[bit // 8] >> (bit % 8)) & 1) << index
            bit += 1
        return value
    blocks, stored, complete = [], bytearray(), False
    for index in range(1024):
        start = bit
        final, kind = bits(1), bits(2)
        row = {"index": index, "header_bit_offset": start, "BFINAL": final, "BTYPE": kind}
        blocks.append(row)
        if kind != 0:
            require(kind in (1, 2), "reserved DEFLATE BTYPE")
            row["scope"] = "non-stored header observed; no custom Huffman parser or later-block claim"
            break
        padding_count = (-bit) % 8
        padding = bits(padding_count)
        length, inverse = bits(16), bits(16)
        require(length ^ inverse == 0xffff, "stored LEN/NLEN mismatch")
        begin = bit // 8
        require(bit % 8 == 0 and begin + length <= len(deflate), "stored payload bounds")
        data = deflate[begin:begin + length]
        stored.extend(data)
        row.update(padding_bits=padding_count, padding_value=padding, LEN=length, NLEN=inverse,
                   payload_deflate_offset=begin, payload_idat_offset=begin + 2, payload=digest(data))
        bit += length * 8
        if final:
            require(bit == len(deflate) * 8, "trailing bytes after final stored block")
            complete = True
            break
    else:
        raise AssertionError("DEFLATE block-count cap")
    if complete:
        require(bytes(stored) == decoded, "stored bytes differ from independent stdlib decode")
    return {"PNG": digest(payload), "IHDR": ihdr, "chunks": chunks, "IDAT": digest(encoded),
            "zlib_header": {"CMF": cmf, "FLG": flags, "window_bits": (cmf >> 4) + 8,
                            "FDICT": bool(flags & 0x20), "FLEVEL": flags >> 6, "first_bytes_hex": encoded[:16].hex()},
            "DEFLATE": digest(deflate), "blocks": blocks, "all_blocks_stored_and_fully_parsed": complete,
            "stored_bytes": len(stored), "independent_stdlib_decoded": digest(decoded),
            "Adler32": f"{adler:08x}", "decoded_scanline_bytes": expected_decoded,
            "scope": "encoded bytes and container structure only; no measured decoder cost or timing attribution"}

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
        def document(name, cap=8 * 1024**2):
            raw = read_member(archive, inventory, name, cap)
            return raw, parse(raw)
        before_raw, before = document("qualification/before.json")
        after_raw, after = document("qualification/after.json")
        context = {"repository": REPO, "source_sha": SOURCE, "run_id": str(RUN), "run_attempt": "1"}
        require(before["schema"] == 1 and before["status"] == "BOUND_BEFORE_BUILD"
                and before["lane"] == after["lane"] == "x64", "ownership source receipt kind")
        require(before["context"] == after["context"] == context and before["sources"] == after["sources"],
                "before/after source binding")
        require(after["before"] == digest(before_raw) and before["time_ns"] < after["time_ns"], "receipt ordering/identity")
        sources = before["sources"]
        require(len(sources) == 867, "original source count")
        for name, expected in sources.items():
            safe_name(name)
            path = ROOT / name
            require(name not in NEW_FILES and path.is_file() and not path.is_symlink()
                    and path.resolve().is_relative_to(ROOT), "source path binding")
            require(digest(path.read_bytes()) == expected, "original source bytes differ: " + name)
        ownership_raw, ownership = document("evidence/report.json")
        product_raw, product = document("evidence/product-validation/report.json")
        mixed_raw, mixed = document("mixed-codec-timing.json")
        jpeg_raw, jpeg = document("timing-control.json")
        receipt_raw, receipt = document("qualification/mixed-primary-execution.json")
        for name, raw in (("evidence/report.json", ownership_raw), ("evidence/product-validation/report.json", product_raw),
                          ("mixed-codec-timing.json", mixed_raw), ("timing-control.json", jpeg_raw),
                          ("qualification/mixed-primary-execution.json", receipt_raw)):
            require(after["files"][name] == digest(raw), "sealed native report identity: " + name)
        require(ownership["status"] == product["status"] == "PASS", "retained semantic fixture qualification")
        require(ownership["native_windows"]["product_native_validation"] == product, "embedded product fixture identity")
        require(mixed["architecture"] == "x64" and mixed["ownership_report_sha256"] == digest(ownership_raw)["sha256"],
                "mixed primary ownership report binding")
        require(receipt["schema"] == 1 and receipt["status"] == "PRIMARY_TIMING_COLLECTED_ONLY"
                and receipt["context"] == context and receipt["lane"] == "x64"
                and receipt["report"] == digest(mixed_raw) and receipt["primary_status"] == mixed["status"],
                "actual primary execution receipt")
        binaries = {"reference": ("evidence/reference/LegacyForensic.exe",
                    ownership["native_windows"]["reference"]["exe"]["sha256"]),
                    "candidate": ("build/NativeApplicationBatchCli.exe",
                    ownership["native_windows"]["binary"]["sha256"])}
        for role, (name, expected) in binaries.items():
            require(mixed["harnesses"][role] == inventory[name]["sha256"] == expected, "actual mixed binary identity")
        current = ownership["qualified_codec_identity"]["foundation"]["source_changes"]
        require(set(current) == set(CODEC_SOURCES), "exact current codec revision set")
        for name, sha in CODEC_SOURCES.items():
            require(sources[name]["sha256"] == current[name]["candidate_sha256"] == sha
                    and current[name]["status"] == "CURRENT_SOURCE_TESTS_REQUIRED", "current codec source identity")
        fixture = mixed["fixture"]
        require(fixture["profiles"] == list(PROFILES) and fixture["count"] == 24
                and fixture["expected_files"] == 216, "fixed mixed fixture declaration")
        generated, streams, payloads, wrappers = bytearray(b"MIXED-INPUT-BEGIN\0"), [], {}, {}
        for profile in PROFILES:
            name = "evidence/product-validation/" + profile + "/inputs/" + profile + ".bin"
            wrapper = read_member(archive, inventory, name)
            require(product["cases"][profile]["status"] == "PASS", "payload source case")
            require(product["cases"][profile]["inputs"] == {profile + ".bin": digest(wrapper)}, "payload wrapper manifest")
            require(len(wrapper) >= 9 and (len(wrapper) - 9) % 2 == 0, "two-payload wrapper size")
            size = (len(wrapper) - 9) // 2
            payload = wrapper[6:6 + size]
            require(wrapper == b"PREFIX" + payload + b"GAP" + payload, "literal two-copy wrapper")
            payloads[profile] = payload
            wrappers[profile] = {"member": name, "wrapper": digest(wrapper), "payload": digest(payload)}
            streams.append({"profile": profile, "format": profile.split("_")[0].upper(),
                            "offset": len(generated), **digest(payload)})
            generated.extend(payload)
            generated.extend(b"\0MIXED-INPUT-SEPARATOR\0")
        names = {f"mixed{index:04}.bin" for index in range(24)}
        require(set(fixture["inputs"]) == set(fixture["streams"]) == names, "actual mixed input names")
        require(all(fixture["streams"][name] == streams and fixture["inputs"][name] == digest(generated)
                    for name in names), "mixed input bytes/stream offsets differ from actual retained fixture")
        require(fixture["input_bytes"] == len(generated) * 24 and receipt["inputs"] == fixture["inputs"], "mixed total bytes")
        emit("actual_first_mixed_stream", prefix_hex=b"MIXED-INPUT-BEGIN\0".hex(),
             prefix_bytes=len(b"MIXED-INPUT-BEGIN\0"), stream=streams[0])
        require(streams[0] == {"profile": "png", "format": "PNG", "offset": 18,
                "bytes": PNG_BYTES, "sha256": PNG_SHA}, "known timing PNG provenance")
        structure = png_structure(payloads["png"])
        require(len(mixed_raw) <= RAW_PRINT_LIMIT, "primary raw report log cap")
        raw_log("mixed-codec-timing.json", mixed_raw)
        summary = {name: {key: value for key, value in case.items()
                          if key not in ("blocks", "warmup", "files", "public_log_bytes", "semantic_summary")}
                   for name, case in mixed["cases"].items()}
        original = {"job_conclusion": job["conclusion"], "ownership_lane_status": after["status"],
                    "ownership_lane_errors": after["errors"], "mixed_status": mixed["status"],
                    "mixed_primary_actual_exit_code": receipt["actual_exit_code"],
                    "jpeg_timing_status": jpeg["status"], "mixed_cases": summary}
        emit("original_native_results_unchanged", reports={
            "mixed-codec-timing.json": digest(mixed_raw), "timing-control.json": digest(jpeg_raw),
            "qualification/after.json": digest(after_raw), "qualification/mixed-primary-execution.json": digest(receipt_raw)},
            original=original)
        emit("actual_mixed_png_provenance", wrappers=wrappers, mixed_input=digest(generated),
             mixed_names=sorted(names), PNG_stream=streams[0], current_codec_sources=current)
        emit("actual_png_stored_data", structure=structure)
        require(mixed["status"] == "REVIEW" and mixed["cases"]["mixed-repair1-w1"]["slowdown_gate_pass"] is False,
                "known primary slowdown must remain failed")
        require(receipt["actual_exit_code"] == 1 and after["status"] == "BLOCKED", "failed lane classification changed")
        result = {"status": "INSPECTION_COMPLETE_TIMING_FAILURE_PRESERVED", "release_ready": False,
            "product_executions": 0, "project_test_imports": 0, "compiler_executions": 0, "replay_executions": 0,
            "original_run": RUN, "original_attempt": 1, "original_source": SOURCE,
            "inspection_head": controller, "artifact_id": ARTIFACT, "zip": zipped,
            "entries": len(inventory), "expanded_bytes": sum(row["bytes"] for row in inventory.values()),
            "all_member_crc_and_sha256_verified": True, "extracted_members": 0,
            "inventory": digest((OUT / "zip-inventory.json").read_bytes()), "verified_source_files": len(sources),
            "source_receipts": {"before": digest(before_raw), "after": digest(after_raw)},
            "wrappers": wrappers, "mixed_input_reconstructed_from_retained_bytes": digest(generated),
            "all_24_fixture_inputs_exact": True, "PNG": structure, "original_results": original,
            "elapsed_seconds": time.monotonic() - START}
        save("inspection.json", result)
        emit("inspection_result", report_file="_mixed_data_inspection/inspection.json", result=result)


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
