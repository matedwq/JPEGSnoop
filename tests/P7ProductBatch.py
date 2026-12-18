#!/usr/bin/env python3
"""External controller for an ordinary, unmodified published/native GUI EXE.

No production observer, Batch driver, test environment switch or injected
callback is used. Input/output identities and normal process exit are retained.
This is a functional controller; its diagnostic times are not a speed verdict.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback

from P7BatchStartPoll import poll_batch_start_text

from P7HistoricalContracts import (DIAGNOSTIC_COUNTS, require_fixture,
                                   require_diagnostics, stream_inventory)

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_LIMIT = 768 * 1024**2


def info(path):
    path = Path(path)
    with path.open('rb') as stream:
        return {'bytes': path.stat().st_size,
                'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def manifest(folder):
    result = {}
    for path in sorted(Path(folder).rglob('*')):
        assert not path.is_symlink()
        if path.is_file(): result[path.relative_to(folder).as_posix()] = info(path)
    return result


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')


def load(path):
    return path.read_text(encoding='utf-8-sig')


def sidecar(path, suffix):
    # A product role such as 1.8.6.6 is a directory name, not a filename
    # extension. Replacing its suffix would collide with the 1.8.6.8 role.
    return path.with_name(path.name + suffix)


def meter_for(process):
    import ctypes as C
    from ctypes import wintypes as W
    class Memory(C.Structure):
        _fields_ = [('cb', W.DWORD), ('faults', W.DWORD)] + [
            (key, C.c_size_t) for key in ('peak_working', 'working', 'peak_paged',
                'paged', 'peak_nonpaged', 'nonpaged', 'pagefile', 'peak_pagefile', 'private')]
    kernel = C.WinDLL('kernel32', use_last_error=True)
    psapi = C.WinDLL('psapi', use_last_error=True)
    times = kernel.GetProcessTimes
    times.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
    times.restype = W.BOOL
    memory = psapi.GetProcessMemoryInfo
    memory.argtypes = [W.HANDLE, C.POINTER(Memory), W.DWORD]
    memory.restype = W.BOOL
    def sample():
        clocks = [W.FILETIME() for _ in range(4)]
        assert times(int(process._handle), *(C.byref(value) for value in clocks))
        value = Memory(); value.cb = C.sizeof(value)
        assert memory(int(process._handle), C.byref(value), value.cb)
        return {'cpu_seconds': sum((v.dwHighDateTime << 32) | v.dwLowDateTime
                    for v in clocks[2:]) / 1e7,
                'private_bytes': value.private, 'peak_pagefile_bytes': value.peak_pagefile,
                'peak_working_set_bytes': value.peak_working}
    return sample


def retain(folder, blobs):
    """Deduplicate retained bytes, never output names, multiplicity or reports."""
    blobs.mkdir(parents=True, exist_ok=True)
    result = manifest(folder)
    for name, expected in result.items():
        target = blobs / expected['sha256']
        if not target.exists(): shutil.copyfile(folder / name, target)
        assert info(target) == expected
    return result


def observe(job):
    import ctypes as C
    import winreg
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    exe, source, work, out, blobs = (Path(job[k]) for k in ('exe', 'source', 'work', 'out', 'blobs'))
    out.mkdir(parents=True, exist_ok=False)
    work.mkdir(parents=True, exist_ok=True)
    assert registry_snapshot() is None, 'refuse to replace an existing user profile'
    assert manifest(source) == job['inputs']
    cohort = job.get('diagnostic_cohort')
    if cohort is not None:
        assert cohort in DIAGNOSTIC_COUNTS
        require_fixture(cohort, job['inputs'])
        assert job['options']['repair'] and not job['options']['standalone']
        assert job['options']['workers'] in (1, 2, 4)
        assert job['options']['formats'] == ('*' if cohort == 'deep-damaged' else 'JPG')
    database = work / 'database'; database.mkdir(exist_ok=True)
    if not (database / 'JPEGsnoop_db.dat').exists(): g.seed_database(ROOT, database)
    database_before = manifest(database)
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists()
    default_before = manifest(default) if default_existed else None
    for name in ('logs', 'exports'):
        directory = work / name
        if directory.exists() and not job['preserve_outputs']: shutil.rmtree(directory)
        directory.mkdir(exist_ok=True)
    report = {'status': 'FAIL', 'scope': 'UNMODIFIED_ORDINARY_GUI_EXE',
              'exe': info(exe), 'inputs': job['inputs'], 'options': job['options'],
              'diagnostic_cohort': cohort,
              'paths': {key: job[key] for key in ('exe', 'source', 'work')},
              'outputs_before': manifest(work / 'exports'), 'logs_before': manifest(work / 'logs')}
    process, frame, created = None, None, False
    meter, initial, current, started = None, None, None, None
    peak, samples = 0, 0
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in (('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(database) + os.sep)
            # Video limits have their own actual dialog. The saved settings
            # initialize it; the main Batch route still commits real controls.
            for name, value in (('BatchVideoMinValue', job['options']['video_minimum'][0]),
                                ('BatchVideoMinUnit', job['options']['video_minimum'][1]),
                                ('BatchVideoMaxValue', job['options']['video_maximum'][0]),
                                ('BatchVideoMaxUnit', job['options']['video_maximum'][1])):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
            for name in ('DecodeIdct', 'ReprocessAuto'):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
        with (out / 'stdout.log').open('wb') as stdout, (out / 'stderr.log').open('wb') as stderr:
            process = subprocess.Popen([str(exe)], cwd=work, stdout=stdout, stderr=stderr)
            def find_frame():
                assert process.poll() is None, ('unexpected process exit', process.returncode)
                return next((h for h in g.owned(process.pid) if g.visible(h) and g.menu(h)
                    and [row['text'] for row in g.menurows(g.menu(h))] == g.ROOTS), None)
            frame = g.wait(find_frame, 'ordinary product main frame', 60)
            report['initial_minimized'] = bool(g.isiconic(frame))
            if g.isiconic(frame):
                g.show(frame, 9)
                g.wait(lambda: not g.isiconic(frame), 'main frame restored', 5)
            g.activate(frame, report)
            report['dpi'] = g.dpi(frame)
            assert report['dpi'] == 96, ('actual worker DPI', report['dpi'])
            module_probe = None
            if job.get('dependency_census') is True:
                from N01ModuleObservation import ModuleObservation
                module_probe = ModuleObservation(process, exe, report)
                module_probe.sample('main_frame_ready')
            def dialog(caption):
                assert process.poll() is None, ('product exited', process.returncode)
                return next((h for h in g.owned(process.pid) if g.visible(h)
                    and g.txt(g.klass, h) == '#32770' and g.txt(g.title, h) == caption), None)
            ids = {name: int(value) for name, value in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',
                (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig'), re.M)}
            assert g.post(frame, 0x111, g.lookup(g.menurows(g.menu(frame)), 'Batch Process...'), 0)
            setup = g.wait(lambda: dialog('Batch Processing'), 'actual Batch setup', 30)
            assert not g.enabled(frame)
            def control(name):
                identifier = ids[name] if isinstance(name, str) else name
                hits = [h for h in g.collect(g.enumchild, setup)
                        if g.controlid(h) == identifier and g.visible(h)]
                assert len(hits) == 1, (name, hits)
                return hits[0]
            options = job['options']
            for name, value in (('IDC_EDIT_DIR_SRC', source), ('IDC_EDIT_DIR_DST', work / 'logs'),
                    ('IDC_EDIT_DIR_EXTRACT', work / 'exports'), ('IDC_EDIT_WORKERS', options['workers']),
                    ('IDC_EDIT_FORMATS', options['formats']),
                    ('IDC_EDIT_MIN_EXPORT_VALUE', options['minimum'][0]),
                    ('IDC_EDIT_EXPORT_LIMIT_MB', options['maximum'][0])):
                field = control(name); text = C.create_unicode_buffer(str(value))
                assert g.message(field, 0xc, 0, C.addressof(text))
                assert g.child_text(field) == str(value)
            for name, value in (('IDC_COMBO_MIN_EXPORT_UNIT', options['minimum'][1]),
                                ('IDC_COMBO_MAX_EXPORT_UNIT', options['maximum'][1])):
                field = control(name)
                assert g.message(field, 0x14e, value) == value
                assert g.message(field, 0x147) == value
                assert g.post(setup, 0x111, ids[name] | (1 << 16), field)
            g.activate(setup, report)
            for name, value in (('IDC_CHECK_SUBDIRS', 1),
                    ('IDC_CHECK_JPEG_AUTO_REPAIR', int(options['repair'])),
                    ('IDC_CHECK_REPAIR_EXISTING', int(options['standalone']))):
                field = control(name)
                if g.message(field, 0xf0) != value: g.message(field, 0xf5)
                assert g.message(field, 0xf0) == value
            report['configured_controls'] = {name: g.child_text(control(name)) for name in
                ('IDC_EDIT_DIR_SRC', 'IDC_EDIT_DIR_DST', 'IDC_EDIT_DIR_EXTRACT',
                 'IDC_EDIT_WORKERS', 'IDC_EDIT_FORMATS', 'IDC_EDIT_MIN_EXPORT_VALUE', 'IDC_EDIT_EXPORT_LIMIT_MB')}
            meter = meter_for(process); initial = meter(); peak = initial['private_bytes']
            if module_probe is not None: module_probe.sample('before_batch')
            started = time.perf_counter()
            assert g.post(control(1), 0xf5, 0, 0)
            completion = None
            while time.perf_counter() - started < 300:
                assert process.poll() is None, ('product exited during Batch', process.returncode)
                current = meter(); samples += 1
                if module_probe is not None: module_probe.poll()
                peak = max(peak, current['private_bytes'], current['peak_pagefile_bytes'])
                assert peak <= PRIVATE_LIMIT, ('product memory cap', peak)
                if 'setup_closed_seconds' not in report and not dialog('Batch Processing'):
                    report['setup_closed_seconds'] = time.perf_counter() - started
                if 'setup_closed_seconds' in report and 'start_observed_seconds' not in report:
                    # The real setup may close just before the first log
                    # update. Empty is allowed only during this bounded poll.
                    state, text = poll_batch_start_text(g, frame)
                    counts = report.setdefault('start_poll_counts', {})
                    counts[state] = counts.get(state, 0) + 1
                    if 'Batch processing started...' in text and 'Batch workers:' in text:
                        report['start_observed_seconds'] = time.perf_counter() - started
                if time.perf_counter() - started >= 30:
                    assert 'setup_closed_seconds' in report and 'start_observed_seconds' in report, 'Batch did not start'
                for handle in g.owned(process.pid):
                    if not g.visible(handle) or g.txt(g.klass, handle) != '#32770': continue
                    texts = [g.child_text(h) for h in g.collect(g.enumchild, handle)
                             if g.visible(h) and g.txt(g.klass, h) == 'Static']
                    assert 'Batch processing failed. Check the log.' not in texts, texts
                    if 'Batch Processing Complete!' in texts: completion = handle; break
                if completion and 'start_observed_seconds' in report: break
                time.sleep(.01)
            assert completion, 'actual Batch completion timeout'
            assert 'start_observed_seconds' in report
            if module_probe is not None: module_probe.sample('completion_notice')
            report['measurement'] = {'seconds_diagnostic_only': time.perf_counter() - started,
                'cpu_seconds': current['cpu_seconds'] - initial['cpu_seconds'],
                'peak_private_or_pagefile_bytes': peak, 'samples': samples, 'sample_seconds': .01}
            text = g.full_analysis_text(frame)
            (out / 'complete-log.txt').write_text(text, encoding='utf-8')
            report['complete_log'] = info(out / 'complete-log.txt')
            worker_rows = re.findall(r'^Batch workers: requested (\d+), started (\d+), input files (\d+)\r?$', text, re.M)
            assert len(worker_rows) == 1
            actual = tuple(map(int, worker_rows[0]))
            count = sum(row['bytes'] > 0 for row in job['inputs'].values())
            assert actual == (options['workers'], min(options['workers'], count), count), actual
            report['worker_counts'] = actual
            assert 'Batch processing complete' in text
            assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
            buttons = [h for h in g.collect(g.enumchild, completion) if g.visible(h) and g.controlid(h) in (1, 2)
                       and g.child_text(h) == 'OK']
            assert len(buttons) == 1
            g.activate(completion, report)
            assert g.post(buttons[0], 0xf5, 0, 0)
            g.wait(lambda: not dialog('JPEGsnoop') and g.enabled(frame), 'completion notice acknowledged', 30)
            assert g.post(frame, 0x10, 0, 0)
            report['exit_code'] = process.wait(timeout=60)
            assert report['exit_code'] == 0
        # These handles belong exclusively to the actual product Popen above;
        # Python/oracle stderr is retained separately in .controller.log.
        report['standard_streams'] = {name: info(out / (name + '.log')) for name in ('stdout', 'stderr')}
        report['diagnostics'] = stream_inventory((out / 'stdout.log').read_bytes(),
                                                (out / 'stderr.log').read_bytes())
        require_diagnostics(cohort, job['inputs'], report['diagnostics'])
        assert manifest(source) == job['inputs'] and manifest(database) == database_before
        assert info(exe) == report['exe']
        report['exports'] = retain(work / 'exports', blobs)
        report['logs'] = retain(work / 'logs', blobs)
        assert not any('.writing.' in Path(name).name.lower() for name in (*report['exports'], *report['logs']))
        jpeg_selected = options['formats'] == '*' or 'JPG' in options['formats'].upper().split(',')
        expected_reports = count if jpeg_selected and not options['standalone'] else 0
        assert len(report['logs']) == expected_reports
        assert all(row['bytes'] for row in report['logs'].values())
        if job['preserve_outputs']:
            assert all(report['exports'].get(name) == row for name, row in report['outputs_before'].items())
            assert all(report['logs'].get(name) == row for name, row in report['logs_before'].items())
        report['profile_after'] = registry_snapshot()
        report['status'] = 'PASS'
    except Exception:
        report['error'] = traceback.format_exc()
        if process is not None and process.poll() is None:
            for name, read in (('failure_windows', lambda: g.startup_windows(process.pid)),
                               ('failure_profile', registry_snapshot),
                               ('failure_meter', lambda: meter() if meter else None)):
                try: report[name] = read()
                except Exception: report[name + '_error'] = traceback.format_exc()
            if frame:
                try: (out / 'failure-log.txt').write_text(g.full_analysis_text(frame), encoding='utf-8')
                except Exception: report['failure_log_error'] = traceback.format_exc()
        raise
    finally:
        if process is not None and process.poll() is None:
            process.kill(); process.wait(timeout=10)
        if report['status'] != 'PASS' and process is not None:
            report['failure_exit_code'] = process.returncode
            try:
                report['partial_exports'] = retain(work / 'exports', blobs)
                report['partial_logs'] = retain(work / 'logs', blobs)
            except Exception: report['partial_evidence_error'] = traceback.format_exc()
        if created: g.erase(g.REG)
        report['profile_restored'] = registry_snapshot() is None
        assert report['profile_restored']
        if not default_existed and default.exists():
            assert not any(default.iterdir()), 'unexpected default-directory files'
            default.rmdir()
        report['default_directory_restored'] = default.exists() == default_existed
        assert report['default_directory_restored']
        if default_existed: assert manifest(default) == default_before
        save(out / 'observation.json', report)
    return report


def desktop_facts(path):
    result = {}
    for line in load(path).splitlines():
        row = json.loads(line); assert len(row) == 1
        key, value = next(iter(row.items())); assert key not in result
        result[key] = value
    assert result['input_active'] == result['created']
    assert result['input_before'] == result['input_restored']
    assert all(result[key] == '0' for key in ('observer_exit', 'owned_processes_remaining', 'cleanup_error'))
    return result


def invoke(runner, exe, source, work, out, blobs, *, workers=1, repair=False,
           standalone=False, formats='*', minimum=(2048, 0), maximum=(200, 2),
           video_minimum=(2048, 0), video_maximum=(20, 3), preserve_outputs=False,
           diagnostic_cohort=None, dependency_census=False):
    assert type(dependency_census) is bool
    assert 1 <= workers <= 128 and not (repair and standalone)
    job = {key: str(value.resolve()) for key, value in
           dict(exe=exe, source=source, work=work, out=out, blobs=blobs).items()}
    job.update(inputs=manifest(source), preserve_outputs=preserve_outputs, diagnostic_cohort=diagnostic_cohort,
        options=dict(workers=workers, repair=repair, standalone=standalone, formats=formats,
                     minimum=minimum, maximum=maximum, video_minimum=video_minimum, video_maximum=video_maximum))
    if dependency_census: job['dependency_census'] = True
    job_path = sidecar(out, '.job.json'); save(job_path, job)
    desktop = sidecar(out, '.desktop.jsonl')
    with sidecar(out, '.controller.log').open('wb') as log:
        run = subprocess.run([str(runner), str(desktop), '420', '--', sys.executable,
            str(Path(__file__).resolve()), '--observe', str(job_path)], stdout=log, stderr=subprocess.STDOUT, timeout=450)
    observation = out / 'observation.json'
    if run.returncode and not observation.exists():
        raise RuntimeError(f'desktop controller exit {run.returncode}: ' +
                           load(sidecar(out, '.controller.log')))
    report = json.loads(load(observation))
    assert run.returncode == 0, report.get('error', run.returncode)
    report['desktop'] = desktop_facts(desktop)
    assert report['status'] == 'PASS' and report['exit_code'] == 0
    assert report['exe'] == info(exe) and report['inputs'] == manifest(source)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observe', type=Path, required=True)
    observe(json.loads(load(parser.parse_args().observe)))
