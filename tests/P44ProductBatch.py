#!/usr/bin/env python3
"""Actual GUI Batch completion and active Stop on bounded owned input files.

Static dialogs retain exact RGB/state comparison. Running progress, durations
and the number of files already in flight are observed whole and validated
against actual completed outputs, not normalized into a false pixel match.
"""
from __future__ import annotations
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import random
import re
import shutil
import time

COMPLETE_JPEGS = (
    {'bytes': 23552, 'sha256': 'e6d4fe2ad577027d4c9bcdb3c3d1571000dada823c9cc630f2c4e475997051e6'},
    {'bytes': 23570, 'sha256': 'b653961d5af9df29aab329f0c563132e3c86294667016e2d916f550703d577a4'},
)
STOP_JPEG = {'bytes': 1471187, 'sha256': 'ad6f06216d213b4e02e9b0e89c9731bb3e7c637f3bae57723b72bb89bb71381b'}


def verify_capture_surface(raw, state):
    from P44NativeProductGui import read_capture
    assert read_capture(raw) == (900, 700, 7)


def fingerprint(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def file_info(path):
    with Path(path).open('rb') as stream:
        return {'bytes': Path(path).stat().st_size, 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def manifest(folder):
    result = {}
    for path in sorted(folder.rglob('*')):
        assert not path.is_symlink()
        if path.is_file(): result[path.relative_to(folder).as_posix()] = file_info(path)
    return result


def create_fixture(root, stop, count=None):
    from PIL import Image
    total = (512 if count is None else count) if stop else 2
    assert 1 <= total <= 512
    inputs = root / 'input'
    inputs.mkdir(parents=True, exist_ok=True)
    expected, payloads = {}, {}
    for index in range(1 if stop else 2):
        seed = 186907 if stop else 12209 + index
        size = (1024, 768) if stop else (128, 96)
        rng = random.Random(seed)
        image = Image.frombytes('RGB', size, rng.randbytes(size[0] * size[1] * 3))
        stream = io.BytesIO()
        image.save(stream, 'JPEG', quality=90, subsampling=0, progressive=False)
        raw = stream.getvalue()
        assert 2048 <= len(raw) <= 200 * 1024 * 1024
        assert fingerprint(raw) == (STOP_JPEG if stop else COMPLETE_JPEGS[index])
        filename = root / f'payload-{index}.jpg'
        if filename.exists(): assert filename.read_bytes() == raw
        else: filename.write_bytes(raw)
        payloads[filename.name] = fingerprint(raw)
        if stop:
            joined = raw + b'GAP' + raw
            backing = root / 'two-jpeg-streams.bin'
            if backing.exists(): assert backing.read_bytes() == joined
            else: backing.write_bytes(joined)
            # Only the expected bytes are shared. The manifest below still
            # opens and hashes every actual input path independently.
            stream_id = fingerprint(joined)
            jpeg_id = payloads[filename.name]
            for number in range(total):
                relative = ('nested_Тест' if number % 2 else 'nested_数据') + f'/stop{number:04d}.bin'
                target = inputs / relative
                target.parent.mkdir(exist_ok=True)
                if not target.exists(): os.link(backing, target)
                assert target.stat().st_size == len(joined)
                expected[relative] = {'input': stream_id.copy(), 'jpeg': jpeg_id.copy(), 'images': 2,
                                      'width': size[0], 'height': size[1]}
        else:
            relative = ('root.jpg', 'nested/child.jpg')[index]
            target = inputs / relative
            target.parent.mkdir(exist_ok=True)
            if target.exists(): assert target.read_bytes() == raw
            else: target.write_bytes(raw)
            expected[relative] = {'input': fingerprint(raw), 'jpeg': fingerprint(raw), 'images': 1,
                                  'width': size[0], 'height': size[1]}
    if not stop: (inputs / 'empty.jpg').write_bytes(b'')
    wanted = {name: row['input'] for name, row in expected.items()}
    if not stop: wanted['empty.jpg'] = fingerprint(b'')
    assert manifest(inputs) == wanted
    return {'total': total, 'files': expected, 'input_manifest': wanted, 'payloads': payloads,
            'fixture_storage': 'owned hard links to identical bounded two-stream fixture' if stop else 'owned independent JPEG fixtures'}


def progress(text, total):
    rows = re.findall(r'^Batch processed file (\d+) of (\d+) \((\d+\.\d{2}) %\): \[([^\r\n]+)\]\r?$', text, re.M)
    result = []
    for number, count, percent, name in rows:
        number, count = int(number), int(count)
        assert count == total and 1 <= number <= total
        assert percent == f'{100.0 * number / total:.2f}'
        result.append({'number': number, 'total': count, 'filename': name})
    # The actual original PostBatchThrottled coalesces completion notices at
    # 150 ms. A single worker delivers increasing counters, not one event per
    # input. The final joined summary and complete output inventory below
    # establish how many inputs really completed.
    numbers = [row['number'] for row in result]
    assert numbers == sorted(set(numbers))
    assert len({row['filename'] for row in result}) == len(result)
    return result


def validate_completion(text, fixture, completed, outputs, input_directory):
    events = progress(text, fixture['total'])
    assert events and events[-1]['number'] <= completed
    root = PureWindowsPath(input_directory)
    for event in events:
        relative = PureWindowsPath(event['filename']).relative_to(root).as_posix()
        assert relative in fixture['files']
        assert PurePosixPath(relative).name in outputs['completed_sources']
    # Both immutable valid fixtures have the same number of images in every
    # input. Empty inputs are excluded from the original catalog's total.
    images = {row['images'] for row in fixture['files'].values()}
    assert len(images) == 1
    expected_images = completed * images.pop()
    summaries = re.findall(r'^Batch summary: [^\r\n]*; files (\d+), modern JPEG (\d+), '
                           r'legacy JPEG (\d+), repaired (\d+)\r?$', text, re.M)
    assert len(summaries) == 1
    assert tuple(map(int, summaries[0])) == (completed, expected_images, expected_images, 0)
    return events


def validate_outputs(folder, fixture, completed):
    logs = manifest(folder / 'logs')
    exports = manifest(folder / 'recovered')
    assert len(logs) == completed
    sources = {}
    for relative, row in logs.items():
        assert relative.endswith('_report.txt') and row['bytes'] > 0
        name = relative.removesuffix('_report.txt')
        assert name in fixture['files']
        source = fixture['files'][name]
        text = (folder / 'logs' / relative).read_bytes().decode('ascii')
        assert f'Input size: {source["input"]["bytes"]} bytes' in text
        assert f'size={source["width"]}x{source["height"]}' in text
        assert f'Complete={source["images"]} Truncated=0' in text
        short = PurePosixPath(name).name
        assert short not in sources
        sources[short] = source
    counts = Counter()
    for relative, row in exports.items():
        match = re.fullmatch(r'JPG/\d+_(.+)\.(carver|legacy)\.export\.\d+\.jpg', relative)
        assert match and match[1] in sources, ('unexpected actual export', relative)
        assert row == sources[match[1]]['jpeg'], ('export bytes differ from complete source JPEG', relative)
        counts[match[1], match[2]] += 1
    wanted = Counter({(name, engine): row['images'] for name, row in sources.items() for engine in ('carver', 'legacy')})
    assert counts == wanted
    assert len(exports) == sum(row['images'] * 2 for row in sources.values())
    return {'logs': logs, 'exports': exports, 'completed_sources': sorted(sources)}


def batch_scenario(p, frame, work, ids, stop):
    g = p.g
    mode = 'batch-stop' if stop else 'batch-complete'
    root = work / mode
    fixture = create_fixture(root, stop)
    for name in ('logs', 'recovered'):
        target = root / name
        target.mkdir(exist_ok=True)
        assert not any(target.iterdir()), 'exclusive owned output directories'
    state = p.report['batch'] = {'status': 'RUNNING', 'fixture': fixture, 'workers': 1, 'stop_requested': stop,
                                'input_directory': str(root / 'input'),
                                'transitions': [], 'dynamic_observations': {}}
    artifact = p.folder / 'batch'
    artifact.mkdir()
    for name, expected in fixture['payloads'].items():
        shutil.copyfile(root / name, artifact / name)
        assert file_info(artifact / name) == expected
    log = next(w for w in g.collect(g.enumchild, frame) if g.txt(g.klass, w) == 'RICHEDIT50W')
    title_before = g.txt(g.title, frame)
    state['title_before'] = title_before
    assert 'Marker: SOI' in p.text(log), 'preexisting real document report required'
    bindings = [('IDC_EDIT_DIR_SRC', root / 'input'), ('IDC_EDIT_DIR_DST', root / 'logs'),
                ('IDC_EDIT_DIR_EXTRACT', root / 'recovered')]

    def stop_enabled():
        menu = g.menu(frame)
        index = next(index for index, row in enumerate(g.menurows(menu)) if row['text'] == '&File')
        submenu = g.submenu(menu, index)
        g.message(frame, 0x117, submenu, index)
        row = next(row for row in g.menurows(submenu) if row['id'] == ids['ID_FILE_STOPBATCHPROCESS'])
        return not bool(row['state'] & 3)

    def transition(name, active):
        start = time.monotonic()
        g.message(frame, 0)
        observed = {'name': name, 'title': g.txt(g.title, frame), 'stop_enabled': stop_enabled(),
                    'minimized': bool(g.isiconic(frame)), 'response_ms': round((time.monotonic() - start) * 1000, 3)}
        state['transitions'].append(observed)
        assert observed['response_ms'] <= 5000 and observed['stop_enabled'] == active
        if active: assert observed['title'].startswith('JPEGsnoop - Batch')
        else: assert observed['title'] == title_before
        return observed

    def dynamic(name):
        # This records the complete live window. A progressing log can change
        # around a GUI-thread RGB request, so retain both states explicitly.
        before = p.state(frame)
        path, raw = p.read_raw_capture(frame)
        width, height, _ = p.decode_capture(raw)
        assert [width, height] == p.capture_dimensions(before)
        after = p.state(frame)
        p.sequence += 1
        state['dynamic_observations'][name] = {'file': path.relative_to(p.folder).as_posix(), 'raw': fingerprint(raw),
                                               'before': before, 'after': after}

    def setup(name, configure):
        p.command(frame, ids['ID_FILE_BATCHPROCESS'])
        window = p.opened('Batch Processing')
        if configure:
            for identifier, value in bindings: p.set_text(window, ids[identifier], str(value))
            p.set_text(window, ids['IDC_EDIT_WORKERS'], '1')
            p.set_text(window, ids['IDC_EDIT_FORMATS'], 'JPG')
        for identifier, value in bindings: assert p.text(p.control(window, ids[identifier])) == str(value)
        assert p.text(p.control(window, ids['IDC_EDIT_WORKERS'])) == '1'
        assert p.text(p.control(window, ids['IDC_EDIT_FORMATS'])) == 'JPG'
        for identifier, value in [('IDC_CHECK_SUBDIRS', 1), ('IDC_CHECK_JPEG_AUTO_REPAIR', 0), ('IDC_CHECK_REPAIR_EXISTING', 0)]:
            assert g.message(p.control(window, ids[identifier]), 0xf0) == value
        p.capture(window, name)
        return window

    try:
        window = setup('batch-configured', True)
        p.press(window, 1)
        p.closed('Batch Processing')
        total = fixture['total']
        worker_line = f'Batch workers: requested 1, started 1, input files {total}'
        if stop:
            def running():
                p.alive()
                assert not p.dialog('JPEGsnoop'), 'batch completed before active Stop observation'
                text = p.text(log)
                done = progress(text, total)
                return text if worker_line in text and done and done[-1]['number'] < total and stop_enabled() else None
            started = g.wait(running, 'real batch with at least one completed input', 90)
            (artifact / 'running.utf8').write_bytes(started.encode('utf-8'))
            state['running_log'] = fingerprint(started.encode('utf-8'))
            transition('running', True)
            dynamic('running')
            assert g.post(frame, 0x112, 0xf020, 0)
            g.wait(lambda: g.isiconic(frame), 'actual running frame minimized', 5)
            transition('minimized', True)
            assert g.post(frame, 0x112, 0xf120, 0)
            g.wait(lambda: not g.isiconic(frame) and g.visible(frame), 'actual running frame restored', 5)
            transition('restored', True)
            text = p.text(log)
            (artifact / 'before-stop.utf8').write_bytes(text.encode('utf-8'))
            state['before_stop_log'] = fingerprint(text.encode('utf-8'))
            events = progress(text, total)
            assert events
            count = events[-1]['number']
            assert 0 < count < total and stop_enabled()
            state['completed_before_stop'] = count
            start = time.monotonic()
            g.message(frame, 0x111, ids['ID_FILE_STOPBATCHPROCESS'])
            assert not stop_enabled(), 'Stop remains enabled after actual command'
            def stopped():
                p.alive()
                assert not p.dialog('JPEGsnoop'), 'unexpected success/failure modal after Stop'
                text = p.text(log)
                return text if g.txt(g.title, frame) == title_before and 'Batch processing stopped:' in text else None
            final = g.wait(stopped, 'active worker joined and original document title restored', 120)
            state['stop_elapsed_ms'] = round((time.monotonic() - start) * 1000, 3)
            match = re.search(r'Batch processing stopped: Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.', final)
            assert match and int(match[2]) == total
            completed = int(match[1])
            assert count <= completed < total
            assert 'Stop requested: no new input files will start. Active files will finish safely.' in final
            assert 'Batch processing complete' not in final and 'Batch processing failed:' not in final
            expected_status = 'Batch processing stopped by user'
            transition('stopped', False)
        else:
            notice = g.wait(lambda: p.dialog('JPEGsnoop'), 'actual successful Batch completion notice', 120)
            texts = [p.text(child) for child in g.collect(g.enumchild, notice)]
            assert 'Batch Processing Complete!' in texts and not g.enabled(frame)
            p.capture(notice, 'batch-completion-notice')
            final = p.text(log)
            assert 'Batch processing complete' in final and 'Batch processing stopped:' not in final
            assert 'Batch processing failed:' not in final
            assert f'files {total}, modern JPEG {total}, legacy JPEG {total}, repaired 0' in final
            completed = total
            p.press(notice, 2)
            p.closed('JPEGsnoop', frame)
            expected_status = 'Batch processing complete'
            transition('completed', False)
        assert final.startswith('Batch processing started...') and worker_line in final
        assert 'Marker: SOI' not in final and 'p44-fixture.jpg' not in final, 'old document report was not cleared'
        finished = progress(final, total)
        assert finished and finished[-1]['number'] <= completed
        if not stop: assert finished[-1]['number'] == completed
        state['completed'] = completed
        state['finished'] = finished
        state['final_log'] = fingerprint(final.encode('utf-8'))
        (artifact / 'final.utf8').write_bytes(final.encode('utf-8'))
        bars = [child for child in g.collect(g.enumchild, frame) if g.controlid(child) == 0xe801
                and g.txt(g.klass, child) == 'msctls_statusbar32']
        assert len(bars) == 1 and p.text(bars[0]) == expected_status
        state['final_status'] = p.text(bars[0])
        dynamic('final')
        state['outputs'] = validate_outputs(root, fixture, completed)
        assert validate_completion(final, fixture, completed, state['outputs'], state['input_directory']) == finished
        window = setup('batch-reopened-after-finish', False)
        p.press(window, 2)
        p.closed('Batch Processing', frame)
        state['input_manifest_after'] = manifest(root / 'input')
        assert state['input_manifest_after'] == fixture['input_manifest']
        state['status'] = 'OBSERVED'
    except Exception:
        # Retain the actual live text before requesting cleanup, including
        # coalesced counters, so a failed transition remains diagnosable.
        try:
            observed = p.text(log).encode('utf-8')
            (artifact / 'failure.utf8').write_bytes(observed)
            state['failure_log'] = fingerprint(observed)
        except Exception as error:
            state['failure_log_error'] = repr(error)
        raise
    finally:
        quiescent = state['status'] == 'OBSERVED' or p.process.poll() is not None
        if not quiescent:
            try:
                if g.txt(g.title, frame).startswith(('JPEGsnoop - Batch', 'JPEGsnoop - Stopping')):
                    if stop_enabled(): g.message(frame, 0x111, ids['ID_FILE_STOPBATCHPROCESS'])
                    g.wait(lambda: p.process.poll() is not None or g.txt(g.title, frame) == title_before,
                           'failed test owned batch safely stopped', 120)
                quiescent = True
            except Exception as error:
                state['cleanup_error'] = repr(error)
        state['cleanup_quiescent'] = quiescent
        (artifact / 'inventory.json').write_text(json.dumps(state, ensure_ascii=True, indent=2) + '\n')
        if not quiescent:
            # Exiting the controller makes the already validated desktop Job
            # terminate its owned descendants. Do not erase active outputs.
            raise SystemExit('Owned Batch failed to settle; desktop job cleanup required')
        # Preserve every completed or partial owned output. The next product
        # receives the same empty output paths, never another product's files.
        for name in ('logs', 'recovered'):
            source = root / name
            shutil.copytree(source, artifact / name)
            shutil.rmtree(source)
            source.mkdir()
        (artifact / 'inventory.json').write_text(json.dumps(state, ensure_ascii=True, indent=2) + '\n')


def verify_batch(folder, report):
    from P44NativeProductGui import read_capture
    state = report['batch']
    assert state['status'] == 'OBSERVED' and state['workers'] == 1 and state['cleanup_quiescent']
    fixture = state['fixture']
    artifact = folder / 'batch'
    assert fixture['input_manifest'] == state['input_manifest_after']
    assert state['outputs'] == validate_outputs(artifact, fixture, state['completed'])
    for name, expected in fixture['payloads'].items(): assert file_info(artifact / name) == expected
    assert fixture['payloads'] == ({'payload-0.jpg': STOP_JPEG} if state['stop_requested'] else
                                   {f'payload-{index}.jpg': value for index, value in enumerate(COMPLETE_JPEGS)})
    from PIL import Image
    payloads = []
    for name in fixture['payloads']:
        raw = (artifact / name).read_bytes()
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            assert image.size == ((1024, 768) if state['stop_requested'] else (128, 96))
        payloads.append(raw)
    if state['stop_requested']:
        assert len(payloads) == 1
        expected = {'input': fingerprint(payloads[0] + b'GAP' + payloads[0]), 'jpeg': fingerprint(payloads[0]),
                    'images': 2, 'width': 1024, 'height': 768}
        assert len(fixture['files']) == fixture['total']
        assert all(value == expected for value in fixture['files'].values())
    else:
        assert set(fixture['files']) == {'root.jpg', 'nested/child.jpg'} and len(payloads) == 2
        assert {item['jpeg']['sha256'] for item in fixture['files'].values()} == {fingerprint(raw)['sha256'] for raw in payloads}
    raw = (artifact / 'final.utf8').read_bytes()
    assert fingerprint(raw) == state['final_log']
    text = raw.decode('utf-8')
    assert text.startswith('Batch processing started...') and 'Marker: SOI' not in text
    assert state['finished'] == validate_completion(text, fixture, state['completed'],
                                                    state['outputs'], state['input_directory'])
    assert all(row['response_ms'] <= 5000 for row in state['transitions'])
    if state['stop_requested']:
        assert fixture['total'] == 512 and 0 < state['completed_before_stop'] <= state['completed'] < 512
        assert 0 <= state['stop_elapsed_ms'] <= 120000
        assert [row['name'] for row in state['transitions']] == ['running', 'minimized', 'restored', 'stopped']
        assert [row['stop_enabled'] for row in state['transitions']] == [True, True, True, False]
        assert [row['minimized'] for row in state['transitions']] == [False, True, False, False]
        assert state['final_status'] == 'Batch processing stopped by user'
        for name, key in [('running.utf8', 'running_log'), ('before-stop.utf8', 'before_stop_log')]:
            raw = (artifact / name).read_bytes()
            assert fingerprint(raw) == state[key]
            observed = progress(raw.decode('utf-8'), fixture['total'])
            assert observed and 0 < observed[-1]['number'] <= state['completed_before_stop'] < fixture['total']
            if name == 'before-stop.utf8': assert observed[-1]['number'] == state['completed_before_stop']
            assert state['finished'][:len(observed)] == observed
        assert f"Stopped by user after {state['completed']} of 512 input files. Existing exports and reports were preserved." in text
        assert 'Batch processing complete' not in text
    else:
        assert fixture['total'] == state['completed'] == 2
        assert state['finished'][-1]['number'] == state['completed']
        assert [row['name'] for row in state['transitions']] == ['completed']
        assert state['final_status'] == 'Batch processing complete'
    for item in state['dynamic_observations'].values():
        relative = PurePosixPath(item['file'])
        assert not relative.is_absolute() and '..' not in relative.parts
        raw = (folder / relative).read_bytes()
        verify_capture_surface(raw, item['before'])
        assert fingerprint(raw) == item['raw']
    final = state['dynamic_observations']['final']
    assert final['before']['window']['text'] == final['after']['window']['text'] == state['title_before']
    return state
