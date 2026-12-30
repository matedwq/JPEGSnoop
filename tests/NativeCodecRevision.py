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
PNG_HEADER = 'source/native_codecs/upstream/png.hpp'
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
GIF = 'source/native_codecs/upstream/gif.cpp'
GIF_HEADER = 'source/native_codecs/upstream/gif.hpp'
APNG = 'source/native_codecs/upstream/apng.cpp'
APNG_HEADER = 'source/native_codecs/upstream/apng.hpp'
APNG_PLAYBACK = 'source/native_codecs/ApngPlayback.h'
JPEG = 'source/native_codecs/upstream/jpeg.cpp'
JPEG_HEADER = 'source/native_codecs/upstream/jpeg.hpp'
PROGRESSIVE_JPEG = 'source/native_codecs/ProgressiveJpeg.h'
CMYK_JPEG = 'source/native_codecs/CmykJpeg.h'
WEBP_AVX2 = 'source/native_codecs/WebpAvx2.cpp'
WEBP_NEON = 'source/native_codecs/WebpNeon.cpp'
WEBP = 'source/native_codecs/Webp.h'
GENERAL_JPEG = 'source/native_codecs/Jpeg.h'
BASELINE_JPEG = 'source/native_codecs/BaselineJpeg.h'
WEBP_ERRORS = 'source/native_codecs/upstream/webp_container.hpp'
WEBP_CONTAINER = 'source/native_codecs/upstream/webp_container.cpp'
WEBP_LOSSLESS = 'source/native_codecs/upstream/webp_lossless.cpp'
WEBP_VP8_HEADER = 'source/native_codecs/upstream/webp_vp8.hpp'
WEBP_VP8_COLOR = 'source/native_codecs/upstream/webp_vp8_color.cpp'
WEBP_VP8 = 'source/native_codecs/upstream/webp_vp8.cpp'
LOCAL_PATCHES = {
    WEBP_VP8: ('source/native_codecs/patches/originals/webp_vp8.cpp', 'source/native_codecs/patches/webp_vp8.cpp.patch'),
    WEBP_VP8_COLOR: ('source/native_codecs/patches/originals/webp_vp8_color.cpp', 'source/native_codecs/patches/webp_vp8_color.cpp.patch'),
    WEBP_VP8_HEADER: ('source/native_codecs/patches/originals/webp_vp8.hpp', 'source/native_codecs/patches/webp_vp8.hpp.patch'),
    WEBP_LOSSLESS: ('source/native_codecs/patches/originals/webp_lossless.cpp', 'source/native_codecs/patches/webp_lossless.cpp.patch'),
    WEBP_CONTAINER: ('source/native_codecs/patches/originals/webp_container.cpp', 'source/native_codecs/patches/webp_container.cpp.patch'),
    WEBP_ERRORS: ('source/native_codecs/patches/originals/webp_container.hpp', 'source/native_codecs/patches/webp_container.hpp.patch'),
    JPEG: ('source/native_codecs/patches/originals/jpeg.cpp', 'source/native_codecs/patches/jpeg.cpp.patch'),
    JPEG_HEADER: ('source/native_codecs/patches/originals/jpeg.hpp', 'source/native_codecs/patches/jpeg.hpp.patch'),
    APNG: ('source/native_codecs/patches/originals/apng.cpp', 'source/native_codecs/patches/apng.cpp.patch'),
    APNG_HEADER: ('source/native_codecs/patches/originals/apng.hpp', 'source/native_codecs/patches/apng.hpp.patch'),
    PNG_HEADER: ('source/native_codecs/patches/originals/png.hpp', 'source/native_codecs/patches/png.hpp.patch'),
    PNG: (ORIGINAL, PATCH), DEFLATE: (DEFLATE_ORIGINAL, DEFLATE_PATCH),
    GIF: ('source/native_codecs/patches/originals/gif.cpp', 'source/native_codecs/patches/gif.cpp.patch'),
    GIF_HEADER: ('source/native_codecs/patches/originals/gif.hpp', 'source/native_codecs/patches/gif.hpp.patch'),
}
SOURCE_PATHS = {WEBP_VP8, WEBP_VP8_COLOR, WEBP_VP8_HEADER, WEBP_LOSSLESS, WEBP_CONTAINER, WEBP_ERRORS, 'source/native_codecs/Validation.cpp', PNG, PNG_HEADER, DEFLATE, GIF, GIF_HEADER, APNG, APNG_HEADER, JPEG, JPEG_HEADER, PROVENANCE}
DRIVER_REVISIONS = {
    'tests/P51Tests.cmake': {
        'historical_sha256': '4f912b03e7d8f91363ef8e95e177195a456b79b0f15c422934a243d569848821',
        'candidate_sha256': '99e69ac94ce7ee376d3aa4530ba444fd82afef6625d7e6c1da76a21c7db81982',
        'change': 'Rename the additional checked JPEG entry point in the independent scalar object',
    },
    'tests/P51NativeCodecs.py': {
        'historical_sha256': '1fec02b286c5f827d3058d9a84b5c66ba11731a5f256fe4d20e20f7d03dc4063',
        'candidate_sha256': '3f0b4afd5fc61ee564e9c2b55d3b374960a078e8ef82549f5bbb5a4007e64fc5',
        'change': 'Current WebP, JPEG, PNG, APNG, DEFLATE and GIF provenance and reports. Original vectors and scalar flags unchanged. Rename the additional checked JPEG symbol in the scalar copy',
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
    # Replay is shallow. Verify each delta, reconstruct the pinned historical
    # manifest and require its complete byte identity, including row order.
    old = json.loads(current_raw)
    lengths = {WEBP_VP8: (6981, 7038),
               WEBP_VP8_COLOR: (2206, 3460),
               WEBP_VP8_HEADER: (3857, 4341),
               WEBP_LOSSLESS: (14813, 14889),
               WEBP_CONTAINER: (7018, 7507),
               WEBP_ERRORS: (1054, 1362),
               JPEG: (26145, 31595), JPEG_HEADER: (649, 1323),
               APNG: (7608, 8214), APNG_HEADER: (1032, 1463),
               PNG: (7160, 7541), PNG_HEADER: (268, 516),
               DEFLATE: (11899, 12104), GIF: (6506, 7015), GIF_HEADER: (930, 1425)}
    assert set(lengths) == set(LOCAL_PATCHES)
    verified = {}
    for path, (snapshot, patch) in LOCAL_PATCHES.items():
        name = Path(path).name
        rows = [item for item in old['files'] if item['destination'] == path]
        assert len(rows) == 1
        row = rows[0]
        pin = ownership.CODEC_REVISIONS[path]
        assert row['upstream_path'] == 'src/' + name
        assert row['patch'] == patch and row['original_snapshot'] == snapshot
        original, current_bytes = (root / snapshot).read_bytes(), (root / path).read_bytes()
        assert (len(original), len(current_bytes)) == lengths[path]
        assert len(original) == row['upstream_bytes']
        assert digest(original) == row['upstream_sha256'] == pin['historical_sha256']
        assert digest(current_bytes) == row['local_sha256'] == pin['candidate_sha256']
        assert digest(b'blob ' + str(len(original)).encode('ascii') + b'\0' + original) == row['upstream_git_blob_sha256']
        expected = ''.join(difflib.unified_diff(
            original.decode('utf-8').splitlines(True), current_bytes.decode('utf-8').splitlines(True),
            fromfile='a/upstream/' + name, tofile='b/upstream/' + name)).encode('utf-8')
        assert (root / patch).read_bytes() == expected, ('patch does not reproduce source delta', path)
        verified[path] = row
        row.update(local_sha256=pin['historical_sha256'], patch=None)
        del row['original_snapshot']
    old_raw = (json.dumps(old, indent=2) + '\n').encode('utf-8')
    assert digest(old_raw) == ownership.CODEC_REVISIONS[PROVENANCE]['historical_sha256']
    assert old['schema'] == 1 and old['upstream_commit'] == UPSTREAM_PIN
    assert old['upstream_git_object_format'] == 'sha256'
    for path, row in verified.items():
        original_path, patch_path = LOCAL_PATCHES[path]
        row.update(local_sha256=ownership.CODEC_REVISIONS[path]['candidate_sha256'],
                   patch=patch_path, original_snapshot=original_path)
    assert actual == old, 'only exact WebP, JPEG, PNG, APNG, DEFLATE and GIF row transitions allowed'
    assert len(actual['files']) == 88 and len(actual['production_cpp']) == 27 and len(actual['upstream_tests']) == 34
    return {
        'upstream_commit': UPSTREAM_PIN, 'upstream_path': verified[PNG]['upstream_path'],
        'upstream_git_blob_sha256': verified[PNG]['upstream_git_blob_sha256'],
        'historical_manifest_sha256': digest(old_raw),
        'current_manifest_sha256': sha(root / PROVENANCE),
        'historical_png_sha256': verified[PNG]['upstream_sha256'], 'current_png_sha256': verified[PNG]['local_sha256'],
        'historical_deflate_sha256': verified[DEFLATE]['upstream_sha256'],
        'current_deflate_sha256': verified[DEFLATE]['local_sha256'],
        'deflate_upstream_path': verified[DEFLATE]['upstream_path'],
        'deflate_upstream_git_blob_sha256': verified[DEFLATE]['upstream_git_blob_sha256'],
        'png_header': verified[PNG_HEADER], 'gif_sources': [verified[GIF], verified[GIF_HEADER]],
        'historical_portability_patched_files': 2, 'current_local_png_patched_files': 2,
        'current_local_deflate_patched_files': 1, 'current_local_gif_patched_files': 2,
        'apng_sources': [verified[APNG], verified[APNG_HEADER]], 'current_local_apng_patched_files': 2,
        'jpeg_sources': [verified[JPEG], verified[JPEG_HEADER]], 'current_local_jpeg_patched_files': 2,
        'webp_sources': [verified[WEBP_ERRORS], verified[WEBP_CONTAINER], verified[WEBP_LOSSLESS],
                         verified[WEBP_VP8], verified[WEBP_VP8_HEADER], verified[WEBP_VP8_COLOR]],
        'current_local_webp_patched_files': 6, 'patched_upstream_files': 17, 'source_files': 51, 'manifest_rows': 88,
    }


def current(root):
    root = Path(root).resolve()
    assert Path(__file__).resolve() == root / 'tests/NativeCodecRevision.py'
    assert Path(ownership.__file__).resolve() == root / 'tests/NativeApplicationIntegration.py'
    assert set(ownership.CODEC_REVISIONS) == SOURCE_PATHS
    assert set(DRIVER_REVISIONS) == {'tests/P51NativeCodecs.py', 'tests/P51FoundationEvidence.py', 'tests/P51Tests.cmake'}
    baseline = _baseline(root)
    revisions = {**ownership.CODEC_REVISIONS, **DRIVER_REVISIONS}
    assert len(revisions) == 20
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
        ORIGINAL, PATCH, DEFLATE_ORIGINAL, DEFLATE_PATCH, INDEXED_BMP, BITFIELD_BMP, RLE_BMP, OS2_BMP,
        BASELINE_JPEG, PROGRESSIVE_JPEG, CMYK_JPEG, GENERAL_JPEG, *LOCAL_PATCHES[JPEG], *LOCAL_PATCHES[JPEG_HEADER],
        *LOCAL_PATCHES[WEBP_ERRORS],
        *LOCAL_PATCHES[WEBP_CONTAINER],
        *LOCAL_PATCHES[WEBP_LOSSLESS],
        *LOCAL_PATCHES[WEBP_VP8_HEADER],
        *LOCAL_PATCHES[WEBP_VP8_COLOR],
        *LOCAL_PATCHES[WEBP_VP8],
        WEBP, WEBP_AVX2, WEBP_NEON, APNG_PLAYBACK, *LOCAL_PATCHES[APNG], *LOCAL_PATCHES[APNG_HEADER],
        *LOCAL_PATCHES[PNG_HEADER], *LOCAL_PATCHES[GIF], *LOCAL_PATCHES[GIF_HEADER]}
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
        'exact_revision_paths': 20, 'unchanged_baseline_paths': 86,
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
