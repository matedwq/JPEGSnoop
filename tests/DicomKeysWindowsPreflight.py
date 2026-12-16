"""Portable controller guards only: no C++ build, Windows EXE or timing run."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys

import DicomKeysWindows as d


def retained_command_guards(report, reject):
    path = d.SUPPORT / 'retained-compiler-commands-49831797618.json'
    fixture = d.read(path)
    assert fixture['run_id'] == 49831797618 and fixture['run_attempt'] == 1
    assert fixture['source_commit'] == '185d30c22db976b1b0565c119bc9cbc7f556ee11'
    assert set(fixture['architectures']) == {'x64', 'ARM64'}

    def pair(roles):
        results = {role: d.normalized_timed_commands({'compiled': row['compiled']},
                    row['compile_commands'], row['work']) for role, row in roles.items()}
        assert results['A'] == results['B'], 'Different compiler policy must remain visible'
        return results

    def change(row, function):
        receipt = row['compiled'][d.CALLER]
        for kind in ('command', 'executed_command'):
            receipt[kind] = function(receipt[kind])
        selected, = [entry for entry in row['compile_commands'] if entry['file'].endswith('/' + d.CALLER)]
        selected['command'] = receipt['command']
        return selected

    def object_operand(command, function):
        # The frozen failing commands all use this literal unquoted form.
        # Variants below are independent syntax guards, not runtime evidence.
        before, tail = command.split(' /Fo', 1)
        operand, after = tail.split(' ', 1)
        return before + ' ' + function(operand) + ' ' + after

    positives = []
    for architecture, evidence in fixture['architectures'].items():
        original = evidence['roles']
        pair(original)
        positives.append(architecture + ': retained commands')
        for label, transform in (
            ('quoted object value', lambda text: object_operand(text, lambda value: '/Fo"' + value + '"')),
            ('quoted whole object option', lambda text: object_operand(text, lambda value: '"/Fo' + value + '"')),
            ('forward-slash object path', lambda text: object_operand(text, lambda value: '/Fo' + value.replace('\\', '/'))),
            ('quoted compiler input', lambda text: text.rsplit(' -c ', 1)[0] + ' -c "' + text.rsplit(' -c ', 1)[1] + '"')):
            altered = copy.deepcopy(original)
            for row in altered.values():
                change(row, transform)
            pair(altered)
            positives.append(architecture + ': ' + label)
        altered = copy.deepcopy(original)
        for receipt in altered['B']['compiled'].values():
            prefix, remainder = receipt['executed_command'].split('] ', 1)
            total = prefix.split('/')[1]
            receipt['executed_command'] = '[1/' + total + '] ' + remainder
        pair(altered)
        positives.append(architecture + ': different valid Ninja progress indices')
        for label in ('changed optimization', 'changed compiler', 'changed input',
                      'object outside target', 'wrong declared output', 'duplicate Fo',
                      'executed-only compiler', 'executed-only extra optimization',
                      'executed-only showIncludes removal', 'invalid Ninja progress',
                      'role-local compiler must not normalize', 'option value must not normalize'):
            altered = copy.deepcopy(original)
            row = altered['B']
            if label == 'changed optimization':
                change(row, lambda text: text.replace(' /O2 ', ' /O1 '))
            elif label == 'changed compiler':
                compiler = row['compiled'][d.CALLER]['command'].split('"')[1]
                change(row, lambda text: text.replace(compiler, 'C:\\OtherCompiler\\cl.exe'))
            elif label == 'changed input':
                change(row, lambda text: text.rsplit(' -c ', 1)[0] + ' -c ' + row['work'] + '\\source\\tests\\Wrong.cpp')
            elif label == 'object outside target':
                selected = change(row, lambda text: object_operand(text, lambda value: '/Fo..\\..\\outside.obj'))
                selected['output'] = 'D:/outside.obj'
            elif label == 'wrong declared output':
                selected, = [entry for entry in row['compile_commands'] if entry['file'].endswith('/' + d.CALLER)]
                selected['output'] += '.wrong'
            elif label == 'duplicate Fo':
                change(row, lambda text: text + ' /Foextra.obj')
            elif label.startswith('executed-only') or label == 'invalid Ninja progress':
                receipt = row['compiled'][d.CALLER]
                command = receipt['executed_command']
                if label == 'executed-only compiler':
                    compiler = receipt['command'].split('"')[1]
                    command = command.replace(compiler, 'C:\\OtherActualCompiler\\cl.exe')
                elif label == 'executed-only extra optimization':
                    command += ' /O1'
                elif label == 'executed-only showIncludes removal':
                    command = command.replace(' /showIncludes ', ' ')
                else:
                    command = '[3/2] ' + command.split('] ', 1)[1]
                receipt['executed_command'] = command
            else:
                # Change both roles to prove that a global work-prefix rewrite
                # cannot conceal a role-local compiler or unrelated option.
                for row in altered.values():
                    if label.startswith('role-local'):
                        compiler = row['compiled'][d.CALLER]['command'].split('"')[1]
                        change(row, lambda text, row=row, compiler=compiler: text.replace(compiler, row['work'] + '\\cl.exe'))
                    else:
                        change(row, lambda text, row=row: text + ' -DVALUE=' + row['work'] + '\\unrelated')
            reject(architecture + ': ' + label, lambda altered=altered: pair(altered))
    report['retained_command_guards'] = {'fixture': d.identity(path), 'positive_syntax_cases': positives,
        'actual_runtime_invocations': 0, 'historical_run_status': 'FAIL_PRESERVED_BEFORE_PRODUCT_EXECUTION'}


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {'status': 'RUNNING', 'windows_product_processes': 0, 'timing_processes': 0,
              'whole_chain_runtime_positives': 0, 'guards': [], 'release_ready': False}

    def reject(label, function):
        try:
            function()
        except (AssertionError, ValueError, KeyError):
            report['guards'].append({'name': label, 'rejected': True})
        else:
            raise AssertionError('Negative was accepted: ' + label)

    manifest, plan = d.freeze()
    expected = d.expected_answers()
    assert len(expected) == 7988
    for relative, row in plan['source_basis'].items():
        assert d.identity(d.ROOT / relative) == row
    assert d.identity(d.SUPPORT / 'production.patch') == plan['production_patch']
    assert d.identity(d.SUPPORT / 'NativeR5TablesCli.overlay.cpp') == plan['common_caller_overlay']
    source = out / 'patch-source'
    source.mkdir()
    for relative in d.PRODUCTION:
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(d.git('show', d.BASE + ':' + relative))
    cp = subprocess.run(['git', 'apply', '--check', str(d.SUPPORT / 'production.patch')],
                        cwd=source, capture_output=True, check=True)
    assert cp.stdout == cp.stderr == b''
    cp = subprocess.run(['git', 'apply', str(d.SUPPORT / 'production.patch')],
                        cwd=source, capture_output=True, check=True)
    assert cp.stdout == cp.stderr == b''
    assert d.tree_inventory(source) == {path: row['B'] for path, row in plan['production_sources'].items()}
    report['exact_patch_application'] = d.tree_inventory(source)
    # A real Python child exits 7. This tests faithful transport, not an invented
    # CompletedProcess and not a product execution or performance observation.
    command = [sys.executable, '-c', 'import sys;print("observer-control");sys.exit(7)']
    original_run = subprocess.run
    captured = []
    forward = d.forwarder(original_run, [(command, 'guard-child')], captured.append)
    completed = forward(command, capture_output=True, timeout=180)
    assert completed.returncode == 7 and d.unblob(captured[0]['stdout']) == completed.stdout
    assert completed.stderr == d.unblob(captured[0]['stderr']) == b''
    assert subprocess.run is original_run and captured[0]['returncode'] == 7
    reject('unexpected extra original invocation', lambda: forward(command, capture_output=True, timeout=180))
    wrong = d.forwarder(original_run, [(command, 'guard-child')], captured.append)
    reject('changed original subprocess kwargs', lambda: wrong(command, capture_output=True, timeout=179))
    reject('changed original argv', lambda: wrong(command + ['extra'], capture_output=True, timeout=180))
    report['real_python_transport_control'] = captured[0]
    # In-memory guard fixtures are explicitly synthetic, never qualified raw.
    rows = []
    for observation, (block, position, role) in enumerate(d.balanced_plan()):
        for repeat in range(d.REPEATS):
            index = len(rows)
            rows.append({'index': index, 'observation': observation, 'block': block,
                'position': position, 'role': role, 'repeat': repeat, 'status': 'COMPLETED',
                'returncode': 0, 'stdout': d.blob(b''), 'stderr': d.blob(b''),
                'output': d.blob(b'0.010000000000 695458500\n'), 'outer_seconds': 0.02,
                'phase_offset_before': index * 0.03, 'phase_offset_after': index * 0.03 + 0.02,
                'timeout_seconds': 10})
    good = d.balanced_rows(rows)
    assert good['analysis']['status'] == 'PASS' and good['timed_processes'] == 7200
    report['synthetic_plan_checks'] = {'observations': 36, 'processes': 7200, 'counts_only': True}
    reject('missing fixed invocation', lambda: d.balanced_rows(rows[:-1]))
    def mutated(key, value, index=300):
        changed = copy.deepcopy(rows)
        changed[index][key] = value
        d.balanced_rows(changed)
    for label, key, value in (
        ('wrong role', 'role', 'H'), ('duplicate raw index', 'index', 299),
        ('wrong repeat', 'repeat', 1), ('unknown stdout', 'stdout', d.blob(b'unknown\n')),
        ('unknown stderr', 'stderr', d.blob(b'unknown\n')), ('failed real child', 'returncode', 1),
        ('wrong checksum', 'output', d.blob(b'0.010000000000 695458501\n')),
        ('nonfinite time', 'output', d.blob(b'nan 695458500\n')),
        ('zero time', 'output', d.blob(b'0.000000000000 695458500\n')),
        ('changed timeout', 'timeout_seconds', 11),
        ('backward process clock', 'phase_offset_before', 0),
        ('exceeded whole phase', 'phase_offset_after', 1801)):
        reject(label, lambda key=key, value=value: mutated(key, value))
    original = {'status': 'PASS'}
    analysis = good['analysis']
    assert d.outcome(original, analysis, 14920)['eligible_for_adoption_review'] is False
    faster = dict(analysis, candidate_over_reference=0.9, median_block_ratio=0.9)
    assert d.outcome(original, faster, 14920)['eligible_for_adoption_review'] is True
    assert d.outcome({'status': 'REVIEW'}, faster, 14920)['blockers'] == ['ORIGINAL_H_B_REVIEW']
    assert not d.outcome(original, dict(faster, median_block_ratio=1), 14920)['eligible_for_adoption_review']
    unstable = dict(faster, control_gate_pass=False, status='REVIEW_CONTROL_BIAS')
    assert d.outcome(original, unstable, 14920)['blockers'] == ['INCONCLUSIVE_TARGET_CONTROL_SPREAD']
    assert not d.outcome(original, unstable, 14920)['eligible_for_adoption_review']
    slow = dict(analysis, candidate_over_reference=1.051, median_block_ratio=1.051, slowdown_gate_pass=False)
    assert d.outcome(original, slow, 14920)['blockers'] == ['REVIEW_TARGET_SLOWDOWN']
    assert not d.outcome(original, slow, 14920)['eligible_for_adoption_review']
    report['status_rules_checked'] = ['original REVIEW remains blocking', 'both ratios strictly below1 for growth',
        'controls remain mandatory', 'slowdown remains blocking', 'nonregression is not benefit']
    retained_command_guards(report, reject)
    report.update(status='PASS_PORTABLE_CONTROLLER_GUARDS', freeze=d.identity(d.SUPPORT / 'freeze.json'),
                  controller=d.identity(d.ROOT / 'tests/DicomKeysWindows.py'))
    d.save(out / 'report.json', report)
    print(json.dumps({'status': report['status'], 'negative_guards': len(report['guards']),
                      'report': d.identity(out / 'report.json'), 'windows_product_processes': 0}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args().out.resolve())
