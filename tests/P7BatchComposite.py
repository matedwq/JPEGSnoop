#!/usr/bin/env python3
"""Declared dynamic batch composites in the ordinary full-desktop adapter.

The four targets are static dialogs above a completed, timing-dependent
report. Retain every whole desktop and its strict three-sample stability,
but do not claim cross-process pixel equality for a different actual log.
No capture is cropped, masked, rewritten or selected after its result.
"""
from __future__ import annotations
from pathlib import Path
import re
import traceback

POLICY = 'four-complete-batch-desktops-with-literal-final-log-v1'
SURFACES = {
    'batch-complete': {
        'batch-completion-notice': 'JPEGsnoop',
        'batch-reopened-after-finish': 'Batch Processing',
    },
    'batch-stop': {'batch-reopened-after-finish': 'Batch Processing'},
    'batch-drop-complete': {'batch-drop-completion-notice': 'JPEGsnoop'},
}
EXPECTED_PAIRS = tuple((mode, name) for mode, states in SURFACES.items() for name in states)


def declared(mode, name):
    return name in SURFACES.get(mode, {})


def log_control(state):
    found = [row for row in state['children']
             if row['id'] == 0xe900 and row['class'] == 'RICHEDIT50W']
    assert len(found) == 1, 'one actual background log control'
    return found[0]


def capture(probe, window, name, original_capture):
    """Add read-only owner snapshots around the unchanged complete triple."""
    mode = probe.report['mode']
    if not declared(mode, name):
        return original_capture(window, name)
    import P44NativeProductGui as ui
    frame = probe.frame()
    assert frame and frame != window
    probe.own(frame); probe.own(window)
    assert probe.g.menu(frame) and not probe.g.enabled(frame)
    assert probe.g.txt(probe.g.klass, window) == '#32770'
    assert probe.g.txt(probe.g.title, window) == SURFACES[mode][name]
    records = probe.report.setdefault('batch_composite_backgrounds', {})
    assert name not in records
    record = {'policy': POLICY, 'mode': mode, 'state': name, 'status': 'RUNNING',
              'process_pid': probe.process.pid, 'frame_hwnd': frame, 'target_hwnd': window,
              'sequence_start': probe.sequence, 'before': probe.state(frame)}
    records[name] = record
    ui.save(probe.folder / 'report.json', probe.report)
    try:
        original_capture(window, name)
        record['after'] = probe.state(frame)
        record['sequence_end'] = probe.sequence
        assert record['sequence_end'] == record['sequence_start'] + 3
        assert record['before'] == record['after'], 'background changed around complete static triple'
        assert not record['before']['window']['enabled']
        assert log_control(record['before'])['text'], 'completed background report must be present'
        record['samples'] = [sample['file'] for sample in probe.report['states'][name]['samples']]
        record['status'] = 'CAPTURED_DYNAMIC_BACKGROUND'
    except Exception:
        record['status'] = 'FAIL'
        record['error'] = traceback.format_exc()
        raise
    finally:
        ui.save(probe.folder / 'report.json', probe.report)


def verify_report(folder, report, *, ui):
    """Bind all declared owner snapshots to actual scenes and literal log bytes.

    The ordinary comparator still runs the complete existing Batch or
    active-drop output validator. This check links those results to the
    four specifically declared composite captures; it does not replace it.
    """
    folder = Path(folder)
    mode = report['mode']
    expected = SURFACES.get(mode, {})
    records = report.get('batch_composite_backgrounds', {})
    assert isinstance(records, dict) and set(records) == set(expected), 'exact composite capture inventory'
    if not expected:
        return {}
    key, directory = ('batch_drop', 'batch-drop') if mode == 'batch-drop-complete' else ('batch', 'batch')
    batch = report[key]
    assert batch['status'] == 'OBSERVED' and batch['cleanup_quiescent'] is True
    raw = (folder / directory / 'final.utf8').read_bytes()
    assert ui.digest(raw) == batch['final_log']
    text = raw.decode('utf-8')
    assert text and '\0' not in text
    proofs = {}
    for name, caption in expected.items():
        record = records[name]
        assert record['policy'] == POLICY and record['status'] == 'CAPTURED_DYNAMIC_BACKGROUND'
        assert record['mode'] == mode and record['state'] == name and 'error' not in record
        assert type(record['process_pid']) is int and record['process_pid'] > 0
        assert type(record['frame_hwnd']) is int and record['frame_hwnd'] > 0
        assert type(record['target_hwnd']) is int and record['target_hwnd'] > 0
        assert record['frame_hwnd'] != record['target_hwnd']
        start, end = record['sequence_start'], record['sequence_end']
        assert type(start) is int and type(end) is int and 0 <= start < end == start + 3
        state = report['states'][name]
        assert state['state']['window']['class'] == '#32770'
        assert state['state']['window']['text'] == caption
        assert len(state['samples']) == 3
        wanted = [f'records/p7-desktop-{number:06d}.bin' for number in range(start, end)]
        assert record['samples'] == [sample['file'] for sample in state['samples']] == wanted
        before = record['before']
        assert before == record['after'], 'complete owner snapshot must remain stable'
        assert before['window']['text'] == batch['title_before']
        assert before['window']['enabled'] is False and before['window']['visible'] is True
        assert before['window']['dpi'] == report['actual_dpi_required'] == 96
        assert before['menu'] and before['desktop_surface'] == state['state']['desktop_surface']
        control = log_control(before)
        assert control['visible'] is True and control['text'].encode('utf-8') == raw
        assert type(control['first_line']) is int and 0 <= control['first_line'] <= len(text.splitlines())
        bars = [child for child in before['children']
                if child['id'] == 0xe801 and child['class'] == 'msctls_statusbar32']
        assert len(bars) == 1 and bars[0]['text'] == batch['final_status']
        images = []
        for number, sample in zip(range(start, end), state['samples']):
            assert re.fullmatch(r'records/p7-desktop-\d{6}\.bin', sample['file'])
            capture_raw = (folder / sample['file']).read_bytes()
            ui.read_capture(capture_raw)
            images.append(capture_raw)
            assert ui.digest(capture_raw) == sample['raw']
            assert sample['before'] == sample['after'] == state['state']
            scene = report['desktop_capture_scenes'][str(number)]
            assert scene['before'] == scene['after'], 'stable composite desktop scene'
            for observation in (scene['before'], scene['after']):
                assert observation['process_pid'] == record['process_pid']
                assert observation['target_hwnd'] == record['target_hwnd']
                windows = observation['visible_windows']
                assert len({row['hwnd'] for row in windows}) == len(windows)
                for handle, facts in ((record['frame_hwnd'], before['window']),
                                      (record['target_hwnd'], state['state']['window'])):
                    matching = [row for row in windows if row['hwnd'] == handle]
                    assert len(matching) == 1
                    observed = matching[0]
                    assert observed['pid'] == record['process_pid'] and not observed['minimized']
                    assert observed['rect'] == facts['rect'] and observed['class'] == facts['class']
        assert images[0] == images[1] == images[2], 'unchanged whole-desktop triple remains required'
        proofs[name] = {'policy': POLICY, 'mode': mode, 'state': name,
            'final_log': batch['final_log'], 'samples': list(record['samples']),
            'full_owner_state_stable': True, 'literal_background_log_bound': True,
            'cross_process_full_rgb_claimed': False}
    return proofs


def owner_contract(state, *, ui, original):
    """Compare static control facts, while retaining the raw dynamic fields.

    Only the actual report text and its resulting scroll line vary here.
    Their literal values are retained and checked by verify_report and the
    existing complete progress/Stop/output validators, not sorted or rounded.
    This is a control-state contract, never an image operation.
    """
    result = ui.contract(state, original)
    control = log_control(result)
    del control['text']
    del control['first_line']
    return result


def compare_pair(out, mode, name, reports, captures):
    """P7-only callback; P44's ordinary per-window comparison stays exact."""
    if not declared(mode, name):
        return None
    import P44NativeProductGui as ui
    assert len(reports) == len(captures) == 2
    proofs = [verify_report(Path(out) / role / mode, report, ui=ui)[name]
              for role, report in zip(('original', 'native'), reports)]
    assert all(ui.digest(raw) == report['states'][name]['samples'][0]['raw']
               for raw, report in zip(captures, reports)), 'comparison uses the recorded full captures'
    assert ui.contract(reports[0]['states'][name]['state'], True) == ui.contract(
        reports[1]['states'][name]['state'], False), 'foreground control contract differs'
    first, second = [report['batch_composite_backgrounds'][name] for report in reports]
    assert owner_contract(first['before'], ui=ui, original=True) == owner_contract(
        second['before'], ui=ui, original=False), 'static background control contract differs'
    return {'policy': POLICY, 'mode': mode, 'state': name,
        'status': 'DYNAMIC_COMPOSITE_OBSERVED', 'cross_process_full_rgb_claimed': False,
        'complete_rgb_equal': captures[0] == captures[1],
        'original': ui.digest(captures[0]), 'native': ui.digest(captures[1]),
        'foreground_control_contract': 'EXACT', 'background_static_controls': 'EXACT',
        'original_background': proofs[0], 'native_background': proofs[1]}


def verify_summary(result):
    """A fresh final report cannot silently lose or reclassify another state."""
    from P7ShellIconException import POLICY as SHELL_POLICY, verify_records
    accepted = result.get('owner_accepted_shell_icon_differences', [])
    count = verify_records(accepted, result.get('arch'), 'primary')
    assert result['comparison'] == ('STATIC_RGB_WITH_OWNER_SHELL_DISPOSITION_AND_DYNAMIC_BATCH_COMPOSITES'
                                    if count else 'EXACT_STATIC_DESKTOP_RGB_AND_DYNAMIC_BATCH_COMPOSITES')
    assert result['counts'] == {'scenarios': 18, 'states': 272,
                                'complete_pixel_pairs': 268, 'dynamic_composite_pairs': 4}
    pairs = result['dynamic_composites']
    assert [(row['mode'], row['state']) for row in pairs] == list(EXPECTED_PAIRS)
    for row in pairs:
        assert row['policy'] == POLICY and row['status'] == 'DYNAMIC_COMPOSITE_OBSERVED'
        assert row['cross_process_full_rgb_claimed'] is False
        assert type(row['complete_rgb_equal']) is bool
        assert row['foreground_control_contract'] == row['background_static_controls'] == 'EXACT'
    summary = {'policy': POLICY, 'whole_desktop_pairs_retained': 272,
            'cross_process_exact_rgb_pairs': 268 - count, 'dynamic_composite_pairs': 4,
            'dynamic_foreground_pixel_parity_claimed': False,
            'all_raw_capture_triples_retained': True}
    if 'owner_accepted_shell_icon_differences' in result:
        summary.update(owner_shell_policy=SHELL_POLICY, owner_accepted_shell_icon_pairs=count)
    return summary
