#!/usr/bin/env python3
"""Portable controls for declared dynamic composites; no Windows execution."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import struct
from types import SimpleNamespace
from unittest import mock

import P44NativeProductGui as ui
import P7OrdinaryProductUi as ordinary
import P7BatchComposite as composite


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    cases = []

    def accept(name, action):
        action()
        cases.append({'case': name, 'result': 'PASS_SYNTHETIC_CONTRACT'})

    def reject(name, action):
        try: action()
        except AssertionError: pass
        else: raise AssertionError(('invalid composite accepted', name))
        cases.append({'case': name, 'result': 'REJECTED_SYNTHETIC_CONTRACT'})

    def fixture(root, role, mode='batch-complete', timing='0.01', color=0):
        folder = root / role / mode
        (folder / 'records').mkdir(parents=True)
        directory = 'batch-drop' if mode == 'batch-drop-complete' else 'batch'
        key = 'batch_drop' if mode == 'batch-drop-complete' else 'batch'
        (folder / directory).mkdir()
        # Explicitly synthetic text and 2x2 raster: this exercises binding,
        # not real Batch validators, rendering or Windows observations.
        text = f'SYNTHETIC observed duration {timing}\r\nSYNTHETIC final status\r\n'
        raw_text = text.encode()
        (folder / directory / 'final.utf8').write_bytes(raw_text)
        surface = {'method': 'SYNTHETIC whole desktop', 'origin': [0, 0], 'extent': [2, 2]}
        frame = {'window': {'id': 0, 'class': 'SyntheticFrame', 'text': 'SYNTHETIC document',
                           'enabled': False, 'visible': True, 'dpi': 96, 'rect': [0, 0, 2, 2]},
                 'children': [{'id': 0xe900, 'class': 'RICHEDIT50W', 'text': text,
                               'first_line': 0, 'visible': True},
                              {'id': 0xe801, 'class': 'msctls_statusbar32', 'text': 'SYNTHETIC final status'},
                              {'id': 77, 'class': 'Static', 'text': 'SYNTHETIC constant label'}],
                 'menu': [{'text': 'SYNTHETIC menu'}], 'desktop_surface': surface}
        report = {'mode': mode, 'actual_dpi_required': 96, 'states': {}, 'desktop_capture_scenes': {},
                  key: {'status': 'OBSERVED', 'cleanup_quiescent': True,
                        'final_log': ui.digest(raw_text), 'title_before': 'SYNTHETIC document',
                        'final_status': 'SYNTHETIC final status'}, 'batch_composite_backgrounds': {}}
        raw = ordinary.MAGIC + struct.pack('<III', 2, 2, ordinary.FLAGS) + bytes([color]) * 12
        sequence = 0
        for name, caption in composite.SURFACES[mode].items():
            target = {'window': {'id': 0, 'class': '#32770', 'text': caption, 'rect': [0, 0, 1, 1]},
                      'children': [], 'desktop_surface': surface}
            samples = []
            start = sequence
            for _ in range(3):
                relative = f'records/p7-desktop-{sequence:06d}.bin'
                (folder / relative).write_bytes(raw)
                samples.append({'file': relative, 'raw': ui.digest(raw),
                                'before': copy.deepcopy(target), 'after': copy.deepcopy(target)})
                scene = {'process_pid': 17, 'target_hwnd': 102,
                         'visible_windows': [{'hwnd': 101, 'pid': 17, 'rect': [0, 0, 2, 2],
                                              'class': 'SyntheticFrame', 'minimized': False},
                                             {'hwnd': 102, 'pid': 17, 'rect': [0, 0, 1, 1],
                                              'class': '#32770', 'minimized': False}]}
                report['desktop_capture_scenes'][str(sequence)] = {'before': scene, 'after': copy.deepcopy(scene)}
                sequence += 1
            report['states'][name] = {'state': target, 'samples': samples}
            report['batch_composite_backgrounds'][name] = {
                'policy': composite.POLICY, 'mode': mode, 'state': name,
                'status': 'CAPTURED_DYNAMIC_BACKGROUND', 'process_pid': 17,
                'frame_hwnd': 101, 'target_hwnd': 102,
                'sequence_start': start, 'sequence_end': sequence,
                'samples': [sample['file'] for sample in samples],
                'before': copy.deepcopy(frame), 'after': copy.deepcopy(frame)}
        return folder, report, raw

    with mock.patch.object(ui, 'read_capture', ordinary.decode), \
         mock.patch.object(ui.subprocess, 'Popen', side_effect=AssertionError('no product launch in portable controls')) as launch:
        pair_root = out / 'synthetic-pair'
        left_folder, left, left_raw = fixture(pair_root, 'original')
        right_folder, right, right_raw = fixture(pair_root, 'native', timing='0.02', color=1)
        name = 'batch-completion-notice'
        def valid_pair():
            result = composite.compare_pair(pair_root, 'batch-complete', name, [left, right], [left_raw, right_raw])
            assert result['complete_rgb_equal'] is False and result['cross_process_full_rgb_claimed'] is False
            assert result['foreground_control_contract'] == result['background_static_controls'] == 'EXACT'
        accept('literal-different-final-logs-and-whole-images-retained', valid_pair)

        for mode in ('batch-stop', 'batch-drop-complete'):
            folder, report, _ = fixture(out / ('synthetic-' + mode), 'original', mode)
            accept(mode + '-declared-inventory', lambda folder=folder, report=report:
                   composite.verify_report(folder, report, ui=ui))

        variants = {}
        bad = copy.deepcopy(left); del bad['batch_composite_backgrounds']
        variants['old-artifact-without-fresh-owner-proof'] = bad
        bad = copy.deepcopy(left); bad['batch_composite_backgrounds']['undeclared-state'] = {}
        variants['undeclared-extra-composite'] = bad
        bad = copy.deepcopy(left); bad['batch_composite_backgrounds'][name]['after']['children'][0]['text'] += 'changed'
        variants['owner-state-changed-around-triple'] = bad
        bad = copy.deepcopy(left); bad['batch']['final_log'] = ui.digest(b'forged log')
        variants['literal-final-log-identity-mismatch'] = bad
        bad = copy.deepcopy(left); bad['batch_composite_backgrounds'][name]['samples'][0] = 'records/p7-desktop-000003.bin'
        variants['capture-link-from-another-state'] = bad
        bad = copy.deepcopy(left); bad['batch_composite_backgrounds'][name]['process_pid'] += 1
        variants['foreign-process-identity'] = bad
        bad = copy.deepcopy(left); bad['batch_composite_backgrounds'][name]['frame_hwnd'] += 2
        variants['missing-visible-owner'] = bad
        bad = copy.deepcopy(left); bad['batch_composite_backgrounds'][name]['sequence_end'] += 1
        variants['four-samples-instead-of-fixed-three'] = bad
        for label, report in variants.items():
            reject(label, lambda report=report: composite.verify_report(left_folder, report, ui=ui))

        bad = copy.deepcopy(right)
        for side in ('before', 'after'):
            bad['batch_composite_backgrounds'][name][side]['children'][2]['text'] = 'changed static label'
        reject('background-static-control-difference', lambda: composite.compare_pair(
            pair_root, 'batch-complete', name, [left, bad], [left_raw, right_raw]))
        reject('unbound-comparison-raster', lambda: composite.compare_pair(
            pair_root, 'batch-complete', name, [left, right], [left_raw, left_raw]))

        folder, report, raw = fixture(out / 'synthetic-unstable', 'original')
        sample = report['states'][name]['samples'][2]
        changed = raw[:-1] + bytes([raw[-1] ^ 1])
        (folder / sample['file']).write_bytes(changed); sample['raw'] = ui.digest(changed)
        reject('one-byte-within-role-instability', lambda: composite.verify_report(folder, report, ui=ui))

        def no_reclassification():
            assert composite.compare_pair(None, 'file-drop', name, None, None) is None
            assert composite.compare_pair(None, 'batch-complete', 'batch-configured', None, None) is None
            assert ui.dynamic_composite_pair(None, 'batch-complete', name, None, None) is None
        accept('all-other-states-and-historical-P44-remain-exact', no_reclassification)

        pairs = [{'mode': mode, 'state': state, 'policy': composite.POLICY,
                  'status': 'DYNAMIC_COMPOSITE_OBSERVED', 'cross_process_full_rgb_claimed': False,
                  'complete_rgb_equal': False, 'foreground_control_contract': 'EXACT',
                  'background_static_controls': 'EXACT'} for mode, state in composite.EXPECTED_PAIRS]
        summary = {'comparison': 'EXACT_STATIC_DESKTOP_RGB_AND_DYNAMIC_BATCH_COMPOSITES',
                   'counts': {'scenarios': 18, 'states': 272, 'complete_pixel_pairs': 268,
                              'dynamic_composite_pairs': 4}, 'dynamic_composites': pairs}
        accept('explicit-268-plus-four-coverage', lambda: composite.verify_summary(summary))
        bad = copy.deepcopy(summary); bad['counts']['complete_pixel_pairs'] = 267
        reject('missing-static-pixel-pair', lambda: composite.verify_summary(bad))
        bad = copy.deepcopy(summary); bad['dynamic_composites'][0]['state'] = 'batch-configured'
        reject('another-state-cannot-be-made-dynamic', lambda: composite.verify_summary(bad))

        # Exercise the actual capture wrapper with a fake observation boundary.
        folder, report, _ = fixture(out / 'synthetic-capture-wrapper', 'original')
        retained = copy.deepcopy(report['batch_composite_backgrounds'][name])
        del report['batch_composite_backgrounds']
        calls = []
        probe = SimpleNamespace(report=report, folder=folder, sequence=0, process=SimpleNamespace(pid=17),
            frame=lambda: 101, own=lambda hwnd: hwnd,
            state=lambda hwnd: copy.deepcopy(retained['before']))
        probe.g = SimpleNamespace(menu=lambda hwnd: 1, enabled=lambda hwnd: False,
                                  klass='klass', title='title',
                                  txt=lambda kind, hwnd: '#32770' if kind == 'klass' else 'JPEGsnoop')
        def captured(window, state_name):
            calls.append((window, state_name)); probe.sequence += 3
        accept('actual-wrapper-keeps-one-original-three-sample-capture',
               lambda: composite.capture(probe, 102, name, captured))
        assert calls == [(102, name)] and report['batch_composite_backgrounds'][name]['status'] == 'CAPTURED_DYNAMIC_BACKGROUND'
        del report['batch_composite_backgrounds']
        probe.sequence = 0
        def broken(window, state_name):
            raise AssertionError('synthetic capture failure')
        reject('actual-wrapper-retains-capture-failure', lambda: composite.capture(probe, 102, name, broken))
        assert report['batch_composite_backgrounds'][name]['status'] == 'FAIL'
        assert 'synthetic capture failure' in report['batch_composite_backgrounds'][name]['error']
        assert launch.call_count == 0
    result = {'status': 'PASS_PORTABLE_COMPOSITE_CONTRACT_ONLY', 'windows_execution': False,
              'product_launches': 0, 'real_desktop_captures': 0,
              'existing_batch_output_validators_executed': False,
              'cases': cases, 'count': len(cases)}
    ui.save(out / 'preflight.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.out)
    print(json.dumps({key: result[key] for key in ('status', 'count', 'windows_execution')}))
