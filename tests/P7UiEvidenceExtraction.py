#!/usr/bin/env python3
"""Extract complete metadata from two fixed failed P7 UI artifacts; run no product."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import traceback
import zipfile


REPOSITORY = "matedwq/JPEGSnoop"
RUN = 49750524877
HEAD = "00829f544efcfe0f548caa05d953dc423b5b84b8"
TREE = "8e9d6128d0cdb7bf89325c71a0551b87af7965fb"
BRANCH = "P7_Final_Candidate"
ARTIFACTS = {
    "x64": {
        "id": 16978803265,
        "name": "final-ui-x64",
        "size": 867933611,
        "sha256": "8cf60b7120496e08e41f8eac39423e5d9e0d93f92a3946dd59f0b2a4d71ff27f",
        "job": 153280055326,
    },
    "ARM64": {
        "id": 16980092964,
        "name": "final-ui-ARM64",
        "size": 614893727,
        "sha256": "5c36740b413b599398ec93f8348f2e59e4639acdfdac8d63b4caee769258e232",
        "job": 153280055327,
    },
}
SUFFIXES = frozenset({".json", ".jsonl", ".log", ".txt", ".utf8"})
MAX_SELECTED_BYTES = 512 * 1024 * 1024


def save(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def require(condition: bool, detail: object) -> None:
    if not condition:
        raise ValueError(detail)


def identity(path: Path) -> dict:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"size": path.stat().st_size, "sha256": digest.hexdigest()}


def verify_api(cache: Path, out: Path, arch: str) -> dict:
    expected = ARTIFACTS[arch]
    data = {name: json.loads((cache / (name + ".json")).read_bytes())
            for name in ("artifact", "run", "job")}
    artifact, run, job = (data[name] for name in ("artifact", "run", "job"))
    require(artifact["id"] == expected["id"] and artifact["name"] == expected["name"], "artifact id/name")
    require(artifact["size_in_bytes"] == expected["size"], "artifact API size")
    require(artifact["digest"] == "sha256:" + expected["sha256"], "artifact API digest")
    require(artifact["expired"] is False, "artifact expired")
    require(artifact["workflow_run"]["id"] == RUN and artifact["workflow_run"]["head_sha"] == HEAD,
            "artifact source run/head")
    require(artifact["workflow_run"]["head_branch"] == BRANCH, "artifact source branch")
    require(run["id"] == RUN and run["head_sha"] == HEAD and run["head_branch"] == BRANCH,
            "source run identity")
    require(run["repository"]["full_name"] == REPOSITORY, "source repository")
    require(run["head_commit"]["tree_id"] == TREE, "source tree")
    require(job["id"] == expected["job"] and job["run_id"] == RUN and job["head_sha"] == HEAD,
            "source job identity")
    require(job["status"] == "completed" and job["conclusion"] == "failure", "retain failed UI job")
    destination = out / "source-api"
    destination.mkdir(exist_ok=True)
    files = []
    for name in ("artifact.json", "run.json", "job.json", "job.log"):
        require((cache / name).is_file(), ("missing API evidence", name))
        shutil.copyfile(cache / name, destination / name)
        files.append({"path": "source-api/" + name, **identity(destination / name)})
    return {"repository": REPOSITORY, "run": RUN, "head": HEAD, "tree": TREE, "branch": BRANCH,
            "arch": arch, "artifact": expected, "api_files": files}


def entry_path(info: zipfile.ZipInfo) -> PurePosixPath:
    name = info.filename
    path = PurePosixPath(name)
    require(name and not path.is_absolute() and "\\" not in name and ":" not in name,
            ("nonrelative archive path", name))
    require(all(part not in ("", ".", "..") for part in name.rstrip("/").split("/")),
            ("unsafe archive path", name))
    require(not stat.S_ISLNK(info.external_attr >> 16), ("archive symlink", name))
    require(not info.flag_bits & 1, ("encrypted archive entry", name))
    return path


def extract(cache: Path, out: Path, arch: str, report: dict) -> None:
    expected = ARTIFACTS[arch]
    archive = cache / "source.zip"
    # Do not parse even the ZIP directory until both the byte count and digest match.
    require(archive.stat().st_size == expected["size"], "downloaded ZIP size")
    actual = identity(archive)
    report["downloaded_zip"] = actual
    require(actual == {"size": expected["size"], "sha256": expected["sha256"]}, "downloaded ZIP digest")
    report["zip_identity_verified_before_read"] = True
    destination = out / "metadata"
    destination.mkdir(exist_ok=False)
    inventory = []
    selected = []
    counts = Counter()
    seen = set()
    total = 0
    with zipfile.ZipFile(archive) as source:
        # First validate all paths and the complete metadata budget; never truncate.
        for info in source.infolist():
            path = entry_path(info)
            key = str(path)
            require(key not in seen, ("duplicate archive path", key))
            seen.add(key)
            suffix = path.suffix.lower()
            take = not info.is_dir() and suffix in SUFFIXES
            if take:
                total += info.file_size
            counts["<directory>" if info.is_dir() else suffix or "<none>"] += 1
            inventory.append({"path": info.filename, "size": info.file_size,
                              "compressed_size": info.compress_size, "crc32": f"{info.CRC:08x}",
                              "directory": info.is_dir(), "selected": take})
        save(out / "archive-inventory.json", inventory)
        report["inventory"] = identity(out / "archive-inventory.json")
        report["entry_suffix_counts"] = dict(sorted(counts.items()))
        report["selected_uncompressed_bytes"] = total
        require(total <= MAX_SELECTED_BYTES, ("metadata budget exceeded; nothing truncated", total))
        for info, entry in zip(source.infolist(), inventory, strict=True):
            if not entry["selected"]:
                continue
            path = destination.joinpath(*PurePosixPath(info.filename).parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            with source.open(info) as stream, path.open("xb") as target:
                shutil.copyfileobj(stream, target, 1024 * 1024)
            actual = identity(path)
            require(actual["size"] == info.file_size, ("extracted byte count", info.filename))
            selected.append({"archive_path": info.filename,
                             "path": str(path.relative_to(out).as_posix()), **actual})
    require(selected, "no metadata entries")
    save(out / "selected-files.json", selected)
    report["selected_file_count"] = len(selected)
    report["selected_files"] = identity(out / "selected-files.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=ARTIFACTS, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify-api-only", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"schema": 1, "status": "FAILED", "arch": args.arch,
              "source": {"repository": REPOSITORY, "run": RUN, "head": HEAD, "tree": TREE,
                         "artifact": ARTIFACTS[args.arch]},
              "extractor": identity(Path(__file__).resolve()),
              "scope": "metadata inspection of retained failed UI artifacts only",
              "product_executed": False, "ui_admission": False,
              "selection_rule": {"all_entries_with_suffix": sorted(SUFFIXES),
                                 "no_result_or_mode_filter": True,
                                 "no_images_or_executables_extracted": True}}
    try:
        report["verified_source"] = verify_api(args.cache, args.out, args.arch)
        if args.verify_api_only:
            report["status"] = "API_IDENTITY_VERIFIED"
        else:
            extract(args.cache, args.out, args.arch, report)
            report["status"] = "EXTRACTED_METADATA_ONLY"
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        save(args.out / ("api-check.json" if args.verify_api_only else "extraction.json"), report)
    print(json.dumps({key: report[key] for key in ("status", "arch", "product_executed", "ui_admission")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
