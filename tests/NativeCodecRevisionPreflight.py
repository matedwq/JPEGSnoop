"""Exercise exact current-codec admission guards without editing any source bytes.

This is a scoped policy check. Fresh native component execution is still required.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
from unittest.mock import patch

import NativeCodecRevision as revision
import P51NativeCodecs as p51
import P52TiffPages as p52
import P53NativePsd as p53

ROOT = Path(__file__).resolve().parents[1]

# Independent inventory for both the producer and fresh artifact replay.
# A duplicate must never substitute for a missing negative with the same count.
REQUIRED_NEGATIVES = (
    'P51-historical-default', 'P52-historical-default', 'P53-historical-default',
    'unknown-BMP-expansion', 'unknown-BMP-masks', 'unknown-BMP-RLE', 'unknown-BMP-OS2',
    'unknown-GIF-decoder', 'unknown-GIF-interface', 'changed-GIF-snapshot', 'changed-GIF-patch',
    'changed-GIF-header-snapshot', 'changed-GIF-header-patch', 'unknown-validation-adapter',
    'unknown-PNG', 'unknown-PNG-interface', 'changed-PNG-header-snapshot', 'changed-PNG-header-patch',
    'unauthorized-APNG', 'unknown-APNG-interface', 'unknown-APNG-playback', 'unknown-APNG-canvas',
    'changed-APNG-snapshot', 'changed-APNG-patch', 'changed-APNG-header-snapshot', 'changed-APNG-header-patch',
    'unknown-JPEG-decoder', 'unknown-JPEG-interface', 'unknown-JPEG-adapter', 'unknown-JPEG-general-adapter', 'unknown-JPEG-CMYK-adapter', 'unknown-JPEG-progressive-adapter',
    'changed-JPEG-snapshot', 'changed-JPEG-patch', 'changed-JPEG-header-snapshot', 'changed-JPEG-header-patch',
    'unknown-current-manifest', 'changed-PNG-snapshot', 'changed-PNG-patch',
    'changed-historical-portability-patch', 'changed-P51-driver', 'changed-P51-cmake', 'changed-P51-evidence-driver',
    'changed-historical-baseline', 'missing-baseline-path', 'current-report-without-opt-in',
    'missing-revision', 'stale-source-commit', 'wrong-current-record', 'false-frozen-change',
    'obsolete-adapter-record',
    'unknown-WebP-adapter',
    'unknown-WebP-AVX2',
    'unknown-WebP-NEON',
    'unknown-WebP-errors',
    'changed-WebP-errors-snapshot',
    'changed-WebP-errors-patch',
    'unknown-WebP-container',
    'changed-WebP-container-snapshot',
    'changed-WebP-container-patch',
    'unknown-WebP-lossless',
    'changed-WebP-lossless-snapshot',
    'changed-WebP-lossless-patch',
    'unknown-WebP-vp8_header',
    'changed-WebP-vp8_header-snapshot',
    'changed-WebP-vp8_header-patch',
    'unknown-WebP-vp8_color',
    'changed-WebP-vp8_color-snapshot',
    'changed-WebP-vp8_color-patch',
    'unknown-WebP-vp8',
    'changed-WebP-vp8-snapshot',
    'changed-WebP-vp8-patch',
)


def verify_guards(report, current):
    assert report['status'] == 'PASS_CURRENT_CODEC_ADMISSION_GUARDS'
    assert report['source_revision'] == current['source_revision']
    assert report['current_codec_revision'] == current
    assert report['preflight_sha256'] == current['policy_sources']['tests/NativeCodecRevisionPreflight.py']
    assert report['source_files_unchanged'] is True and report['historical_default_P51_provenance'] == 'PASS'
    assert report['positive_component_provenance_checks'] == 3
    rows = report['negative_controls']
    expected = Counter(REQUIRED_NEGATIVES)
    assert len(expected) == len(REQUIRED_NEGATIVES) == 72
    actual = Counter(row['case'] for row in rows)
    assert actual == expected, ('missing or excess admission controls', expected - actual, actual - expected)
    assert all(row['result'] == 'REJECTED' for row in rows)


def check_guard_replay(report, current):
    verify_guards(report, current)
    for mutation in ('missing', 'duplicate', 'unknown', 'accepted', 'stale'):
        altered = copy.deepcopy(report)
        rows = altered['negative_controls']
        if mutation == 'missing':
            rows.pop()
        elif mutation == 'duplicate':
            rows[-1] = rows[0]
        elif mutation == 'unknown':
            rows[0]['case'] = 'unrecognized'
        elif mutation == 'accepted':
            rows[0]['result'] = 'ACCEPTED'
        else:
            altered['preflight_sha256'] = '0' * 64
        try:
            verify_guards(altered, current)
        except AssertionError:
            continue
        raise AssertionError(('altered admission evidence accepted', mutation))


def run(out):
    assert not out.exists(), 'fresh guard report required'
    rows = []
    out.parent.mkdir(parents=True, exist_ok=True)
    current = revision.current(ROOT)
    baseline = revision._baseline(ROOT)
    source_paths = set(baseline['files']) | set(current['support_files']) | set(current['policy_sources'])
    before = {name: revision.sha(ROOT / name) for name in sorted(source_paths)}

    def rejected(name, function):
        try:
            function()
        except AssertionError as error:
            rows.append({'case': name, 'result': 'REJECTED', 'error': repr(error)})
        else:
            raise AssertionError(('unexpected admission', name))

    assert len(p51.verify_provenance(True)['files']) == 88
    p52.sources(True)
    p53.sources(True)
    # Exercise the same default P51 verifier against literal historical sources.
    historical_archive = subprocess.check_output(['git', 'archive', revision.PIN, '--',
        'source/native_codecs', 'tests/P51Upstream'], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix='codec-historical-', dir=out.parent) as temporary:
        historical = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(historical_archive)) as archive:
            for member in archive:
                path = Path(member.name)
                assert not path.is_absolute() and '..' not in path.parts
                if member.isdir():
                    continue
                assert member.isfile()
                target = historical / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
        with patch.object(p51, 'ROOT', historical), patch.object(p51, 'CODECS', historical / 'source/native_codecs'):
            assert len(p51.verify_provenance()['files']) == 88
    for name, function in (('P51-historical-default', p51.verify_provenance),
                           ('P52-historical-default', p52.sources), ('P53-historical-default', p53.sources)):
        rejected(name, function)

    # Force one changed read at the real filesystem boundary; never change a file.
    original_read = Path.read_bytes
    for name, relative in (
        ('unknown-BMP-expansion', revision.INDEXED_BMP),
        ('unknown-BMP-masks', revision.BITFIELD_BMP),
        ('unknown-BMP-RLE', revision.RLE_BMP),
        ('unknown-BMP-OS2', revision.OS2_BMP),
        ('unknown-GIF-decoder', revision.GIF),
        ('unknown-GIF-interface', revision.GIF_HEADER),
        ('changed-GIF-snapshot', revision.LOCAL_PATCHES[revision.GIF][0]),
        ('changed-GIF-patch', revision.LOCAL_PATCHES[revision.GIF][1]),
        ('changed-GIF-header-snapshot', revision.LOCAL_PATCHES[revision.GIF_HEADER][0]),
        ('changed-GIF-header-patch', revision.LOCAL_PATCHES[revision.GIF_HEADER][1]),
        ('unknown-validation-adapter', 'source/native_codecs/Validation.cpp'),
        ('unknown-PNG', revision.PNG),
        ('unknown-PNG-interface', revision.PNG_HEADER),
        ('changed-PNG-header-snapshot', revision.LOCAL_PATCHES[revision.PNG_HEADER][0]),
        ('changed-PNG-header-patch', revision.LOCAL_PATCHES[revision.PNG_HEADER][1]),
        ('unauthorized-APNG', 'source/native_codecs/upstream/apng.cpp'),
        ('unknown-APNG-interface', revision.APNG_HEADER),
        ('unknown-APNG-playback', revision.APNG_PLAYBACK),
        ('unknown-APNG-canvas', 'source/native_codecs/upstream/apng_canvas.cpp'),
        ('changed-APNG-snapshot', revision.LOCAL_PATCHES[revision.APNG][0]),
        ('changed-APNG-patch', revision.LOCAL_PATCHES[revision.APNG][1]),
        ('changed-APNG-header-snapshot', revision.LOCAL_PATCHES[revision.APNG_HEADER][0]),
        ('changed-APNG-header-patch', revision.LOCAL_PATCHES[revision.APNG_HEADER][1]),
        ('unknown-WebP-adapter', revision.WEBP),
        ('unknown-WebP-AVX2', revision.WEBP_AVX2),
        ('unknown-WebP-NEON', revision.WEBP_NEON),
        ('unknown-WebP-errors', revision.WEBP_ERRORS),
        ('changed-WebP-errors-snapshot', revision.LOCAL_PATCHES[revision.WEBP_ERRORS][0]),
        ('changed-WebP-errors-patch', revision.LOCAL_PATCHES[revision.WEBP_ERRORS][1]),
        ('unknown-WebP-container', revision.WEBP_CONTAINER),
        ('changed-WebP-container-snapshot', revision.LOCAL_PATCHES[revision.WEBP_CONTAINER][0]),
        ('changed-WebP-container-patch', revision.LOCAL_PATCHES[revision.WEBP_CONTAINER][1]),
        ('unknown-WebP-lossless', revision.WEBP_LOSSLESS),
        ('changed-WebP-lossless-snapshot', revision.LOCAL_PATCHES[revision.WEBP_LOSSLESS][0]),
        ('changed-WebP-lossless-patch', revision.LOCAL_PATCHES[revision.WEBP_LOSSLESS][1]),
        ('unknown-WebP-vp8_header', revision.WEBP_VP8_HEADER),
        ('changed-WebP-vp8_header-snapshot', revision.LOCAL_PATCHES[revision.WEBP_VP8_HEADER][0]),
        ('changed-WebP-vp8_header-patch', revision.LOCAL_PATCHES[revision.WEBP_VP8_HEADER][1]),
        ('unknown-WebP-vp8_color', revision.WEBP_VP8_COLOR),
        ('changed-WebP-vp8_color-snapshot', revision.LOCAL_PATCHES[revision.WEBP_VP8_COLOR][0]),
        ('changed-WebP-vp8_color-patch', revision.LOCAL_PATCHES[revision.WEBP_VP8_COLOR][1]),
        ('unknown-WebP-vp8', revision.WEBP_VP8),
        ('changed-WebP-vp8-snapshot', revision.LOCAL_PATCHES[revision.WEBP_VP8][0]),
        ('changed-WebP-vp8-patch', revision.LOCAL_PATCHES[revision.WEBP_VP8][1]),
        ('unknown-JPEG-decoder', revision.JPEG),
        ('unknown-JPEG-interface', revision.JPEG_HEADER),
        ('unknown-JPEG-adapter', revision.BASELINE_JPEG),
        ('unknown-JPEG-general-adapter', revision.GENERAL_JPEG),
        ('unknown-JPEG-CMYK-adapter', revision.CMYK_JPEG),
        ('unknown-JPEG-progressive-adapter', revision.PROGRESSIVE_JPEG),
        ('changed-JPEG-snapshot', revision.LOCAL_PATCHES[revision.JPEG][0]),
        ('changed-JPEG-patch', revision.LOCAL_PATCHES[revision.JPEG][1]),
        ('changed-JPEG-header-snapshot', revision.LOCAL_PATCHES[revision.JPEG_HEADER][0]),
        ('changed-JPEG-header-patch', revision.LOCAL_PATCHES[revision.JPEG_HEADER][1]),
        ('unknown-current-manifest', revision.PROVENANCE),
        ('changed-PNG-snapshot', revision.ORIGINAL),
        ('changed-PNG-patch', revision.PATCH),
        ('changed-historical-portability-patch', 'source/native_codecs/patches/arm64-portability.patch'),
        ('changed-P51-driver', 'tests/P51NativeCodecs.py'),
        ('changed-P51-cmake', 'tests/P51Tests.cmake'),
        ('changed-P51-evidence-driver', 'tests/P51FoundationEvidence.py'),
        ('changed-historical-baseline', 'tests/P52Baseline.json'),
    ):
        target = ROOT / relative

        def altered(path):
            raw = original_read(path)
            return bytes([raw[0] ^ 1]) + raw[1:] if path == target else raw

        with patch.object(Path, 'read_bytes', altered):
            rejected(name, lambda: revision.current(ROOT))

    incomplete = copy.deepcopy(baseline)
    del incomplete['files']['source/native_codecs/upstream/apng.cpp']
    rejected('missing-baseline-path', lambda: revision.admitted(ROOT, incomplete, True))

    report = {'source_revision': current['source_revision'], 'frozen_P51_changed': True,
              'current_codec_revision': current}
    revision.verify_report(ROOT, report, True)
    rejected('current-report-without-opt-in', lambda: revision.verify_report(ROOT, report, False))
    for name, mutate in (
        ('missing-revision', lambda value: value.pop('current_codec_revision')),
        ('stale-source-commit', lambda value: value.update(source_revision='0' * 40)),
        ('wrong-current-record', lambda value: value['current_codec_revision'].update(source_revision='0' * 40)),
        ('false-frozen-change', lambda value: value.update(frozen_P51_changed=False)),
        ('obsolete-adapter-record', lambda value: value.update(current_adapter_revision={})),
    ):
        changed = copy.deepcopy(report)
        mutate(changed)
        rejected(name, lambda: revision.verify_report(ROOT, changed, True))

    assert before == {name: revision.sha(ROOT / name) for name in sorted(source_paths)}
    assert revision.current(ROOT) == current
    result = {'status': 'PASS_CURRENT_CODEC_ADMISSION_GUARDS', 'source_revision': current['source_revision'],
              'current_codec_revision': current, 'positive_component_provenance_checks': 3,
              'historical_default_P51_provenance': 'PASS',
              'preflight_sha256': revision.sha(Path(__file__)),
              'negative_controls': rows, 'source_files_unchanged': True,
              'scope': 'Admission guards only; no codec execution, cross-architecture or product qualification claimed'}
    check_guard_replay(result, current)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'negative_controls': len(rows), 'report': str(out)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args().out.resolve())
