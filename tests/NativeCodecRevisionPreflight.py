"""Exercise exact current-codec admission guards without editing any source bytes.

This is a scoped policy check. Fresh native component execution is still required.
"""
from __future__ import annotations

import argparse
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
        ('unknown-current-manifest', revision.PROVENANCE),
        ('changed-PNG-snapshot', revision.ORIGINAL),
        ('changed-PNG-patch', revision.PATCH),
        ('changed-historical-portability-patch', 'source/native_codecs/patches/arm64-portability.patch'),
        ('changed-P51-driver', 'tests/P51NativeCodecs.py'),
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
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'negative_controls': len(rows), 'report': str(out)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args().out.resolve())
