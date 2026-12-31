#!/usr/bin/env python3
"""Three-way functional qualification of actual, unmodified GUI products.

Published references are pinned by byte count and SHA-256. The candidate is
the actual native EXE. Original generators/oracles remain unchanged. No Batch
harness executable is substituted for a published product.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback

from P7ProductBatch import ROOT, PRIVATE_LIMIT, info, manifest, save, load, retain, invoke, desktop_facts, sidecar
import P7HistoricalContracts as contracts
from RC2Layout import rc2_observation

REFERENCES = {
    'x64': {
        '1.8.6.6': {'bytes': 5781504, 'sha256': 'f6469922247f9e7a05e7743e59417bbc68f2bb5319f90ef3cf5702639580ff50'},
        '1.8.6.8': {'bytes': 4941312, 'sha256': '819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f'}},
    'ARM64': {
        '1.8.6.6': {'bytes': 6434816, 'sha256': '6d4d0eb6d7928d7c52fb05a2e95e704eb47cf2989eca93f24046c4f04eaef9b2'},
        '1.8.6.8': {'bytes': 5464576, 'sha256': '11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd'}}}
ROLES = ('1.8.6.6', '1.8.6.8', 'candidate')
DEFAULT_OPTIONS = {'workers': 1, 'repair': False, 'standalone': False, 'formats': '*',
                   'minimum': [2048, 0], 'maximum': [200, 2],
                   'video_minimum': [2048, 0], 'video_maximum': [20, 3]}


def digest(raw): return hashlib.sha256(raw).hexdigest()


def unescape(text):
    return re.sub(r'\\([\\trn])', lambda m: {'\\': '\\', 't': '\t', 'r': '\r', 'n': '\n'}[m[1]], text)


def relative_windows(value, prefix):
    path = PureWindowsPath(unescape(value))
    result = path.relative_to(PureWindowsPath(prefix))
    assert not result.is_absolute() and '..' not in result.parts
    return result.as_posix()


def bytes_for(blobs, entry):
    raw = (blobs / entry['sha256']).read_bytes()
    assert len(raw) == entry['bytes'] and digest(raw) == entry['sha256']
    return raw


def inventory(observation, blobs):
    """Replay exact source spans and all journal aliases from retained bytes.

    Video's physical owner can depend on worker scheduling. The existing
    historical oracle defines equality by complete logical streams, parts and
    alias classes. Raw physical filenames/journal bytes remain in observation.
    Other image and repair filenames remain exact comparison fields.
    """
    from P12HistoricalExtended import decode_rgb, exact_offsets
    inputs, exports = observation['inputs'], observation['exports']
    source_data = {name: bytes_for(blobs, row) for name, row in inputs.items()}
    by_name = {PureWindowsPath(name).name.casefold(): name for name in inputs}
    assert len(by_name) == len(inputs), 'unique source names required by the frozen corpora'
    images, repairs, journals = {}, {}, {}
    video_rows, video_parts = [], set()
    for path, entry in exports.items():
        raw = bytes_for(blobs, entry)
        assert '.writing.' not in path.lower()
        if path.endswith('.tsv'):
            rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter='\t'))
            semantic = []
            for original in rows:
                row = dict(original)
                source = relative_windows(row['source_file'], observation['paths']['source'])
                assert source in inputs
                row['source_file'] = source
                if 'output_path' in row:
                    target = relative_windows(row['output_path'],
                        str(PureWindowsPath(observation['paths']['work']) / 'exports'))
                    assert target in exports
                    row['output_path'] = target
                    output = bytes_for(blobs, exports[target])
                    offset = int(row['source_offset']) + int(row.get('part_offset', 0))
                    size = int(row['bytes'])
                    assert offset >= 0 and len(output) == size
                    assert source_data[source][offset:offset + size] == output
                if path.startswith('VIDEO/'):
                    assert 'part' in row and row['decision'] in ('SAVED', 'EXACT_DUPLICATE_REUSED')
                    video_rows.append(row); video_parts.add(row['output_path'])
                else: semantic.append(row)
            if not path.startswith('VIDEO/'):
                journals[path] = sorted(semantic, key=lambda row: json.dumps(row, sort_keys=True))
            continue
        if path.startswith('VIDEO/'): continue
        filename = PureWindowsPath(path).name
        stem = re.sub(r'^\d{8}_', '', filename, count=1).casefold()
        names = [name for basename, name in by_name.items() if stem.startswith(basename + '.')]
        assert len(names) == 1, (path, names)
        name = names[0]
        row = dict(entry, source=name, source_id=PureWindowsPath(name).name)
        if any(part.upper() == 'RECOVERED' or part.upper().endswith('_RECOVERED')
               for part in PureWindowsPath(path).parts[:-1]):
            if filename.lower().endswith('.jpg'):
                row['decode'] = decode_rgb(raw)
                if '.unverified' not in filename.lower(): assert row['decode']['status'] == 'DECODED'
            repairs[path] = row
        else:
            row['offsets'] = exact_offsets(source_data[name], raw)
            assert row['offsets'], ('original is not an exact source span', path)
            folder = path.split('/')[0].upper()
            row['engine'] = ('modern-jpeg' if '.carver.' in filename else 'legacy-jpeg') if folder == 'JPG' else folder
            images[path] = row
    groups, aliases, saved = defaultdict(list), defaultdict(list), Counter()
    for row in video_rows:
        key = (row['source_file'], int(row['source_offset']), row['group'])
        groups[key].append(row)
        ref = [row['source_file'], int(row['source_offset']), int(row['part'])]
        aliases[row['output_path']].append(ref)
        if row['decision'] == 'SAVED': saved[row['output_path']] += 1
    actual_video = {name for name in exports if name.startswith('VIDEO/') and not name.endswith('.tsv')}
    assert actual_video == video_parts
    assert set(saved) == video_parts and all(value == 1 for value in saved.values())
    assert all(len(rows) == len({tuple(row) for row in rows}) for rows in aliases.values())
    streams = {}
    for (source, offset, _group), rows in groups.items():
        rows.sort(key=lambda row: int(row['part']))
        first = rows[0]
        total = int(first['stream_bytes'])
        assert len(rows) == int(first['parts'])
        payload = bytearray(); parts = []
        for index, row in enumerate(rows, 1):
            assert int(row['part']) == index and int(row['part_offset']) == len(payload)
            assert int(row['parts']) == len(rows) and int(row['stream_bytes']) == total
            assert all(row[key] == first[key] for key in ('format', 'codecs', 'structure'))
            part = bytes_for(blobs, exports[row['output_path']])
            parts.append({'part': index, 'offset': len(payload), 'bytes': len(part),
                          'sha256': digest(part), 'aliases': sorted(aliases[row['output_path']])})
            payload.extend(part)
        assert len(payload) == total and source_data[source][offset:offset + total] == payload
        key = f'{source}@{offset}'
        assert key not in streams
        streams[key] = {'source': source, 'offset': offset, 'bytes': total, 'sha256': digest(payload),
            'format': first['format'], 'codecs': first['codecs'], 'structure': first['structure'], 'parts': parts}
    return {'images': images, 'repairs': repairs, 'journals': journals, 'video': streams}


def deep_records(value):
    records = Counter((row['source_id'], row['engine'], tuple(row['offsets']), row['bytes'], row['sha256'])
                      for row in value['images'].values())
    records.update((PureWindowsPath(row['source']).name, 'VIDEO', (row['offset'],), row['bytes'], row['sha256'])
                   for row in value['video'].values())
    return records


def write_video_negative_png(source):
    # Keep the historical Windows input bytes for this non-video fixture.
    # Original: run 49881042943, x64 blob 20b14c01edcc64d94486e968ffaaf11efb4f20725b6ac1b70e6089de24da4877.
    # Run 49890758636 verified CRC, filtered scanlines and 96x96 RGB ffba28 pixels.
    # The historical video_fixture generator remains unchanged.
    raw = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000600000006008020000006dfae0"
        "6f000000d449444154789cedd03101c02000c030981afc9f98630aa00692b75f"
        "e7d96b70f73d1a0635838241c1a06050302818140c0a0605838241c1a0605030"
        "2818140c0a0605838241c1a06050302818140c0a0605838241c1a06050302818"
        "140c0a0605838241c1a06050302818140c0a0605838241c1a06050302818140c"
        "0a0605838241c1a06050302818140c0a0605838241c1a06050302818140c0a06"
        "05838241c1a06050302818140c0a0605838241c1a06050302818140c0a060583"
        "8241c1a06050302818140c0a0605838241c1a060503068bcfdbc2102a1481d1d"
        "620000000049454e44ae426082"
    )
    assert len(raw) == 269 and digest(raw) == '20b14c01edcc64d94486e968ffaaf11efb4f20725b6ac1b70e6089de24da4877'
    target = source / 'image.png'
    assert target.is_file() and not target.is_symlink()
    written = target.write_bytes(raw)
    assert written == len(raw)


def fixtures(root, smoke):
    from P12HistoricalBaseline import corpus
    shared = root / 'shared'
    shared_truth = corpus(shared)
    cases = [{'label': f'shared-w{w}', 'kind': 'shared', 'source': shared, 'truth': shared_truth,
              'options': {'workers': w}} for w in ((1,) if smoke else (1, 2, 4))]
    if smoke: return cases
    from DeepExtractionAudit import make_corpus
    from P12HistoricalExtended import fixtures as extended_fixture
    from P12HistoricalRepair import fixture as repair_fixture
    from P12HistoricalMedia import samples
    from P12HistoricalScaleProvenance import fixture as scale_fixture
    from P12HistoricalVideoPerformance import video_fixture, VIDEO_CASES
    sources, truth = make_corpus(root / 'deep')
    assert sum(len(manifest(path)) for path in sources.values()) == 375
    assert len(truth) == 88
    for label, group, repair in (('clean', 'clean', False), ('damaged-off', 'damaged', False),
                                  ('damaged-on', 'damaged', True), ('negative', 'negative', False)):
        for workers in (1, 2, 4):
            cases.append({'label': f'deep-{label}-w{workers}', 'kind': 'deep', 'source': sources[group],
                'truth': truth if group == 'clean' else [], 'negative': group == 'negative',
                'options': {'workers': workers, 'repair': repair}})
    extended = root / 'extended'; extended_fixture(extended)
    for repair in (False, True):
        for workers in (1, 2, 4):
            cases.append({'label': f'extended-r{int(repair)}-w{workers}', 'kind': 'extended', 'source': extended,
                'options': {'workers': workers, 'repair': repair, 'formats': 'JPG'}})
    repair_source = root / 'repair'; _cases, pixels = repair_fixture(repair_source)
    for mode in ('off', 'on', 'standalone'):
        for workers in (1, 2, 4):
            cases.append({'label': f'repair-{mode}-w{workers}', 'kind': 'repair', 'source': repair_source,
                'mode': mode, 'pixel_sha256': digest(pixels), 'options': {'workers': workers,
                    'repair': mode == 'on', 'standalone': mode == 'standalone', 'formats': 'JPG'}})
    for label, (formats, items) in samples().items():
        source = root / ('media-' + label); source.mkdir()
        for name, data in items.items(): (source / (name.lower() + '.bin')).write_bytes(data)
        for workers in (1, 2, 4):
            cases.append({'label': f'media-{label}-w{workers}', 'kind': 'media', 'source': source,
                'media_group': label, 'options': {'workers': workers, 'formats': formats}})
    source = root / 'scale'; scale_fixture(source)
    for workers in (1, 32, 64, 128):
        cases.append({'label': f'scale-w{workers}', 'kind': 'scale', 'source': source,
                      'options': {'workers': workers, 'formats': 'JPG'}})
    source = root / 'video'; video_truth = video_fixture(source)
    write_video_negative_png(source)
    for repair, workers, maximum in VIDEO_CASES:
        cases.append({'label': f'video-r{int(repair)}-w{workers}-m{maximum}', 'kind': 'video', 'source': source,
            'truth': video_truth, 'maximum': maximum, 'options': {'workers': workers,
                'repair': repair, 'formats': 'VIDEO', 'video_maximum': (20, 3) if maximum > 2**32 else (maximum, 0)}})
    assert len({row['label'] for row in cases}) == len(cases) == 49
    return cases


def check_truth(case, value, observation, blobs, *, role='candidate', arch=None):
    from P12HistoricalBaseline import truth_check
    from DeepExtractionAudit import truth_check as deep_truth
    from P12HistoricalExtended import known_truth, decode_rgb
    from P12HistoricalMedia import media_truth, samples, decoded_frames
    if case['kind'] == 'shared':
        rows = [dict(row, source_offset_candidates=row['offsets']) for row in value['images'].values()]
        assert not truth_check(rows, case['truth'])
        assert not value['repairs']
    elif case['kind'] == 'deep':
        misses = deep_truth(deep_records(value), case['truth'])
        if role == '1.8.6.6' and contracts.fixture_key(case) == 'deep-clean':
            return contracts.require_old_cr3_truth(case, value, observation, blobs, misses)
        assert not misses
        if case['negative']: assert not any(value.values())
    elif case['kind'] == 'extended':
        sources = {PureWindowsPath(name).name: bytes_for(blobs, row) for name, row in observation['inputs'].items()}
        rows = {name: dict(row, source=row['source_id']) for name, row in value['images'].items()}
        assert not known_truth(rows, sources)
        assert {row['engine'] for row in rows.values()} == {'modern-jpeg', 'legacy-jpeg'}
        assert bool(value['repairs']) == case['options']['repair']
        assert all(row['decode']['status'] == 'DECODED' for row in value['repairs'].values())
    elif case['kind'] == 'repair':
        if role == '1.8.6.6' and arch == 'x64' and case['mode'] in ('on', 'standalone'):
            return contracts.require_old_x64_repair_truth(case, value, observation, blobs)
        # Use the unchanged frozen oracle on retained bytes in both the live
        # run and independent replay. Its exact repaired hashes are mandatory,
        # alongside the independently decoded pixels and naming relationships.
        from PIL import Image
        from P12HistoricalRepair import inspect
        source_cases = {PureWindowsPath(name).name: bytes_for(blobs, row)
                        for name, row in observation['inputs'].items()}
        with Image.open(io.BytesIO(source_cases['valid.jpg'])) as image:
            pixels = image.convert('RGB').tobytes()
        assert digest(pixels) == case['pixel_sha256']
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name, entry in observation['exports'].items():
                target = directory / name
                assert target.resolve().is_relative_to(directory.resolve())
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bytes_for(blobs, entry))
            inspect(directory, source_cases, pixels, case['mode'])
        assert len(value['images']) == (0 if case['mode'] == 'standalone' else 6)
        assert len(value['repairs']) == {'off': 0, 'on': 4, 'standalone': 3}[case['mode']]
        for row in value['repairs'].values():
            assert row['decode']['status'] == 'DECODED'
            assert row['decode']['rgb_sha256'] == case['pixel_sha256']
    elif case['kind'] == 'media':
        items = samples()[case['media_group']][1]
        wanted = Counter((name, offset, size, hash_) for name, rows in media_truth(items).items()
                         for offset, size, hash_ in rows)
        actual = Counter((row['source_id'], offset, row['bytes'], row['sha256'])
                         for row in value['images'].values() for offset in row['offsets'])
        assert wanted == actual and not value['repairs']
        for row in value['images'].values():
            label = row['source_id'][:-4].upper()
            if label in ('PNG', 'APNG', 'WEBP', 'WEBP_ANIM', 'TIFF', 'DNG', 'BMP', 'GIF', 'JP2'):
                raw = bytes_for(blobs, row)
                source = items[label][row['offsets'][0]:row['offsets'][0] + row['bytes']]
                assert decoded_frames(raw, label) == decoded_frames(source, label)
    elif case['kind'] == 'scale':
        assert len(value['images']) == 640 and not value['repairs']
        counts = Counter((row['source_id'], row['engine']) for row in value['images'].values())
        assert len(counts) == 320 and set(counts.values()) == {2}
        assert observation['worker_counts'] == [case['options']['workers'], case['options']['workers'], 160]
    elif case['kind'] == 'video':
        wanted = Counter((name, offset, size, hash_) for name, rows in case['truth'].items()
                         for offset, size, hash_ in rows)
        actual = Counter((PureWindowsPath(row['source']).name, row['offset'], row['bytes'], row['sha256'])
                         for row in value['video'].values())
        assert actual == wanted and not value['images'] and not value['repairs']
        assert all(2048 <= part['bytes'] <= case['maximum'] for row in value['video'].values() for part in row['parts'])
    else: raise AssertionError(case['kind'])
    return {'status': 'PASS_INDEPENDENT_TRUTH'}


def compare(left, right):
    from P12HistoricalRepair import difference
    return difference(left, right)


def worker_pairs(cases):
    groups = defaultdict(list)
    for label in cases: groups[re.sub(r'-w\d+', '', label)].append(label)
    return [(role, labels[0], label) for labels in groups.values()
            for label in labels[1:] for role in ROLES]


def run_suite(assets, candidate, runner, out, arch, smoke):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out.mkdir(parents=True, exist_ok=False)
    blobs = out / 'blobs'; blobs.mkdir()
    images = {version: assets / f'JPEGsnoop-{version}-{arch}.exe' for version in ROLES[:2]}
    for version, image in images.items(): assert info(image) == REFERENCES[arch][version]
    images['candidate'] = candidate
    for image in images.values():
        raw = image.read_bytes(); offset = struct.unpack_from('<I', raw, 0x3c)[0]
        assert struct.unpack_from('<H', raw, offset + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
    (out / 'product').mkdir()
    shutil.copyfile(candidate, out / 'product/JPEGsnoop.exe')
    cases = fixtures(out / 'inputs', smoke)
    report = {'status': 'RUNNING', 'release_ready': False, 'smoke_only': smoke, 'arch': arch,
        'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'scope': 'Actual published 1.8.6.6 / published 1.8.6.8 / ordinary native candidate GUI Batch',
        'executables': {role: info(image) for role, image in images.items()}, 'cases': {}, 'failures': [],
        'reference_contract': {'version': contracts.CONTRACT_VERSION, 'provenance': contracts.PROVENANCE}}
    sources = {name: info(ROOT / name) for name in subprocess.check_output(
        ['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0') if name}
    save(out / 'source-identity.json', sources)
    save(out / 'report.json', report)
    for case in cases:
        source = case['source']; inputs = retain(source, blobs)
        label = case['label']
        state = {key: value for key, value in case.items() if key != 'source'}
        state.update(status='RUNNING', inputs=inputs, runs={}, comparisons={})
        report['cases'][label] = state
        for role in ROLES:
            observation_out = out / 'observations' / label / role
            print('P7 ordinary product', arch, label, role, flush=True)
            try:
                observed = invoke(runner, images[role], source, out / 'owned-work',
                    observation_out, blobs, diagnostic_cohort=contracts.diagnostic_cohort(case), **case['options'])
                observed = rc2_observation(observed, role)
                value = inventory(observed, blobs)
                truth = check_truth(state, value, observed, blobs, role=role, arch=arch)
                row = {'status': 'PASS', 'inventory': value, 'observation': info(observation_out / 'observation.json'),
                       'truth': truth, 'diagnostics': observed['diagnostics'],
                       'logs': observed['logs'], 'relative': observation_out.relative_to(out).as_posix()}
                state['runs'][role] = row
                if case['kind'] == 'repair' and case['mode'] == 'standalone':
                    repeat_out = observation_out.with_name(role + '-repeat')
                    repeated = invoke(runner, images[role], source, out / 'owned-work', repeat_out, blobs,
                                      preserve_outputs=True, **case['options'])
                    repeated = rc2_observation(repeated, role)
                    added = {name: entry for name, entry in repeated['exports'].items() if name not in observed['exports']}
                    expected_count = contracts.standalone_count(role, arch)
                    assert len(added) == expected_count and Counter((r['bytes'], r['sha256']) for r in added.values()) == Counter(
                        (r['bytes'], r['sha256']) for r in observed['exports'].values())
                    row['repeat'] = {'observation': info(repeat_out / 'observation.json'),
                        'relative': repeat_out.relative_to(out).as_posix(), 'added': added,
                        'expected_added_count': expected_count}
            except Exception:
                state['runs'][role] = {'status': 'FAIL', 'error': traceback.format_exc()}
                report['failures'].append(label + '/' + role)
            save(out / 'report.json', report)
        for reference in ROLES[:2]:
            left, right = state['runs'][reference], state['runs']['candidate']
            delta = {'status': 'BLOCKED'}
            diagnostics = {'status': 'BLOCKED'}
            if left['status'] == right['status'] == 'PASS':
                try:
                    delta = (contracts.compare_historical(state, left['inventory'], right['inventory'],
                        {'inputs': inputs}, blobs, arch) if reference == '1.8.6.6'
                        else compare(left['inventory'], right['inventory']))
                except Exception:
                    delta = {'status': 'FAIL', 'error': traceback.format_exc()}
                try:
                    diagnostics = contracts.compare_diagnostics(left['diagnostics'], right['diagnostics'],
                                                                 case['options']['workers'])
                except Exception:
                    diagnostics = {'status': 'FAIL', 'error': traceback.format_exc()}
            state['comparisons'][reference] = delta
            if delta['status'] != 'PASS': report['failures'].append(label + '/compare/' + reference)
            state['comparisons'][reference + '-diagnostics'] = diagnostics
            if diagnostics['status'] != 'PASS': report['failures'].append(label + '/diagnostics/' + reference)
        old, new = state['runs']['1.8.6.8'], state['runs']['candidate']
        if old['status'] == new['status'] == 'PASS':
            # Batch's compact per-input reports have no version or wall-clock
            # substitution. Compare every name and byte exactly.
            state['comparisons']['1.8.6.8-reports'] = compare(old['logs'], new['logs'])
            if old['logs'] != new['logs']: report['failures'].append(label + '/reports')
        assert manifest(source) == inputs
        state['status'] = 'FAIL' if any(item.startswith(label + '/') for item in report['failures']) else 'PASS'
        save(out / 'report.json', report)
    report['worker_comparisons'] = {}
    for role, first_label, label in worker_pairs(report['cases']):
        left, right = report['cases'][first_label]['runs'][role], report['cases'][label]['runs'][role]
        delta = compare(left['inventory'], right['inventory']) if left['status'] == right['status'] == 'PASS' else {'status': 'BLOCKED'}
        key = f'{role}/{first_label}/{label}'
        report['worker_comparisons'][key] = delta
        if delta['status'] != 'PASS': report['failures'].append('worker-count/' + key)
    assert sources == {name: info(ROOT / name) for name in sources}
    report['status'] = 'FAIL' if report['failures'] else 'PASS_SMOKE' if smoke else 'PASS_FUNCTIONAL_MATRIX'
    save(out / 'report.json', report)
    assert not report['failures'], report['failures']
    return report


def verify_completion(folder, observed, case):
    assert observed['dpi'] == 96
    assert 0 <= observed['setup_closed_seconds'] <= observed['start_observed_seconds'] < 30
    measurement = observed['measurement']
    assert measurement['samples'] > 0 and measurement['sample_seconds'] == .01
    assert 0 < measurement['seconds_diagnostic_only'] <= 300 and measurement['cpu_seconds'] >= 0
    assert 0 < measurement['peak_private_or_pagefile_bytes'] <= PRIVATE_LIMIT
    assert info(folder / 'complete-log.txt') == observed['complete_log']
    text = load(folder / 'complete-log.txt')
    assert text.startswith('Batch processing started...')
    assert re.search(r'^Batch processing complete\r?$', text, re.M)
    assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
    counts = re.findall(r'^Batch workers: requested (\d+), started (\d+), input files (\d+)\r?$', text, re.M)
    count = sum(entry['bytes'] > 0 for entry in case['inputs'].values())
    workers = observed['options']['workers']
    expected_counts = [workers, min(workers, count), count]
    assert len(counts) == 1 and list(map(int, counts[0])) == observed['worker_counts'] == expected_counts


def verify_diagnostics(folder, observed, case):
    cohort = contracts.diagnostic_cohort(case)
    assert observed['diagnostic_cohort'] == cohort
    streams = contracts.stream_inventory((folder / 'stdout.log').read_bytes(), (folder / 'stderr.log').read_bytes())
    contracts.require_diagnostics(cohort, case['inputs'], streams)
    assert streams == observed['diagnostics']
    assert observed['standard_streams'] == {name: streams[name] for name in ('stdout', 'stderr')}
    return streams


def replay(out):
    report = json.loads(load(out / 'report.json'))
    assert report['status'] == ('PASS_SMOKE' if report['smoke_only'] else 'PASS_FUNCTIONAL_MATRIX')
    assert not report['release_ready'] and report['failures'] == []
    assert report['reference_contract'] == {'version': contracts.CONTRACT_VERSION, 'provenance': contracts.PROVENANCE}
    with tempfile.TemporaryDirectory() as directory:
        expected_cases = fixtures(Path(directory) / 'inputs', report['smoke_only'])
        assert set(report['cases']) == {row['label'] for row in expected_cases}
        for expected in expected_cases:
            state = report['cases'][expected['label']]
            assert state['inputs'] == manifest(expected['source'])
            for key, value in expected.items():
                if key != 'source': assert state[key] == json.loads(json.dumps(value)), (expected['label'], key)
    assert report['commit'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    source_identity = json.loads(load(out / 'source-identity.json'))
    assert set(source_identity) == {name for name in subprocess.check_output(
        ['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0') if name}
    assert source_identity == {name: info(ROOT / name) for name in source_identity}
    assert info(out / 'product/JPEGsnoop.exe') == report['executables']['candidate']
    assert all(report['executables'][role] == REFERENCES[report['arch']][role] for role in ROLES[:2])
    blobs = out / 'blobs'
    for case in report['cases'].values():
        assert case['status'] == 'PASS' and set(case['runs']) == set(ROLES)
        for role, row in case['runs'].items():
            folder = out / row['relative']
            assert folder.resolve().is_relative_to(out.resolve())
            assert info(folder / 'observation.json') == row['observation']
            observed = json.loads(load(folder / 'observation.json'))
            assert observed['status'] == 'PASS' and observed['exit_code'] == 0
            assert observed['exe'] == report['executables'][role]
            assert observed['inputs'] == case['inputs'] and observed['logs'] == row['logs']
            assert observed['options'] == DEFAULT_OPTIONS | case['options']
            assert observed['profile_restored'] and observed['default_directory_restored']
            verify_completion(folder, observed, case)
            assert verify_diagnostics(folder, observed, case) == row['diagnostics']
            desktop_facts(sidecar(folder, '.desktop.jsonl'))
            observed = rc2_observation(observed, role)
            value = inventory(observed, blobs)
            assert value == row['inventory']
            assert check_truth(case, value, observed, blobs, role=role, arch=report['arch']) == row['truth']
            for entry in observed['logs'].values(): bytes_for(blobs, entry)
            repeat_required = case['kind'] == 'repair' and case['mode'] == 'standalone'
            assert ('repeat' in row) == repeat_required
            if repeat_required:
                repeat = row['repeat']; folder = out / repeat['relative']
                assert folder.resolve().is_relative_to(out.resolve())
                assert info(folder / 'observation.json') == repeat['observation']
                repeated = json.loads(load(folder / 'observation.json'))
                repeated = rc2_observation(repeated, role)
                assert repeated['status'] == 'PASS' and repeated['exit_code'] == 0
                assert repeated['exe'] == observed['exe'] and repeated['inputs'] == observed['inputs']
                assert repeated['options'] == observed['options']
                assert repeated['outputs_before'] == observed['exports'] and repeated['logs_before'] == observed['logs']
                verify_completion(folder, repeated, case)
                verify_diagnostics(folder, repeated, case)
                assert repeated['profile_restored'] and repeated['default_directory_restored']
                desktop_facts(sidecar(folder, '.desktop.jsonl'))
                assert all(repeated['exports'].get(name) == entry for name, entry in observed['exports'].items())
                assert {name: entry for name, entry in repeated['exports'].items() if name not in observed['exports']} == repeat['added']
                assert repeat['expected_added_count'] == contracts.standalone_count(role, report['arch'])
                assert len(repeat['added']) == repeat['expected_added_count']
                assert Counter((row['bytes'], row['sha256']) for row in repeat['added'].values()) == Counter(
                    (row['bytes'], row['sha256']) for row in observed['exports'].values())
                for entry in repeated['exports'].values(): bytes_for(blobs, entry)
        assert set(case['comparisons']) == {'1.8.6.6', '1.8.6.8', '1.8.6.8-reports',
                                            '1.8.6.6-diagnostics', '1.8.6.8-diagnostics'}
        for role in ROLES[:2]:
            left, right = case['runs'][role], case['runs']['candidate']
            delta = (contracts.compare_historical(case, left['inventory'], right['inventory'],
                {'inputs': case['inputs']}, blobs, report['arch']) if role == '1.8.6.6'
                else compare(left['inventory'], right['inventory']))
            assert delta == case['comparisons'][role] and delta['status'] == 'PASS'
            diagnostics = contracts.compare_diagnostics(left['diagnostics'], right['diagnostics'],
                                                         case['options']['workers'])
            assert diagnostics == case['comparisons'][role + '-diagnostics']
        assert case['runs']['1.8.6.8']['logs'] == case['runs']['candidate']['logs']
        assert compare(case['runs']['1.8.6.8']['logs'], case['runs']['candidate']['logs']) == case['comparisons']['1.8.6.8-reports']
    assert set(report['worker_comparisons']) == {'/'.join(row) for row in worker_pairs(report['cases'])}
    for key, expected in report['worker_comparisons'].items():
        role, left, right = key.split('/')
        delta = compare(report['cases'][left]['runs'][role]['inventory'], report['cases'][right]['runs'][role]['inventory'])
        assert delta == expected and delta['status'] == 'PASS'
    return {'status': 'PASS', 'arch': report['arch'], 'cases': len(report['cases']), 'scope': report['status']}


def cross(root):
    for arch in ('x64', 'ARM64'): replay(root / arch)
    reports = [json.loads(load(root / arch / 'report.json')) for arch in ('x64', 'ARM64')]
    assert [report['arch'] for report in reports] == ['x64', 'ARM64']
    assert reports[0]['commit'] == reports[1]['commit']
    assert set(reports[0]['cases']) == set(reports[1]['cases'])
    dispositions = {}
    for label, left in reports[0]['cases'].items():
        right = reports[1]['cases'][label]
        assert left['inputs'] == right['inputs']
        for role in ROLES:
            before, after = left['runs'][role]['inventory'], right['runs'][role]['inventory']
            if role == '1.8.6.6':
                delta = contracts.compare_historical(left, before, after, {'inputs': left['inputs']},
                    root / 'x64' / 'blobs', 'x64', cross_architecture=True)
                assert delta['status'] == 'PASS', (label, role, delta)
                if delta['documented_dispositions']: dispositions[label] = delta
            else:
                assert before == after, (label, role)
    return {'status': 'PASS', 'cases': len(reports[0]['cases']),
            'historical_6_architecture_dispositions': dispositions,
            'scope': 'Exact .8/candidate output and independent truth; explicitly retained historical .6 CR3/DHT contracts'}


def preflight():
    with tempfile.TemporaryDirectory() as directory:
        cases = fixtures(Path(directory) / 'inputs', False)
        assert len(cases) == 49
        assert sum(row['kind'] == 'shared' for row in cases) == 3
        checked = set()
        for case in cases:
            key = contracts.fixture_key(case)
            if key is not None and key not in checked:
                contracts.require_fixture(key, manifest(case['source']))
                checked.add(key)
        assert checked == set(contracts.FIXTURE_MANIFESTS)
        # The independent table literal/hash came from the pinned historical
        # fix.  Check the current production table as well, without requiring
        # unavailable historical Git objects in a shallow ordinary-job checkout.
        assert len(contracts.STANDARD_DHT) == 420
        assert digest(contracts.STANDARD_DHT) == contracts.STANDARD_DHT_SHA256
        declaration = re.search(rb'kStandardDht\[\]\s*=\s*\{(.*?)\};',
                                (ROOT / 'source/JpegRepair.cpp').read_bytes(), re.S)
        assert declaration
        assert bytes(int(item, 16) for item in re.findall(rb'0x([0-9a-fA-F]{2})\b', declaration[1])) == contracts.STANDARD_DHT
        names = [sidecar(Path(directory) / role, suffix).name for role in ROLES
                 for suffix in ('.job.json', '.desktop.jsonl', '.controller.log')]
        assert len(set(names)) == 9 and '1.8.6.6.desktop.jsonl' in names and '1.8.6.8.desktop.jsonl' in names
        assert relative_windows(r'D:\\owned\\inputs\\nested\\x.bin', r'D:\owned\inputs') == 'nested/x.bin'
        try: relative_windows(r'D:\\elsewhere\\x.bin', r'D:\owned\inputs')
        except ValueError: pass
        else: raise AssertionError('outside evidence path accepted')
    print('P7 frozen complete corpus plan and evidence path guards PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--cross', type=Path)
    parser.add_argument('--smoke', action='store_true')
    for name in ('assets', 'candidate', 'runner', 'out'): parser.add_argument('--' + name, type=Path)
    parser.add_argument('--arch', choices=('x64', 'ARM64'))
    args = parser.parse_args()
    if args.preflight: preflight()
    elif args.replay: print(json.dumps(replay(args.replay.resolve())))
    elif args.cross: print(json.dumps(cross(args.cross.resolve())))
    else:
        assert args.assets and args.candidate and args.runner and args.out and args.arch
        result = run_suite(args.assets.resolve(), args.candidate.resolve(), args.runner.resolve(),
                           args.out.resolve(), args.arch, args.smoke)
        print(json.dumps({'status': result['status'], 'cases': len(result['cases']), 'arch': result['arch']}))
