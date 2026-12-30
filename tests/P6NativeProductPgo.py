#!/usr/bin/env python3
"""Fresh PGO for the actual unmodified native GUI, with retained evidence.

The ordinary program is trained through its public GUI on an owned desktop.
No Batch harness, injected observer, test callback or fake application path is
linked into the profiled executable. All three links reuse identical objects.
Held-out inputs and fixed balanced timing remain separate from training.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import io
import json
import math
import os
from pathlib import Path, PureWindowsPath
import random
import re
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
TRAIN_SEED, HOLD_SEED = 186906101, 186906199
BLOCKS = 8
REPEATS = 2
# The historical observers import REPEATS. Keep their schedules unchanged.
PROFILE_REPEATS = 4
PROFILE_JPEG = 512
PROFILE_MIXED = 16
LIMIT = 768 * 1024**2
PRODUCT_COMPLETION_SECONDS = 300
TRAINING_COMPLETION_SECONDS = 900
MODES = (('jpeg-1', 'jpeg', 1, False), ('jpeg-128', 'jpeg', 128, False),
         ('jpeg-repair-4', 'jpeg', 4, True), ('mixed-repair-4', 'mixed', 4, True))
ROLES = ('reference', 'optimized')


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def manifest(folder):
    return {p.relative_to(folder).as_posix(): info(p) for p in sorted(folder.rglob('*')) if p.is_file()}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def run(command, log, timeout=1200, cwd=ROOT):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('wb') as stream:
        result = subprocess.run(list(map(str, command)), cwd=cwd, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=timeout)
    assert result.returncode == 0, (command, result.returncode, str(log), log.read_text(errors='replace')[-6000:])


def psd(image, version):
    # Independent uncompressed RGB merged-image fixture, with empty optional
    # graphs. Both PSD and PSB length widths follow their actual container.
    width, height = image.size
    rgb = image.tobytes()
    return (b'8BPS' + struct.pack('>H6sHIIHH', version, b'\0'*6, 3, height, width, 8, 3)
            + b'\0'*8 + b'\0'*(8 if version == 2 else 4) + b'\0\0'
            + rgb[0::3] + rgb[1::3] + rgb[2::3])


def fixtures(folder, seed, jpeg_count=128, mixed_count=4):
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=False)
    result = {}
    for kind, count in (('jpeg', jpeg_count), ('mixed', mixed_count)):
        source = folder / kind
        source.mkdir()
        expected = []
        rng = random.Random(seed + (1 if kind == 'mixed' else 0))
        for index in range(count):
            width, height = (384, 256) if kind == 'jpeg' else (256 + index * 8, 192)
            image = Image.frombytes('RGB', (width, height), rng.randbytes(width * height * 3))
            formats = ('JPEG',) if kind == 'jpeg' else ('JPEG', 'PNG', 'WEBP', 'TIFF', 'GIF', 'BMP', 'PSD', 'PSB')
            for encoding in formats:
                stream = io.BytesIO()
                if encoding in ('PSD', 'PSB'):
                    payload = psd(image, 1 if encoding == 'PSD' else 2)
                else:
                    options = {'quality': 91, 'subsampling': 0} if encoding == 'JPEG' else (
                        {'lossless': True} if encoding == 'WEBP' else
                        {'compression': 'tiff_adobe_deflate'} if encoding == 'TIFF' else {})
                    image.save(stream, format=encoding, **options)
                    payload = stream.getvalue()
                assert 2048 <= len(payload) < 8 * 1024**2
                name = f'{index:03}-{encoding.lower()}.bin'
                # Two complete embedded objects exercise actual recovery rather
                # than letting the filename dispatch stand in for a carver.
                (source / name).write_bytes(b'P6PREFIX' + payload + b'P6GAP' + payload)
                expected.append({'input': name, 'format': encoding, 'bytes': len(payload),
                                 'sha256': hashlib.sha256(payload).hexdigest()})
        (source / 'empty.bin').write_bytes(b'')
        (source / 'no-signature.bin').write_bytes(b'\x35' * 8192)
        result[kind] = {'inputs': manifest(source), 'streams': expected,
                        'positive_inputs': len(expected), 'input_count': len(expected) + 1}
    save(folder / 'fixtures.json', result)
    return result


def process_meter(process):
    import ctypes as C
    from ctypes import wintypes as W
    class Memory(C.Structure):
        _fields_ = [('cb', W.DWORD), ('PageFaultCount', W.DWORD)] + [
            (name, C.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
            'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
            'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]
    kernel = C.WinDLL('kernel32', use_last_error=True)
    psapi = C.WinDLL('psapi', use_last_error=True)
    times = kernel.GetProcessTimes
    times.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
    times.restype = W.BOOL
    memory = psapi.GetProcessMemoryInfo
    memory.argtypes = [W.HANDLE, C.POINTER(Memory), W.DWORD]
    memory.restype = W.BOOL
    def sample():
        values = [W.FILETIME() for _ in range(4)]
        assert times(int(process._handle), *(C.byref(v) for v in values))
        current = Memory(); current.cb = C.sizeof(current)
        assert memory(int(process._handle), C.byref(current), current.cb)
        return {'cpu_seconds': sum((v.dwHighDateTime << 32) | v.dwLowDateTime for v in values[2:]) / 1e7,
                'private_bytes': current.PrivateUsage, 'peak_pagefile_bytes': current.PeakPagefileUsage,
                'peak_working_set': current.PeakWorkingSetSize}
    return sample


def observe(job):
    import ctypes as C
    import winreg
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    from NativeApplicationValidation import public_summary
    exe, source, work, out = (Path(job[key]) for key in ('exe', 'source', 'work', 'out'))
    out.mkdir(parents=True, exist_ok=False)
    work.mkdir(parents=True, exist_ok=True)
    assert registry_snapshot() is None, 'refuse to replace an existing user profile'
    assert manifest(source) == job['fixture']['inputs']
    db = work / 'database'; db.mkdir(exist_ok=True)
    if not (db / 'JPEGsnoop_db.dat').exists(): g.seed_database(ROOT, db)
    db_before = manifest(db)
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists()
    default_before = manifest(default) if default_existed else None
    for name in ('logs', 'exports'):
        path = work / name
        if path.exists(): shutil.rmtree(path)
        path.mkdir()
    report = {'status': 'FAIL', 'exe': info(exe), 'workers': job['workers'], 'repair': job['repair'],
              'source': job['fixture']['inputs'], 'profile_before': None, 'ordinary_gui_route': True}
    completion_limit = TRAINING_COMPLETION_SECONDS if job.get('training_diagnostics') else PRODUCT_COMPLETION_SECONDS
    report['completion_limit_seconds'] = completion_limit
    report['instrumented_training'] = bool(job.get('training_diagnostics'))
    process, created, window = None, False, None
    meter, before, started, current = None, None, None, None
    peak, samples = 0, 0

    def progress():
        row = {'seconds': time.perf_counter() - started, 'samples': samples,
               'cpu_seconds': current['cpu_seconds'] - before['cpu_seconds'],
               'private_bytes': current['private_bytes'], 'peak_private_bytes': peak,
               'foreground': g.foreground_info(), 'windows': []}
        for handle in g.owned(process.pid):
            row['windows'].append({'hwnd': handle, 'class': g.txt(g.klass, handle),
                'title': g.txt(g.title, handle), 'visible': bool(g.visible(handle)),
                'enabled': bool(g.enabled(handle)), 'minimized': bool(g.isiconic(handle))})
        return row

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in (('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
            for name in ('DecodeIdct', 'ReprocessAuto'): winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
        with (out / 'stdout.log').open('wb') as stdout, (out / 'stderr.log').open('wb') as stderr:
            process = subprocess.Popen([str(exe)], cwd=work, stdout=stdout, stderr=stderr)
            def frame():
                assert process.poll() is None, ('unexpected process exit', process.returncode)
                return next((h for h in g.owned(process.pid) if g.visible(h) and g.menu(h)
                    and [r['text'] for r in g.menurows(g.menu(h))] == g.ROOTS), None)
            window = g.wait(frame, 'ordinary native main frame', 60)
            report['initial_frame_minimized'] = bool(g.isiconic(window))
            if g.isiconic(window):
                g.show(window, 9)
                g.wait(lambda: not g.isiconic(window), 'ordinary main frame restored', 5)
            g.activate(window, report)
            report['dpi'] = g.dpi(window)
            assert report['dpi'] == 96, ('actual runner DPI', report['dpi'])
            def modal(caption):
                assert process.poll() is None
                return next((w for w in g.owned(process.pid) if g.visible(w)
                    and g.txt(g.klass, w) == '#32770' and g.txt(g.title, w) == caption), None)
            header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
            ids = {name: int(value) for name, value in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}
            assert g.post(window, 0x111, g.lookup(g.menurows(g.menu(window)), 'Batch Process...'), 0)
            dialog = g.wait(lambda: modal('Batch Processing'), 'actual Batch setup', 30)
            assert not g.enabled(window)
            def control(identifier):
                wanted = ids[identifier] if isinstance(identifier, str) else identifier
                children = [w for w in g.collect(g.enumchild, dialog) if g.controlid(w) == wanted and g.visible(w)]
                assert len(children) == 1, identifier
                return children[0]
            for identifier, value in (('IDC_EDIT_DIR_SRC', source), ('IDC_EDIT_DIR_DST', work / 'logs'),
                    ('IDC_EDIT_DIR_EXTRACT', work / 'exports'), ('IDC_EDIT_WORKERS', job['workers']),
                    ('IDC_EDIT_FORMATS', '*')):
                text = C.create_unicode_buffer(str(value)); field = control(identifier)
                assert g.message(field, 0xc, 0, C.addressof(text))
                assert g.child_text(field) == str(value)
            for identifier, wanted in (('IDC_CHECK_SUBDIRS', 1), ('IDC_CHECK_JPEG_AUTO_REPAIR', int(job['repair'])),
                                       ('IDC_CHECK_REPAIR_EXISTING', 0)):
                field = control(identifier)
                if g.message(field, 0xf0) != wanted: g.message(field, 0xf5)
                assert g.message(field, 0xf0) == wanted
            # BM_CLICK can fail in an inactive dialog (Microsoft Win32 BM_CLICK
            # remarks). Activate the real dialog and prove that the public
            # Start action actually closes setup and starts the worker route.
            g.activate(dialog, report)
            report['start_foreground'] = g.foreground_info()
            meter = process_meter(process)
            before = meter(); peak = max(before['private_bytes'], before['peak_pagefile_bytes']); samples = 0
            started = time.perf_counter()
            assert g.post(control(1), 0xf5, 0, 0)
            expected_workers = min(job['workers'], job['fixture']['input_count'])
            expected = f"Batch workers: requested {job['workers']}, started {expected_workers}, input files {job['fixture']['input_count']}"
            completion = None
            next_progress = 0.
            while time.perf_counter() - started < completion_limit:
                assert process.poll() is None, ('batch process exited', process.returncode)
                current = meter(); samples += 1; peak = max(peak, current['private_bytes'], current['peak_pagefile_bytes'])
                assert peak <= LIMIT, ('actual product private memory', peak)
                if 'setup_closed_seconds' not in report and not modal('Batch Processing'):
                    report['setup_closed_seconds'] = time.perf_counter() - started
                if 'setup_closed_seconds' in report and 'start_observed_seconds' not in report:
                    # Setup can hide before RichEdit redraw exposes its
                    # first nonempty log. Only this bounded startup poll
                    # admits zero views/text; duplicates and final logs fail.
                    views = [h for h in g.collect(g.enumchild, window) if g.visible(h)
                             and g.txt(g.klass, h).upper() == 'RICHEDIT50W' and g.controlid(h) == 59648]
                    assert len(views) <= 1
                    text = (g.full_analysis_text(window, allow_missing=True) or '') if views and g.message(views[0], 0xe) else ''
                    if 'Batch processing started...' in text and expected in text:
                        report['start_observed_seconds'] = time.perf_counter() - started
                if time.perf_counter() - started >= 30:
                    assert 'setup_closed_seconds' in report, 'actual Batch setup did not close'
                    assert 'start_observed_seconds' in report, 'actual Batch worker start was not observed'
                # Training-only diagnostics do not enter measured held-out
                # timing runs. Persist each sample so a failed run remains
                # diagnosable even if the outer owned-desktop bound expires.
                if job.get('training_diagnostics') and time.perf_counter() - started >= next_progress:
                    with (out / 'training-progress.jsonl').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(progress(), ensure_ascii=True) + '\n')
                    next_progress = time.perf_counter() - started + 5.
                for candidate in g.owned(process.pid):
                    if not g.visible(candidate) or g.txt(g.klass, candidate) != '#32770': continue
                    texts = [g.child_text(w) for w in g.collect(g.enumchild, candidate)
                             if g.visible(w) and g.txt(g.klass, w) == 'Static']
                    assert 'Batch processing failed. Check the log.' not in texts, texts
                    if 'Batch Processing Complete!' in texts: completion = candidate; break
                if completion and 'start_observed_seconds' in report: break
                time.sleep(.01)
            assert completion, 'actual Batch completion timeout'
            assert 'setup_closed_seconds' in report and 'start_observed_seconds' in report
            seconds = time.perf_counter() - started
            after = meter()
            report['measurement'] = {'seconds': seconds, 'cpu_seconds': after['cpu_seconds'] - before['cpu_seconds'],
                                     'peak_private_bytes': max(peak, after['private_bytes'], after['peak_pagefile_bytes']),
                                     'peak_pagefile_bytes': after['peak_pagefile_bytes'],
                                     'peak_working_set': after['peak_working_set'], 'samples': samples, 'poll_seconds': .01}
            assert report['measurement']['peak_private_bytes'] <= LIMIT
            # All disk reads and hash comparisons occur after real completion.
            text = g.full_analysis_text(window)
            (out / 'complete-log.txt').write_text(text, encoding='utf-8')
            report['summary'] = public_summary(text)
            assert expected in text, expected
            assert 'Batch processing started...' in text and 'Batch processing complete' in text
            assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
            report['exports'], report['logs'] = manifest(work / 'exports'), manifest(work / 'logs')
            assert report['exports'] and not any(Path(name).name.lower().startswith('.jpegsnoop.writing.')
                for name in list(report['exports']) + list(report['logs']))
            # Each independently encoded complete stream must survive at least
            # twice. JPEG can have both modern and preserved forensic exports.
            actual = Counter((row['bytes'], row['sha256']) for row in report['exports'].values())
            for stream in job['fixture']['streams']:
                assert actual[(stream['bytes'], stream['sha256'])] >= 2, ('lost complete source stream', stream)
            shutil.copytree(work / 'logs', out / 'reports')
            buttons = [w for w in g.collect(g.enumchild, completion) if g.visible(w) and g.controlid(w) == 2]
            assert len(buttons) == 1 and g.child_text(buttons[0]) == 'OK'
            assert g.post(buttons[0], 0xf5, 0, 0)
            g.wait(lambda: not modal('JPEGsnoop') and g.enabled(window), 'completed Batch acknowledged', 30)
            assert g.post(window, 0x10, 0, 0)
            report['exit_code'] = process.wait(timeout=60)
            assert report['exit_code'] == 0
        assert not (out / 'stdout.log').read_bytes() and not (out / 'stderr.log').read_bytes()
        assert manifest(source) == report['source'] and manifest(db) == db_before and info(exe) == report['exe']
        report['profile_after'] = registry_snapshot()
        report['status'] = 'PASS'
    except Exception:
        report['error'] = traceback.format_exc()
        # These are observations of the failing ordinary program, never a
        # retry or an alternate completion predicate. Preserve the cause even
        # if an individual diagnostic read is unavailable.
        if process is not None and process.poll() is None:
            if meter is not None and before is not None:
                try:
                    current = meter(); peak = max(peak, current['private_bytes'], current['peak_pagefile_bytes'])
                except Exception: report['failure_meter_error'] = traceback.format_exc()
            for key, read in (
                ('failure_windows', lambda: g.startup_windows(process.pid)),
                ('failure_profile', registry_snapshot),
                ('failure_progress', lambda: progress() if current is not None else None),
            ):
                try: report[key] = read()
                except Exception: report[key + '_error'] = traceback.format_exc()
            if window is not None:
                try:
                    (out / 'failure-log.txt').write_text(g.full_analysis_text(window), encoding='utf-8')
                except Exception: report['failure_log_error'] = traceback.format_exc()
        raise
    finally:
        if process is not None and process.poll() is None:
            process.kill(); process.wait(timeout=10)
        if report['status'] != 'PASS' and process is not None:
            report['failure_exit_code'] = process.returncode
            # The child has joined before reading partial output. Keep raw
            # per-input reports and the complete export inventory outside
            # owned-work, which the upload intentionally excludes.
            try:
                report['partial_exports'] = manifest(work / 'exports')
                report['partial_logs'] = manifest(work / 'logs')
                shutil.copytree(work / 'logs', out / 'partial-reports')
                report['failure_source_unchanged'] = manifest(source) == job['fixture']['inputs']
                report['failure_database_unchanged'] = manifest(db) == db_before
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
    facts = {}
    for line in path.read_text().splitlines():
        row = json.loads(line); assert len(row) == 1
        key, value = next(iter(row.items())); assert key not in facts; facts[key] = value
    assert facts['input_active'] == facts['created'] and facts['input_restored'] == facts['input_before']
    assert all(facts[key] == '0' for key in ('observer_exit', 'cleanup_error', 'owned_processes_remaining'))
    return facts


def invoke(runner, exe, source, fixture, work, out, workers, repair, training_diagnostics=False):
    jobfile = out.with_suffix('.job.json')
    job = {key: str(value.resolve()) for key, value in dict(exe=exe, source=source, work=work, out=out).items()}
    job.update(workers=workers, repair=repair, fixture=fixture,
               training_diagnostics=training_diagnostics)
    save(jobfile, job)
    log, desktop = out.with_suffix('.controller.log'), out.with_suffix('.desktop.jsonl')
    completion_limit = TRAINING_COMPLETION_SECONDS if training_diagnostics else PRODUCT_COMPLETION_SECONDS
    desktop_limit = completion_limit + 120
    run([runner, desktop, str(desktop_limit), '--', sys.executable, Path(__file__).resolve(), '--observe', jobfile], log, desktop_limit + 30)
    facts = desktop_facts(desktop)
    result = load(out / 'observation.json')
    assert result['status'] == 'PASS' and result['profile_restored'] and result['default_directory_restored']
    assert result['exe'] == info(exe) and result['source'] == fixture['inputs'] and result['exit_code'] == 0
    assert result['logs'] == manifest(out / 'reports')
    result['desktop'] = facts
    return result


def link_inputs(build, product_source):
    result = {p.relative_to(build).as_posix(): info(p) for p in sorted(build.rglob('*'))
              if p.is_file() and p.suffix.lower() in ('.obj', '.res', '.pch', '.lib')}
    assert len(result) > 30 and any(name.endswith('.res') for name in result)
    # N5.2 starts from a fresh checkout with no restored decoder archives.
    assert not list((product_source / 'third_party/libwebp/lib').rglob('*.lib'))
    from N52NativeProfile import no_external
    no_external(result)
    return result


def profile_increment_policy(arch):
    assert arch in ('x64', 'ARM64'), ('unsupported profile architecture', arch)
    return 'NOEXACT' if arch == 'x64' else 'EXACT'


def verify_profile_link_options(flags, mode, arch, database):
    assert mode in ('OFF', 'INSTRUMENT', 'USE')
    policy = profile_increment_policy(arch)
    database = PureWindowsPath(database)
    assert database.is_absolute() and database.suffix.lower() == '.pgd'
    assert not any(char in str(database) for char in ',;\"\r\n')
    assert '/LTCG' in flags.upper()
    switches = []
    # CMake quotes the complete switch when its PGD path contains spaces.
    # Read through that closing quote, or to the end of an unquoted token.
    # A partial/malformed spelling is rejected, never prefix-matched.
    for match in re.finditer(r'(?i)(?<![^\s\"])[/-](?:GENPROFILE|FASTGENPROFILE|USEPROFILE)(?=[:\s\"]|$)', flags):
        start = match.start()
        if start and flags[start - 1] == '\"':
            assert start == 1 or flags[start - 2].isspace(), 'profile switch begins inside another argument'
            end = flags.find('\"', start)
            assert end >= 0, 'unterminated quoted profile switch'
            assert end + 1 == len(flags) or flags[end + 1].isspace(), 'profile switch has a quoted suffix'
        else:
            end = start + len(re.match(r'[^\s\"]+', flags[start:])[0])
            assert end == len(flags) or flags[end].isspace(), 'profile switch contains a partial quote'
        token = flags[start:end]
        name, separator, argument = token.partition(':')
        assert separator and argument, ('bare or empty profile switch', token)
        name = '/' + name[1:].upper()
        assert name != '/FASTGENPROFILE', token
        if mode == 'INSTRUMENT':
            assert name == '/GENPROFILE', (mode, token)
            values = argument.split(',')
            assert len(values) == 3 and [part.upper() for part in values[:2]] == [policy, 'COUNTER32'], token
            pgd = values[2]
        elif mode == 'USE':
            assert name == '/USEPROFILE' and ',' not in argument, (mode, token)
            pgd = argument
        else:
            raise AssertionError(('profile switch in ordinary link', token))
        assert pgd[:4].upper() == 'PGD=' and pgd[4:], token
        assert PureWindowsPath(pgd[4:]) == database, ('profile database differs', token, str(database))
        switches.append(token)
    assert bool(switches) == (mode != 'OFF'), (mode, switches)


def retained_profile_link_options(out, mode, arch, database):
    command = (out / (mode + '-commands.txt')).read_text(encoding='utf-8-sig')
    links = [line for line in command.splitlines() if 'vs_link_exe' in line and 'JPEGsnoop.exe' in line]
    assert len(links) == 1
    response = (out / (mode + '-responses.txt')).read_text(encoding='utf-8-sig')
    verify_profile_link_options(links[0] + '\n' + response, mode, arch, database)
    build_log = (out / (mode + '-build.log')).read_text(encoding='utf-8-sig')
    actual = [line for line in build_log.splitlines()
              if 'link.exe' in line.lower() and 'vs_link_exe' not in line.lower()
              and re.search(r'(?i)/out:(?:\"[^\"]*|[^\s\"]*)JPEGsnoop\.exe(?=[\s\"]|$)', line)]
    assert actual, 'missing actual product linker command'
    for line in actual:
        verify_profile_link_options(line + '\n' + response, mode, arch, database)


def build_mode(out, mode, database, product_source, arch):
    print('P6 product link', mode, flush=True)
    build = out / 'build'
    run(['cmake', '-G', 'Ninja', '-S', product_source / 'source/native_ui', '-B', build,
         '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
         '-DJPEGSNOOP_NATIVE_VERIFICATION=ON',
         '-DCMAKE_NINJA_FORCE_RESPONSE_FILE=ON', '-DJPEGSNOOP_LINK_EVIDENCE=ON',
         '-DJPEGSNOOP_PGO_MODE=' + mode,
         '-DJPEGSNOOP_PGO_DATABASE=' + str(database)], out / (mode + '-configure.log'))
    # CMake's vs_link_exe captures successful link stdout unless VERBOSE is
    # present (Kitware Source/cmcmd.cxx, VisualStudioLink/RunCommand). Ninja -v
    # alone only prints the wrapper invocation and hides MSVC's PGO-use proof.
    run(['cmake', '-E', 'env', 'VERBOSE=1', 'cmake', '--build', build, '--target',
         'JPEGsnoopNativeGUI', '--parallel', '3', '--', '-v', '-d', 'keeprsp'],
        out / (mode + '-build.log'))
    command = subprocess.check_output(['ninja', '-C', str(build), '-t', 'commands', 'JPEGsnoopNativeGUI'], text=True)
    (out / (mode + '-commands.txt')).write_text(command, encoding='utf-8')
    dependencies = subprocess.check_output(['ninja', '-C', str(build), '-t', 'deps'], text=True)
    assert dependencies.strip(), 'missing actual compiler header dependencies'
    (out / (mode + '-dependencies.txt')).write_text(dependencies, encoding='utf-8')
    links = [line for line in command.splitlines() if 'vs_link_exe' in line and 'JPEGsnoop.exe' in line]
    assert len(links) == 1
    response = '\n'.join(p.read_text(encoding='utf-8-sig', errors='strict') for p in sorted(build.rglob('*.rsp')))
    (out / (mode + '-responses.txt')).write_text(response, encoding='utf-8')
    shutil.copyfile(build / 'product/JPEGsnoop.map', out / (mode + '-product.map'))
    retained_profile_link_options(out, mode, arch, database)
    compiler = load(build / 'compile_commands.json')
    assert 'JPEGSNOOP_NATIVE_VERIFICATION:BOOL=ON' in (build/'CMakeCache.txt').read_text()
    shutil.copyfile(build/'CMakeCache.txt',out/(mode+'-cache.txt'))
    assert compiler and all('/GL' in row['command'] for row in compiler if '/source/native_' in row['file'].replace('\\', '/'))
    save(out / (mode + '-compiler.json'), compiler)
    inputs = link_inputs(build, product_source); save(out / (mode + '-inputs.json'), inputs)
    return build / 'product/JPEGsnoop.exe', compiler, inputs


def dependency_evidence(exe, map_path, build_log, arch, out):
    from P13ReachabilityCensus import parse_map
    from BinarySizeAudit import inspect
    segments, symbols = parse_map(map_path.read_text(encoding='utf-8-sig', errors='replace'))
    assert segments and len(symbols) > 100
    assert not any(row['family'] == 'mfc_atl' for row in symbols), 'MFC/ATL object remains in final map'
    text = build_log.read_text(encoding='utf-8-sig', errors='replace')
    assert not re.search(r'(?i)(?:^|[\\/\s])(?:uafxcw|nafxcw|mfc\w*|atls|atlthunk)\.lib', text)
    # List actual linked module/symbol evidence. A mere mention of a library
    # search or source filename is not proof that its code was linked.
    modules = sorted(set(row['module'] for row in symbols))
    result = {'scope': 'Actual public map and linker selection; public ranges are not exact object sizes',
              'arch': arch, 'exe': info(exe), 'map': info(map_path), 'link_log': info(build_log),
              'pe': inspect(exe), 'modules': modules,
              'public_symbols': len(symbols), 'mfc_atl_public_symbols': 0,
              'webp_modules': [name for name in modules if 'webp' in name.lower()],
              'sharpyuv_modules': [name for name in modules if 'sharpyuv' in name.lower()]}
    save(out, result)
    return result


def comparable(value):
    return {key: value[key] for key in ('source', 'workers', 'repair', 'exports', 'logs', 'summary', 'exit_code')}


def ordered(block):
    a, b = ROLES if block % 2 == 0 else ROLES[::-1]
    return a, b, b, a


def profile_inputs(out):
    from N02PerformanceFrozen import validate_fixture
    training, held = (out / name for name in ('training-input', 'holdout-input'))
    train = validate_fixture(load(training / 'fixtures.json'), 128, 4, training)
    check = validate_fixture(load(held / 'fixtures.json'), PROFILE_JPEG, PROFILE_MIXED, held)
    assert {r['sha256'] for f in train.values() for r in f['streams']}.isdisjoint(
        r['sha256'] for f in check.values() for r in f['streams'])
    original = load(out / 'original-holdout.json')
    validate_fixture(original, 128, 4)
    for kind, sample in original.items():
        assert sample['streams'] == check[kind]['streams'][:len(sample['streams'])]
        assert all(check[kind]['inputs'][k] == v for k, v in sample['inputs'].items())
    return train, check


def profile_position(name, block, pos, row):
    assert row['position'] == pos and row['role'] == ordered(block)[pos]
    assert len(row['observations']) == PROFILE_REPEATS
    for index, obs in enumerate(row['observations']):
        assert Path(obs['relative']).as_posix() == f'timing/{name}/b{block}-p{pos}-s{index}'
        assert math.isfinite(obs['seconds']) and 0 < obs['seconds'] < PRODUCT_COMPLETION_SECONDS
    assert row['seconds'] == sum(v['seconds'] for v in row['observations'])


def analyze(blocks):
    assert len(blocks) == BLOCKS
    samples, controls, ratios = {k: [] for k in ROLES}, {k: [] for k in ROLES}, []
    for index, rows in enumerate(blocks):
        assert tuple(r['role'] for r in rows) == ordered(index)
        values = {role: [row['seconds'] for row in rows if row['role'] == role] for role in ROLES}
        for role, numbers in values.items():
            assert len(numbers) == 2 and min(numbers) > 0 and all(map(math.isfinite, numbers))
            samples[role] += numbers
            controls[role].append(max(numbers) / min(numbers))
        ratios.append(sum(values['optimized']) / sum(values['reference']))
    medians = {role: statistics.median(numbers) for role, numbers in samples.items()}
    ratio, pair = medians['optimized'] / medians['reference'], statistics.median(ratios)
    spreads = {role: statistics.median(numbers) for role, numbers in controls.items()}
    control, speed = max(spreads.values()) <= 1.05, max(ratio, pair) <= 1.05
    return {'status': 'PASS' if control and speed else 'REVIEW_CONTROL_BIAS' if not control else 'REVIEW_SLOWDOWN',
            'candidate_over_reference': ratio, 'median_block_ratio': pair, 'median_seconds': medians,
            'same_binary_median_spread': spreads, 'slowdown_gate_pass': speed, 'control_gate_pass': control}


def optimization_verdict(report):
    assert set(report['performance']) == {name for name, _, _, _ in MODES}
    speed = all(row['status'] == 'PASS' for row in report['performance'].values())
    reference, optimized = (report['executables'][role]['bytes'] for role in ROLES)
    smaller = optimized < reference
    faster = any(max(row['candidate_over_reference'], row['median_block_ratio']) <= .95
                 for row in report['performance'].values())
    limit = min({'x64': 5065984, 'ARM64': 5993574}[report['arch']], reference * 110 // 100)
    size = optimized <= limit
    return {'status': 'PASS_EXPERIMENT', 'performance_pass': speed, 'size_pass': size,
            'decision': 'PGO_ELIGIBLE' if speed and size and (smaller or faster) else 'RETAIN_LTCG_OR_REVIEW'}


def pipeline(out, arch, feasibility=False, clean_source=None):
    from P14PgoPipeline import install_profiler, profile_usage
    from P44NativeProductResources import inspect
    from P121UiResourceBaseline import pe_resources
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out = out.resolve(); out.mkdir(parents=True, exist_ok=False)
    product_source = ROOT
    clean_manifest = None
    if clean_source is not None:
        from P8CleanSource import verify
        clean_source = clean_source.resolve()
        clean_manifest = verify(clean_source)
        product_source = clean_source / 'source'
        assert clean_manifest['commit'] == subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        for name, expected in clean_manifest['files'].items():
            if (ROOT / name).is_file() and 'clean release build documentation' not in expected['reasons']:
                assert info(ROOT / name) == {key: expected[key] for key in ('bytes', 'sha256')}
        # Preserve the exact manifest bytes prepared on the Linux host. JSON
        # reserialization on Windows would translate LF to CRLF and break the
        # source identity carried through selection and final aggregation.
        shutil.copyfile(clean_source / 'manifest.json', out / 'clean-source-manifest.json')
        assert info(out / 'clean-source-manifest.json') == info(clean_source / 'manifest.json')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    sources = {name: info(ROOT / name) for name in names if name}
    save(out / 'sources.json', sources)
    if clean_manifest is None:
        # Build the development profile from a separate directory, without
        # even the tracked historical demux archive or the restore scripts.
        product_source=out/'native-source'
        for name in sources:
            if name.startswith(('source/','res/')) or name=='VERSION.txt':
                dst=product_source/name
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,dst)
                assert info(dst)==sources[name]
    database = out / 'JPEGsnoop.pgd'
    report = {'status': 'RUNNING', 'scope': 'FRESH_UNMODIFIED_NATIVE_PRODUCT_PGO', 'arch': arch,
              'commit': revision, 'release_ready': False, 'training_seed': TRAIN_SEED, 'holdout_seed': HOLD_SEED,
              'profile_increment_policy': profile_increment_policy(arch),
              'profile_probe_increments_thread_safe': profile_increment_policy(arch) == 'EXACT',
              'profile_database_path': str(database),
              'feasibility_only': feasibility,
              'clean_source_build': clean_manifest is not None,
              'completion_limits': {'instrumented_training': TRAINING_COMPLETION_SECONDS,
                                    'ordinary_reference_and_optimized': PRODUCT_COMPLETION_SECONDS}}
    save(out / 'report.json', report)
    assert not list((product_source/'third_party/libwebp/lib').rglob('*.lib'))
    runner = out / 'NativeUiDesktopRunner.exe'
    run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
         '/DJPEGSNOOP_PROFILE_COLLECTION_DESKTOP=1',
         ROOT / 'tests/NativeUiDesktopRunner.cpp', 'user32.lib', '/Fo' + str(out / 'desktop.obj'),
         '/Fe' + str(runner), '/link', '/SUBSYSTEM:CONSOLE'], out / 'desktop-build.log', 180)
    train = fixtures(out / 'training-input', TRAIN_SEED)
    if feasibility:
        held = fixtures(out / 'holdout-input', HOLD_SEED)
    else:
        with tempfile.TemporaryDirectory() as temp:
            original = fixtures(Path(temp) / 'original', HOLD_SEED)
        save(out / 'original-holdout.json', original)
        held = fixtures(out / 'holdout-input', HOLD_SEED, PROFILE_JPEG, PROFILE_MIXED)
        assert profile_inputs(out) == (train, held)
    assert set(row['sha256'] for group in train.values() for row in group['streams']).isdisjoint(
        row['sha256'] for group in held.values() for row in group['streams'])
    exe, compiler, objects = build_mode(out, 'OFF', database, product_source, arch)
    if clean_manifest is not None:
        from P8CleanSource import compiler_closure
        actual_closure = compiler_closure(compiler, (out / 'OFF-dependencies.txt').read_text(encoding='utf-8-sig'))
        for name in actual_closure['translation_units'] + actual_closure['headers']:
            assert name in clean_manifest['files'], ('clean build used undeclared source', name)
        report['clean_source_closure'] = actual_closure
        report['clean_source_manifest'] = info(out / 'clean-source-manifest.json')
        save(out / 'report.json', report)
    reference = out / 'reference/JPEGsnoop.exe'; reference.parent.mkdir(); shutil.copyfile(exe, reference)
    admission = inspect(reference, arch, out / 'reference-admission.json')
    exe, second_compiler, second_objects = build_mode(out, 'INSTRUMENT', database, product_source, arch)
    assert compiler == second_compiler and objects == second_objects, 'instrumentation changed an input object'
    instrumented = out / 'instrumented/JPEGsnoop.exe'
    instrumented.parent.mkdir(); shutil.copyfile(exe, instrumented)
    assert database.is_file() and database.stat().st_size > 0
    initial = info(database)
    profile_folder = out / 'collected'; profile_folder.mkdir()
    old_profile = os.environ.get('VCPROFILE_PATH')
    os.environ['VCPROFILE_PATH'] = str(profile_folder)
    profiler_folder = out / 'profiler'; profiler_folder.mkdir()
    copied = install_profiler(exe, arch, profiler_folder)
    training = {}
    try:
        for name, corpus, workers, repair in MODES:
            print('P6 ordinary GUI training', arch, name, flush=True)
            training[name] = invoke(runner, exe, out / 'training-input' / corpus, train[corpus],
                                    out / 'owned-work', out / 'training' / name, workers, repair,
                                    training_diagnostics=True)
    finally:
        for path in copied: path.unlink()
        if old_profile is None: os.environ.pop('VCPROFILE_PATH', None)
        else: os.environ['VCPROFILE_PATH'] = old_profile
    profiles = sorted(set(out.rglob('*.pgc')))
    assert profiles and all(path.stat().st_size > 0 for path in profiles)
    pgc = {str(path.relative_to(out)): info(path) for path in profiles}
    retained = out / 'profile-evidence'; retained.mkdir()
    for index, path in enumerate(profiles): shutil.copyfile(path, retained / f'{index:03}.pgc.evidence')
    run(['pgomgr', '/merge', *profiles, database], out / 'merge.log')
    merged = info(database); assert merged != initial
    shutil.copyfile(database, retained / 'merged.pgd.evidence')
    for index, path in enumerate(profiles):
        assert info(retained / f'{index:03}.pgc.evidence') == pgc[str(path.relative_to(out))]
        if path.exists(): assert info(path) == pgc[str(path.relative_to(out))]; path.unlink()
    assert not list(out.rglob('*.pgc'))
    summary = out / 'summary'; summary.mkdir(); shutil.copyfile(database, summary / database.name)
    run(['pgomgr', '/summary', '/detail', summary / database.name], out / 'profile-detail.log', cwd=summary)
    detail = (out / 'profile-detail.log').read_text(encoding='utf-8-sig', errors='strict')
    counter_values = re.findall(r'Max Probe Counter:\s*0x([0-9a-fA-F]+)', detail)
    assert len(counter_values) == 1
    maximum_counter = int(counter_values[0], 16)
    assert 0 < maximum_counter < 0xffffffff // 2, ('profile counter headroom', maximum_counter)
    assert not re.search(r'(?i)counter.*overflow|overflow.*counter', detail)
    assert info(database) == merged == info(retained / 'merged.pgd.evidence')
    exe, final_compiler, final_objects = build_mode(out, 'USE', database, product_source, arch)
    assert compiler == final_compiler and objects == final_objects, 'profile relink changed an input object'
    build_log = (out / 'USE-build.log').read_text(errors='replace')
    assert not re.search(r'(?i)LNK(?:1268|1257|1269|1270|1271|1272|1273|1274|1275)|profile.*(?:ignored|not found|mismatch|out of date|invalid)', build_log)
    usage = profile_usage(build_log)
    optimized = out / 'optimized/JPEGsnoop.exe'; optimized.parent.mkdir(); shutil.copyfile(exe, optimized)
    optimized_admission = inspect(optimized, arch, out / 'optimized-admission.json')
    assert admission['imports'] == optimized_admission['imports']
    assert not any('pgort' in dll.lower() for dll in optimized_admission['imports'])
    assert pe_resources(reference.read_bytes()) == pe_resources(optimized.read_bytes())
    images = dict(zip(ROLES, (reference, optimized)))
    dependencies = {role: dependency_evidence(image, out / (mode + '-product.map'),
        out / (mode + '-build.log'), arch, out / (role + '-dependencies.json'))
        for role, mode, image in (('reference', 'OFF', reference), ('optimized', 'USE', optimized))}
    report.update(profile_use=usage, initial_pgd=initial, merged_pgd=merged, pgc=pgc,
                  instrumented=info(instrumented), profile_counter_bits=32, maximum_profile_counter=maximum_counter,
                  input_objects_unchanged=True, compiler_commands_unchanged=True,
                  executables={role: info(path) for role, path in images.items()},
                  training=training, dependencies=dependencies, holdout={}, performance={})
    save(out / 'report.json', report)
    for name, corpus, workers, repair in MODES:
        evidence = {}
        for role, image in images.items():
            print('P6 held-out ordinary GUI', arch, name, role, flush=True)
            evidence[role] = invoke(runner, image, out / 'holdout-input' / corpus, held[corpus],
                                   out / 'owned-work', out / 'holdout' / name / role, workers, repair)
        assert comparable(evidence['reference']) == comparable(evidence['optimized']), ('heldout behavior', name)
        report['holdout'][name] = evidence
        save(out / 'report.json', report)
        if feasibility: continue
        timing = {'blocks': [], 'warmup': [], 'repeats': PROFILE_REPEATS, 'invocations': 0}
        report['performance'][name] = timing
        for block in range(-1, BLOCKS):
            rows = []
            for position, role in enumerate(ordered(block)):
                observations = []
                for repeat in range(PROFILE_REPEATS):
                    folder = out / 'timing' / name / f'b{block}-p{position}-s{repeat}'
                    observation = invoke(runner, images[role], out / 'holdout-input' / corpus, held[corpus],
                                         out / 'owned-work', folder, workers, repair)
                    assert comparable(observation) == comparable(evidence[role]), ('timed behavior', name, block, position)
                    observations.append({'relative': folder.relative_to(out).as_posix(),
                                         'observation': info(folder / 'observation.json'), **observation['measurement']})
                    timing['invocations'] += 1
                rows.append({'role': role, 'position': position, 'seconds': sum(row['seconds'] for row in observations),
                             'observations': observations})
                profile_position(name, block, position, rows[-1])
            if block < 0: timing['warmup'] = rows
            else: timing['blocks'].append(rows)
            save(out / 'report.json', report)
            print('P6 actual GUI timing', arch, name, block, flush=True)
        timing.update(analyze(timing['blocks']))
        save(out / 'report.json', report)
    assert sources == {name: info(ROOT / name) for name in sources}
    if clean_manifest is None:
        assert manifest(product_source)=={k:v for k,v in sources.items()
                                         if k.startswith(('source/','res/')) or k=='VERSION.txt'}
    if clean_manifest is not None:
        assert all(info(product_source / name) == {key: row[key] for key in ('bytes', 'sha256')}
                   for name, row in clean_manifest['files'].items())
    assert train == load(out / 'training-input/fixtures.json') and held == load(out / 'holdout-input/fixtures.json')
    for corpus in ('jpeg', 'mixed'):
        assert train[corpus]['inputs'] == manifest(out / 'training-input' / corpus)
        assert held[corpus]['inputs'] == manifest(out / 'holdout-input' / corpus)
    if feasibility:
        report.update(status='PASS_FEASIBILITY', performance_pass=False,
                      size_pass=info(optimized)['bytes'] <= {'x64': 5065984, 'ARM64': 5993574}[arch],
                      decision='PERFORMANCE_AND_FINAL_SOURCE_QUALIFICATION_PENDING')
        save(out / 'report.json', report)
        return report
    # Apply both the fixed cumulative budget and the immediate-reference 10%
    # limit. Any growth also needs measured repeatable runtime benefit.
    report.update(optimization_verdict(report))
    save(out / 'report.json', report)
    return report


def replay(out):
    report = load(out / 'report.json')
    assert report['status'] in ('PASS_EXPERIMENT', 'PASS_FEASIBILITY') and not report['release_ready']
    assert report['commit'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    assert load(out / 'sources.json') == {name: info(ROOT / name) for name in load(out / 'sources.json')}
    assert report['profile_increment_policy'] == profile_increment_policy(report['arch'])
    assert report['profile_probe_increments_thread_safe'] is (profile_increment_policy(report['arch']) == 'EXACT')
    for mode in ('OFF', 'INSTRUMENT', 'USE'):
        retained_profile_link_options(out, mode, report['arch'], report['profile_database_path'])
    assert report['compiler_commands_unchanged'] and report['input_objects_unchanged']
    assert load(out / 'OFF-compiler.json') == load(out / 'INSTRUMENT-compiler.json') == load(out / 'USE-compiler.json')
    assert load(out / 'OFF-inputs.json') == load(out / 'INSTRUMENT-inputs.json') == load(out / 'USE-inputs.json')
    if report.get('clean_source_build'):
        from P8CleanSource import compiler_closure
        assert info(out / 'clean-source-manifest.json') == report['clean_source_manifest']
        clean_manifest = load(out / 'clean-source-manifest.json')
        assert clean_manifest['commit'] == report['commit']
        closure = compiler_closure(load(out / 'OFF-compiler.json'),
                                   (out / 'OFF-dependencies.txt').read_text(encoding='utf-8-sig'))
        assert closure == report['clean_source_closure']
        assert set(closure['translation_units'] + closure['headers']) <= set(clean_manifest['files'])
        for name, row in clean_manifest['files'].items():
            if 'clean release build documentation' not in row['reasons']:
                assert info(ROOT / name) == {key: row[key] for key in ('bytes', 'sha256')}
    for role in ROLES: assert info(out / role / 'JPEGsnoop.exe') == report['executables'][role]
    for role, mode in (('reference', 'OFF'), ('optimized', 'USE')):
        dependency = report['dependencies'][role]
        assert dependency == load(out / (role + '-dependencies.json'))
        assert dependency['map'] == info(out / (mode + '-product.map'))
        assert dependency['link_log'] == info(out / (mode + '-build.log'))
        assert dependency['exe'] == report['executables'][role]
    assert info(out / 'profile-evidence/merged.pgd.evidence') == report['merged_pgd']
    assert info(out / 'instrumented/JPEGsnoop.exe') == report['instrumented']
    assert report['profile_counter_bits'] == 32 and 0 < report['maximum_profile_counter'] < 0xffffffff // 2
    detail = (out / 'profile-detail.log').read_text(encoding='utf-8-sig')
    maximum = re.findall(r'Max Probe Counter:\s*0x([0-9a-fA-F]+)', detail)
    assert len(maximum) == 1 and int(maximum[0], 16) == report['maximum_profile_counter']
    for index, value in enumerate(report['pgc'].values()): assert info(out / 'profile-evidence' / f'{index:03}.pgc.evidence') == value
    def verify_observation(observed, role, workers, repair):
        assert observed['status'] == 'PASS' and observed['exit_code'] == 0
        assert observed['ordinary_gui_route'] and not observed['instrumented_training']
        assert observed['exe'] == report['executables'][role]
        assert observed['workers'] == workers and observed['repair'] == repair and observed['dpi'] == 96
        assert observed['completion_limit_seconds'] == PRODUCT_COMPLETION_SECONDS
        assert 0 <= observed['setup_closed_seconds'] <= observed['start_observed_seconds'] < 30
        assert observed['profile_restored'] and observed['default_directory_restored']
        measurement = observed['measurement']
        assert 0 < measurement['seconds'] < PRODUCT_COMPLETION_SECONDS
        assert 0 <= measurement['cpu_seconds'] and math.isfinite(measurement['cpu_seconds'])
        assert 0 < measurement['peak_private_bytes'] <= LIMIT
        assert 0 <= measurement['peak_pagefile_bytes'] <= LIMIT
        assert measurement['samples'] > 0 and measurement['poll_seconds'] == .01
    if not report['feasibility_only']:
        train, held = profile_inputs(out)
        assert report['training_seed'] == TRAIN_SEED and report['holdout_seed'] == HOLD_SEED
        for name, corpus, _, _ in MODES:
            assert report['training'][name]['source'] == train[corpus]['inputs']
            for role in ROLES:
                assert report['holdout'][name][role]['source'] == held[corpus]['inputs']
    for name, _, workers, repair in MODES:
        reference, optimized = (report['holdout'][name][role] for role in ROLES)
        assert comparable(reference) == comparable(optimized)
        for role in ROLES:
            directory = out / 'holdout' / name / role
            observed = load(directory / 'observation.json')
            verify_observation(observed, role, workers, repair)
            assert comparable(observed) == comparable(report['holdout'][name][role])
            assert observed['logs'] == manifest(directory / 'reports')
            assert observed['profile_restored'] and observed['default_directory_restored']
            desktop_facts(directory.with_suffix('.desktop.jsonl'))
        if report['feasibility_only']:
            assert not report['performance'] and report['status'] == 'PASS_FEASIBILITY'
            continue
        timing = report['performance'][name]
        assert timing['repeats'] == PROFILE_REPEATS
        assert timing['invocations'] == 4 * (BLOCKS + 1) * PROFILE_REPEATS == 144
        for block, rows in enumerate([timing['warmup']] + timing['blocks'], -1):
            assert tuple(row['role'] for row in rows) == ordered(block)
            for pos, row in enumerate(rows):
                profile_position(name, block, pos, row)
                for value in row['observations']:
                    directory = out / value['relative']
                    assert directory.resolve().is_relative_to(out.resolve())
                    assert info(directory / 'observation.json') == value['observation']
                    observed = load(directory / 'observation.json')
                    verify_observation(observed, row['role'], workers, repair)
                    assert comparable(observed) == comparable(report['holdout'][name][row['role']])
                    assert observed['logs'] == manifest(directory / 'reports')
                    assert observed['measurement'] == {key: value[key] for key in observed['measurement']}
                    assert observed['profile_restored'] and observed['default_directory_restored']
                    desktop_facts(directory.with_suffix('.desktop.jsonl'))
        assert all(timing[key] == value for key, value in analyze(timing['blocks']).items())
    if report['feasibility_only']:
        assert report['performance_pass'] is False and report['decision'] == 'PERFORMANCE_AND_FINAL_SOURCE_QUALIFICATION_PENDING'
        assert report['size_pass'] == (report['executables']['optimized']['bytes'] <= {'x64': 5065984, 'ARM64': 5993574}[report['arch']])
    else:
        assert all(report[key] == value for key, value in optimization_verdict(report).items())
    return {'status': 'PASS', 'arch': report['arch'], 'decision': report['decision'],
            'pgo_eligible': report['decision'] == 'PGO_ELIGIBLE',
            'scope': 'Independent retained raw observation and balanced timing replay'}


def profile_link_preflight():
    accepted, rejected = 0, 0
    for arch in ('x64', 'ARM64'):
        for database in ('D:/profile.pgd', 'D:/work space/profile.pgd'):
            for mode in ('OFF', 'INSTRUMENT', 'USE'):
                option = '' if mode == 'OFF' else (
                    '/GENPROFILE:' + profile_increment_policy(arch) + ',COUNTER32,PGD=' + database
                    if mode == 'INSTRUMENT' else '/USEPROFILE:PGD=' + database)
                quoted = '\"' + option + '\"' if ' ' in option else option
                verify_profile_link_options('/LTCG ' + quoted, mode, arch, database)
                accepted += 1
    database = 'D:/profile.pgd'
    valid = '/LTCG /GENPROFILE:NOEXACT,COUNTER32,PGD=' + database
    invalid = [
        ('x64', 'INSTRUMENT', valid.replace('NOEXACT', 'EXACT')),
        ('ARM64', 'INSTRUMENT', valid),
        ('x64', 'INSTRUMENT', valid.replace('COUNTER32', 'COUNTER64')),
        ('x64', 'INSTRUMENT', valid + ',NOPATH'),
        ('x64', 'INSTRUMENT', valid + ',NOTRACKEH'),
        ('x64', 'INSTRUMENT', valid + ',EXACT'),
        ('x64', 'INSTRUMENT', valid + ',COUNTER64'),
        ('x64', 'INSTRUMENT', valid + ' /GENPROFILE'),
        ('x64', 'INSTRUMENT', valid + ' /FASTGENPROFILE'),
        ('x64', 'INSTRUMENT', valid + ' /USEPROFILE:PGD=' + database),
        ('x64', 'INSTRUMENT', valid + ' /GENPROFILE:EXACT,COUNTER32,PGD=' + database),
        ('x64', 'INSTRUMENT', valid + ' -GENPROFILE:EXACT,COUNTER32,PGD=' + database),
        ('x64', 'INSTRUMENT', valid + ' -FASTGENPROFILE'),
        ('x64', 'INSTRUMENT', valid + '\",NOPATH\"'),
        ('x64', 'INSTRUMENT', valid.replace(database, '')),
        ('x64', 'INSTRUMENT', valid.replace(database, 'D:/other.pgd')),
        ('x64', 'INSTRUMENT', '/LTCG \"' + valid[6:] + '\"EXACT'),
        ('x64', 'INSTRUMENT', '/LTCG \"' + valid[6:]),
        ('x64', 'OFF', valid),
        ('x64', 'USE', valid),
        ('x64', 'USE', '/LTCG /USEPROFILE'),
        ('ARM', 'INSTRUMENT', valid),
    ]
    for arch, mode, flags in invalid:
        try: verify_profile_link_options(flags, mode, arch, database)
        except AssertionError: rejected += 1
        else: raise AssertionError(('invalid profile options accepted', arch, mode, flags))
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        declared = 'cmake -E vs_link_exe -- link.exe /out:product/JPEGsnoop.exe ' + valid
        actual = 'D:/tools/link.exe /out:product/JPEGsnoop.exe ' + valid
        (folder / 'INSTRUMENT-commands.txt').write_text(declared, encoding='utf-8')
        (folder / 'INSTRUMENT-responses.txt').write_text('', encoding='utf-8')
        (folder / 'INSTRUMENT-build.log').write_text(actual, encoding='utf-8')
        retained_profile_link_options(folder, 'INSTRUMENT', 'x64', database); accepted += 1
        for wrong in (actual + ',NOPATH', actual.replace('NOEXACT', 'EXACT'), actual + ' /GENPROFILE', declared):
            (folder / 'INSTRUMENT-build.log').write_text(wrong, encoding='utf-8')
            try: retained_profile_link_options(folder, 'INSTRUMENT', 'x64', database)
            except AssertionError: rejected += 1
            else: raise AssertionError(('invalid actual link evidence accepted', wrong))
    return {'accepted': accepted, 'expected_rejections': rejected, 'status': 'PASS_PORTABLE_LINK_POLICY_ONLY'}


def preflight():
    policy = profile_link_preflight()
    from PIL import Image
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        a = fixtures(root / 'a', TRAIN_SEED, 2, 1)
        b = fixtures(root / 'b', HOLD_SEED, 2, 1)
        assert a != b and a['mixed']['positive_inputs'] == 8
        image = Image.new('RGB', (16, 12), (23, 45, 67))
        with Image.open(io.BytesIO(psd(image, 1))) as decoded:
            decoded.load(); assert decoded.convert('RGB').tobytes() == image.tobytes()
    def observations(ratio=1., drift=1.):
        blocks = []
        for block in range(BLOCKS):
            counts = Counter(); rows = []
            for role in ordered(block):
                seconds = (ratio if role == 'optimized' else 1.) * (drift if counts[role] else 1.)
                counts[role] += 1; rows.append({'role': role, 'seconds': seconds})
            blocks.append(rows)
        return blocks
    assert analyze(observations())['status'] == 'PASS'
    assert analyze(observations(1.1))['status'] == 'REVIEW_SLOWDOWN'
    assert analyze(observations(1., 1.1))['status'] == 'REVIEW_CONTROL_BIAS'
    assert analyze(observations(1.05001))['status'] == 'REVIEW_SLOWDOWN'
    assert analyze(observations(1., 1.05001))['status'] == 'REVIEW_CONTROL_BIAS'
    sample = dict(role='reference', position=0, seconds=4., observations=[
        dict(seconds=1., relative=f'timing/jpeg-128/b0-p0-s{i}') for i in range(4)])
    profile_position('jpeg-128', 0, 0, sample)
    for update in (dict(position=1), dict(role='optimized'), dict(seconds=3.),
                   dict(observations=sample['observations'][:2],seconds=2.),
                   dict(observations=sample['observations'][:1]*4)):
        try:
            profile_position('jpeg-128', 0, 0, {**sample, **update})
        except AssertionError:
            continue
        raise AssertionError('incomplete or reassigned timing position')
    print(json.dumps(policy, sort_keys=True))
    print('P6 fixture independence, PSD bytes and timing negative controls PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--observe', type=Path)
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=('x64', 'ARM64'))
    parser.add_argument('--feasibility', action='store_true')
    parser.add_argument('--clean-source', type=Path, help='P8 prepared tree; all actual product compilation uses its source subdirectory')
    args = parser.parse_args()
    if args.preflight: preflight()
    elif args.observe: observe(load(args.observe))
    elif args.replay: print(json.dumps(replay(args.replay.resolve())))
    else:
        assert args.out and args.arch
        try:
            result = pipeline(args.out, args.arch, args.feasibility, args.clean_source)
        except Exception:
            path = args.out.resolve() / 'report.json'
            if path.exists():
                failed = load(path)
                failed.update(status='FAIL', error=traceback.format_exc())
                save(path, failed)
            raise
        print(json.dumps({key: result[key] for key in ('status', 'arch', 'decision', 'performance_pass', 'size_pass')}))
