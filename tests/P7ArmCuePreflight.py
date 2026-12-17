#!/usr/bin/env python3
"""Portable checks of the new passive adapter; no product, registry or GUI execution."""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import importlib
import inspect
import json
from pathlib import Path
import sys
import tempfile
import types

import P7ArmCueDiagnostic as diagnostic

CONTROLLER = {'bytes': 76237, 'sha256': '9ab439d37f1ba56d41cba34dacf69dc918abe3d399863eb44fc8535bd5da0ffc'}


def run(source_root):
    record = {'status': 'FAIL', 'scope': 'PORTABLE_ARM_CUE_ADAPTER_ONLY',
              'release_ready': False, 'product_launches': 0, 'Win32_calls': 0,
              'registry_operations': 0, 'compiler_invocations': 0, 'checks': []}
    controller = Path(diagnostic.__file__).resolve()
    diagnostic.require(diagnostic.file_info(controller) == CONTROLLER, 'exact reviewed diagnostic source')
    context = diagnostic.binding(source_root)
    ordinary = diagnostic.support(source_root, install_probe=False)
    plan = diagnostic.load(diagnostic.PLAN)
    sources_before = {str(Path(source_root) / name): value for name, value in context['support_source'].items()}
    sources_before.update({str(diagnostic.DIAG_ROOT / name): value for name, value in context['controller_source'].items()})
    for path in (controller, Path(__file__).resolve()):
        ast.parse(path.read_bytes(), filename=str(path))
    diagnostic.require(inspect.getsource(diagnostic.run_phases) == inspect.getsource(ordinary.run_phases),
                       'literal existing full-cohort orchestration; only module entrypoint resolves to this wrapper')
    diagnostic.require(diagnostic.ExternalProbe is ordinary.ExternalProbe and ordinary.ui.Probe is ordinary.ExternalProbe,
                       'portable import did not install a Win32 observation adapter')
    record['source'] = {key: value for key, value in context.items() if key not in ('support_source', 'controller_source')}
    record['source_counts'] = {'unchanged_original': len(context['support_source']), 'diagnostic': len(context['controller_source'])}
    record['controller'] = CONTROLLER

    def no_execution(event, args):
        if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn'):
            raise AssertionError('portable pure checks attempted an external process: ' + event)
        if event == 'ctypes.dlopen':
            raise AssertionError('portable pure checks attempted a dynamic Win32 library')
    # Git is used above only to read the two actual source checkouts. Everything
    # below tests pure validators or a synthetic capture callback, never a PE.
    sys.addaudithook(no_execution)

    def accept(name, action):
        action()
        record['checks'].append({'name': name, 'expectation': 'ACCEPT', 'observed': 'ACCEPT'})

    def reject(name, action):
        try:
            action()
        except (AssertionError, KeyError, TypeError, ValueError) as error:
            record['checks'].append({'name': name, 'expectation': 'REJECT', 'observed': 'REJECT',
                                     'exception': type(error).__name__})
        else:
            raise AssertionError('invalid evidence accepted: ' + name)

    def plan_change(name, mutation):
        value = copy.deepcopy(plan); mutation(value)
        reject(name, lambda: diagnostic.check_plan(value))

    accept('exact_8phase_18mode_38start_plan', lambda: diagnostic.check_plan(plan))
    plan_change('no_omitted_prior_modeless_phase', lambda p: p['phases'].pop('dirty-modeless-owner'))
    plan_change('no_shortened_route_start_count', lambda p: p['route_counts'].__setitem__('application_starts', 36))
    plan_change('no_different_target_mode', lambda p: p.__setitem__('target_mode', 'batch-drop-stop'))
    plan_change('no_extra_passive_reads', lambda p: p['counts'].__setitem__('wm_queryuistate', 42))
    plan_change('no_extended_preparation_deadline', lambda p: p.__setitem__('preparation_seconds', 61))
    plan_change('no_changed_retained_PE', lambda p: p['executables']['build/native/JPEGsnoop.exe'].__setitem__('sha256', '0' * 64))
    plan_change('no_release_admission', lambda p: p.__setitem__('release_ready', True))
    plan_change('no_unbounded_stdout', lambda p: p['stdout_limits'].__setitem__('bytes', 8 * 1024**2))
    accept('only_target_process_preparation_selected', lambda: diagnostic.require(
        diagnostic.cue_target({'mode': 'process-shell-preparation', 'editing_mode': 'batch-drop-complete'})
        and not diagnostic.cue_target({'mode': 'batch-drop-complete'})
        and all(not diagnostic.cue_target({'mode': 'process-shell-preparation', 'editing_mode': mode})
                for mode in ordinary.ui.MODES if mode != 'batch-drop-complete'),
        'passive adapter must not change earlier history'))

    process = {'pid': 4242, 'creation_filetime': 134419149735041445}
    targets = [
        {'name': 'frame', 'hwnd': 100, 'class': 'Afx:retained-frame', 'id': 0},
        {'name': 'dialog', 'hwnd': 200, 'class': '#32770', 'id': 0},
        {'name': 'filename-label', 'hwnd': 201, 'class': 'Static', 'id': 1090},
        {'name': 'open-button', 'hwnd': 202, 'class': 'Button', 'id': 1},
    ]
    packet = {'schema': diagnostic.CUE_SCHEMA, 'clock': 'monotonic_seconds', 'status': 'COMPLETE_PASSIVE_READ',
        'process': process, 'no_setters': True, 'zero_ui_state_is_valid': True, 'deadline': 70.0,
        'started': 10.0, 'finished': 11.0, 'queries': []}
    for index, target in enumerate(targets):
        started = 10.1 + index * .1
        identity = {'hwnd': target['hwnd'], 'is_window_before': True, 'is_window_after': True,
                    'pid': process['pid'], 'thread': 900}
        packet['queries'].append({**target, 'before': dict(identity), 'after': dict(identity),
            'started': started, 'call_started': started + .01, 'call_finished': started + .02,
            'finished': started + .03, 'timeout_ms': 500, 'message': 0x129, 'wparam': 0,
            'lparam': 0, 'send_flags': 2, 'transport_result': 1, 'transport_succeeded': True,
            'result': 0, 'hide_focus': False, 'hide_accelerators': False, 'active': False,
            'unknown_bits': 0, 'last_error': 0})
    packet['keyboard_cues'] = {'action': 0x100a, 'ui_param': 0, 'flags': 0,
        'started': 10.6, 'finished': 10.7, 'api_result': 1, 'success': True,
        'value': 0, 'value_valid': True, 'value_is_true': False, 'last_error': 0}

    def verify(value):
        return diagnostic.verify_passive_packet(value, targets, process, 'monotonic_seconds', 70.0)

    def packet_change(name, mutation):
        value = copy.deepcopy(packet); mutation(value)
        reject(name, lambda: verify(value))

    accept('zero_WM_result_and_FALSE_SPI_value_are_valid', lambda: verify(packet))
    def unknown():
        value = copy.deepcopy(packet); row = value['queries'][0]
        row.update(result=19, hide_focus=True, hide_accelerators=True, active=False, unknown_bits=16)
        verify(value)
    accept('unknown_query_bits_are_retained_not_selected', unknown)
    packet_change('WM_transport_failure', lambda p: p['queries'][0].update(transport_result=0))
    packet_change('foreign_process_before', lambda p: p['queries'][0]['before'].update(pid=4243))
    packet_change('thread_changed_after', lambda p: p['queries'][0]['after'].update(thread=901))
    packet_change('different_creation_identity', lambda p: p.__setitem__('process', {**process, 'creation_filetime': process['creation_filetime'] + 1}))
    packet_change('WM_CHANGEUISTATE_is_never_a_passive_read', lambda p: p['queries'][0].update(message=0x127))
    packet_change('nonzero_message_parameters', lambda p: p['queries'][0].update(wparam=1))
    packet_change('missing_fixed_target', lambda p: p['queries'].pop())
    packet_change('query_after_original_deadline', lambda p: p.update(finished=70.0))
    packet_change('timeout_exceeds_remaining_budget', lambda p: p['queries'][0].update(timeout_ms=70000))
    packet_change('SPI_failure_is_not_FALSE_output', lambda p: p['keyboard_cues'].update(api_result=0))
    packet_change('query_retained_error_is_not_success', lambda p: p['queries'][0].update(error='retained API failure'))
    packet_change('no_setter_claim_must_be_true', lambda p: p.update(no_setters=False))

    metadata = {'state': 'open-2-initial', 'target_hwnd': 200,
        'frame_metadata': {'hwnd': 100, 'class': 'Afx:retained-frame', 'id': 0},
        'dialog_metadata': {'hwnd': 200, 'class': '#32770', 'id': 0, 'owner_hwnd': 100},
        'children_metadata': [
            {'hwnd': 201, 'class': 'Static', 'id': 1090, 'visible': True},
            {'hwnd': 202, 'class': 'Button', 'id': 1, 'visible': True}],
        'enumeration': {'limit': 128, 'overflow': False, 'hwnds': [201, 202]}}
    accept('fixed_visible_metadata_targets', lambda: diagnostic.require(
        diagnostic.packet_targets(metadata) == targets, 'exact fixed target selection'))

    def meta_change(name, mutation):
        value = copy.deepcopy(metadata); mutation(value)
        reject(name, lambda: diagnostic.packet_targets(value))

    meta_change('foreign_dialog_owner', lambda p: p['dialog_metadata'].update(owner_hwnd=999))
    meta_change('child_enumeration_overflow', lambda p: p['enumeration'].update(overflow=True))
    meta_change('hidden_filename_target', lambda p: p['children_metadata'][0].update(visible=False))
    def ambiguous(p):
        p['children_metadata'].append({'hwnd': 203, 'class': 'Static', 'id': 1090, 'visible': True})
        p['enumeration']['hwnds'].append(203)
    meta_change('ambiguous_filename_target', ambiguous)
    meta_change('metadata_inventory_mismatch', lambda p: p['enumeration']['hwnds'].reverse())

    for name in ('../report.json', 'C:/outside.json', '/absolute.json', 'folder\\report.json'):
        reject('bounded_relative_path_' + name, lambda name=name: diagnostic.safe_name(name))

    class CaptureBase:
        def capture(self, window, name):
            self.base_calls.append((window, name))
            if self.fail_capture:
                raise ValueError('synthetic retained capture failure')
            self.sequence += 3
            return 'existing-capture-result'

    probe_class = diagnostic.make_passive_probe(CaptureBase)
    with tempfile.TemporaryDirectory(prefix='jpegsnoop-arm-passive-preflight-') as temporary:
        def new_probe(enabled=True, fail=False):
            # Only the new ordering adapter is tested; the constructor and all
            # real Win32 APIs are intentionally not instantiated on this host.
            probe = object.__new__(probe_class)
            probe.cue_enabled, probe.fail_capture = enabled, fail
            probe.sequence, probe.base_calls = 0, []
            probe.cue_path = Path(temporary) / 'sidecar.json'
            probe.cue_record = {'status': 'COLLECTING', 'packets': []}
            def read(self, window, state, boundary):
                self.cue_record['packets'].append({'state': state, 'boundary': boundary, 'sequence': self.sequence})
            probe.cue_read = types.MethodType(read, probe)
            return probe

        def untouched():
            probe = new_probe(enabled=False)
            value = probe.capture(100, 'some-existing-nontarget-state')
            diagnostic.require(value == 'existing-capture-result' and probe.base_calls == [(100, 'some-existing-nontarget-state')]
                and probe.cue_record['packets'] == [], 'no passive query on any unselected capture')
        accept('unselected_existing_capture_is_single_unchanged_call', untouched)

        def ordered():
            probe = new_probe()
            for state in diagnostic.TARGET_STATES:
                diagnostic.require(probe.capture(100, state) == 'existing-capture-result', 'original return retained')
            diagnostic.require(len(probe.base_calls) == 4 and probe.sequence == 12
                and [(row['state'], row['boundary'], row['sequence']) for row in probe.cue_record['packets']] ==
                [(state, boundary, index * 3 + (3 if boundary == 'after' else 0))
                 for index, state in enumerate(diagnostic.TARGET_STATES) for boundary in ('before', 'after')]
                and probe.cue_record['status'] == 'COMPLETE_FIXED_PASSIVE_READS',
                'exact query bracket; no extra capture/retry')
        accept('four_existing_capture_calls_eight_ordered_packets', ordered)

        probe = new_probe()
        reject('cannot_start_at_second_Open', lambda: probe.capture(200, 'open-2-initial'))
        diagnostic.require(probe.base_calls == [] and probe.cue_record['packets'] == [], 'wrong order does not act')

        def capture_failure():
            probe = new_probe(fail=True)
            try:
                probe.capture(100, 'frame-before')
            except ValueError as error:
                diagnostic.require(str(error) == 'synthetic retained capture failure'
                    and probe.base_calls == [(100, 'frame-before')]
                    and len(probe.cue_record['packets']) == 1 and probe.cue_record['status'] == 'FAIL'
                    and 'capture_error' in diagnostic.load(probe.cue_path),
                    'original capture failure retained without retry or after query')
            else: raise AssertionError('capture failure was hidden')
        accept('retained_capture_error_propagates_and_is_saved', capture_failure)

    diagnostic.require(all(diagnostic.file_info(Path(path)) == value for path, value in sources_before.items()),
                       'no checked-out source bytes changed during portable controls')
    record['counts'] = {'accept': sum(row['expectation'] == 'ACCEPT' for row in record['checks']),
                        'reject': sum(row['expectation'] == 'REJECT' for row in record['checks'])}
    record['status'] = 'PASS_PORTABLE_SOURCE_AND_SYNTHETIC_ADAPTER_CHECKS'
    record['runtime_cue_efficacy_not_tested'] = True
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', required=True, type=Path)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args()
    result = run(args.source_root.resolve())
    diagnostic.save(args.report.resolve(), result)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    raise SystemExit(main())
