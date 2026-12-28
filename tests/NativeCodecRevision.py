"""Exact current codec admission; unchanged historical component defaults stay strict.

Admission identifies reviewed bytes that still require fresh component execution.
It never transfers a historical qualification to a revised decoder or driver.
"""
from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path
import subprocess

import NativeApplicationIntegration as ownership

PIN = 'ee002543e5672a1790c9c090aea155ae9cc8d294'
UPSTREAM_PIN = 'a7a1686ba4ae2ded83943b6e7d5843cebe4f386cd328723a7e88f4b6e6199437'
BASELINE_SHA256 = '3eaddb36b0dbc61b4e109d168c75e587b264c1f3555bcdda1e9115ac2e639cb3'
PNG = 'source/native_codecs/upstream/png.cpp'
PROVENANCE = 'source/native_codecs/PROVENANCE.json'
ORIGINAL = 'source/native_codecs/patches/originals/png.cpp'
PATCH = 'source/native_codecs/patches/png-crc-table.patch'
DEFLATE = 'source/native_codecs/upstream/deflate.cpp'
DEFLATE_ORIGINAL = 'source/native_codecs/patches/originals/deflate.cpp'
DEFLATE_PATCH = 'source/native_codecs/patches/deflate-stored-block.patch'
INDEXED_BMP = 'source/native_codecs/IndexedBmp.h'
BITFIELD_BMP = 'source/native_codecs/BitfieldBmp.h'
RLE_BMP = 'source/native_codecs/RleBmp.h'
OS2_BMP = 'source/native_codecs/Os2Bmp.h'
LOCAL_PATCHES = {PNG: (ORIGINAL, PATCH), DEFLATE: (DEFLATE_ORIGINAL, DEFLATE_PATCH)}
SOURCE_PATHS = {'source/native_codecs/Validation.cpp', PNG, DEFLATE, PROVENANCE}
DRIVER_REVISIONS = {
    'tests/P51NativeCodecs.py': {
        'historical_sha256': '1fec02b286c5f827d3058d9a84b5c66ba11731a5f256fe4d20e20f7d03dc4063',
        'candidate_sha256': '0f546eb90f66b20724678160319ad99b7230a441e12cafbbc6c0cac577df204f',
        'change': 'Explicit current PNG/DEFLATE provenance/run/report admission; original vectors and build flags unchanged',
    },
    'tests/P51FoundationEvidence.py': {
        'historical_sha256': 'fa150a33e5753c12454bbdd5b6f46c377af5fc2a876931689217546276bccd0f',
        'candidate_sha256': '0091db98d8a1d45ec419b017cbd2735abff414e4909eaaeb52108de4a484be5c',
        'change': 'Explicit current revision binding in evidence collection and independent replay',
    },
}
HISTORICAL_SUPPORT = {
    'source/native_codecs/patches/arm64-portability.patch':
        'cf631881c54b67ca56cab7bd23a21cd5743a87a056c41582904c12f25bfcf648',
    'source/native_codecs/patches/originals/build_architecture.hpp':
        'd997e5c1876eca4af0a36c30f4927abc4ba4746b8bab3e21b3dfe3cad3962b8b',
    'source/native_codecs/patches/originals/jpeg_idct.cpp':
        '4e2e437126218f1305d12efe81c04c71366959239276b1123c48219eba4a0db4',
}
POLICY_FILES = (
    'tests/NativeApplicationIntegration.py', 'tests/NativeCodecRevision.py',
    'tests/NativeCodecRevisionPreflight.py',
    'tests/P51NativeCodecs.py', 'tests/P51FoundationEvidence.py',
    'tests/P52TiffPages.py', 'tests/P53NativePsd.py',
    'tests/NativeR5ModuleQualification.py', 'tests/P8CleanSource.py',
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(path):
    return digest(Path(path).read_bytes())


def _baseline(root):
    raw = (root / 'tests/P52Baseline.json').read_bytes()
    assert digest(raw) == BASELINE_SHA256
    assert (root / 'tests/P53Baseline.json').read_bytes() == raw
    baseline = json.loads(raw)
    assert baseline['schema'] == 1 and baseline['commit'] == PIN and len(baseline['files']) == 106
    return baseline


def _patched_provenance(root):
    current_raw = (root / PROVENANCE).read_bytes()
    actual = json.loads(current_raw)
    # The independent replay checkout is shallow. Reverse only the declared
    # PNG and DEFLATE row transitions and require the exact historical bytes.
    old = json.loads(current_raw)
    rows = [row for row in old['files'] if row['destination'] == PNG]
    assert len(rows) == 1
    row = rows[0]
    assert row['local_sha256'] == ownership.CODEC_REVISIONS[PNG]['candidate_sha256']
    assert row['patch'] == PATCH and row['original_snapshot'] == ORIGINAL
    row.update(local_sha256=ownership.CODEC_REVISIONS[PNG]['historical_sha256'], patch=None)
    del row['original_snapshot']
    deflate_rows = [item for item in old['files'] if item['destination'] == DEFLATE]
    assert len(deflate_rows) == 1
    deflate_row = deflate_rows[0]
    assert deflate_row['local_sha256'] == ownership.CODEC_REVISIONS[DEFLATE]['candidate_sha256']
    assert deflate_row['patch'] == DEFLATE_PATCH and deflate_row['original_snapshot'] == DEFLATE_ORIGINAL
    deflate_row.update(local_sha256=ownership.CODEC_REVISIONS[DEFLATE]['historical_sha256'], patch=None)
    del deflate_row['original_snapshot']
    old_raw = (json.dumps(old, indent=2) + '\n').encode('utf-8')
    assert digest(old_raw) == ownership.CODEC_REVISIONS[PROVENANCE]['historical_sha256']
    assert old['schema'] == 1 and old['upstream_commit'] == UPSTREAM_PIN
    assert old['upstream_git_object_format'] == 'sha256'
    assert row['patch'] is None and row['upstream_path'] == 'src/png.cpp'
    assert row['upstream_sha256'] == ownership.CODEC_REVISIONS[PNG]['historical_sha256']
    original = (root / ORIGINAL).read_bytes()
    assert len(original) == row['upstream_bytes'] == 7160 and digest(original) == row['upstream_sha256']
    assert digest(b'blob ' + str(len(original)).encode('ascii') + b'\0' + original) == row['upstream_git_blob_sha256']
    row.update(local_sha256=ownership.CODEC_REVISIONS[PNG]['candidate_sha256'],
               patch=PATCH, original_snapshot=ORIGINAL)
    assert deflate_row['patch'] is None and deflate_row['upstream_path'] == 'src/deflate.cpp'
    assert deflate_row['upstream_sha256'] == ownership.CODEC_REVISIONS[DEFLATE]['historical_sha256']
    deflate_original = (root / DEFLATE_ORIGINAL).read_bytes()
    assert len(deflate_original) == deflate_row['upstream_bytes'] == 11899
    assert digest(deflate_original) == deflate_row['upstream_sha256']
    assert digest(b'blob ' + str(len(deflate_original)).encode('ascii') + b'\0' +
                  deflate_original) == deflate_row['upstream_git_blob_sha256']
    deflate_row.update(local_sha256=ownership.CODEC_REVISIONS[DEFLATE]['candidate_sha256'],
                       patch=DEFLATE_PATCH, original_snapshot=DEFLATE_ORIGINAL)
    assert actual == old, 'only the exact PNG/DEFLATE local hash/patch/original_snapshot rows may change'
    assert len(actual['files']) == 88 and len(actual['production_cpp']) == 27 and len(actual['upstream_tests']) == 34
    after = (root / PNG).read_bytes()
    assert len(after) == 7424
    expected_patch = ''.join(difflib.unified_diff(
        original.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True),
        fromfile='a/upstream/png.cpp', tofile='b/upstream/png.cpp')).encode('utf-8')
    assert (root / PATCH).read_bytes() == expected_patch, 'PNG patch does not reproduce the exact source delta'
    deflate_after = (root / DEFLATE).read_bytes()
    assert len(deflate_after) == 12104
    expected_deflate_patch = ''.join(difflib.unified_diff(
        deflate_original.decode('utf-8').splitlines(True), deflate_after.decode('utf-8').splitlines(True),
        fromfile='a/upstream/deflate.cpp', tofile='b/upstream/deflate.cpp')).encode('utf-8')
    assert (root / DEFLATE_PATCH).read_bytes() == expected_deflate_patch, 'DEFLATE patch does not reproduce the exact source delta'
    return {
        'upstream_commit': UPSTREAM_PIN, 'upstream_path': row['upstream_path'],
        'upstream_git_blob_sha256': row['upstream_git_blob_sha256'],
        'historical_manifest_sha256': digest(old_raw),
        'current_manifest_sha256': sha(root / PROVENANCE),
        'historical_png_sha256': digest(original), 'current_png_sha256': digest(after),
        'historical_deflate_sha256': digest(deflate_original), 'current_deflate_sha256': digest(deflate_after),
        'deflate_upstream_path': deflate_row['upstream_path'],
        'deflate_upstream_git_blob_sha256': deflate_row['upstream_git_blob_sha256'],
        'historical_portability_patched_files': 2, 'current_local_png_patched_files': 1,
        'current_local_deflate_patched_files': 1,
        'patched_upstream_files': 4, 'source_files': 51, 'manifest_rows': 88,
    }


def current(root):
    root = Path(root).resolve()
    assert Path(__file__).resolve() == root / 'tests/NativeCodecRevision.py'
    assert Path(ownership.__file__).resolve() == root / 'tests/NativeApplicationIntegration.py'
    assert set(ownership.CODEC_REVISIONS) == SOURCE_PATHS
    assert set(DRIVER_REVISIONS) == {'tests/P51NativeCodecs.py', 'tests/P51FoundationEvidence.py'}
    baseline = _baseline(root)
    revisions = {**ownership.CODEC_REVISIONS, **DRIVER_REVISIONS}
    assert len(revisions) == 6
    observed = {}
    for path, historical in baseline['files'].items():
        assert not Path(path).is_absolute() and '..' not in Path(path).parts
        revision = revisions.get(path)
        expected = historical
        if revision is not None:
            assert historical == revision['historical_sha256'], ('historical revision identity changed', path)
            expected = revision['candidate_sha256']
            assert expected != historical
        observed[path] = sha(root / path)
        assert observed[path] == expected, ('unknown current codec/source-driver revision', path)
    assert set(revisions) <= set(baseline['files'])
    support = {}
    assert set(ownership.CODEC_LOCAL_SUPPORT) == {
        ORIGINAL, PATCH, DEFLATE_ORIGINAL, DEFLATE_PATCH, INDEXED_BMP, BITFIELD_BMP, RLE_BMP, OS2_BMP}
    for path, expected in HISTORICAL_SUPPORT.items():
        raw = (root / path).read_bytes()
        assert digest(raw) == expected
        support[path] = {'bytes': len(raw), 'sha256': expected}
    for path, expected in ownership.CODEC_LOCAL_SUPPORT.items():
        raw = (root / path).read_bytes()
        support[path] = {'bytes': len(raw), 'sha256': digest(raw)}
        assert support[path] == expected, ('current codec support identity changed', path)
    return {
        'schema': 2, 'historical_commit': PIN,
        'source_changes': ownership.CODEC_REVISIONS,
        'qualification_driver_changes': DRIVER_REVISIONS,
        'baseline_sha256': BASELINE_SHA256, 'baseline_paths': 106,
        'exact_revision_paths': 6, 'unchanged_baseline_paths': 100,
        'observed_baseline_manifest_sha256': digest(json.dumps(observed, sort_keys=True).encode('utf-8')),
        'provenance': _patched_provenance(root), 'support_files': support,
        'source_revision': subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
        'policy_sources': {name: sha(root / name) for name in POLICY_FILES},
        'status': 'CURRENT_SOURCE_TESTS_REQUIRED',
        'scope': 'EXPLICIT_CURRENT_CODEC_REVISION_REQUIRING_FRESH_COMPONENT_TESTS',
    }


def admitted(root, baseline, enabled=False):
    assert type(enabled) is bool
    if not enabled:
        return None
    revision = current(root)
    assert baseline == _baseline(Path(root))
    return revision


def expected_digest(path, historical_digest, revision):
    if revision is not None:
        revisions = {**revision['source_changes'], **revision['qualification_driver_changes']}
        if path in revisions:
            row = revisions[path]
            assert historical_digest == row['historical_sha256']
            return row['candidate_sha256']
    return historical_digest


def status(historical_status, enabled=False):
    assert type(enabled) is bool
    return historical_status + ('_CURRENT_CODEC_REVISION' if enabled else '')


def report_fields(root, enabled=False):
    assert type(enabled) is bool
    result = {'frozen_P51_changed': enabled}
    if enabled:
        result['current_codec_revision'] = current(root)
    return result


def verify_report(root, report, enabled=False):
    assert type(enabled) is bool
    assert report.get('frozen_P51_changed', False) is enabled
    assert 'current_adapter_revision' not in report, 'obsolete one-path adapter record is not current codec evidence'
    if enabled:
        revision = current(root)
        assert report.get('current_codec_revision') == revision, 'current codec revision record changed'
        assert report['source_revision'] == revision['source_revision']
    else:
        assert 'current_codec_revision' not in report, 'current codec report requires explicit admission'
