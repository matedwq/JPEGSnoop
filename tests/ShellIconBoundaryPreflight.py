#!/usr/bin/env python3
"""Small portable controls for the diagnostic; never Windows or release evidence."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import traceback
from unittest.mock import patch

sys.dont_write_bytecode = True
import ShellIconBoundaryDiagnostic as diagnostic
from P7ShellEnvironmentPreflight import MemoryRegistry, tree, value

OBSERVER_SHA256 = '7a34f6138f49a5497e1f81e8533d4e38189bb9f140d41240b1cb27c29b871845'


def approved_observer(raw):
    # The reviewed C++ owns only extracted icons/bitmaps/private DCs. This pin
    # binds that source review, including caps/one-shot/cleanup, not a runtime test.
    assert hashlib.sha256(raw).hexdigest() == OBSERVER_SHA256


def run(report_path):
    report_path = report_path.resolve()
    assert not report_path.exists(), 'preflight must not overwrite retained evidence'
    report_path.parent.mkdir(parents=True, exist_ok=True)
    checks = []
    result = {'status': 'FAIL_PORTABLE_PROTOCOL', 'release_ready': False,
              'scope': 'SHELL_ICON_BOUNDARY_PORTABLE_CONTROLS_ONLY',
              'windows_ui_or_registry_calls': 0, 'product_launches': 0, 'compiler_runs': 0,
              'header_runtime_ownership': 'NOT_RUN_SOURCE_REVIEW_BOUND_ONLY',
              'checks': checks}

    def positive(name, function):
        returned = function()
        checks.append({'case': name, 'result': 'PASS'})
        return returned

    def rejected(name, function):
        try:
            function()
        except AssertionError as error:
            checks.append({'case': name, 'result': 'REJECTED', 'reason': str(error)})
        else:
            raise AssertionError(('negative control accepted', name))

    try:
        plan = positive('actual-source-plan-binding', lambda: diagnostic.freeze(require_tracked=False))
        result['inputs'] = {name: diagnostic.info(diagnostic.ROOT / name) for name in diagnostic.NEW_FILES}
        header = diagnostic.HEADER.read_bytes()
        positive('reviewed-observer-one-shot-caps-and-resource-contract', lambda: approved_observer(header))
        rejected('unreviewed-observer-byte-change', lambda: approved_observer(header + b'\n'))
        for key, replacement in (
                ('request_message', diagnostic.MESSAGE + 1), ('source_rpc_per_launch', 2),
                ('source_observer_limit_ms', 1801), ('release_ready', True),
                ('order', [['A1', 'A'], ['A2', 'A'], ['B1', 'B'], ['B2', 'B']])):
            changed = copy.deepcopy(plan); changed[key] = replacement
            rejected('plan-' + key, lambda changed=changed: diagnostic.check_plan(changed))
        for key, field in (('source_limits', 'icon_edge'), ('artifact_limits', 'file_bytes')):
            changed = copy.deepcopy(plan); changed[key][field] += 1
            rejected('plan-' + field + '-cap', lambda changed=changed: diagnostic.check_plan(changed))
        positive('actual-existing-message-namespace', lambda: diagnostic.message_inventory(
            plan['baseline_files'], lambda name: (diagnostic.ROOT / name).read_bytes()))
        for index, expression in enumerate(('WM_APP + 0x6d3', 'WM_USER + 0x82d3', '0x86d3')):
            rejected('rpc-collision-' + str(index), lambda expression=expression:
                     diagnostic.message_inventory({'source/owned.h': {}}, lambda name: expression.encode()))

        with tempfile.TemporaryDirectory(prefix='shell-icon-preflight-', dir=report_path.parent) as scratch:
            scratch = Path(scratch)
            for role, legacy in (('A', True), ('B', False)):
                name, _, anchor, _, _ = diagnostic.additions(legacy)
                raw = (diagnostic.git('show', diagnostic.ui.PIN + ':' + name) if legacy
                       else (diagnostic.ROOT / name).read_bytes())
                folder = scratch / ('source-' + role)
                source = folder / name; source.parent.mkdir(parents=True)
                (folder / 'tests').mkdir(exist_ok=True)
                source.write_bytes(raw)
                record = positive('exact-body-reversible-Attach-' + role,
                                  lambda: diagnostic.add_observer(folder, legacy))
                restored = source.read_bytes().replace(record['include'].encode(), b'', 1)
                restored = restored.replace(record['insertion'].encode(), b'', 1)
                assert restored == raw and record['before'] == diagnostic.ui.digest(raw)
                # An ambiguous anchor must fail before either source/header write.
                bad = raw + b'\n' + anchor.encode(); source.write_bytes(bad)
                rejected('ambiguous-Attach-anchor-' + role,
                         lambda: diagnostic.add_observer(folder, legacy))
                assert source.read_bytes() == bad

            first = bytes((0x11, 0x22, 0x33, 0x00, 0xa0, 0xb0, 0xc0, 0xff))
            assert diagnostic.bgrx_rgb(first, 2, 1) == bytes((0x33, 0x22, 0x11, 0xc0, 0xb0, 0xa0))
            reserved = first[:3] + b'\x7f' + first[4:]
            difference = positive('reserved-only-change-kept-separate-from-RGB',
                                  lambda: diagnostic.representation_difference(first, reserved, 2, 1))
            assert difference['full_raw_equal'] is False and difference['rgb']['pixels'] == 0
            assert difference['first_full_raw'] == diagnostic.ui.digest(first)
            assert difference['second_full_raw'] == diagnostic.ui.digest(reserved)
            assert difference['reserved_fourth_bytes_differ'] == 1
            assert difference['fourth_byte_is_not_interpreted_as_alpha'] is True
            changed_rgb = bytes((first[0] + 1,)) + first[1:]
            difference = positive('one-BGR-channel-change-is-one-RGB-pixel',
                                  lambda: diagnostic.representation_difference(first, changed_rgb, 2, 1))
            assert difference['rgb']['pixels'] == 1 and difference['reserved_fourth_bytes_differ'] == 0
            assert difference['rgb']['maximum_channel_difference'] == 1
            assert difference['rgb']['changed_pixels'] == [
                {'point': [0, 0], 'before': [0x33, 0x22, 0x11], 'after': [0x33, 0x22, 0x12]}]
            result['reserved_only_fixture'] = diagnostic.representation_difference(first, reserved, 2, 1)
            rejected('truncated-BGRX-input', lambda: diagnostic.representation_difference(first, first[:-1], 2, 1))

            # Exercise the actual restore proof verifier on a memory registry;
            # no Win32 registry object or Windows API is instantiated.
            restored_dir = scratch / 'restoration'; restored_dir.mkdir()
            registry = MemoryRegistry(tree([value('State', 3, b'observed')]))
            before = registry.packet(); target = copy.deepcopy(before)
            target['trees'][diagnostic.shell.COMMON] = tree([value('State', 3, b'host')])
            diagnostic.save(restored_dir / 'before.json', before)
            registry.restore(target['trees'][diagnostic.shell.COMMON], restored_dir / 'restore.json',
                             before['trees'][diagnostic.shell.COMMON])
            after = registry.packet(); diagnostic.save(restored_dir / 'after.json', after)

            def restoration():
                identities = {name: diagnostic.info(restored_dir / (name + '.json'))
                              for name in ('before', 'after', 'restore')}
                return diagnostic.verify_restoration(restored_dir, target, identities)

            positive('literal-host-restore-and-readonly-view-proof', restoration)
            changed = copy.deepcopy(after)
            changed['trees'][diagnostic.shell.VIEWS[0]] = tree(root=diagnostic.shell.VIEWS[0])
            diagnostic.save(restored_dir / 'after.json', changed)
            rejected('readonly-view-change-despite-updated-file-hash', restoration)
            diagnostic.save(restored_dir / 'after.json', after)
            journal = diagnostic.load(restored_dir / 'restore.json')
            changed = copy.deepcopy(journal); changed['restored'] = False
            diagnostic.save(restored_dir / 'restore.json', changed)
            rejected('unfinished-registry-restore-is-not-cleanup-proof', restoration)
            diagnostic.save(restored_dir / 'restore.json', journal)

            bundle = scratch / 'bundle'; bundle.mkdir()
            (bundle / 'owned.bin').write_bytes(b'owned evidence')
            fake_binding = {'fixture': 'portable-only-no-CI-admission'}
            inventory = {'owned.bin': diagnostic.info(bundle / 'owned.bin')}
            seal = {'schema': diagnostic.SCHEMA, 'scope': diagnostic.SCOPE,
                    'release_ready': False, 'never_release_product': True,
                    'binding': fake_binding, 'plan': diagnostic.info(diagnostic.PLAN),
                    'support': result['inputs'], 'files': inventory, 'limits': plan['artifact_limits']}

            def verify_bundle(record, location=bundle):
                diagnostic.save(location / 'sealed.json', record)
                # Only CI identity/source setup is isolated. The path, symlink,
                # limits, content hashes and inventory checks are the real body.
                with patch.object(diagnostic, 'freeze', return_value=plan), \
                     patch.object(diagnostic, 'binding', return_value=fake_binding):
                    return diagnostic.verify_seal(location)

            positive('bounded-real-sealed-file-roundtrip', lambda: verify_bundle(seal))
            for bad_path in ('../outside.bin', '/absolute.bin', 'C:/outside.bin', 'C:relative.bin', 'x\\owned.bin'):
                changed = copy.deepcopy(seal); changed['files'] = {bad_path: inventory['owned.bin']}
                rejected('artifact-path-' + bad_path, lambda changed=changed: verify_bundle(changed))
            for name, changed_files in (
                    ('per-file-limit', {'owned.bin': {**inventory['owned.bin'], 'bytes': plan['artifact_limits']['file_bytes'] + 1}}),
                    ('file-count-limit', {str(index): {'bytes': 0, 'sha256': '0' * 64}
                                          for index in range(plan['artifact_limits']['files'] + 1)}),
                    ('total-byte-limit', {str(index): {'bytes': plan['artifact_limits']['file_bytes'], 'sha256': '0' * 64}
                                         for index in range(plan['artifact_limits']['bytes'] // plan['artifact_limits']['file_bytes'] + 1)})):
                changed = copy.deepcopy(seal); changed['files'] = changed_files
                rejected('artifact-' + name, lambda changed=changed: verify_bundle(changed))
            # Model only the filesystem's symlink predicate, so the real parent
            # traversal guard is tested without requiring Windows link privilege.
            # No data reader or path-normalization implementation is replaced.
            class MarkedLinkPath(type(bundle)):
                def is_symlink(self):
                    return self.name == 'marked-link' or super().is_symlink()
            (bundle / 'marked-link').mkdir()
            (bundle / 'marked-link/file.bin').write_bytes(b'owned evidence')
            modeled = MarkedLinkPath(bundle)
            assert (modeled / 'marked-link/file.bin').parent.is_symlink()
            changed = copy.deepcopy(seal); changed['files'] = {'marked-link/file.bin': inventory['owned.bin']}
            rejected('artifact-parent-symlink-metadata', lambda: verify_bundle(changed, modeled))
            (bundle / 'marked-link/file.bin').unlink(); (bundle / 'marked-link').rmdir()
            changed = copy.deepcopy(seal); changed['files']['owned.bin']['sha256'] = '0' * 64
            rejected('artifact-tampered-byte-identity', lambda: verify_bundle(changed))

            env = scratch / 'unavailable-environment'; (env / 'environment').mkdir(parents=True)
            history_tree = tree(children=[{'path': 'LastVisitedPidlMRU', 'values': [
                value('0', 3, 'JPEGsnoop.exe\0'.encode('utf-16-le') + b'\x00\xff')]}])
            host = MemoryRegistry(history_tree).packet()
            history = diagnostic.prior_jpegsnoop_history(host)
            diagnostic.save(env / 'environment/prior-app-history.json', history)
            environment = {'environment_inconclusive': {'reason': 'prior_JPEGsnoop_CommonDialog_history'}}
            outcome = positive('environment-inconclusive-retains-proved-reason', lambda:
                               diagnostic.verify_environment_outcome(env, environment, host, {}))
            assert outcome == {'reason': environment['environment_inconclusive']['reason'],
                               'product_launches': 0, 'capture_samples': 0}
            result['environment_fixture'] = outcome
            changed = {**environment, 'launch_attempted': True}
            rejected('prior-history-cannot-explain-an-already-launched-product', lambda:
                     diagnostic.verify_environment_outcome(env, changed, host, {}))
            changed = {'environment_inconclusive': {'reason': 'arbitrary-controller-failure'}}
            rejected('unknown-failure-cannot-be-relabelled-environment', lambda:
                     diagnostic.verify_environment_outcome(env, changed, host, {}))
            diagnostic.save(env / 'environment/prior-app-history.json', [])
            rejected('environment-reason-without-matching-retained-history', lambda:
                     diagnostic.verify_environment_outcome(env, environment, host, {}))

        assert {name: diagnostic.info(diagnostic.ROOT / name) for name in diagnostic.NEW_FILES} == result['inputs']
        result['status'] = 'PASS_PORTABLE_PROTOCOL_ONLY'
    except Exception:
        result['error'] = traceback.format_exc()
    result['case_count'] = len(checks)
    diagnostic.save(report_path, result)
    print(json.dumps({'status': result['status'], 'cases': len(checks), 'report': str(report_path)}))
    return 0 if result['status'] == 'PASS_PORTABLE_PROTOCOL_ONLY' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    raise SystemExit(run(parser.parse_args().report))
