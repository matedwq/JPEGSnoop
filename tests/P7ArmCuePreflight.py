#!/usr/bin/env python3
"""Portable source, fixed-input admission and passive adapter checks; no Win32 or PE."""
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

CONTROLLER = {'bytes': 86580, 'sha256': 'de9627495de10326ede853f766e744d625a7fada07cb26233a1a1a3fa10f79b3'}


def mouse_revision_checks(context, ordinary, plan, accept, reject):
    """Synthetic source/admission and callback-lifetime checks; no Win32 or PE."""
    retained = context['retained_support_source']
    current = context['controller_source']
    support = context['support_source']
    accept('current_875_unchanged_2_reviewed_5_added_source_contract',
           lambda: diagnostic.check_support_sources(retained, current, support))

    def changed_source(name, mutate):
        first, second = copy.deepcopy(current), copy.deepcopy(support)
        mutate(first, second)
        reject(name, lambda: diagnostic.check_support_sources(retained, first, second))

    shell = 'tests/P7ShellEnvironment.py'
    unchanged = next(name for name in retained if name not in diagnostic.SUPPORT_REVISIONS)
    def same_change(first, second, name, value):
        first[name] = copy.deepcopy(value)
        second[name] = copy.deepcopy(value)
    changed_source('retained_old_Shell_cannot_claim_current_mouse_fixture',
                   lambda a, b: same_change(a, b, shell, retained[shell]))
    changed_source('unrelated_baseline_change_rejected',
                   lambda a, b: same_change(a, b, unchanged, {'bytes': 1, 'sha256': '0' * 64}))
    changed_source('arbitrary_Shell_change_rejected',
                   lambda a, b: same_change(a, b, shell, {'bytes': 1, 'sha256': '0' * 64}))
    changed_source('physical_support_checkout_mismatch_rejected',
                   lambda a, b: b.__setitem__(shell, retained[shell]))
    def missing(first, second):
        first.pop(diagnostic.NEW_FILES[0])
        second.pop(diagnostic.NEW_FILES[0])
    changed_source('missing_declared_diagnostic_addition_rejected', missing)
    changed_source('undeclared_diagnostic_addition_rejected',
                   lambda a, b: same_change(a, b, 'tests/undeclared-extra.py', {'bytes': 0, 'sha256': '0' * 64}))

    def plan_change(name, mutate):
        value = copy.deepcopy(plan)
        mutate(value)
        reject(name, lambda: diagnostic.check_plan(value))
    plan_change('missing_one_fixed_mouse_role_rejected',
                lambda p: p['fixed_input_precondition'].__setitem__('completed_caption_calls', 11))
    plan_change('missing_Shell_mode_in_input_policy_rejected',
                lambda p: p['fixed_input_precondition']['modes'].pop())
    plan_change('old_no_added_input_claim_rejected',
                lambda p: p.__setitem__('no_added_inputs_waits_retries', True))

    def exact_suffix():
        # The historical metadata prefix is replaced explicitly. Every actual
        # ordinary capture/scene/backend/Shell/caret predicate after it remains.
        original = inspect.getsource(ordinary.verify_build)
        adapter = inspect.getsource(diagnostic.diagnostic_verify_build)
        marker = '    for phase in ui.PHASES:\n'
        diagnostic.require(original.count(marker) == adapter.count(marker) == 1,
                           'one complete ordinary validation suffix')
        source = original[original.index(marker):].rstrip()
        adapted = adapter[adapter.index(marker):].rstrip()
        adapted = adapted.replace('shell_environment.verify(ordinary, out, ui.PHASES)',
                                  'shell_environment.verify(sys.modules[__name__], out, ui.PHASES)')
        diagnostic.require(source == adapted, 'complete ordinary suffix preserved with explicit actual API object')
        body = inspect.getsource(ordinary.ui.compare)
        diagnostic.require(body.count('verify_build(out, arch)') == 1,
                           'one ordinary comparator build-admission callback')
    accept('actual_diagnostic_adapter_retains_entire_ordinary_validation_suffix', exact_suffix)

    def comparison_lifetime(mode):
        # Only this comparison callback is synthetic. The actual wrapper runs,
        # writes its receipt, and must restore the callback even after failure.
        # It does not execute diagnostic_verify_build, ui.compare or any PE.
        def original_verifier(*args):
            raise AssertionError('synthetic callback must not execute a build verifier')
        def unexpected_verifier(*args):
            raise AssertionError('unapproved synthetic callback must not execute')
        before = unexpected_verifier if mode == 'unapproved' else original_verifier
        fake_ui = types.SimpleNamespace(verify_build=before)
        calls = []
        def compare(out, arch):
            calls.append((out, arch))
            diagnostic.require(fake_ui.verify_build is diagnostic.diagnostic_verify_build,
                               'actual wrapper installed only its declared adapter')
            if mode == 'error':
                fake_ui.verify_build = unexpected_verifier
                raise ValueError('synthetic comparator failure after adapter installation')
            return {'scope': 'SYNTHETIC_CALLBACK_ONLY', 'product_launches': 0}
        fake_ui.compare = compare
        fake_ordinary = types.SimpleNamespace(ui=fake_ui, verify_build=original_verifier)
        actual_ordinary = diagnostic.ordinary
        try:
            diagnostic.ordinary = fake_ordinary
            with tempfile.TemporaryDirectory(prefix='jpegsnoop-arm-mouse-comparison-preflight-') as directory:
                out = Path(directory)
                value = diagnostic.ordinary_comparison(out, context)
                diagnostic.require(fake_ui.verify_build is before and value['verify_build_restored'] is True,
                                   'previous callback restored, including exception and rejected admission')
                diagnostic.require(diagnostic.load(out / 'ordinary-comparison.json') == value
                    and value['source'] == diagnostic.SOURCE and value['qualification_claim'] is False
                    and value['scope'] == 'CURRENT_INPUT_RETAINED_PE_DIAGNOSTIC_ONLY'
                    and value['support_commit'] == context['support_commit']
                    and value['support_tree'] == context['support_tree']
                    and value['support_revision'] == context['support_revision']
                    and value['fixed_input_precondition'] == diagnostic.MOUSE_INPUT_POLICY,
                    'actual saved diagnostic receipt keeps old PE/current support distinction')
                if mode == 'pass':
                    diagnostic.require(value['status'] == 'PASS' and len(calls) == 1
                        and value['result'] == {'scope': 'SYNTHETIC_CALLBACK_ONLY', 'product_launches': 0},
                        'one synthetic callback result is retained')
                elif mode == 'error':
                    diagnostic.require(value['status'] == 'FAIL' and len(calls) == 1
                        and value['exception_type'] == 'ValueError'
                        and 'synthetic comparator failure after adapter installation' in value['error'],
                        'comparator error remains failed and is saved')
                else:
                    diagnostic.require(mode == 'unapproved' and value['status'] == 'FAIL'
                        and calls == [] and value['exception_type'] == 'AssertionError'
                        and 'ordinary verifier must be intact' in value['error'],
                        'unexpected prior callback prevents comparator execution')
        finally:
            diagnostic.ordinary = actual_ordinary
        diagnostic.require(diagnostic.ordinary is actual_ordinary, 'actual ordinary module restored')
    accept('actual_comparison_wrapper_restores_callback_on_synthetic_success',
           lambda: comparison_lifetime('pass'))
    accept('actual_comparison_wrapper_retains_synthetic_failure_and_restores_callback',
           lambda: comparison_lifetime('error'))
    accept('unapproved_prior_callback_blocks_comparison_without_replacement_leak',
           lambda: comparison_lifetime('unapproved'))


def run(source_root):
    record = {'status': 'FAIL', 'scope': 'PORTABLE_ARM_FIXED_MOUSE_INPUT_AND_PASSIVE_ADAPTER_ONLY',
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
    record['source'] = {key: value for key, value in context.items() if key not in ('retained_support_source', 'support_source', 'controller_source')}
    record['source_counts'] = {'retained_baseline': len(context['retained_support_source']),
                               'unchanged_baseline': context['support_revision']['unchanged_baseline_files'],
                               'modified_baseline': len(diagnostic.SUPPORT_REVISIONS),
                               'current_support': len(context['support_source']), 'diagnostic': len(context['controller_source'])}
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

    mouse_revision_checks(context, ordinary, plan, accept, reject)

    diagnostic.require(all(diagnostic.file_info(Path(path)) == value for path, value in sources_before.items()),
                       'no checked-out source bytes changed during portable controls')
    record['counts'] = {'accept': sum(row['expectation'] == 'ACCEPT' for row in record['checks']),
                        'reject': sum(row['expectation'] == 'REJECT' for row in record['checks'])}
    diagnostic.require(len(record['checks']) == 52 and record['counts'] == {'accept': 13, 'reject': 39},
                       'all 38 inherited and 14 focused portable controls completed')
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
