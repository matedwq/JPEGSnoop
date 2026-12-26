#!/usr/bin/env python3
"""Separate observer telemetry for the unresolved historical active-Stop failure.

Only generated test observers change. Original retained executables and the
failed qualification stay intact. This diagnostic cannot close that gate.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import traceback

import NativeApplicationActiveStop as stop
import P34NativeForensic as forensic
import WindowsNativeBatchRegression as native
from P7ProductBatch import info, manifest, save

ROOT = Path(__file__).resolve().parents[1]
PRODUCER = 'd06e3a6039c9fdce2895457e8292f2cb11f2c98d'
PRODUCER_RUN = '51798518529'
PLAN = ('reference', 'candidate', 'candidate', 'reference')
TRACE_ENV = 'JPEGSNOOP_TEST_STOP_TELEMETRY'
SCOPE = ('Separate generated observers; unchanged production sources and strict '
         'Stop/output oracles. No qualification, selection or publication.')

# All records are collected on the observer/message-pump thread. The existing
# status logger remains unchanged except for measuring its own elapsed time.
# Trace-file I/O happens only after supervisor join and the final message drain.
HELPER = r'''
#include <array>
#include <cstdio>
namespace n02stop {
struct Record {
    unsigned kind, current, total;
    ULONGLONG tick, logMs;
    DWORD messageTick, age;
    unsigned logCalls;
};
struct Trace {
    std::array<Record, 8192> records{};
    unsigned count = 0, seen = 0, logCalls = 0;
    ULONGLONG startTick = 0, stopTick = 0, finishTick = 0, joinTick = 0;
    ULONGLONG logMs = 0, preStopLogMs = 0, maxPreStopLogMs = 0;
    unsigned preStopLogCalls = 0, stopCurrent = 0, stopTotal = 0;
    unsigned joinedBeforeStop = 0;
    DWORD supervisorAtStop = WAIT_FAILED, supervisorError = 0, stopAge = 0;
    HANDLE supervisor = nullptr;
    void Start(HANDLE handle) { supervisor = handle; startTick = GetTickCount64(); }
    void Message(unsigned kind, unsigned current, unsigned total) {
        const DWORD messageTick = static_cast<DWORD>(GetMessageTime());
        const DWORD now = GetTickCount();
        ++seen;
        if (count < records.size())
            records[count++] = {kind, current, total, GetTickCount64(), logMs,
                messageTick, static_cast<DWORD>(now - messageTick), logCalls};
        if (kind == 2) finishTick = GetTickCount64();
    }
    void Stop(unsigned current, unsigned total) {
        // Called immediately AFTER the original sequentially-consistent store.
        stopTick = GetTickCount64(); stopCurrent = current; stopTotal = total;
        stopAge = static_cast<DWORD>(GetTickCount() - static_cast<DWORD>(GetMessageTime()));
        joinedBeforeStop = joinTick ? 1u : 0u;
        supervisorAtStop = supervisor ? WaitForSingleObject(supervisor, 0) : WAIT_FAILED;
        if (supervisor && supervisorAtStop == WAIT_FAILED) supervisorError = GetLastError();
    }
    void Joined() { joinTick = GetTickCount64(); supervisor = nullptr; }
    bool Write() const {
        wchar_t path[32768]{};
        const DWORD length = GetEnvironmentVariableW(L"JPEGSNOOP_TEST_STOP_TELEMETRY", path, 32768);
        if (!length || length >= 32768) return false;
        FILE* file = nullptr;
        if (_wfopen_s(&file, path, L"wb") || !file) return false;
        bool okay = true;
        for (unsigned i = 0; i < count; ++i) {
            const auto& r = records[i];
            okay = okay && std::fprintf(file,
                "{\"kind\":%u,\"dispatch_tick_ms\":%llu,\"message_tick_32\":%lu,\"queue_age_ms\":%lu,"
                "\"current\":%u,\"total\":%u,\"log_ms_before\":%llu,\"log_calls_before\":%u}\n",
                r.kind, r.tick, r.messageTick, r.age, r.current, r.total, r.logMs, r.logCalls) > 0;
        }
        okay = okay && std::fprintf(file,
            "{\"summary\":true,\"supervisor_handle_tick_ms\":%llu,\"stop_tick_ms\":%llu,\"finished_tick_ms\":%llu,"
            "\"joined_tick_ms\":%llu,\"stop_current\":%u,\"stop_total\":%u,\"stop_queue_age_ms\":%lu,"
            "\"supervisor_wait_at_stop\":%lu,\"supervisor_wait_error\":%lu,\"joined_before_stop\":%u,"
            "\"messages_seen\":%u,\"messages_retained\":%u,"
            "\"pre_stop_log_ms\":%llu,\"max_pre_stop_log_ms\":%llu,\"pre_stop_log_calls\":%u,"
            "\"all_log_ms\":%llu,\"all_log_calls\":%u}\n",
            startTick, stopTick, finishTick, joinTick, stopCurrent, stopTotal, stopAge,
            supervisorAtStop, supervisorError, joinedBeforeStop, seen, count,
            preStopLogMs, maxPreStopLogMs, preStopLogCalls,
            logMs, logCalls) > 0;
        const bool flushed = std::fflush(file) == 0;
        const bool closed = std::fclose(file) == 0;
        return okay && flushed && closed;
    }
};
Trace trace;
struct LogCost {
    const ULONGLONG begin = GetTickCount64();
    ~LogCost() {
        const auto elapsed = GetTickCount64() - begin;
        trace.logMs += elapsed; ++trace.logCalls;
        if (!trace.stopTick) {
            trace.preStopLogMs += elapsed; ++trace.preStopLogCalls;
            if (elapsed > trace.maxPreStopLogMs) trace.maxPreStopLogMs = elapsed;
        }
    }
};
}
'''


def replace_once(text, old, new):
    assert text.count(old) == 1, ('observer anchor changed', old)
    return text.replace(old, new)


def instrument_reference(text):
    text = replace_once(text, 'namespace {\nstruct NativeBatchNotices',
                        HELPER + '\nnamespace {\nstruct NativeBatchNotices')
    text = replace_once(text, 'void NativeBatchLog(FILE* log, const CString& value)\n{',
                        'void NativeBatchLog(FILE* log, const CString& value)\n{\n    n02stop::LogCost cost;')
    text = replace_once(text,
        'std::unique_ptr<CBatchProgressNotice> notice(reinterpret_cast<CBatchProgressNotice*>(lp));',
        'std::unique_ptr<CBatchProgressNotice> notice(reinterpret_cast<CBatchProgressNotice*>(lp));\n'
        '        n02stop::trace.Message(1, notice->current, notice->total);')
    text = replace_once(text, 'state->stopFlag->store(true);',
        'state->stopFlag->store(true);\n            n02stop::trace.Stop(state->stopAt, state->stopTotal);')
    text = replace_once(text,
        'std::unique_ptr<CBatchFinishedNotice> notice(reinterpret_cast<CBatchFinishedNotice*>(lp));',
        'std::unique_ptr<CBatchFinishedNotice> notice(reinterpret_cast<CBatchFinishedNotice*>(lp));\n'
        '        n02stop::trace.Message(2, 0, 0);')
    text = replace_once(text, 'HANDLE workerHandle = supervisor->m_hThread;',
        'HANDLE workerHandle = supervisor->m_hThread;\n        n02stop::trace.Start(workerHandle);')
    text = replace_once(text, 'state.joinedTick = ::GetTickCount64();',
        'state.joinedTick = ::GetTickCount64();\n        n02stop::trace.Joined();')
    text = replace_once(text, 'RunBatchWorker(job.release());',
        'n02stop::trace.Start(nullptr);\n        RunBatchWorker(job.release());\n        n02stop::trace.Joined();')
    text = replace_once(text, 'const bool flushed = std::fflush(state.log) == 0;',
        'const bool telemetryClosed = n02stop::trace.Write();\n    const bool flushed = std::fflush(state.log) == 0;')
    return replace_once(text, '&& flushed && closed ? 0 : 97;',
                        '&& flushed && closed && telemetryClosed ? 0 : 97;')


def instrument_candidate(text):
    # Generated copy resolves original includes to their original source paths.
    text = text.replace('#include "../source/', '#include "' + (ROOT / 'source').as_posix() + '/')
    text = replace_once(text, 'namespace {\nnamespace app', HELPER + '\nnamespace {\nnamespace app')
    text = replace_once(text, 'void Log(Observer& o, std::wstring_view value) {',
        'void Log(Observer& o, std::wstring_view value) {\n    n02stop::LogCost cost;')
    text = replace_once(text,
        'std::unique_ptr<app::BatchProgress> notice(reinterpret_cast<app::BatchProgress*>(lp));',
        'std::unique_ptr<app::BatchProgress> notice(reinterpret_cast<app::BatchProgress*>(lp));\n'
        '        n02stop::trace.Message(1, notice->current, notice->total);')
    text = replace_once(text, 'o->stop->store(true);',
        'o->stop->store(true);\n            n02stop::trace.Stop(o->stopAt, o->stopTotal);')
    text = replace_once(text,
        'std::unique_ptr<app::BatchResult> result(reinterpret_cast<app::BatchResult*>(lp));',
        'std::unique_ptr<app::BatchResult> result(reinterpret_cast<app::BatchResult*>(lp));\n'
        '        n02stop::trace.Message(2, 0, 0);')
    text = replace_once(text, 'HANDLE handle = supervisor.native_handle();',
        'HANDLE handle = supervisor.native_handle();\n        n02stop::trace.Start(handle);')
    text = replace_once(text, 'supervisor.join(); state.joinedTick = GetTickCount64();',
        'supervisor.join(); state.joinedTick = GetTickCount64(); n02stop::trace.Joined();')
    text = replace_once(text, '} else run();',
        '} else { n02stop::trace.Start(nullptr); run(); n02stop::trace.Joined(); }')
    text = replace_once(text, 'const bool closed = std::fclose(state.log) == 0;',
        'const bool telemetryClosed = n02stop::trace.Write();\n    const bool closed = std::fclose(state.log) == 0;')
    return replace_once(text, '&& !state.deliveryFailed && closed &&',
                        '&& !state.deliveryFailed && closed && telemetryClosed &&')


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def revision():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def production_identity():
    # HEAD must still contain the exact production bytes from the failed
    # producer; a clean worktree alone would not establish that relationship.
    subprocess.run(['git', 'diff', '--exit-code', PRODUCER, 'HEAD', '--', 'source',
        'third_party', 'JPEGsnoop.vcxproj', 'Restore_WebP.ps1'], cwd=ROOT, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    paths = subprocess.check_output(['git', 'ls-files', 'source', 'third_party',
        'JPEGsnoop.vcxproj', 'Restore_WebP.ps1'], cwd=ROOT, text=True).splitlines()
    subprocess.run(['git', 'diff', '--exit-code', '--', *paths], cwd=ROOT, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return {p: info(ROOT / p) for p in paths}


def fixture_and_inventory(out, report, files, completed):
    payload = (out / 'fixture-payload.bin').read_bytes()
    size = (len(payload) - 3) // 2
    assert len(payload) == size * 2 + 3 and payload[size:size+3] == b'GAP'
    assert payload[:size] == payload[size+3:]
    image = {'bytes': size, 'sha256': stop.sha(payload[:size])}
    expected = {f'stop{i:04}.bin': image for i in range(stop.COUNT)}
    assert report['expected'] == expected
    expected_inputs = {('nested_Тест' if i % 2 else 'nested_数据') + f'/stop{i:04}.bin':
                       report['fixture_payload'] for i in range(stop.COUNT)}
    assert report['inputs'] == expected_inputs
    counts = Counter()
    for path, row in files.items():
        assert path.startswith('JPG/') and path.endswith('.jpg')
        assert row['source'] in expected and '_' + row['source'] + '.' in path
        assert {key: row[key] for key in ('bytes', 'sha256')} == image
        engine = 'modern' if '.carver.export.' in path else 'legacy'
        assert engine == 'modern' or '.legacy.export.' in path
        assert row['engine'] == engine
        counts[row['source'], engine] += 1
    names = {name for name, _ in counts}
    assert len(names) == completed
    assert counts == Counter({(name, engine): 2 for name in names for engine in ('modern', 'legacy')})
    return names


def originals(prior, out):
    before = load(prior / 'qualification/before.json')
    after = load(prior / 'qualification/after.json')
    assert before['context']['source_sha'] == after['context']['source_sha'] == PRODUCER
    assert str(before['context']['run_id']) == str(after['context']['run_id']) == PRODUCER_RUN
    assert before['lane'] == after['lane'] == 'x64'
    assert after['before'] == info(prior / 'qualification/before.json') and after['status'] == 'BLOCKED'
    failed = load(prior / 'active-stop.json')
    assert info(prior / 'active-stop.json') == after['files']['active-stop.json']
    assert failed['status'] == 'FAIL'
    assert failed['failures'] == ['reference-w128-repair0', 'reference-w128-repair0 subset parity']
    out.mkdir(parents=True)
    saved = {}
    for role, label in (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli')):
        row = after['binaries'][label]
        source = prior / row['retained_path']
        assert info(source) == row['identity']
        target = out / (role + '.exe'); shutil.copyfile(source, target)
        saved[role] = info(target)
    for source, target in (('active-stop.json', 'failed-active-stop.json'),
                           ('qualification/before.json', 'before.json'),
                           ('qualification/after.json', 'after.json'),
                           ('reference-w128-repair0-stop-status.txt', 'failed-status.txt')):
        shutil.copyfile(prior / source, out / target)
    assert '(24, 512, 512)' in failed['stop']['reference-w128-repair0']['error']
    return saved


def build_observers(out, arch):
    import Generate_Windows_Native_Batch as generator
    original_generate = generator.generate
    def generated(source_root, build_dir, platform='x64'):
        project = original_generate(source_root, build_dir, platform)
        doc = build_dir / 'NativeBatchDoc.cpp'
        text = doc.read_text(encoding='utf-8-sig')
        original = (ROOT / 'tests/WindowsNativeBatchDriver.inl').read_text().replace(
            '#include "VideoDialogsNative.inl"',
            '#include "' + (ROOT / 'tests/VideoDialogsNative.inl').as_posix() + '"')
        assert text == '#include "' + (source_root / 'source/JPEGsnoopDoc.cpp').resolve().as_posix() + '"\n' + original
        doc.write_text(text[:-len(original)] + instrument_reference(original), encoding='utf-8-sig')
        return project
    try:
        generator.generate = generated
        reference, reference_provenance = forensic.build_legacy(out / 'reference-build', arch)
    finally:
        generator.generate = original_generate
    source = out / 'candidate-project'; source.mkdir()
    observer = source / 'N02StopCandidateObserver.cpp'
    observer.write_text(instrument_candidate((ROOT / 'tests/NativeApplicationBatchCli.cpp').read_text()), encoding='utf-8')
    cmake = ('cmake_minimum_required(VERSION 3.24)\nproject(N02StopObservation LANGUAGES CXX)\n'
        'set(CMAKE_CXX_STANDARD 23)\nset(CMAKE_CXX_STANDARD_REQUIRED ON)\n'
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded")\n'
        'set(JPEGSNOOP_RUNTIME_TESTS OFF CACHE BOOL "" FORCE)\n'
        f'add_subdirectory("{(ROOT / "source/native_runtime").as_posix()}" runtime)\n'
        'add_executable(N02StopCandidateObserver N02StopCandidateObserver.cpp)\n'
        'target_link_libraries(N02StopCandidateObserver PRIVATE JpegsnoopNativeRuntime)\n'
        f'target_include_directories(N02StopCandidateObserver PRIVATE "{(ROOT / "tests").as_posix()}")\n'
        'target_compile_definitions(N02StopCandidateObserver PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)\n'
        'target_compile_options(N02StopCandidateObserver PRIVATE /W4 /utf-8 /fp:precise)\n')
    (source / 'CMakeLists.txt').write_text(cmake, encoding='utf-8')
    build = out / 'candidate-build'
    forensic.run(['cmake', '-G', 'Ninja', '-S', source, '-B', build, '-DCMAKE_BUILD_TYPE=Release'],
                 out / 'candidate-configure.log', 300)
    forensic.run(['cmake', '--build', build, '--target', 'N02StopCandidateObserver', '--parallel', '3'],
                 out / 'candidate-build.log', 1200)
    images = {}
    for role, executable in (('reference', reference), ('candidate', build / 'N02StopCandidateObserver.exe')):
        target = out / ('instrumented-' + role + '.exe'); shutil.copyfile(executable, target)
        images[role] = target
    generated = out / 'generated-observers'; generated.mkdir()
    shutil.copyfile(out / 'reference-build/build/NativeBatchDoc.cpp', generated / 'reference.cpp')
    shutil.copyfile(observer, generated / 'candidate.cpp')
    reference_provenance['instrumented_observer'] = info(out / 'reference-build/build/NativeBatchDoc.cpp')
    reference_provenance['qualification_claimed'] = False
    save(out / 'reference-provenance.json', reference_provenance)
    return images


def telemetry(path, stopped=True):
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    assert len(rows) > 1 and rows[-1]['summary'] is True
    summary = rows[-1]; records = rows[:-1]
    assert summary['messages_seen'] == summary['messages_retained'] == len(records) <= 8192
    assert all(row['kind'] in (1, 2) for row in records)
    assert [row['kind'] for row in records].count(2) == 1
    assert all(a['dispatch_tick_ms'] <= b['dispatch_tick_ms'] for a, b in zip(records, records[1:]))
    assert all(0 <= row['queue_age_ms'] < 300000 for row in records)
    assert 0 <= summary['max_pre_stop_log_ms'] <= summary['pre_stop_log_ms'] <= summary['all_log_ms']
    assert 0 < summary['pre_stop_log_calls'] <= summary['all_log_calls']
    assert 0 < summary['supervisor_handle_tick_ms'] <= min(summary['finished_tick_ms'], summary['joined_tick_ms'])
    if stopped and summary['stop_tick_ms']:
        assert summary['supervisor_handle_tick_ms'] <= summary['stop_tick_ms']
        assert 0 < summary['stop_current'] < summary['stop_total'] == stop.COUNT
        assert summary['joined_before_stop'] in (0, 1)
        if summary['joined_before_stop']:
            assert summary['joined_tick_ms'] <= summary['stop_tick_ms']
            assert summary['supervisor_wait_at_stop'] == 4294967295 and summary['supervisor_wait_error'] == 0
        else:
            assert summary['supervisor_wait_at_stop'] in (0, 258)
            assert summary['supervisor_wait_error'] == 0
        assert 0 <= summary['stop_queue_age_ms'] < 300000
    else:
        assert summary['stop_tick_ms'] == summary['stop_current'] == summary['stop_total'] == 0
    return summary


def run_trial(executable, source, expected, work, evidence):
    work.mkdir(); (work / 'EXTRACTED').mkdir(); (work / 'logs').mkdir()
    evidence.mkdir(parents=True)
    statusfile = work / 'native_status.txt'
    tracefile = evidence / 'telemetry.jsonl'
    previous = {key: os.environ.get(key) for key in ('JPEGSNOOP_TEST_ACTIVE_STOP', TRACE_ENV)}
    os.environ['JPEGSNOOP_TEST_ACTIVE_STOP'] = '1'; os.environ[TRACE_ENV] = str(tracefile)
    metrics = {}
    try:
        proc = native.run_with_windows_memory([str(executable), str(source), str(work / 'logs'),
            str(work / 'EXTRACTED'), 'JPG', '128', '0', '0', str(statusfile)], 300, metrics, stop.LIMIT)
    finally:
        for key, value in previous.items():
            if value is None: os.environ.pop(key, None)
            else: os.environ[key] = value
        if statusfile.exists(): shutil.copyfile(statusfile, evidence / 'status.txt')
    # 97 is the unchanged observer's failed-outcome code. A delayed Stop may
    # legitimately reach its final drain after normal completion; retain that
    # as a strict FAIL with telemetry, not as a successful cancellation.
    assert proc.returncode in (0, 97), proc.returncode
    summary = telemetry(tracefile)
    status = statusfile.read_text(encoding='utf-8')
    strict = None; error = None
    try:
        strict = stop.stop_status(status, 128, stop.COUNT)
    except AssertionError as exc:
        error = repr(exc)
    if proc.returncode != 0: error = (error or '') + f'; observer exit {proc.returncode}'
    # Do not turn an all-complete observation or another oracle failure into a
    # strict PASS. Preserve all files on failure for inspection.
    result = {'strict_stop_status': 'PASS' if strict and proc.returncode == 0 else 'FAIL', 'strict_error': error,
              'exit_code': proc.returncode,
              'strict_state': strict, 'telemetry': summary, 'memory': metrics,
              'status_identity': info(evidence / 'status.txt'), 'trace_identity': info(tracefile)}
    completed = re.findall(r'Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.', status)
    if completed:
        assert len(set(completed)) == 1
        done, total = map(int, completed[0]); assert 0 < done <= total == stop.COUNT
        result['completion_summary_kind'] = 'reported_stopped'
        result['completion_count_source'] = 'stopped_summary_checked_against_exact_outputs'
        rows, names = stop.subset_outputs(work / 'EXTRACTED', expected, done)
    else:
        assert proc.returncode == 97 and 'NATIVE_BATCH_SUCCESS' in status and 'NATIVE_BATCH_FAILED' not in status
        rows = stop.photo_outputs(work / 'EXTRACTED', expected)
        names = {row['source'] for row in rows.values()}
        done = len(names)
        assert done == stop.COUNT
        result['completion_summary_kind'] = 'completed_without_stop'
        result['completion_count_source'] = 'exact_full_output_inventory'
    result['completed'] = done
    result['files'] = rows
    result['reports'] = stop.report_outputs(work / 'logs', names)
    shutil.copytree(work / 'logs', evidence / 'reports')
    assert not any('.writing' in p.name for p in work.rglob('*'))
    if strict:
        assert summary['stop_current'] == strict['request_at'] and summary['stop_total'] == strict['total']
    save(evidence / 'result.json', result)
    return result


def run(out, prior, arch):
    import N02RuntimeQualification as runtime
    runtime.scope()
    assert os.name == 'nt' and arch == 'x64'
    assert os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower() == 'x64'
    out.mkdir(parents=True, exist_ok=False)
    production = production_identity()
    report = {'status': 'RUNNING', 'release_ready': False, 'qualification_claimed': False,
        'original_gate_status': 'BLOCKED', 'scope': SCOPE, 'commit': revision(), 'arch': arch,
        'clock_scope': 'Supervisor handle timestamp is an observer hook, not actual work start. '
                       'Reference records it before ResumeThread; candidate after std::thread construction. '
                       'Only message age and observed dispatch/Stop/completion/join times are measured.',
        'producer': PRODUCER, 'producer_run': PRODUCER_RUN, 'plan': list(PLAN), 'trials': [], 'replays': {}}
    report['originals'] = originals(prior, out / 'original')
    save(out / 'report.json', report)
    try:
        images = build_observers(out, arch)
        report['instrumented_binaries'] = {role: info(path) for role, path in images.items()}
        report['generated_observers'] = manifest(out / 'generated-observers')
        report['controller'] = info(Path(__file__))
        assert all(report['instrumented_binaries'][role] != report['originals'][role] for role in PLAN)
        source = out / 'inputs'; expected = stop.fixture(source)
        inputs = manifest(source)
        report['inputs'] = inputs; report['expected'] = expected
        first = next(source.rglob('*.bin')); shutil.copyfile(first, out / 'fixture-payload.bin')
        report['fixture_payload'] = info(out / 'fixture-payload.bin')
        assert set(json.dumps(row, sort_keys=True) for row in inputs.values()) == {json.dumps(report['fixture_payload'], sort_keys=True)}
        save(out / 'report.json', report)
        for index, role in enumerate(PLAN):
            label = f'{index:02}-{role}'
            row = run_trial(images[role], source, expected, out / ('work-' + label), out / 'trials' / label)
            assert manifest(source) == inputs and info(images[role]) == report['instrumented_binaries'][role]
            report['trials'].append({'role': role, 'label': label, **row})
            save(out / 'report.json', report)
            print(json.dumps({'trial': label, 'strict_stop_status': row['strict_stop_status'], 'telemetry': row['telemetry']}), flush=True)
            # Exact export bytes are validated against the retained payload;
            # retain every report and complete export inventory for all cases.
            shutil.rmtree(out / ('work-' + label))
        for role, executable in images.items():
            folder = out / 'replays' / role; folder.mkdir(parents=True)
            previous = {key: os.environ.get(key) for key in (TRACE_ENV, 'JPEGSNOOP_TEST_ACTIVE_STOP')}
            os.environ[TRACE_ENV] = str(folder / 'telemetry.jsonl')
            os.environ.pop('JPEGSNOOP_TEST_ACTIVE_STOP', None)
            try:
                exports, logs, status = native.invoke(executable, source, out / ('replay-work-' + role), formats='JPG', workers=128, timeout=300)
            finally:
                for key, value in previous.items():
                    if value is None: os.environ.pop(key, None)
                    else: os.environ[key] = value
            files = stop.photo_outputs(exports, expected)
            assert len(files) == stop.COUNT * 4
            reports = stop.report_outputs(logs, set(expected))
            shutil.copytree(logs, folder / 'reports')
            telemetry(folder / 'telemetry.jsonl', stopped=False)
            (folder / 'status.txt').write_text(status, encoding='utf-8')
            report['replays'][role] = {'status': 'PASS', 'files': files, 'reports': reports,
                'status_identity': info(folder / 'status.txt'), 'trace_identity': info(folder / 'telemetry.jsonl')}
            save(out / 'report.json', report)
            shutil.rmtree(out / ('replay-work-' + role))
        assert report['replays']['reference']['files'] == report['replays']['candidate']['files']
        for row in report['trials']:
            full = report['replays'][row['role']]['files']
            assert stop.difference(row['files'], {key: full[key] for key in row['files'] if key in full})['status'] == 'PASS'
        assert manifest(source) == inputs
        shutil.rmtree(source)
        report['status'] = 'DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'
    except BaseException:
        report['status'] = 'DIAGNOSTIC_ERROR_NOT_QUALIFICATION'
        report['error'] = traceback.format_exc()
        raise
    finally:
        report['production_unchanged'] = production_identity() == production
        report['production_sources'] = production
        report['strict_failures'] = [row['label'] for row in report['trials'] if row['strict_stop_status'] != 'PASS']
        save(out / 'report.json', report)
    assert report['production_unchanged']
    result = replay(out)
    print(json.dumps(result), flush=True)
    return result


def replay(out):
    import N02RuntimeQualification as runtime
    runtime.scope()
    report = load(out / 'report.json')
    assert report['status'] == 'DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'
    assert report['arch'] == 'x64' and report['commit'] == revision()
    assert report['producer'] == PRODUCER and report['producer_run'] == PRODUCER_RUN
    assert report['original_gate_status'] == 'BLOCKED' and not report['release_ready'] and not report['qualification_claimed']
    assert report['production_unchanged'] and report['production_sources'] == production_identity()
    assert report['plan'] == list(PLAN) and len(report['trials']) == len(PLAN)
    assert report['controller'] == info(Path(__file__))
    assert report['generated_observers'] == manifest(out / 'generated-observers')
    assert info(out / 'fixture-payload.bin') == report['fixture_payload']
    assert len(report['inputs']) == stop.COUNT and all(row == report['fixture_payload'] for row in report['inputs'].values())
    for role in ('reference', 'candidate'):
        assert info(out / 'original' / (role + '.exe')) == report['originals'][role]
        assert info(out / ('instrumented-' + role + '.exe')) == report['instrumented_binaries'][role]
    for index, (role, row) in enumerate(zip(PLAN, report['trials'], strict=True)):
        assert row['role'] == role and row['label'] == f'{index:02}-{role}'
        folder = out / 'trials' / row['label']
        assert info(folder / 'status.txt') == row['status_identity']
        assert info(folder / 'telemetry.jsonl') == row['trace_identity']
        assert telemetry(folder / 'telemetry.jsonl') == row['telemetry']
        assert stop.input_manifest(folder / 'reports') == row['reports']
        names = fixture_and_inventory(out, report, row['files'], row['completed'])
        assert stop.report_outputs(folder / 'reports', names) == row['reports']
        strict = None
        status = (folder / 'status.txt').read_text(encoding='utf-8')
        try: strict = stop.stop_status(status, 128, stop.COUNT)
        except AssertionError: pass
        assert row['exit_code'] in (0, 97)
        assert (strict is not None and row['exit_code'] == 0) == (row['strict_stop_status'] == 'PASS')
        assert strict == row['strict_state']
        completed = re.findall(r'Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.', status)
        if completed:
            assert len(set(completed)) == 1 and tuple(map(int, completed[0])) == (row['completed'], stop.COUNT)
            assert row['completion_summary_kind'] == 'reported_stopped'
            assert row['completion_count_source'] == 'stopped_summary_checked_against_exact_outputs'
        else:
            assert row['exit_code'] == 97 and 'NATIVE_BATCH_SUCCESS' in status and 'NATIVE_BATCH_FAILED' not in status
            assert row['completed'] == stop.COUNT and row['completion_summary_kind'] == 'completed_without_stop'
            assert row['completion_count_source'] == 'exact_full_output_inventory'
        full = report['replays'][role]['files']
        assert stop.difference(row['files'], {key: full[key] for key in row['files'] if key in full})['status'] == 'PASS'
        assert len(row['files']) == row['completed'] * 4
    for role in ('reference', 'candidate'):
        folder = out / 'replays' / role; row = report['replays'][role]
        assert info(folder / 'status.txt') == row['status_identity']
        assert info(folder / 'telemetry.jsonl') == row['trace_identity']
        assert stop.input_manifest(folder / 'reports') == row['reports']
        names = fixture_and_inventory(out, report, row['files'], stop.COUNT)
        assert stop.report_outputs(folder / 'reports', names) == row['reports']
        telemetry(folder / 'telemetry.jsonl', stopped=False)
    assert report['replays']['reference']['files'] == report['replays']['candidate']['files']
    assert all(row['status'] == 'PASS' and len(row['files']) == stop.COUNT * 4 for row in report['replays'].values())
    failures = [row['label'] for row in report['trials'] if row['strict_stop_status'] != 'PASS']
    assert report['strict_failures'] == failures
    return {'status': 'PASS_SEPARATE_STOP_DIAGNOSTIC_REPLAY', 'strict_failures': failures,
            'original_gate_status': 'BLOCKED', 'release_ready': False, 'qualification_claimed': False,
            'trials': len(PLAN), 'scope': SCOPE}


def preflight(out):
    out.mkdir(parents=True, exist_ok=False)
    reference = (ROOT / 'tests/WindowsNativeBatchDriver.inl').read_text()
    candidate = (ROOT / 'tests/NativeApplicationBatchCli.cpp').read_text()
    for role, original, instrument in (('reference', reference, instrument_reference),
                                        ('candidate', candidate, instrument_candidate)):
        rendered = instrument(original)
        assert rendered.count('n02stop::trace.Stop(') == 1
        assert rendered.count('n02stop::trace.Write()') == 1
        assert 'WaitForSingleObject(supervisor, 0)' in rendered
        assert 'GetMessageTime()' in rendered and 'NATIVE_STOP_REQUEST current=%u total=%u' in rendered
        (out / (role + '.cpp')).write_text(rendered, encoding='utf-8')
        try: instrument(original.replace('NATIVE_STOP_REQUEST', 'CHANGED').replace('store(true);', 'store(false);'))
        except AssertionError: pass
        else: raise AssertionError('Changed Stop anchor accepted')
    stop.preflight(out / 'oracle')
    # A queued request dispatched only after the supervisor was joined must
    # survive telemetry replay as evidence, while the unchanged Stop oracle
    # still rejects its normal/full completion.
    records = [{'kind': 1, 'dispatch_tick_ms': 140, 'message_tick_32': 100,
        'queue_age_ms': 40, 'current': 24, 'total': 512, 'log_ms_before': 3, 'log_calls_before': 2},
        {'kind': 2, 'dispatch_tick_ms': 150, 'message_tick_32': 120,
         'queue_age_ms': 30, 'current': 0, 'total': 0, 'log_ms_before': 4, 'log_calls_before': 4}]
    summary = {'summary': True, 'supervisor_handle_tick_ms': 100, 'stop_tick_ms': 140,
        'finished_tick_ms': 150, 'joined_tick_ms': 125, 'stop_current': 24, 'stop_total': 512,
        'stop_queue_age_ms': 40, 'supervisor_wait_at_stop': 4294967295, 'supervisor_wait_error': 0,
        'joined_before_stop': 1, 'messages_seen': 2, 'messages_retained': 2, 'pre_stop_log_ms': 3,
        'max_pre_stop_log_ms': 2, 'pre_stop_log_calls': 2, 'all_log_ms': 4, 'all_log_calls': 5}
    trace = out / 'late-delivery.jsonl'
    trace.write_text('\n'.join(json.dumps(row) for row in [*records, summary]) + '\n', encoding='utf-8')
    assert telemetry(trace)['joined_before_stop'] == 1
    late_status = ('Batch workers: requested 128, started 128, input files 512\n'
        'NATIVE_SUPERVISOR_JOINED\nNATIVE_STOP_REQUEST current=24 total=512\n'
        'NATIVE_BATCH_SUCCESS\nNATIVE_STOP_OUTCOME issued=1 stopped=0 completed=1 success=1 current=24 total=512\n')
    try: stop.stop_status(late_status, 128, stop.COUNT)
    except AssertionError: pass
    else: raise AssertionError('Late normal completion accepted as strict Stop')
    for change in ({'messages_seen': 8193}, {'supervisor_wait_error': 6}, {'stop_total': 511}):
        trace.write_text('\n'.join(json.dumps(row) for row in [*records, summary | change]) + '\n', encoding='utf-8')
        try: telemetry(trace)
        except AssertionError: pass
        else: raise AssertionError(('Invalid telemetry accepted', change))
    result = {'status': 'PASS_OBSERVER_GENERATION_AND_UNCHANGED_STRICT_ORACLE_PREFLIGHT',
              'windows_build_executed': False, 'release_ready': False}
    print(json.dumps(result))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('run', 'replay', 'preflight'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--prior', type=Path)
    parser.add_argument('--arch', choices=('x64',), default='x64')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.mode == 'run': result = run(args.out.resolve(), args.prior.resolve(), args.arch)
    elif args.mode == 'replay':
        result = replay(args.out.resolve())
        print(json.dumps(result))
    else: result = preflight(args.out.resolve())
    if args.report: save(args.report, result)
