#!/usr/bin/env python3
"""Retain ordinary-product evidence with one target check per distinct payload.

Every actual output file is hashed on every invocation.  Only the subsequent
checks of duplicate content-addressed targets are coalesced.  The source tree
must be quiescent, as it is after the observed product has exited.  This module
does not alter the historical observer or its retention helper and makes no
product qualification or physical disk-I/O claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

import P7ProductBatch as batch


def _payload_sources(files):
    """One representative name per digest, preserving the original full map."""
    payloads = {}
    for name, identity in files.items():
        if (set(identity) != {'bytes', 'sha256'} or type(identity['bytes']) is not int
                or identity['bytes'] < 0 or not isinstance(identity['sha256'], str)
                or not re.fullmatch(r'[0-9a-f]{64}', identity['sha256'])):
            raise ValueError(('invalid output identity', name, identity))
        digest = identity['sha256']
        previous = payloads.get(digest)
        if previous is not None and previous[1] != identity:
            raise ValueError(('conflicting sizes for one payload digest', digest))
        if previous is None:
            payloads[digest] = (name, identity)
    return payloads


def retain_unique_with_costs(folder, blobs):
    """Return (complete output-name map, logical counters) after actual checks.

The counters describe file bytes passed to hashing/copy operations.  They do
not measure physical storage traffic, cache misses or elapsed time.  No cache
or remembered verification result survives this invocation.
    """
    folder, blobs = Path(folder), Path(blobs)
    if folder.is_symlink():
        raise ValueError(('source directory is a symbolic link', str(folder)))
    if not folder.exists():
        raise FileNotFoundError(str(folder))
    if not folder.is_dir():
        raise NotADirectoryError(str(folder))
    if blobs.is_symlink():
        raise ValueError(('blob directory is a symbolic link', str(blobs)))
    source_root, blob_root = folder.resolve(), blobs.resolve()
    if source_root.is_relative_to(blob_root) or blob_root.is_relative_to(source_root):
        raise ValueError('source and retained-blob directories must be separate')
    blobs.mkdir(parents=True, exist_ok=True)

    # The historical manifest routine hashes each actual file and retains all
    # relative names, including different names with identical bytes.
    files = batch.manifest(folder)
    payloads = _payload_sources(files)
    costs = {
        'scope': 'LOGICAL_RETENTION_FILE_OPERATIONS',
        'physical_io_measured': False,
        'verification_cache_scope': 'current_invocation_only',
        'source_files': len(files),
        'source_hash_bytes': sum(value['bytes'] for value in files.values()),
        'distinct_payloads': len(payloads),
        'target_hash_files': 0,
        'target_hash_bytes': 0,
        'copied_payloads': 0,
        'copy_read_bytes': 0,
        'copy_write_bytes': 0,
    }
    for digest, (name, expected) in payloads.items():
        target = blobs / digest
        if target.is_symlink():
            raise ValueError(('retained payload is a symbolic link', digest))
        if target.exists() and not target.is_file():
            raise IsADirectoryError(str(target))
        if not target.exists():
            shutil.copyfile(folder / name, target)
            costs['copied_payloads'] += 1
            costs['copy_read_bytes'] += expected['bytes']
            costs['copy_write_bytes'] += expected['bytes']
        actual = batch.info(target)
        costs['target_hash_files'] += 1
        costs['target_hash_bytes'] += actual['bytes']
        if actual != expected:
            # Existing evidence is never repaired or overwritten silently.
            raise ValueError(('retained payload identity mismatch', digest, expected, actual))
    return files, costs


def retain_unique(folder, blobs):
    """Match batch.retain's full output-name map for valid source directories."""
    return retain_unique_with_costs(folder, blobs)[0]


def preflight():
    """Portable evidence semantics and error guards; no product is executed."""
    checks, rejections = [], []

    def identity(raw):
        return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}

    def reject(name, operation, exception):
        try:
            operation()
        except exception:
            rejections.append(name)
        else:
            raise AssertionError(('invalid retention accepted', name))

    with tempfile.TemporaryDirectory(prefix='jpegsnoop-retention-') as temporary:
        root = Path(temporary)
        source, legacy, unique = (root / name for name in ('source', 'legacy', 'unique'))
        source.mkdir()
        first = bytes(range(256)) * 4
        second = b'range-prefix\0' + first[127:897] + b'\0range-suffix'
        contents = {'one.bin': first, 'nested/one-copy.bin': first,
                    'range.bin': second, 'nested/range-copy.bin': second, 'empty.bin': b''}
        for name, raw in contents.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        expected = {name: identity(raw) for name, raw in contents.items()}
        old = batch.retain(source, legacy)
        current, costs = retain_unique_with_costs(source, unique)
        assert old == current == expected
        payloads = {identity(raw)['sha256']: raw for raw in contents.values()}
        for store in (legacy, unique):
            assert {path.name: path.read_bytes() for path in store.iterdir()} == payloads
        assert costs['source_files'] == 5 and costs['distinct_payloads'] == 3
        assert costs['source_hash_bytes'] == sum(len(raw) for raw in contents.values())
        assert costs['target_hash_files'] == costs['copied_payloads'] == 3
        assert costs['target_hash_bytes'] == sum(len(raw) for raw in payloads.values())
        assert costs['copy_read_bytes'] == costs['copy_write_bytes'] == costs['target_hash_bytes']
        checks.append('legacy-map-and-exact-blob-parity-with-nested-duplicates-and-empty-file')
        again, repeated = retain_unique_with_costs(source, unique)
        assert again == expected and repeated['copied_payloads'] == 0
        assert repeated['copy_read_bytes'] == repeated['copy_write_bytes'] == 0
        assert repeated['target_hash_files'] == 3 and repeated['target_hash_bytes'] == costs['target_hash_bytes']
        checks.append('existing-payloads-rechecked-each-invocation-without-recopy')

        # A same-length mutation after a successful call detects any accidental
        # cross-invocation verification cache, not merely a changed file size.
        target = unique / identity(first)['sha256']
        corrupt = bytes([first[0] ^ 1]) + first[1:]
        target.write_bytes(corrupt)
        reject('cross-invocation-same-size-blob-corruption',
               lambda: retain_unique(source, unique), ValueError)
        assert target.read_bytes() == corrupt
        target.write_bytes(first)
        assert retain_unique(source, unique) == expected

        bad_store = root / 'preexisting-corrupt'
        bad_store.mkdir()
        bad_target = bad_store / identity(first)['sha256']
        bad_target.write_bytes(b'truncated')
        reject('preexisting-corrupt-blob', lambda: retain_unique(source, bad_store), ValueError)
        assert bad_target.read_bytes() == b'truncated'

        # The next invocation must read changed source ranges and new names.
        # The unchanged duplicate still identifies the original payload.
        changed = bytearray(first)
        changed[101:109] = b'CHANGED!'
        (source / 'one.bin').write_bytes(changed)
        added = b'new-output\0' + second
        (source / 'added.bin').write_bytes(added)
        contents.update({'one.bin': bytes(changed), 'added.bin': added})
        updated = {name: identity(raw) for name, raw in contents.items()}
        current, changed_costs = retain_unique_with_costs(source, unique)
        assert current == batch.retain(source, legacy) == updated
        assert current['one.bin'] != expected['one.bin']
        assert current['nested/one-copy.bin'] == expected['one.bin']
        assert changed_costs['source_files'] == 6 and changed_costs['distinct_payloads'] == 5
        assert changed_costs['copied_payloads'] == 2 and changed_costs['target_hash_files'] == 5
        assert batch.manifest(legacy) == batch.manifest(unique)
        checks.append('new-source-file-and-same-size-range-change-rehashed')
        (source / 'nested/one-copy.bin').unlink()
        assert retain_unique(source, unique) == batch.retain(source, legacy) == {
            name: value for name, value in updated.items() if name != 'nested/one-copy.bin'}
        checks.append('removed-source-name-not-reused-from-previous-invocation')

        empty = root / 'empty-source'
        empty.mkdir()
        empty_map, empty_costs = retain_unique_with_costs(empty, root / 'empty-store')
        assert empty_map == batch.retain(empty, root / 'legacy-empty') == {}
        assert all(empty_costs[key] == 0 for key in (
            'source_files', 'source_hash_bytes', 'distinct_payloads', 'target_hash_files',
            'target_hash_bytes', 'copied_payloads', 'copy_read_bytes', 'copy_write_bytes'))
        checks.append('empty-existing-source-directory')

        missing_store = root / 'missing-store'
        reject('missing-source-directory', lambda: retain_unique(root / 'absent', missing_store),
               FileNotFoundError)
        assert not missing_store.exists()
        reject('source-is-file', lambda: retain_unique(source / 'one.bin', missing_store),
               NotADirectoryError)
        store_file = root / 'store-file'
        store_file.write_bytes(b'not a directory')
        reject('blob-store-is-file', lambda: retain_unique(source, store_file), FileExistsError)
        assert store_file.read_bytes() == b'not a directory'
        reject('overlapping-output-and-blob-trees', lambda: retain_unique(source, source / 'blobs'), ValueError)
        invalid_target = root / 'invalid-target'
        invalid_target.mkdir()
        (invalid_target / identity(added)['sha256']).mkdir()
        reject('payload-target-is-directory', lambda: retain_unique(source, invalid_target),
               IsADirectoryError)
        reject('conflicting-size-for-one-digest', lambda: _payload_sources({
            'first': {'bytes': 1, 'sha256': '0' * 64},
            'second': {'bytes': 2, 'sha256': '0' * 64}}), ValueError)
    return {
        'status': 'PASS_DIAGNOSTIC_RETENTION_PREFLIGHT',
        'scope': 'PORTABLE_RETENTION_SEMANTICS_ONLY',
        'checks': checks, 'expected_rejections': rejections,
        'product_observations': 0, 'product_qualification_claimed': False,
        'physical_io_measured': False, 'release_ready': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'retain'))
    parser.add_argument('--source', type=Path)
    parser.add_argument('--blobs', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.action == 'preflight':
        result = preflight()
    else:
        assert args.source and args.blobs
        files, costs = retain_unique_with_costs(args.source, args.blobs)
        result = {'status': 'PASS_RAW_OUTPUT_RETENTION', 'files': files, 'costs': costs,
                  'product_qualification_claimed': False, 'release_ready': False}
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
