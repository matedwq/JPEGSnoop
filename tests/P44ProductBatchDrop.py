#!/usr/bin/env python3
"""Reachable direct file drop during real Batch, followed by completion/Stop.

Live scheduling remains live evidence. Each completed output filename and
byte payload is preserved, with identical payloads stored once and replayed
through the complete original filename inventory.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import errno
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import time

from P44ProductBatch import (STOP_JPEG, create_fixture, file_info, fingerprint,
                             manifest, progress, validate_completion, validate_outputs)
from P44ProductEditing import Editing, physical_file_drop

MODES = ('batch-drop-complete', 'batch-drop-stop')


def verify_capture_surface(raw, state):
    from P44NativeProductGui import read_capture
    assert read_capture(raw) == (900, 700, 7)
    rect = state['window']['rect']
    assert [rect[2] - rect[0], rect[3] - rect[1]] == [900, 700]


def preserve_outputs(source, artifact):
    blobs = artifact / 'blobs'
    blobs.mkdir(exist_ok=True)
    files = {}
    for kind in ('logs', 'recovered'):
        for path in sorted((source / kind).rglob('*')):
            assert not path.is_symlink()
            if not path.is_file(): continue
            raw = path.read_bytes()
            observed = fingerprint(raw)
            relative = (PurePosixPath(kind) / path.relative_to(source / kind).as_posix()).as_posix()
            files[relative] = observed
            blob = blobs / observed['sha256']
            if blob.exists(): assert blob.read_bytes() == raw
            else:
                with blob.open('xb') as stream: stream.write(raw)
    assert len(files) <= 4096
    (artifact / 'output-files.json').write_text(json.dumps(files, ensure_ascii=True, indent=2) + '\n')
    return files


def validate_preserved_outputs(artifact, fixture, completed, files):
    assert json.loads((artifact / 'output-files.json').read_text()) == files
    assert all(set(row) == {'bytes', 'sha256'} and 0 <= row['bytes'] <= 200 * 1024 * 1024
               and re.fullmatch(r'[0-9a-f]{64}', row['sha256']) for row in files.values())
    blobs = artifact / 'blobs'
    assert {path.name for path in blobs.iterdir()} == {row['sha256'] for row in files.values()}
    for path in blobs.iterdir():
        assert path.is_file() and not path.is_symlink() and file_info(path)['sha256'] == path.name
    with tempfile.TemporaryDirectory(prefix='replay-output-', dir=artifact) as temporary:
        root = Path(temporary)
        for kind in ('logs', 'recovered'): (root / kind).mkdir()
        anchors = {}
        for name, expected in files.items():
            relative = PurePosixPath(name)
            assert not relative.is_absolute() and '..' not in relative.parts and relative.parts[0] in ('logs', 'recovered')
            original = blobs / expected['sha256']
            assert file_info(original) == expected
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(anchors.get(expected['sha256'], original), target)
            except OSError as error:
                if error.errno != errno.EMLINK and getattr(error, 'winerror', None) != 1142:
                    raise
                # Start another group only at the filesystem's actual hard-link limit.
                shutil.copyfile(original, target)
                anchors[expected['sha256']] = target
        return validate_outputs(root, fixture, completed)


def batch_drop_scenario(p, frame, work, ids, mode, helper):
    g, stop = p.g, mode == 'batch-drop-stop'
    root = work / mode
    fixture = create_fixture(root, True, 512)
    for name in ('logs', 'recovered'):
        (root / name).mkdir(exist_ok=True)
        assert not any((root / name).iterdir())
    artifact = p.folder / 'batch-drop'
    artifact.mkdir()
    shutil.copyfile(root / 'payload-0.jpg', artifact / 'payload-0.jpg')
    document_folder = work / 'batch-drop-documents'
    document_folder.mkdir(exist_ok=True)
    dropped = document_folder / 'document-b.jpg'
    # B has different dimensions and pixels from the loaded 64x48 A. A stale
    # preview cannot satisfy the later complete-frame comparisons.
    expected_document = (root / 'payload-0.jpg').read_bytes()
    assert fingerprint(expected_document) == STOP_JPEG
    if dropped.exists(): assert dropped.read_bytes() == expected_document
    else: dropped.write_bytes(expected_document)
    assert {path.name for path in document_folder.iterdir()} == {'document-b.jpg'}
    document_modified = dropped.stat().st_mtime_ns
    e = Editing(p, frame, work, ids, helper)
    title_before = None
    database = work / 'database/JPEGsnoop_db.dat'
    state = p.report['batch_drop'] = {'status': 'RUNNING', 'workers': 1, 'fixture': fixture,
        'input_directory': str(root / 'input'), 'stop_requested': stop, 'batch_requested': False,
        'dropped_document': {'path': str(dropped), 'bytes': fingerprint(expected_document)},
        'document_mtime_before': document_modified,
        'database_before': file_info(database), 'dynamic_observations': {}, 'blocked_commands': []}

    def stop_enabled():
        menu = g.submenu(g.menu(frame), 0)
        g.message(frame, 0x117, menu, 0)
        row = next(row for row in g.menurows(menu) if row['id'] == ids['ID_FILE_STOPBATCHPROCESS'])
        return not bool(row['state'] & 3)

    def status():
        bar = next(child for child in g.collect(g.enumchild, frame) if g.controlid(child) == 0xe801
                   and g.txt(g.klass, child) == 'msctls_statusbar32')
        return p.text(bar)

    def dynamic(name):
        before = p.state(frame)
        p.capture_backend_ready(frame)
        path, raw = p.read_raw_capture(frame)
        width, height, _ = p.decode_capture(raw)
        assert [width, height] == p.capture_dimensions(before)
        after = p.state(frame)
        p.sequence += 1
        state['dynamic_observations'][name] = {'file': path.relative_to(p.folder).as_posix(),
                                               'raw': fingerprint(raw), 'before': before, 'after': after}

    def live_log(name):
        text = e.text()
        raw = text.encode('utf-8')
        (artifact / (name + '.utf8')).write_bytes(raw)
        state[name + '_log'] = fingerprint(raw)
        return text

    def no_modal():
        return not any(g.visible(window) and g.txt(g.klass, window) == '#32770'
                       for window in g.owned(p.process.pid))

    try:
        e.open(e.a, 'editing-loaded-a')
        title_before = state['title_before'] = g.txt(g.title, frame)
        p.command(frame, ids['ID_FILE_BATCHPROCESS'])
        window = p.opened('Batch Processing')
        for key, value in [('IDC_EDIT_DIR_SRC', root / 'input'), ('IDC_EDIT_DIR_DST', root / 'logs'),
                           ('IDC_EDIT_DIR_EXTRACT', root / 'recovered'), ('IDC_EDIT_WORKERS', '1'),
                           ('IDC_EDIT_FORMATS', 'JPG')]:
            p.set_text(window, ids[key], str(value))
        for key, expected in [('IDC_CHECK_SUBDIRS', 1), ('IDC_CHECK_JPEG_AUTO_REPAIR', 0), ('IDC_CHECK_REPAIR_EXISTING', 0)]:
            assert g.message(p.control(window, ids[key]), 0xf0) == expected
        p.capture(window, 'batch-drop-configured')
        state['batch_requested'] = True
        p.press(window, 1); p.closed('Batch Processing')

        def running():
            p.alive()
            assert no_modal(), 'Batch finished or reported an error before the active drop'
            text = e.text()
            events = progress(text, fixture['total'])
            return events if f'Batch workers: requested 1, started 1, input files {fixture["total"]}' in text \
                and events and events[-1]['number'] < fixture['total'] and stop_enabled() else None

        events = g.wait(running, 'actual single-worker Batch before external drop', 90)
        state['pre_drop_completed'] = events[-1]['number']
        before = live_log('before-drop')
        assert before.startswith('Batch processing started...') and str(e.a) not in before
        dynamic('before-drop')
        physical_file_drop(p, frame, e.log, [dropped], helper, 'batch-active-document-drop')

        def dropped_while_active():
            p.alive()
            assert no_modal(), 'Batch must remain active when dropped document analysis finishes'
            text = e.text()
            events = progress(text, fixture['total'])
            return events if str(dropped) in text and 'Marker: EOI' in text and events \
                and events[-1]['number'] < fixture['total'] and stop_enabled() else None

        events = g.wait(dropped_while_active, 'dropped real document and continuing worker', 10)
        state['post_drop_completed'] = events[-1]['number']
        assert 0 < state['pre_drop_completed'] <= state['post_drop_completed'] < fixture['total']
        after_drop = live_log('after-drop')
        assert not after_drop.startswith('Batch processing started...') and str(dropped) in after_drop
        dynamic('after-drop')

        # Original CN_COMMAND guard consumes menu/MRU/DB mutation routes
        # while the worker is active. Their update handlers need not disable
        # the menu item; test the actual routed command and retained document.
        menu = g.submenu(g.menu(frame), 0)
        g.message(frame, 0x117, menu, 0)
        recent_a = [row for row in g.menurows(menu) if row.get('id') is not None and
                    0xe110 <= row['id'] <= 0xe11f and 'p44-fixture' in row['text']]
        assert len(recent_a) == 1
        for identifier in (0xe100, 0xe101, recent_a[0]['id'], ids['ID_TOOLS_ADDCAMERATODB']):
            assert stop_enabled() and no_modal(), 'active worker required before blocked command'
            started = time.monotonic()
            g.message(frame, 0x111, identifier)
            elapsed = round((time.monotonic() - started) * 1000, 3)
            assert elapsed <= 5000 and no_modal() and stop_enabled()
            assert str(dropped) in e.text() and 'Marker: EOI' in e.text()
            state['blocked_commands'].append({'command': identifier, 'response_ms': elapsed,
                                               'no_modal': True, 'dropped_document_retained': True})
        assert file_info(database) == state['database_before']

        if stop:
            before_stop = live_log('before-stop')
            events = progress(before_stop, fixture['total'])
            assert events and stop_enabled()
            state['completed_before_stop'] = events[-1]['number']
            assert state['post_drop_completed'] <= state['completed_before_stop'] < fixture['total']
            started = time.monotonic()
            g.message(frame, 0x111, ids['ID_FILE_STOPBATCHPROCESS'])
            assert not stop_enabled()

            def stopped():
                p.alive()
                assert no_modal(), 'Stop must not show the normal success modal'
                text = e.text()
                return text if g.txt(g.title, frame) == title_before and 'Batch processing stopped:' in text else None

            final = g.wait(stopped, 'active-drop worker safely stopped and joined', 120)
            state['stop_elapsed_ms'] = round((time.monotonic() - started) * 1000, 3)
            match = re.search(r'Batch processing stopped: Stopped by user after (\d+) of 512 input files\. '
                              r'Existing exports and reports were preserved\.', final)
            assert match
            completed = int(match[1])
            assert state['completed_before_stop'] <= completed < fixture['total']
            assert 'Stop requested: no new input files will start. Active files will finish safely.' in final
            assert 'Batch processing complete' not in final
            wanted_status = 'Batch processing stopped by user'
        else:
            notice = g.wait(lambda: p.dialog('JPEGsnoop'), 'active-drop normal completion notice', 120)
            assert 'Batch Processing Complete!' in [p.text(child) for child in g.collect(g.enumchild, notice)]
            p.capture(notice, 'batch-drop-completion-notice')
            final = e.text()
            assert 'Batch processing complete' in final and 'Batch processing stopped:' not in final
            completed = fixture['total']
            p.press(notice, 2); p.closed('JPEGsnoop', frame)
            wanted_status = 'Batch processing complete'
        assert 'Batch processing failed:' not in final and str(dropped) in final and 'Marker: EOI' in final
        assert g.txt(g.title, frame) == title_before and status() == wanted_status and not stop_enabled()
        state['completed'], state['final_status'] = completed, status()
        final = live_log('final')
        state['outputs'] = validate_outputs(root, fixture, completed)
        state['finished'] = validate_completion(final, fixture, completed, state['outputs'], state['input_directory'])
        if not stop: assert state['finished'][-1]['number'] == completed
        dynamic('final')
        state['joined'] = True

        # A normal menu command now reprocesses the dropped frontend/core
        # filename. The pre-Batch frame caption may remain the saved old A
        # caption; preserve that original behavior rather than rewriting it.
        p.command(frame, ids['ID_FILE_REPROCESS'])
        e.loaded(dropped, 'after-join-reprocessed-b')
        p.choose(frame, 'Save JPEGsnoop Log File', None, 'after-drop-save-frontend-filename', 0xe104, cancel=True)
        e.mark('after-join-save-cancel-preserved-b', modified=False)

        # The original AnalyzeOpen error is interactive only when the saved
        # bInteractive was restored. This owned sharing-denial route also
        # independently proves the core still refers to dropped B.
        assert dropped.read_bytes() == expected_document
        kernel = C.WinDLL('kernel32', use_last_error=True)
        create = g.api(kernel, 'CreateFileW', W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD,
                       C.c_void_p, W.DWORD, W.DWORD, W.HANDLE)
        close = g.api(kernel, 'CloseHandle', W.BOOL, W.HANDLE)
        locked = create(str(dropped), 0x40000000, 0, None, 3, 0x80, None)
        assert locked and locked != C.c_void_p(-1).value, ('owned post-Batch sharing fixture', C.get_last_error())
        try:
            p.command(frame, ids['ID_FILE_REPROCESS'])
            message = "ERROR: Couldn't open file: [Encountered a sharing violation while accessing " + str(dropped) + '.]'
            window = e.modal(message, 'after-join-interactive-core-error', (2,))
            p.report['application_results']['post_batch_interactive_error'] = message
            p.press(window, 2); p.closed('JPEGsnoop', frame)
        finally:
            assert close(locked)
        p.command(frame, ids['ID_FILE_REPROCESS'])
        e.loaded(dropped, 'interactive-error-restored-b')
        state['input_manifest_after'] = manifest(root / 'input')
        state['database_after'] = file_info(database)
        assert state['input_manifest_after'] == fixture['input_manifest']
        assert state['database_after'] == state['database_before']
        assert dropped.read_bytes() == expected_document
        state['dropped_document_after'] = file_info(dropped)
        assert state['dropped_document_after'] == state['dropped_document']['bytes']
        state['document_mtime_after'] = dropped.stat().st_mtime_ns
        assert state['document_mtime_after'] == document_modified
        p.report['application_results']['document_source_bytes_preserved'] = True
        state['status'] = 'OBSERVED'
    except Exception:
        try: live_log('failure')
        except Exception as error: state['failure_capture_error'] = repr(error)
        raise
    finally:
        quiescent = not state['batch_requested'] or state.get('joined', False) or p.process.poll() is not None
        if not quiescent:
            try:
                if stop_enabled(): g.message(frame, 0x111, ids['ID_FILE_STOPBATCHPROCESS'])
                g.wait(lambda: p.process.poll() is not None or g.txt(g.title, frame) == title_before and
                       status() in ('Batch processing complete', 'Batch processing stopped by user', 'Batch processing failed'),
                       'failed active-drop test worker safely joined', 120)
                quiescent = True
            except Exception as error: state['cleanup_error'] = repr(error)
        state['cleanup_quiescent'] = quiescent
        if not quiescent:
            (artifact / 'inventory.json').write_text(json.dumps(state, ensure_ascii=True, indent=2) + '\n')
            raise SystemExit('Active-drop worker did not join; owned desktop job cleanup required')
        state['preserved_output_files'] = preserve_outputs(root, artifact)
        for kind in ('logs', 'recovered'):
            shutil.rmtree(root / kind); (root / kind).mkdir()
        assert dropped.read_bytes() == expected_document and dropped.stat().st_mtime_ns == document_modified
        (artifact / 'inventory.json').write_text(json.dumps(state, ensure_ascii=True, indent=2) + '\n')


def verify_batch_drop(folder, report, helper, check_capture=None):
    if check_capture is None: check_capture = verify_capture_surface
    state, artifact = report['batch_drop'], folder / 'batch-drop'
    assert state['status'] == 'OBSERVED' and state['joined'] and state['cleanup_quiescent'] and state['workers'] == 1
    fixture = state['fixture']
    assert fixture['total'] == 512 and file_info(artifact / 'payload-0.jpg') == STOP_JPEG
    raw = (artifact / 'payload-0.jpg').read_bytes()
    expected = {'input': fingerprint(raw + b'GAP' + raw), 'jpeg': STOP_JPEG, 'images': 2, 'width': 1024, 'height': 768}
    expected_files = {('nested_Тест' if number % 2 else 'nested_数据') + f'/stop{number:04d}.bin': expected for number in range(512)}
    assert fixture['files'] == expected_files
    assert fixture['input_manifest'] == state['input_manifest_after'] == {name: expected['input'] for name in expected_files}
    assert 0 < state['pre_drop_completed'] <= state['post_drop_completed'] < 512
    assert state['database_before'] == state['database_after']
    assert state['dropped_document']['bytes'] == state['dropped_document_after'] == STOP_JPEG
    assert state['document_mtime_before'] == state['document_mtime_after']
    outputs = validate_preserved_outputs(artifact, fixture, state['completed'], state['preserved_output_files'])
    assert outputs == state['outputs']
    logs = {}
    for name in ('before-drop', 'after-drop', 'final', *(('before-stop',) if state['stop_requested'] else ())):
        observed = (artifact / (name + '.utf8')).read_bytes()
        assert fingerprint(observed) == state[name + '_log']
        logs[name] = observed.decode('utf-8')
    assert logs['before-drop'].startswith('Batch processing started...')
    assert 'Batch workers: requested 1, started 1, input files 512' in logs['before-drop']
    assert state['dropped_document']['path'] in logs['after-drop'] and 'Marker: EOI' in logs['after-drop']
    before_events, after_events = progress(logs['before-drop'], 512), progress(logs['after-drop'], 512)
    assert before_events and after_events
    assert state['pre_drop_completed'] <= before_events[-1]['number'] <= state['post_drop_completed']
    assert state['post_drop_completed'] <= after_events[-1]['number'] <= state['completed']
    final = logs['final']
    assert state['dropped_document']['path'] in final and 'Marker: EOI' in final
    assert validate_completion(final, fixture, state['completed'], outputs, state['input_directory']) == state['finished']
    assert len(state['blocked_commands']) == 4 and all(row['response_ms'] <= 5000 and row['no_modal']
        and row['dropped_document_retained'] for row in state['blocked_commands'])
    assert [row['command'] for row in state['blocked_commands'][:2]] == [0xe100, 0xe101]
    assert 0xe110 <= state['blocked_commands'][2]['command'] <= 0xe11f
    header = (Path(__file__).resolve().parents[1] / 'source/resource.h').read_text(encoding='utf-8-sig')
    identifier = re.search(r'^#define\s+ID_TOOLS_ADDCAMERATODB\s+(\d+)\s*$', header, re.M)
    assert identifier and state['blocked_commands'][3]['command'] == int(identifier[1])
    if state['stop_requested']:
        assert report['mode'] == 'batch-drop-stop'
        assert state['post_drop_completed'] <= state['completed_before_stop'] <= state['completed'] < 512
        assert progress(logs['before-stop'], 512)[-1]['number'] == state['completed_before_stop']
        assert 0 <= state['stop_elapsed_ms'] <= 120000 and state['final_status'] == 'Batch processing stopped by user'
        assert f"Stopped by user after {state['completed']} of 512 input files. Existing exports and reports were preserved." in final
        assert 'Batch processing complete' not in final
    else:
        assert report['mode'] == 'batch-drop-complete' and state['completed'] == 512
        assert state['finished'][-1]['number'] == 512 and state['final_status'] == 'Batch processing complete'
        assert 'Batch processing complete' in final and 'Batch processing stopped:' not in final
    assert set(state['dynamic_observations']) == {'before-drop', 'after-drop', 'final'}
    for item in state['dynamic_observations'].values():
        relative = PurePosixPath(item['file'])
        assert not relative.is_absolute() and '..' not in relative.parts
        observed = (folder / relative).read_bytes()
        assert fingerprint(observed) == item['raw']
        check_capture(observed, item['before'])
    event = report['physical_file_drops']['batch-active-document-drop']
    assert set(report['physical_file_drops']) == {'batch-active-document-drop'}
    assert event['helper'] == helper and event['exit_code'] == 0
    assert event['files'] == [state['dropped_document']['path']]
    assert event['inputs_before'] == event['inputs_after'] == [STOP_JPEG]
    evidence = (folder / event['evidence']).read_bytes()
    assert fingerprint(evidence) == event['raw']
    actual = json.loads(evidence)
    assert actual['method'] == 'physical OLE CF_HDROP'
    assert event['source_positioned'] is event['press_acknowledged'] is actual['source_positioned'] is True
    assert actual['files'] == event['files'] and actual['button_down_received'] and actual['release_on_owned_target']
    assert actual['hresult'] == 0x40100 and actual['effect'] == 1 and actual['query_continue_calls'] > 0
    contracts = report['application_results']['document_contracts']
    assert set(contracts) == {'editing-loaded-a', 'after-join-reprocessed-b', 'after-join-save-cancel-preserved-b',
                              'interactive-error-restored-b'}
    for name, contract in contracts.items():
        item = report['states'][name]['state']
        log = next(child for child in item['children'] if child['class'] == 'RICHEDIT50W')
        assert not contract['modified'] and not log['modified'] and contract['title'] == item['window']['text']
        encoded = (folder / contract['text_file']).read_bytes()
        assert fingerprint(encoded) == contract['text'] and encoded.decode('utf-8') == log['text']
        if name != 'editing-loaded-a': assert state['dropped_document']['path'] in log['text'] and 'Marker: EOI' in log['text']
    assert report['application_results']['document_source_bytes_preserved']
    assert state['dropped_document']['path'] in report['application_results']['post_batch_interactive_error']
    return state
