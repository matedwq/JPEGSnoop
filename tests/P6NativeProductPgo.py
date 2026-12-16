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
from pathlib import Path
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
LIMIT = 768 * 1024**2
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
                'private_bytes': current.PrivateUsage, 'peak_working_set': current.PeakWorkingSetSize}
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
    process, created = None, False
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
            meter = process_meter(process)
            before = meter(); peak = before['private_bytes']; samples = 0
            started = time.perf_counter()
            assert g.post(control(1), 0xf5, 0, 0)
            completion = None
            while time.perf_counter() - started < 300:
                assert process.poll() is None, ('batch process exited', process.returncode)
                current = meter(); samples += 1; peak = max(peak, current['private_bytes'])
                assert peak <= LIMIT, ('actual product private memory', peak)
                for candidate in g.owned(process.pid):
                    if not g.visible(candidate) or g.txt(g.klass, candidate) != '#32770': continue
                    texts = [g.child_text(w) for w in g.collect(g.enumchild, candidate)
                             if g.visible(w) and g.txt(g.klass, w) == 'Static']
                    assert 'Batch processing failed. Check the log.' not in texts, texts
                    if 'Batch Processing Complete!' in texts: completion = candidate; break
                if completion: break
                time.sleep(.01)
            assert completion, 'actual Batch completion timeout'
            seconds = time.perf_counter() - started
            after = meter()
            report['measurement'] = {'seconds': seconds, 'cpu_seconds': after['cpu_seconds'] - before['cpu_seconds'],
                                     'peak_private_bytes': max(peak, after['private_bytes']),
                                     'peak_working_set': after['peak_working_set'], 'samples': samples, 'poll_seconds': .01}
            # All disk reads and hash comparisons occur after real completion.
            text = g.full_analysis_text(window)
            (out / 'complete-log.txt').write_text(text, encoding='utf-8')
            report['summary'] = public_summary(text)
            expected_workers = min(job['workers'], job['fixture']['input_count'])
            expected = f"Batch workers: requested {job['workers']}, started {expected_workers}, input files {job['fixture']['input_count']}"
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
        raise
    finally:
        if process is not None and process.poll() is None:
            process.kill(); process.wait(timeout=10)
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


def invoke(runner, exe, source, fixture, work, out, workers, repair):
    jobfile = out.with_suffix('.job.json')
    job = {key: str(value.resolve()) for key, value in dict(exe=exe, source=source, work=work, out=out).items()}
    job.update(workers=workers, repair=repair, fixture=fixture)
    save(jobfile, job)
    log, desktop = out.with_suffix('.controller.log'), out.with_suffix('.desktop.jsonl')
    run([runner, desktop, '420', '--', sys.executable, Path(__file__).resolve(), '--observe', jobfile], log, 450)
    facts = desktop_facts(desktop)
    result = load(out / 'observation.json')
    assert result['status'] == 'PASS' and result['profile_restored'] and result['default_directory_restored']
    assert result['exe'] == info(exe) and result['source'] == fixture['inputs'] and result['exit_code'] == 0
    assert result['logs'] == manifest(out / 'reports')
    result['desktop'] = facts
    return result


def link_inputs(build):
    result = {p.relative_to(build).as_posix(): info(p) for p in sorted(build.rglob('*'))
              if p.is_file() and p.suffix.lower() in ('.obj', '.res', '.pch', '.lib')}
    assert len(result) > 30 and any(name.endswith('.res') for name in result)
    return result


def build_mode(out, mode, database):
    build = out / 'build'
    run(['cmake', '-G', 'Ninja', '-S', ROOT / 'source/native_ui', '-B', build,
         '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
         '-DCMAKE_NINJA_FORCE_RESPONSE_FILE=ON', '-DJPEGSNOOP_PGO_MODE=' + mode,
         '-DJPEGSNOOP_PGO_DATABASE=' + str(database)], out / (mode + '-configure.log'))
    run(['cmake', '--build', build, '--target', 'JPEGsnoopNativeGUI', '--parallel', '3',
         '--', '-v', '-d', 'keeprsp'], out / (mode + '-build.log'))
    command = subprocess.check_output(['ninja', '-C', str(build), '-t', 'commands', 'JPEGsnoopNativeGUI'], text=True)
    (out / (mode + '-commands.txt')).write_text(command, encoding='utf-8')
    links = [line for line in command.splitlines() if 'vs_link_exe' in line and 'JPEGsnoop.exe' in line]
    assert len(links) == 1
    response = '\n'.join(p.read_text(encoding='utf-8-sig', errors='strict') for p in sorted(build.rglob('*.rsp')))
    (out / (mode + '-responses.txt')).write_text(response, encoding='utf-8')
    flags = links[0] + '\n' + response
    assert '/LTCG' in flags.upper()
    assert ('/GENPROFILE:' in flags.upper()) == (mode == 'INSTRUMENT')
    assert ('/USEPROFILE:' in flags.upper()) == (mode == 'USE')
    compiler = load(build / 'compile_commands.json')
    assert compiler and all('/GL' in row['command'] for row in compiler if '/source/native_' in row['file'].replace('\\', '/'))
    save(out / (mode + '-compiler.json'), compiler)
    inputs = link_inputs(build); save(out / (mode + '-inputs.json'), inputs)
    return build / 'product/JPEGsnoop.exe', compiler, inputs


def comparable(value):
    return {key: value[key] for key in ('source', 'workers', 'repair', 'exports', 'logs', 'summary', 'exit_code')}


def ordered(block):
    a, b = ROLES if block % 2 == 0 else ROLES[::-1]
    return a, b, b, a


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


def pipeline(out, arch, feasibility=False):
    from P14PgoPipeline import install_profiler, profile_usage
    from P44NativeProductResources import inspect
    from P121UiResourceBaseline import pe_resources
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out = out.resolve(); out.mkdir(parents=True, exist_ok=False)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    sources = {name: info(ROOT / name) for name in names if name}
    save(out / 'sources.json', sources)
    report = {'status': 'RUNNING', 'scope': 'FRESH_UNMODIFIED_NATIVE_PRODUCT_PGO', 'arch': arch,
              'commit': revision, 'release_ready': False, 'training_seed': TRAIN_SEED, 'holdout_seed': HOLD_SEED,
              'feasibility_only': feasibility}
    save(out / 'report.json', report)
    run(['pwsh', '-NoProfile', '-File', ROOT / 'Restore_WebP.ps1', '-Platform', arch], out / 'restore.log')
    runner = out / 'NativeUiDesktopRunner.exe'
    run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
         ROOT / 'tests/NativeUiDesktopRunner.cpp', 'user32.lib', '/Fo' + str(out / 'desktop.obj'),
         '/Fe' + str(runner), '/link', '/SUBSYSTEM:CONSOLE'], out / 'desktop-build.log', 180)
    train = fixtures(out / 'training-input', TRAIN_SEED)
    held = fixtures(out / 'holdout-input', HOLD_SEED)
    assert set(row['sha256'] for group in train.values() for row in group['streams']).isdisjoint(
        row['sha256'] for group in held.values() for row in group['streams'])
    database = out / 'JPEGsnoop.pgd'
    exe, compiler, objects = build_mode(out, 'OFF', database)
    reference = out / 'reference/JPEGsnoop.exe'; reference.parent.mkdir(); shutil.copyfile(exe, reference)
    admission = inspect(reference, arch, out / 'reference-admission.json')
    exe, second_compiler, second_objects = build_mode(out, 'INSTRUMENT', database)
    assert compiler == second_compiler and objects == second_objects, 'instrumentation changed an input object'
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
            training[name] = invoke(runner, exe, out / 'training-input' / corpus, train[corpus],
                                    out / 'owned-work', out / 'training' / name, workers, repair)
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
    assert info(database) == merged == info(retained / 'merged.pgd.evidence')
    exe, final_compiler, final_objects = build_mode(out, 'USE', database)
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
    report.update(profile_use=usage, initial_pgd=initial, merged_pgd=merged, pgc=pgc,
                  input_objects_unchanged=True, compiler_commands_unchanged=True,
                  executables={role: info(path) for role, path in images.items()},
                  training=training, holdout={}, performance={})
    save(out / 'report.json', report)
    for name, corpus, workers, repair in MODES:
        evidence = {}
        for role, image in images.items():
            evidence[role] = invoke(runner, image, out / 'holdout-input' / corpus, held[corpus],
                                   out / 'owned-work', out / 'holdout' / name / role, workers, repair)
        assert comparable(evidence['reference']) == comparable(evidence['optimized']), ('heldout behavior', name)
        report['holdout'][name] = evidence
        save(out / 'report.json', report)
        if feasibility: continue
        timing = {'blocks': [], 'warmup': [], 'repeats': REPEATS, 'invocations': 0}
        report['performance'][name] = timing
        for block in range(-1, BLOCKS):
            rows = []
            for position, role in enumerate(ordered(block)):
                observations = []
                for repeat in range(REPEATS):
                    folder = out / 'timing' / name / f'b{block}-p{position}-s{repeat}'
                    observation = invoke(runner, images[role], out / 'holdout-input' / corpus, held[corpus],
                                         out / 'owned-work', folder, workers, repair)
                    assert comparable(observation) == comparable(evidence[role]), ('timed behavior', name, block, position)
                    observations.append({'relative': folder.relative_to(out).as_posix(),
                                         'observation': info(folder / 'observation.json'), **observation['measurement']})
                    timing['invocations'] += 1
                rows.append({'role': role, 'position': position, 'seconds': sum(row['seconds'] for row in observations),
                             'observations': observations})
            if block < 0: timing['warmup'] = rows
            else: timing['blocks'].append(rows)
            save(out / 'report.json', report)
            print('P6 actual GUI timing', arch, name, block, flush=True)
        timing.update(analyze(timing['blocks']))
        save(out / 'report.json', report)
    assert sources == {name: info(ROOT / name) for name in sources}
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
    speed = all(row['status'] == 'PASS' for row in report['performance'].values())
    smaller = info(optimized)['bytes'] < info(reference)['bytes']
    faster = any(max(row['candidate_over_reference'], row['median_block_ratio']) <= .95
                 for row in report['performance'].values())
    size_limit = {'x64': 5065984, 'ARM64': 5993574}[arch]
    size = info(optimized)['bytes'] <= size_limit
    report.update(status='PASS_EXPERIMENT', performance_pass=speed, size_pass=size,
                  decision='PGO_ELIGIBLE' if speed and size and (smaller or faster) else 'RETAIN_LTCG_OR_REVIEW')
    save(out / 'report.json', report)
    return report


def replay(out):
    report = load(out / 'report.json')
    assert report['status'] in ('PASS_EXPERIMENT', 'PASS_FEASIBILITY') and not report['release_ready']
    assert report['commit'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    assert load(out / 'sources.json') == {name: info(ROOT / name) for name in load(out / 'sources.json')}
    assert report['compiler_commands_unchanged'] and report['input_objects_unchanged']
    assert load(out / 'OFF-compiler.json') == load(out / 'INSTRUMENT-compiler.json') == load(out / 'USE-compiler.json')
    assert load(out / 'OFF-inputs.json') == load(out / 'INSTRUMENT-inputs.json') == load(out / 'USE-inputs.json')
    for role in ROLES: assert info(out / role / 'JPEGsnoop.exe') == report['executables'][role]
    assert info(out / 'profile-evidence/merged.pgd.evidence') == report['merged_pgd']
    for index, value in enumerate(report['pgc'].values()): assert info(out / 'profile-evidence' / f'{index:03}.pgc.evidence') == value
    for name, _, _, _ in MODES:
        reference, optimized = (report['holdout'][name][role] for role in ROLES)
        assert comparable(reference) == comparable(optimized)
        for role in ROLES:
            directory = out / 'holdout' / name / role
            observed = load(directory / 'observation.json')
            assert comparable(observed) == comparable(report['holdout'][name][role])
            assert observed['logs'] == manifest(directory / 'reports')
            assert observed['profile_restored'] and observed['default_directory_restored']
            desktop_facts(directory.with_suffix('.desktop.jsonl'))
        if report['feasibility_only']:
            assert not report['performance'] and report['status'] == 'PASS_FEASIBILITY'
            continue
        timing = report['performance'][name]
        assert timing['invocations'] == 4 * (BLOCKS + 1) * REPEATS
        for block, rows in enumerate([timing['warmup']] + timing['blocks'], -1):
            assert tuple(row['role'] for row in rows) == ordered(block)
            for row in rows:
                assert len(row['observations']) == REPEATS
                assert row['seconds'] == sum(value['seconds'] for value in row['observations'])
                for value in row['observations']:
                    directory = out / value['relative']
                    assert directory.resolve().is_relative_to(out.resolve())
                    assert info(directory / 'observation.json') == value['observation']
                    observed = load(directory / 'observation.json')
                    assert comparable(observed) == comparable(report['holdout'][name][row['role']])
                    assert observed['logs'] == manifest(directory / 'reports')
                    assert observed['measurement'] == {key: value[key] for key in observed['measurement']}
                    assert observed['profile_restored'] and observed['default_directory_restored']
                    desktop_facts(directory.with_suffix('.desktop.jsonl'))
        assert all(timing[key] == value for key, value in analyze(timing['blocks']).items())
    return {'status': 'PASS', 'arch': report['arch'], 'decision': report['decision'],
            'scope': 'Independent retained raw observation and balanced timing replay'}


def preflight():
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
    print('P6 fixture independence, PSD bytes and timing negative controls PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--observe', type=Path)
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=('x64', 'ARM64'))
    parser.add_argument('--feasibility', action='store_true')
    args = parser.parse_args()
    if args.preflight: preflight()
    elif args.observe: observe(load(args.observe))
    elif args.replay: print(json.dumps(replay(args.replay.resolve())))
    else:
        assert args.out and args.arch
        result = pipeline(args.out, args.arch, args.feasibility)
        print(json.dumps({key: result[key] for key in ('status', 'arch', 'decision', 'performance_pass', 'size_pass')}))
