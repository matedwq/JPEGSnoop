"""Retain cold Shell evidence, then require exact A/A and A/B warm controls.

Reversed fresh-host orders in run 49716701369 established that the first Shell
icon raster differs independently of which unchanged application opens it.
This module explicitly prepares that shared OS state. It retains the complete
cold observation, requires exact final three observations, and never masks,
normalizes, drops or tolerates pixels in the subsequent cohort comparison.
"""
from __future__ import annotations

import json
from pathlib import Path

ORDER = ('native', 'legacy', 'legacy', 'native')
SCHEMA = 'jpeg-snoop-p41-shell-cache-control-v1'
SCOPE = ('Cold Shell capture retained; original A/A and original/native complete '
         'warm observations must be byte-exact before the main cohort.')


def replay(cohort, folder: Path, environment, case_name):
    from PIL import Image
    case = next(row for row in cohort.CASES if row['name'] == case_name)
    observations, records = [], []
    for sequence, mode in enumerate(ORDER):
        directory = folder / f'{sequence}-{mode}'
        observed = json.loads((directory / 'observation.json').read_text(encoding='utf-8'))
        cohort.validate_observation(observed, case, environment)
        assert observed['result'] == json.loads((directory / 'host-result.json').read_text(encoding='utf-8'))
        assert not (directory / 'host.stdout').read_bytes() and not (directory / 'host.stderr').read_bytes()
        capture = 0
        for name, metadata in observed['snapshots'].items():
            x1, y1, x2, y2 = metadata['rect']
            width, height = x2-x1, y2-y1
            raw = (directory / (name+'.rgb')).read_bytes()
            assert 80 <= width <= 2048 and 60 <= height <= 2048 and len(raw) == width*height*3
            assert metadata['raw'] == cohort.info(directory / (name+'.rgb'))
            assert metadata['stable_samples'] == cohort.first.CAPTURE_SAMPLES
            trace = json.loads((directory / (name+'.samples.json')).read_text(encoding='utf-8'))
            state = {key: value for key, value in metadata.items() if key not in ('raw','stable_samples')}
            assert trace['metadata_before_idle'] == state
            assert trace['idle_seconds'] == cohort.first.CAPTURE_IDLE_SECONDS
            assert trace['interval_seconds'] == cohort.first.CAPTURE_INTERVAL_SECONDS
            assert len(trace['samples']) == cohort.first.CAPTURE_SAMPLES
            for index, extension in enumerate(('.sample-0.rgb','.repeat.rgb','.rgb')):
                sample = trace['samples'][index]
                assert sample['index'] == index and sample['file'] == name+extension
                assert sample['metadata_before'] == sample['metadata_after'] == state
                assert sample['raw'] == metadata['raw'] == cohort.info(directory / sample['file'])
                assert (directory / sample['file']).read_bytes() == raw
                assert sample['gdi_completion'] == cohort.first.GDI_COMPLETION
                cohort.first.verify_capture_record(directory, sample, capture, width, height, raw)
                capture += 1
            with Image.open(directory / (name+'.png')) as image:
                image.load()
                assert image.mode == 'RGB' and image.size == (width,height) and image.tobytes() == raw
        assert {p.name for p in directory.glob('p41-ui-*.bin')} == {f'p41-ui-{i:06d}.bin' for i in range(capture)}
        observations.append(observed)
        records.append({'sequence': sequence, 'mode': mode,
                        'observation': cohort.info(directory / 'observation.json'),
                        'captures': len(observed['snapshots'])})
    # Full original A/A followed by full native B. This includes all pixel
    # hashes and controls, models, selection, font, focus and callback results.
    assert observations[1] == observations[2] == observations[3], 'Shell warm control is not exact'
    for name in cohort.snapshot_names(case):
        for extension in ('.sample-0.rgb','.repeat.rgb','.rgb','.samples.json','.png'):
            values = [(folder/f'{i}-{ORDER[i]}'/(name+extension)).read_bytes() for i in (1,2,3)]
            assert values[0] == values[1] == values[2], ('Shell warm raw control differs',name,extension)
    for name in cohort.snapshot_names(case):
        cold = observations[0]['snapshots'][name]
        warm = observations[1]['snapshots'][name]
        assert {k:v for k,v in cold.items() if k!='raw'} == {k:v for k,v in warm.items() if k!='raw'}
    assert observations[0]['result'] == observations[1]['result']
    return {'schema': SCHEMA, 'scope': SCOPE, 'diagnostic_run': 49716701369,
            'order': list(ORDER), 'case': case_name, 'records': records,
            'warm_comparison': 'EXACT',
            'cold_pixel_differences': [name for name in cohort.snapshot_names(case)
                if observations[0]['snapshots'][name]['raw'] != observations[1]['snapshots'][name]['raw']]}


def prepare(cohort, executables, product: Path, folder: Path, environment, case_name):
    assert not folder.exists()
    folder.mkdir()
    case = next(row for row in cohort.CASES if row['name'] == case_name)
    database = Path(environment['selected_directory']) / 'JPEGsnoop_db.dat'
    for sequence, mode in enumerate(ORDER):
        assert not Path(environment['default_directory']).exists()
        assert cohort.registry_snapshot() == environment['registry_before']
        directory = folder / f'{sequence}-{mode}'
        observed = cohort.run_case(executables[mode], product, directory, case, environment)
        assert not Path(environment['default_directory']).exists()
        assert cohort.registry_snapshot() == environment['registry_before']
        assert cohort.info(database) == environment['database']
        observed['side_effects'] = {'default_directory_created': False,
                                  'registry_unchanged': True, 'fixture_unchanged': True}
        cohort.save(directory / 'observation.json', observed)
    result = replay(cohort, folder, environment, case_name)
    cohort.save(folder / 'control.json', result)
    return result
