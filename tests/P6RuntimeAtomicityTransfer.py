#!/usr/bin/env python3
"""Transfer one pinned, failed diagnostic artifact without executing its contents.

Adapted from the previously reviewed P7UiEvidenceExtraction.py (6010641/f39ff012).
The original ZIP is verified in full, then split into exactly three fixed parts.
The small metadata copy and console summary never alter the source verdict.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import traceback
import zipfile

REPOSITORY = 'matedwq/JPEGSnoop'
RUN = 49856046416
ATTEMPT = 1
HEAD = '027e0677388064e0edee75cc1795eb67a12eef44'
TREE = '2d815b60ff845ab774a7ec00962f2ad873ee2454'
BRANCH = 'P6_Runtime_Atomicity_Diagnostic'
TRANSFER_BRANCH = 'P6_Runtime_Atomicity_Evidence_Transfer'
ARTIFACT = dict(id=17026669404, name='p6-runtime-atomicity-diagnostic-x64',
    size=735654044, sha256='12afa49b5e01d677651f0c42f2253484ab673f3a24a40923824b8d7d3663ecd5',
    job=153627919882)
CHUNK_BYTES = 256 * 1024 * 1024
PART_BYTES = (268435456, 268435456, 198783132)
SUFFIXES = frozenset({'.json', '.jsonl', '.log', '.txt', '.utf8'})
MAX_METADATA_BYTES = 128 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]
NEW_PATHS = ('tests/P6RuntimeAtomicityTransfer.py', '.github/workflows/p6-runtime-atomicity-transfer.yml')


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')


def identity(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return dict(size=path.stat().st_size, sha256=digest.hexdigest())


def source_identity():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
    require(os.environ['GITHUB_REPOSITORY'] == REPOSITORY, 'transfer repository')
    require(os.environ['GITHUB_REF'] == 'refs/heads/' + TRANSFER_BRANCH, 'transfer branch')
    require(os.environ['GITHUB_RUN_ATTEMPT'] == '1', 'fixed transfer attempt')
    require(git('rev-parse', 'HEAD') == os.environ['GITHUB_SHA'], 'transfer source HEAD')
    require(git('rev-parse', 'HEAD^') == HEAD, 'transfer source parent')
    require(not git('status', '--porcelain', '--untracked-files=no'), 'changed transfer source')
    require(sorted(git('diff', '--name-status', HEAD, 'HEAD').splitlines()) == sorted('A\t' + p for p in NEW_PATHS),
            'transfer support-only scope')
    return dict(commit=git('rev-parse', 'HEAD'), tree=git('rev-parse', 'HEAD^{tree}'), parent=HEAD,
        run_id=int(os.environ['GITHUB_RUN_ID']), attempt=1, repository=REPOSITORY,
        files={p: identity(ROOT / p) for p in NEW_PATHS})


def verify_api(cache, meta):
    data = {name: json.loads((cache / (name + '.json')).read_bytes()) for name in ('artifact', 'run', 'job')}
    artifact, run, job = (data[name] for name in ('artifact', 'run', 'job'))
    require(artifact['id'] == ARTIFACT['id'] and artifact['name'] == ARTIFACT['name'], 'artifact id/name')
    require(artifact['size_in_bytes'] == ARTIFACT['size'], 'artifact API size')
    require(artifact['digest'] == 'sha256:' + ARTIFACT['sha256'], 'artifact API digest')
    require(artifact['expired'] is False, 'expired artifact')
    require(artifact['workflow_run']['id'] == RUN and artifact['workflow_run']['head_sha'] == HEAD and
            artifact['workflow_run']['head_branch'] == BRANCH, 'artifact source run/head/branch')
    require(run['id'] == RUN and run['head_sha'] == HEAD and run['head_branch'] == BRANCH, 'source run identity')
    require(run['run_attempt'] == ATTEMPT and run['run_number'] == 1, 'source attempt/number')
    require(run['repository']['full_name'] == REPOSITORY and run['head_commit']['tree_id'] == TREE, 'source repository/tree')
    require(run['status'] == 'completed' and run['conclusion'] == 'failure', 'retain failed source run')
    require(job['id'] == ARTIFACT['job'] and job['run_id'] == RUN and job['head_sha'] == HEAD and
            job['run_attempt'] == ATTEMPT, 'source job identity')
    require(job['status'] == 'completed' and job['conclusion'] == 'failure', 'retain failed source job')
    destination = meta / 'source-api'; destination.mkdir(exist_ok=True)
    files = {}
    for name in ('artifact.json', 'run.json', 'job.json', 'job.log'):
        require((cache / name).is_file(), ('missing API evidence', name))
        if (destination / name).exists():
            require(identity(cache / name) == identity(destination / name), ('API evidence changed', name))
        else:
            shutil.copyfile(cache / name, destination / name)
        files['source-api/' + name] = identity(destination / name)
    return dict(repository=REPOSITORY, run=RUN, attempt=ATTEMPT, head=HEAD, tree=TREE,
                branch=BRANCH, artifact=ARTIFACT, api_files=files)


def entry_path(info):
    name = info.filename; path = PurePosixPath(name)
    require(name and not path.is_absolute() and '\\' not in name and ':' not in name, ('nonrelative ZIP path', name))
    require(all(part not in ('', '.', '..') for part in name.rstrip('/').split('/')), ('unsafe ZIP path', name))
    require(not stat.S_ISLNK(info.external_attr >> 16), ('ZIP symlink', name))
    require(not info.flag_bits & 1, ('encrypted ZIP entry', name))
    return path


def metadata_selected(info, path):
    # Complete suffix selection, independent of status/role/results.
    # Large dumpbin text remains byte-complete in the authoritative ZIP/chunks.
    return not info.is_dir() and path.suffix.lower() in SUFFIXES and path.name != 'dumpbin-disassembly.txt'


def console_error(text):
    # Raw errors are copied unchanged in metadata. Never print URL-shaped strings
    # or token-shaped strings from an arbitrary retained exception to the CI log.
    text = re.sub(r'https?://[^\s<>"\']+', '<URL retained in metadata>', text, flags=re.I)
    return re.sub(r'\b(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+)\b', '<token-shaped text omitted>', text)


def split_verified_archive(archive, out, report):
    require(sum(PART_BYTES) == ARTIFACT['size'] and len(PART_BYTES) == 3 and max(PART_BYTES) <= CHUNK_BYTES,
            'fixed three-part plan')
    whole = hashlib.sha256(); parts = []; offset = 0
    with archive.open('rb') as source:
        for index, size in enumerate(PART_BYTES):
            name = f'source.part-{index:03d}'
            destination = out / 'parts' / f'part-{index:03d}'; destination.mkdir(parents=True, exist_ok=False)
            target = destination / name; digest = hashlib.sha256(); remaining = size
            with target.open('xb') as output:
                while remaining:
                    raw = source.read(min(1024 * 1024, remaining))
                    require(raw, ('premature source ZIP EOF', index, remaining))
                    output.write(raw); digest.update(raw); whole.update(raw); remaining -= len(raw)
            require(target.stat().st_size == size, ('part size', index))
            parts.append(dict(index=index, offset=offset, bytes=size, sha256=digest.hexdigest(), member=name,
                artifact_name=f'p6-runtime-atomicity-transfer-part-{index}', path=target.relative_to(out).as_posix()))
            offset += size
        require(source.read(1) == b'', 'source ZIP gained bytes')
    require(whole.hexdigest() == ARTIFACT['sha256'] and offset == ARTIFACT['size'], 'split concatenation identity')
    ledger = dict(schema=1, status='VERIFIED_BYTE_TRANSFER_NOT_QUALIFICATION', source=ARTIFACT,
        source_run=RUN, source_attempt=ATTEMPT, source_head=HEAD, source_tree=TREE,
        part_count=3, max_part_bytes=CHUNK_BYTES, parts=parts,
        concatenated=dict(bytes=offset, sha256=whole.hexdigest()), product_executed=False, profile_adoption=False)
    save(out / 'meta/parts-ledger.json', ledger)
    report['parts_ledger'] = identity(out / 'meta/parts-ledger.json')
    report['parts'] = parts


def transfer(cache, out, report):
    archive = cache / 'source.zip'; meta = out / 'meta'
    require(archive.stat().st_size == ARTIFACT['size'], 'downloaded ZIP size')
    actual = identity(archive)
    require(actual == {'size': ARTIFACT['size'], 'sha256': ARTIFACT['sha256']}, 'downloaded ZIP digest')
    report['downloaded_zip'] = actual; report['zip_identity_verified_before_read'] = True
    inventory = []; selected = []; seen = set(); counts = Counter(); total = 0
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            path = entry_path(item); key = str(path)
            require(key not in seen, ('duplicate ZIP entry', key)); seen.add(key)
            take = metadata_selected(item, path)
            if take: total += item.file_size
            counts['<directory>' if item.is_dir() else path.suffix.lower() or '<none>'] += 1
            inventory.append(dict(path=item.filename, size=item.file_size, compressed_size=item.compress_size,
                crc32=f'{item.CRC:08x}', directory=item.is_dir(), selected_metadata=take))
        save(meta / 'archive-inventory.json', inventory)
        report['archive_inventory'] = identity(meta / 'archive-inventory.json')
        report['member_count'] = len(inventory)
        report['uncompressed_bytes'] = sum(row['size'] for row in inventory)
        report['suffix_counts'] = dict(sorted(counts.items()))
        require(source.testzip() is None, 'complete ZIP CRC check failed')
        report['all_member_crc_verified'] = True
        # Only after authoritative SHA and every CRC have passed may source
        # report status/errors appear in the log. Verdict is never normalized.
        original = json.loads(source.read('report.json'))
        require(original['status'] == 'DIAGNOSTIC_ERROR' and original['acceptance'] == 'UNRESOLVED' and
                original['release_ready'] is False and original['profile_adoption'] is False, 'source report verdict')
        # A transfer must not hide evidence if the diagnostic itself failed its
        # source-binding check. The authoritative ZIP/API identity is mandatory;
        # the report's own fields are retained as observations, not repaired.
        binding = original.get('source_binding', {})
        observed_identity = {key: binding.get(key) for key in ('commit', 'tree', 'run_id', 'attempt')}
        report['source_report_identity'] = observed_identity
        report['source_report_identity_matches_pin'] = observed_identity == dict(commit=HEAD, tree=TREE, run_id=RUN, attempt=ATTEMPT)
        report['source_report'] = dict(status=original['status'], errors=original['errors'],
            role_count=len(original['roles']), roles=original['roles'])
        print(json.dumps(dict(source_run=RUN, artifact=ARTIFACT, source_status=original['status'],
            source_errors=[console_error(value) for value in original['errors']],
            role_count=len(original['roles']), role_status_counts=dict(Counter(row['status'] for row in original['roles'])),
            report_identity=observed_identity, all_member_crc_verified=True), ensure_ascii=True), flush=True)
        require(total <= MAX_METADATA_BYTES, ('metadata budget exceeded; nothing truncated', total))
        destination = meta / 'original-metadata'; destination.mkdir(exist_ok=False)
        for item, entry in zip(source.infolist(), inventory, strict=True):
            if not entry['selected_metadata']: continue
            target = destination.joinpath(*PurePosixPath(item.filename).parts); target.parent.mkdir(parents=True, exist_ok=True)
            with source.open(item) as incoming, target.open('xb') as output:
                shutil.copyfileobj(incoming, output, 1024 * 1024)
            actual = identity(target); require(actual['size'] == item.file_size, ('extracted size', item.filename))
            selected.append(dict(archive_member=item.filename, path=target.relative_to(meta).as_posix(), **actual))
    save(meta / 'selected-files.json', selected)
    report['selected_files'] = identity(meta / 'selected-files.json')
    report['selected_file_count'] = len(selected); report['selected_bytes'] = total
    split_verified_archive(archive, out, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--verify-api-only', action='store_true')
    args = parser.parse_args(); meta = args.out / 'meta'; meta.mkdir(parents=True, exist_ok=True)
    report = dict(schema=1, status='TRANSFER_FAILED', scope='Existing byte transfer and metadata only',
        product_executed=False, build_executed=False, replay_executed=False, profile_adoption=False,
        release_ready=False, source=dict(repository=REPOSITORY, run=RUN, attempt=ATTEMPT,
            head=HEAD, tree=TREE, artifact=ARTIFACT), extractor=identity(Path(__file__)),
        selection_rule=dict(suffixes=sorted(SUFFIXES), excluded_basename='dumpbin-disassembly.txt',
            no_status_or_role_filter=True, full_zip_retained_as_three_parts=True))
    try:
        report['transfer_source'] = source_identity()
        report['verified_source'] = verify_api(args.cache, meta)
        if args.verify_api_only:
            report['status'] = 'API_IDENTITY_VERIFIED'
        else:
            transfer(args.cache, args.out, report)
            report['status'] = 'VERIFIED_BYTE_TRANSFER_NOT_QUALIFICATION'
    except BaseException:
        report['error'] = traceback.format_exc()
        raise
    finally:
        save(meta / ('api-check.json' if args.verify_api_only else 'transfer.json'), report)
    print(json.dumps({key: report[key] for key in ('status', 'product_executed', 'build_executed', 'replay_executed')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
