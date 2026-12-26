#!/usr/bin/env python3
"""Generated-only live Stop pool evidence, never an ownership qualification.

The frozen reference and corrected current candidate receive separately audited
test hooks. Natural trials retain the old strict Stop verdict, including FAIL.
The declared queue-exhausted control must fail that same strict oracle: its last
accepted file is held while the old queued progress message requests Stop.
This tests a mechanism; it cannot establish the cause of the historical failure.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import difflib
import hashlib
import io
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import traceback
import xml.etree.ElementTree as ET

import NativeApplicationActiveStop as stop
import N02DiagnosticRetention as retention
import P34NativeForensic as forensic
import P7ProductBatch as batch
import WindowsNativeBatchRegression as native

ROOT = Path(__file__).resolve().parents[1]
PARENT = '8ba09e9c6951db70f2061725c38dda0dabf25e48'
POLICY = 'N02-GENERATED-STOP-POOL-DIAGNOSTIC-1'
ORIGINAL_COMMIT = 'd06e3a6039c9fdce2895457e8292f2cb11f2c98d'
ORIGINAL_RUN = '51798518529'
ORIGINAL_ARTIFACT = 17854235910
ORIGINAL_DIGEST = '201b2e56c64c7871eace65873da78b201fe69777e48c9e56209ec0aa4d3cd0e8'
PLAN = (('natural', 'reference'), ('natural', 'candidate'),
        ('natural', 'candidate'), ('natural', 'reference'),
        ('queue-exhausted', 'reference'), ('queue-exhausted', 'candidate'))
ALLOWED = {
    'tests/N02MeasurementDiagnostics.py': 'A',
    'tests/N02DiagnosticRetention.py': 'A',
    'tests/N02RetainedFunctional.py': 'A',
    'tests/N02StopPoolDiagnostics.py': 'A',
    '.github/workflows/n02-measurement-diagnostics.yml': 'A',
    '.github/workflows/n02-stop-pool-diagnostics.yml': 'A',
    'docs/N0_2_VALIDATION_CONTRACT.md': 'M',
}
TRACE_ENV = 'JPEGSNOOP_TEST_STOP_POOL_TRACE'
CONTROL_ENV = 'JPEGSNOOP_TEST_STOP_POOL_CONTROL'
COMPLETE = 'STOP_POOL_DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'

# This header is shared by generated worker and observer translation units.
# The mutex protects only registration/lifetime/snapshots and the declared
# control. Natural worker hot paths add one sequentially consistent increment.
# Individual atomic reads are not claimed to be a simultaneous pool snapshot.
CORE = r'''#pragma once
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <stdexcept>
namespace n02pool {
struct Snapshot {
    std::uint64_t seq = 0;
    unsigned live = 0, generation = 0, next = 0, finished = 0, total = 0, admitted = 0;
};
struct State {
    std::mutex mutex;
    std::condition_variable condition;
    std::atomic<std::uint64_t> sequence{0};
    std::atomic<unsigned> admitted{0};
    std::atomic<unsigned>* next = nullptr;
    std::atomic<unsigned>* finished = nullptr;
    unsigned total = 0, registrations = 0, unregistrations = 0, held = 0;
    unsigned readyTimeouts = 0, holdTimeouts = 0, holdTimeoutMs = 150000;
    bool controlled = false, released = false;
    std::uint64_t registeredSeq = 0, unregisteredSeq = 0, readySeq = 0;
    std::uint64_t holdEnterSeq = 0, holdExitSeq = 0, releaseSeq = 0;
    Snapshot finalPool;
};
inline State state;
inline std::uint64_t Event() { return ++state.sequence; }
inline Snapshot ReadLocked() {
    Snapshot s;
    s.seq = Event(); s.generation = state.registrations;
    if (state.next && state.finished) {
        s.live = 1; s.total = state.total;
        s.next = state.next->load(); s.finished = state.finished->load();
        s.admitted = state.admitted.load();
    }
    return s;
}
inline Snapshot Capture() {
    const std::lock_guard<std::mutex> lock(state.mutex);
    return ReadLocked();
}
inline void Configure(bool controlled, unsigned holdTimeoutMs = 150000) {
    const std::lock_guard<std::mutex> lock(state.mutex);
    if (state.next || state.registrations) throw std::logic_error("pool trace configured twice");
    state.controlled = controlled; state.holdTimeoutMs = holdTimeoutMs;
}
class Registration {
public:
    Registration(std::atomic<unsigned>& next, std::atomic<unsigned>& finished, unsigned total) {
        const std::lock_guard<std::mutex> lock(state.mutex);
        if (state.next || state.registrations) throw std::logic_error("overlapping pool lifetime");
        state.next = &next; state.finished = &finished; state.total = total;
        ++state.registrations; state.registeredSeq = Event();
        state.condition.notify_all();
    }
    Registration(const Registration&) = delete;
    Registration& operator=(const Registration&) = delete;
    ~Registration() {
        const std::lock_guard<std::mutex> lock(state.mutex);
        state.finalPool = ReadLocked();
        state.next = nullptr; state.finished = nullptr; state.total = 0;
        ++state.unregistrations; state.unregisteredSeq = Event();
        state.condition.notify_all();
    }
};
inline void ReleaseLocked() {
    if (!state.released) { state.released = true; state.releaseSeq = Event(); }
    state.condition.notify_all();
}
inline void Release() {
    const std::lock_guard<std::mutex> lock(state.mutex);
    if (state.controlled) ReleaseLocked();
}
inline void Admitted(unsigned index, unsigned total) {
    // Inserted only AFTER the original second stopRequested->load() check.
    const unsigned admitted = ++state.admitted;
    if (!state.controlled) return;
    if (index + 1 != total) {
        if (admitted == total) {
            const std::lock_guard<std::mutex> lock(state.mutex);
            state.condition.notify_all();
        }
        return;
    }
    std::unique_lock<std::mutex> lock(state.mutex);
    ++state.held; state.holdEnterSeq = Event(); state.condition.notify_all();
    if (!state.condition.wait_for(lock, std::chrono::milliseconds(state.holdTimeoutMs),
                                 [] { return state.released; })) {
        ++state.holdTimeouts; ReleaseLocked();
    }
    --state.held; state.holdExitSeq = Event();
}
inline bool ReadyLocked() {
    return state.next && state.finished && state.total && state.held == 1 &&
        state.admitted.load() == state.total && state.finished->load() < state.total;
}
inline bool AwaitReady(unsigned timeoutMs = 120000) {
    if (!state.controlled) return true;
    std::unique_lock<std::mutex> lock(state.mutex);
    if (!state.condition.wait_for(lock, std::chrono::milliseconds(timeoutMs), ReadyLocked)) {
        ++state.readyTimeouts; ReleaseLocked(); return false;
    }
    state.readySeq = Event(); return true;
}
}
'''

OBSERVER = r'''
#include <array>
#include <cstdio>
#include <string_view>
namespace n02pool {
struct Message {
    std::uint64_t seq = 0;
    ULONGLONG tick = 0;
    DWORD posted = 0, age = 0;
    unsigned kind = 0, current = 0, total = 0;
};
struct Trace {
    std::array<Message, 8192> records{};
    unsigned count = 0, seen = 0, stopCurrent = 0, stopTotal = 0;
    std::uint64_t startSeq = 0, joinedSeq = 0, pumpSeq = 0;
    ULONGLONG startTick = 0, beforeTick = 0, afterTick = 0, joinedTick = 0;
    DWORD queueAge = 0, supervisorWait = WAIT_FAILED, supervisorError = 0;
    unsigned joinedBeforeStop = 0;
    HANDLE supervisor = nullptr;
    Snapshot before, after;
    void Configure() {
        wchar_t value[32]{};
        GetEnvironmentVariableW(L"JPEGSNOOP_TEST_STOP_POOL_CONTROL", value, 32);
        n02pool::Configure(std::wstring_view(value) == L"queue-exhausted");
    }
    void Start(HANDLE handle) { supervisor = handle; startTick = GetTickCount64(); startSeq = Event(); }
    void BeforePump() { AwaitReady(); pumpSeq = Event(); }
    void Notice(unsigned kind, unsigned current, unsigned total) {
        ++seen;
        if (count < records.size()) {
            const DWORD posted = static_cast<DWORD>(GetMessageTime());
            records[count++] = {Event(), GetTickCount64(), posted,
                static_cast<DWORD>(GetTickCount() - posted), kind, current, total};
        }
    }
    void BeforeStop(unsigned current, unsigned total) {
        stopCurrent = current; stopTotal = total;
        queueAge = static_cast<DWORD>(GetTickCount() - static_cast<DWORD>(GetMessageTime()));
        joinedBeforeStop = joinedSeq ? 1u : 0u;
        before = Capture(); beforeTick = GetTickCount64();
    }
    void AfterStop() {
        after = Capture(); afterTick = GetTickCount64();
        supervisorWait = supervisor ? WaitForSingleObject(supervisor, 0) : WAIT_FAILED;
        if (supervisor && supervisorWait == WAIT_FAILED) supervisorError = GetLastError();
        Release();
    }
    void Joined() { joinedTick = GetTickCount64(); joinedSeq = Event(); supervisor = nullptr; Release(); }
    static bool Pool(FILE* file, const Snapshot& s) {
        return std::fprintf(file,
            "{\"seq\":%llu,\"live\":%u,\"generation\":%u,\"next\":%u,"
            "\"finished\":%u,\"total\":%u,\"admitted\":%u}",
            static_cast<unsigned long long>(s.seq), s.live, s.generation,
            s.next, s.finished, s.total, s.admitted) > 0;
    }
    bool Write() const {
        // No worker or observer trace file I/O precedes the supervisor join.
        if (!joinedSeq) return false;
        wchar_t path[32768]{};
        const DWORD length = GetEnvironmentVariableW(L"JPEGSNOOP_TEST_STOP_POOL_TRACE", path, 32768);
        if (!length || length >= 32768) return false;
        FILE* file = nullptr;
        if (_wfopen_s(&file, path, L"wb") || !file) return false;
        bool okay = std::fprintf(file, "{\"messages\":[") > 0;
        for (unsigned i = 0; i < count; ++i) {
            const auto& r = records[i];
            okay = okay && std::fprintf(file,
                "%s{\"seq\":%llu,\"dispatch_tick_ms\":%llu,\"message_tick_32\":%lu,"
                "\"queue_age_ms\":%lu,\"kind\":%u,\"current\":%u,\"total\":%u}",
                i ? "," : "", static_cast<unsigned long long>(r.seq), r.tick,
                r.posted, r.age, r.kind, r.current, r.total) > 0;
        }
        okay = okay && std::fprintf(file,
            "],\"messages_seen\":%u,\"messages_retained\":%u,\"start_seq\":%llu,\"joined_seq\":%llu,"
            "\"pump_seq\":%llu,\"start_tick_ms\":%llu,\"before_tick_ms\":%llu,\"after_tick_ms\":%llu,"
            "\"joined_tick_ms\":%llu,\"stop_current\":%u,\"stop_total\":%u,\"stop_queue_age_ms\":%lu,"
            "\"supervisor_wait\":%lu,\"supervisor_error\":%lu,\"joined_before_stop\":%u,\"before\":",
            seen, count, static_cast<unsigned long long>(startSeq), static_cast<unsigned long long>(joinedSeq),
            static_cast<unsigned long long>(pumpSeq), startTick, beforeTick, afterTick, joinedTick,
            stopCurrent, stopTotal, queueAge, supervisorWait, supervisorError, joinedBeforeStop) > 0;
        okay = okay && Pool(file, before) && std::fprintf(file, ",\"after\":") > 0 && Pool(file, after);
        const std::lock_guard<std::mutex> lock(state.mutex);
        okay = okay && std::fprintf(file,
            ",\"controlled\":%s,\"registrations\":%u,\"unregistrations\":%u,\"live_at_write\":%u,"
            "\"registered_seq\":%llu,\"unregistered_seq\":%llu,\"ready_seq\":%llu,"
            "\"hold_enter_seq\":%llu,\"hold_exit_seq\":%llu,\"release_seq\":%llu,"
            "\"held_at_write\":%u,\"ready_timeouts\":%u,\"hold_timeouts\":%u,\"final_pool\":",
            state.controlled ? "true" : "false", state.registrations, state.unregistrations, state.next ? 1u : 0u,
            static_cast<unsigned long long>(state.registeredSeq), static_cast<unsigned long long>(state.unregisteredSeq),
            static_cast<unsigned long long>(state.readySeq), static_cast<unsigned long long>(state.holdEnterSeq),
            static_cast<unsigned long long>(state.holdExitSeq), static_cast<unsigned long long>(state.releaseSeq),
            state.held, state.readyTimeouts, state.holdTimeouts) > 0;
        okay = okay && Pool(file, state.finalPool) && std::fprintf(file, "}\n") > 0;
        const bool flushed = std::fflush(file) == 0;
        const bool closed = std::fclose(file) == 0;
        return okay && flushed && closed;
    }
};
inline Trace trace;
}
'''


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def scope():
    changes = {}
    for line in git('diff', '--name-status', PARENT, 'HEAD').decode().splitlines():
        status, name = line.split('\t')
        assert ALLOWED.get(name) == status, ('unreviewed diagnostic-stage change', line)
        changes[name] = status
    assert {'tests/N02StopPoolDiagnostics.py', '.github/workflows/n02-stop-pool-diagnostics.yml'} <= set(changes)
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True)
    names = git('ls-files', 'source', 'tests', 'third_party', 'JPEGsnoop.vcxproj', 'Restore_WebP.ps1').decode().splitlines()
    return {'parent': PARENT, 'commit': git('rev-parse', 'HEAD').decode().strip(),
            'changes': changes, 'files': {name: batch.info(ROOT / name) for name in names},
            'production_unchanged_from_corrected_parent': True,
            'historical_d06_scope_modified': False}


def run_identity():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    value = {'repository': os.environ['GITHUB_REPOSITORY'],
             'run_id': int(os.environ['GITHUB_RUN_ID']), 'run_attempt': int(os.environ['GITHUB_RUN_ATTEMPT'])}
    assert re.fullmatch(r'[\w.\-]+/[\w.\-]+', value['repository'])
    assert value['run_id'] > 0 and value['run_attempt'] > 0
    return value


def replace_once(text, old, new):
    assert text.count(old) == 1, ('generated hook anchor changed', old)
    return text.replace(old, new)


def worker_hooks(text, header):
    text = replace_once(text, '#include <mutex>', '#include <mutex>\n#include "' + header.as_posix() + '"')
    text = replace_once(text, 'BatchPool pool(*job, core);',
        'BatchPool pool(*job, core);\n        n02pool::Registration poolObservation(pool.next, pool.finished, pool.total);')
    anchor = ('// The user may have pressed Stop during the queue claim above.\n'
              '\t\tif (pool.job.stopRequested && pool.job.stopRequested->load()) break;')
    return replace_once(text, anchor, anchor + '\n        n02pool::Admitted(index, pool.total);')


def reference_observer(text):
    text = replace_once(text, 'namespace {\nstruct NativeBatchNotices', OBSERVER + '\nnamespace {\nstruct NativeBatchNotices')
    text = replace_once(text, 'NativeBatchNotices state;', 'n02pool::trace.Configure();\n    NativeBatchNotices state;')
    text = replace_once(text,
        'std::unique_ptr<CBatchProgressNotice> notice(reinterpret_cast<CBatchProgressNotice*>(lp));',
        'std::unique_ptr<CBatchProgressNotice> notice(reinterpret_cast<CBatchProgressNotice*>(lp));\n'
        '        n02pool::trace.Notice(1, notice->current, notice->total);')
    text = replace_once(text, 'state->stopFlag->store(true);',
        'n02pool::trace.BeforeStop(state->stopAt, state->stopTotal);\n'
        '            state->stopFlag->store(true);\n            n02pool::trace.AfterStop();')
    text = replace_once(text,
        'std::unique_ptr<CBatchFinishedNotice> notice(reinterpret_cast<CBatchFinishedNotice*>(lp));',
        'std::unique_ptr<CBatchFinishedNotice> notice(reinterpret_cast<CBatchFinishedNotice*>(lp));\n'
        '        n02pool::trace.Notice(2, 0, 0);')
    text = replace_once(text, 'HANDLE workerHandle = supervisor->m_hThread;',
        'HANDLE workerHandle = supervisor->m_hThread;\n        n02pool::trace.Start(workerHandle);')
    text = replace_once(text, 'if (supervisor->ResumeThread() == static_cast<DWORD>(-1)) ::ExitProcess(101);',
        'if (supervisor->ResumeThread() == static_cast<DWORD>(-1)) ::ExitProcess(101);\n        n02pool::trace.BeforePump();')
    text = replace_once(text, 'state.joinedTick = ::GetTickCount64();',
        'state.joinedTick = ::GetTickCount64();\n        n02pool::trace.Joined();')
    text = replace_once(text, 'RunBatchWorker(job.release());',
        'n02pool::trace.Start(nullptr);\n        RunBatchWorker(job.release());\n        n02pool::trace.Joined();')
    text = replace_once(text, 'const bool flushed = std::fflush(state.log) == 0;',
        'const bool poolTraceClosed = n02pool::trace.Write();\n    const bool flushed = std::fflush(state.log) == 0;')
    return replace_once(text, '&& flushed && closed ? 0 : 97;', '&& flushed && closed && poolTraceClosed ? 0 : 97;')


def candidate_observer(text, header, source_root=ROOT):
    text = text.replace('#include "../source/', '#include "' + (source_root / 'source').as_posix() + '/')
    text = replace_once(text, 'namespace {\nnamespace app',
        '#include "' + header.as_posix() + '"\n' + OBSERVER + '\nnamespace {\nnamespace app')
    text = replace_once(text, 'Observer state;', 'n02pool::trace.Configure();\n    Observer state;')
    text = replace_once(text,
        'std::unique_ptr<app::BatchProgress> notice(reinterpret_cast<app::BatchProgress*>(lp));',
        'std::unique_ptr<app::BatchProgress> notice(reinterpret_cast<app::BatchProgress*>(lp));\n'
        '        n02pool::trace.Notice(1, notice->current, notice->total);')
    text = replace_once(text, 'o->stop->store(true);',
        'n02pool::trace.BeforeStop(o->stopAt, o->stopTotal);\n'
        '            o->stop->store(true); n02pool::trace.AfterStop();')
    text = replace_once(text,
        'std::unique_ptr<app::BatchResult> result(reinterpret_cast<app::BatchResult*>(lp));',
        'std::unique_ptr<app::BatchResult> result(reinterpret_cast<app::BatchResult*>(lp));\n'
        '        n02pool::trace.Notice(2, 0, 0);')
    text = replace_once(text, 'HANDLE handle = supervisor.native_handle();',
        'HANDLE handle = supervisor.native_handle();\n        n02pool::trace.Start(handle); n02pool::trace.BeforePump();')
    text = replace_once(text, 'supervisor.join(); state.joinedTick = GetTickCount64();',
        'supervisor.join(); state.joinedTick = GetTickCount64(); n02pool::trace.Joined();')
    text = replace_once(text, '} else run();',
        '} else { n02pool::trace.Start(nullptr); run(); n02pool::trace.Joined(); }')
    text = replace_once(text, 'const bool closed = std::fclose(state.log) == 0;',
        'const bool poolTraceClosed = n02pool::trace.Write();\n    const bool closed = std::fclose(state.log) == 0;')
    return replace_once(text, '&& !state.deliveryFailed && closed &&',
        '&& !state.deliveryFailed && closed && poolTraceClosed &&')


def normalize_includes(text, source_dir):
    return re.sub(r'^(#include\s+")([^"]+)(")',
                  lambda m: m[1] + posixpath.normpath(source_dir.as_posix() + '/' + m[2]) + m[3],
                  text, flags=re.M)


def audited_source(folder, name, original, generated):
    (folder / (name + '.original.txt')).write_text(original, encoding='utf-8')
    (folder / (name + '.generated.cpp')).write_text(generated, encoding='utf-8')
    (folder / (name + '.patch')).write_text(''.join(difflib.unified_diff(
        original.splitlines(True), generated.splitlines(True),
        fromfile=name + '.original', tofile=name + '.generated')), encoding='utf-8')


def rendered_sources(context):
    source_root, out, snapshot = (Path(context[key]) for key in ('root', 'out', 'snapshot'))
    header = out / 'generated/N02StopPoolCore.h'
    reference = git('show', forensic.PIN + ':source/JPEGsnoopDoc.cpp').decode('utf-8-sig').replace('\r\n', '\n')
    driver = (ROOT / 'tests/WindowsNativeBatchDriver.inl').read_text(encoding='utf-8-sig')
    driver = driver.replace('#include "VideoDialogsNative.inl"',
        '#include "' + (source_root / 'tests/VideoDialogsNative.inl').as_posix() + '"')
    candidate = (ROOT / 'source/native_app/Batch.cpp').read_text(encoding='utf-8-sig')
    observer = (ROOT / 'tests/NativeApplicationBatchCli.cpp').read_text(encoding='utf-8-sig')
    return {
        'reference-worker': (reference, worker_hooks(normalize_includes(reference, snapshot / 'source'), header)),
        'reference-observer': (driver, reference_observer(driver)),
        'candidate-worker': (candidate, worker_hooks(normalize_includes(candidate, source_root / 'source/native_app'), header)),
        'candidate-observer': (observer, candidate_observer(observer, header, source_root)),
    }


def pe_identity(path, arch):
    raw = path.read_bytes()
    assert raw[:2] == b'MZ'
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    assert raw[pe:pe+4] == b'PE\0\0'
    machine, sections = struct.unpack_from('<HH', raw, pe + 4)
    assert machine == forensic.MACHINES[arch]
    optional = struct.unpack_from('<H', raw, pe + 20)[0]
    resource = []
    for index in range(sections):
        offset = pe + 24 + optional + index * 40
        name = raw[offset:offset+8].rstrip(b'\0').decode('ascii')
        size, start = struct.unpack_from('<II', raw, offset + 16)
        assert start + size <= len(raw)
        if name == '.rsrc':
            content = raw[start:start+size]
            resource.append({'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()})
    return {'file': batch.info(path), 'architecture': arch, 'pe_machine': machine,
            'resource_sections': resource, 'resource_scope': 'Exact retained PE section bytes, including linker manifest if present'}


def retain_original(prior, out):
    """Keep the original failed receipt and EXEs; never execute or relabel them."""
    before, after = (load(prior / 'qualification' / name) for name in ('before.json', 'after.json'))
    assert before['context']['source_sha'] == after['context']['source_sha'] == ORIGINAL_COMMIT
    assert str(before['context']['run_id']) == str(after['context']['run_id']) == ORIGINAL_RUN
    assert before['lane'] == after['lane'] == 'x64' and after['status'] == 'BLOCKED'
    assert after['before'] == batch.info(prior / 'qualification/before.json')
    assert after['files']['active-stop.json'] == batch.info(prior / 'active-stop.json')
    failed = load(prior / 'active-stop.json')
    assert failed['status'] == 'FAIL'
    assert failed['failures'] == ['reference-w128-repair0', 'reference-w128-repair0 subset parity']
    assert '(24, 512, 512)' in failed['stop']['reference-w128-repair0']['error']
    out.mkdir(parents=True, exist_ok=False)
    for source, target in (('qualification/before.json', 'before.json'),
                           ('qualification/after.json', 'after.json'),
                           ('active-stop.json', 'failed-active-stop.json'),
                           ('reference-w128-repair0-stop-status.txt', 'failed-status.txt')):
        shutil.copyfile(prior / source, out / target)
    for role, label in (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli')):
        row = after['binaries'][label]
        source = prior / row['retained_path']
        assert batch.info(source) == row['identity']
        shutil.copyfile(source, out / (role + '.exe'))
    receipt = {'status': 'ORIGINAL_FAILED_STOP_RETAINED_UNWAIVED',
        'run_id': ORIGINAL_RUN, 'commit': ORIGINAL_COMMIT, 'artifact_id': ORIGINAL_ARTIFACT,
        'artifact_digest': ORIGINAL_DIGEST, 'architecture': 'x64',
        'files': batch.manifest(out), 'qualification_claimed': False}
    batch.save(out / 'receipt.json', receipt)
    return verify_original(out)


def verify_original(out):
    receipt = load(out / 'receipt.json')
    assert receipt['status'] == 'ORIGINAL_FAILED_STOP_RETAINED_UNWAIVED'
    assert (receipt['run_id'], receipt['commit'], receipt['artifact_id'], receipt['artifact_digest']) == (
        ORIGINAL_RUN, ORIGINAL_COMMIT, ORIGINAL_ARTIFACT, ORIGINAL_DIGEST)
    assert receipt['architecture'] == 'x64' and receipt['qualification_claimed'] is False
    assert receipt['files'] == {name: value for name, value in batch.manifest(out).items() if name != 'receipt.json'}
    before, after, failed = (load(out / name) for name in ('before.json', 'after.json', 'failed-active-stop.json'))
    assert str(before['context']['run_id']) == str(after['context']['run_id']) == ORIGINAL_RUN
    assert before['context']['source_sha'] == after['context']['source_sha'] == ORIGINAL_COMMIT
    assert after['status'] == 'BLOCKED' and failed['status'] == 'FAIL'
    assert after['before'] == batch.info(out / 'before.json')
    assert after['files']['active-stop.json'] == batch.info(out / 'failed-active-stop.json')
    status = (out / 'failed-status.txt').read_text(encoding='utf-8-sig')
    assert 'NATIVE_STOP_REQUEST current=24 total=512' in status
    assert 'Stopped by user after 512 of 512 input files.' in status
    try:
        stop.stop_status(status, 128, stop.COUNT)
    except AssertionError:
        pass
    else:
        raise AssertionError('Original failed Stop was accepted')
    for role, label in (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli')):
        assert batch.info(out / (role + '.exe')) == after['binaries'][label]['identity']
    return receipt


def build_observers(out, arch):
    from Generate_Windows_Native_Batch import generate
    reference = out / 'reference-build'
    snapshot = reference / 'source'
    snapshot.mkdir(parents=True)
    archive = git('archive', forensic.PIN)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(snapshot, filter='data')
    frozen = batch.manifest(snapshot)
    assert frozen == forensic.frozen_manifest()
    batch.save(out / 'frozen-source.json', {'pin': forensic.PIN, 'files': frozen})
    forensic.run(['pwsh', '-NoProfile', '-File', snapshot / 'Restore_WebP.ps1', '-Platform', arch],
                 reference / 'restore-webp.log', 900)
    libraries = {'reference': batch.manifest(snapshot / 'third_party/libwebp/lib'),
                 'candidate': batch.manifest(ROOT / 'third_party/libwebp/lib')}
    generated = out / 'generated'; generated.mkdir()
    context = {'root': ROOT.as_posix(), 'out': out.as_posix(), 'snapshot': snapshot.as_posix()}
    batch.save(generated / 'context.json', context)
    (generated / 'N02StopPoolCore.h').write_text(CORE, encoding='utf-8')
    for name, (original, modified) in rendered_sources(context).items():
        audited_source(generated, name, original, modified)

    work = reference / 'build'
    project = generate(snapshot, work, arch)
    tree = ET.parse(project)
    for node in tree.getroot().iter():
        if node.text:
            node.text = node.text.replace('$(MSBuildProjectDirectory)\\source', str(snapshot / 'source'))
    tree.write(project, encoding='utf-8', xml_declaration=True)
    original_generated_doc = (work / 'NativeBatchDoc.cpp').read_text(encoding='utf-8-sig')
    assert original_generated_doc.startswith('#include "' + (snapshot / 'source/JPEGsnoopDoc.cpp').as_posix() + '"\n')
    translation = '\n'.join('#include "' + (generated / (name + '.generated.cpp')).as_posix() + '"'
                            for name in ('reference-worker', 'reference-observer')) + '\n'
    (work / 'NativeBatchDoc.cpp').write_text(translation, encoding='utf-8-sig')
    shutil.copyfile(work / 'NativeBatchDoc.cpp', generated / 'reference-translation.cpp')
    # Keep the same existing P34 startup/probe adapter as the ownership builder.
    app = work / 'NativeBatchApp.cpp'
    text = app.read_text(encoding='utf-8-sig')
    text = replace_once(text, 'BOOL CJPEGsnoopApp::InitInstance()',
        '#include "' + (ROOT / 'tests/P34ForensicDriver.inl').as_posix() + '"\nBOOL CJPEGsnoopApp::InitInstance()')
    anchor = 'int result = argv ? ('
    text = replace_once(text, anchor, anchor + 'argc==6 && wcscmp(argv[1],L"--tiff")==0 ? '
        'RunTiffProbe(argv[2],static_cast<unsigned>(_wtoi(argv[3])),static_cast<unsigned>(_wtoi(argv[4])),static_cast<unsigned>(_wtoi(argv[5]))) : '
        'argc==6 && wcscmp(argv[1],L"--forensic")==0 ? '
        'RunForensicProbe(argv[2],argv[3],static_cast<unsigned>(_wtoi(argv[4])),static_cast<unsigned>(_wtoi(argv[5]))) : ')
    app.write_text(text, encoding='utf-8-sig')
    shutil.copyfile(app, generated / 'reference-app.cpp')
    shutil.copyfile(project, generated / 'reference.vcxproj')
    forensic.run(['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'],
                 reference / 'build.log', 1200)

    cmake = ('cmake_minimum_required(VERSION 3.24)\nproject(N02StopPool LANGUAGES CXX)\n'
        'set(CMAKE_CXX_STANDARD 23)\nset(CMAKE_CXX_STANDARD_REQUIRED ON)\n'
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded")\n'
        'set(CMAKE_EXPORT_COMPILE_COMMANDS ON)\nset(JPEGSNOOP_RUNTIME_TESTS OFF CACHE BOOL "" FORCE)\n'
        f'add_subdirectory("{(ROOT / "source/native_runtime").as_posix()}" runtime)\n'
        f'set_source_files_properties("{(ROOT / "source/native_app/Batch.cpp").as_posix()}" '
        'TARGET_DIRECTORY JpegsnoopNativeRuntime PROPERTIES HEADER_FILE_ONLY TRUE)\n'
        f'target_sources(JpegsnoopNativeRuntime PRIVATE "{(generated / "candidate-worker.generated.cpp").as_posix()}")\n'
        'add_executable(N02StopPoolCandidate candidate-observer.generated.cpp)\n'
        'target_link_libraries(N02StopPoolCandidate PRIVATE JpegsnoopNativeRuntime)\n'
        f'target_include_directories(N02StopPoolCandidate PRIVATE "{(ROOT / "tests").as_posix()}")\n'
        'target_compile_definitions(N02StopPoolCandidate PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)\n'
        'target_compile_options(N02StopPoolCandidate PRIVATE /W4 /utf-8 /fp:precise)\n')
    (generated / 'CMakeLists.txt').write_text(cmake, encoding='utf-8')
    build = out / 'candidate-build'
    forensic.run(['cmake', '-G', 'Ninja', '-S', generated, '-B', build, '-DCMAKE_BUILD_TYPE=Release'],
                 out / 'candidate-configure.log', 300)
    commands = load(build / 'compile_commands.json')
    compiled = [Path(row['file']).resolve() for row in commands]
    assert (ROOT / 'source/native_app/Batch.cpp').resolve() not in compiled
    assert compiled.count((generated / 'candidate-worker.generated.cpp').resolve()) == 1
    shutil.copyfile(build / 'compile_commands.json', generated / 'candidate-compile-commands.json')
    forensic.run(['cmake', '--build', build, '--target', 'N02StopPoolCandidate', '--parallel', '3'],
                 out / 'candidate-build.log', 1200)
    assert all(batch.info(snapshot / name) == identity for name, identity in frozen.items()), 'Frozen source changed during build'
    bins = out / 'binaries'; bins.mkdir()
    results = {}
    for role, executable in (('reference', work / 'out/NativeBatchHarness.exe'),
                              ('candidate', build / 'N02StopPoolCandidate.exe')):
        target = bins / (role + '.exe'); shutil.copyfile(executable, target)
        imports = forensic.run(['dumpbin', '/nologo', '/imports', target], bins / (role + '-imports.txt'))
        dlls = sorted(set(re.findall(r'^\s+([^\s]+\.dll)\s*$', imports, re.I | re.M)))
        assert dlls and not any(re.match(r'(mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', value, re.I) for value in dlls)
        results[role] = {**pe_identity(target, arch), 'imports': dlls,
                         'imports_report': batch.info(bins / (role + '-imports.txt'))}
    provenance = {'instrumented_binaries': results, 'generated': batch.manifest(generated),
        'frozen_source': batch.info(out / 'frozen-source.json'), 'restored_libraries': libraries,
        'generated_only_changes': True, 'qualification_claimed': False,
        'original_reference_pin': forensic.PIN,
        'candidate_source_parent': PARENT,
        'instrumentation_scope': 'Generated pool registration, admitted counter and observer; declared control additionally delays dispatch and holds final admitted file. Original source files and old oracle are unchanged.'}
    batch.save(out / 'build-provenance.json', provenance)
    return provenance


def validate_trace(value, mode, completed):
    assert mode in ('natural', 'queue-exhausted', 'fresh')
    messages = value['messages']
    assert value['messages_seen'] == value['messages_retained'] == len(messages) <= 8192
    assert [row['kind'] for row in messages].count(2) == 1
    assert all(row['kind'] in (1, 2) and 0 <= row['queue_age_ms'] < 300000 for row in messages)
    assert all(a['seq'] < b['seq'] and a['dispatch_tick_ms'] <= b['dispatch_tick_ms']
               for a, b in zip(messages, messages[1:]))
    assert value['registrations'] == value['unregistrations'] == 1
    assert value['live_at_write'] == value['held_at_write'] == 0
    assert value['ready_timeouts'] == value['hold_timeouts'] == 0
    assert 0 < value['registered_seq'] < value['final_pool']['seq'] < value['unregistered_seq'] < value['joined_seq']
    assert 0 < value['start_seq'] < value['joined_seq']
    assert value['start_tick_ms'] <= value['joined_tick_ms']
    final = value['final_pool']
    assert final['live'] == final['generation'] == 1 and final['total'] == stop.COUNT
    assert final['finished'] == completed and 0 <= completed <= final['admitted'] <= stop.COUNT
    assert value['controlled'] is (mode == 'queue-exhausted')
    if mode == 'fresh':
        assert value['stop_current'] == value['stop_total'] == value['before']['seq'] == value['after']['seq'] == 0
        assert final['admitted'] == completed == stop.COUNT
        assert value['pump_seq'] == 0
    else:
        assert 0 < value['pump_seq'] < value['joined_seq']
        assert 0 < value['stop_current'] < value['stop_total'] == stop.COUNT
        assert value['before']['seq'] < value['after']['seq']
        assert value['start_tick_ms'] <= value['before_tick_ms'] <= value['after_tick_ms']
        assert 0 <= value['stop_queue_age_ms'] < 300000
        assert value['joined_before_stop'] in (0, 1)
        assert value['supervisor_error'] == 0
        if value['joined_before_stop']:
            # A final message drain may issue Stop after actual completion.
            # Keep this valid observation; the unchanged strict oracle fails it.
            assert value['joined_seq'] < value['before']['seq']
            assert value['joined_tick_ms'] <= value['before_tick_ms']
            assert value['supervisor_wait'] == 4294967295
        else:
            assert value['supervisor_wait'] in (0, 258)
            assert value['after']['seq'] < value['joined_seq']
            assert value['after_tick_ms'] <= value['joined_tick_ms']
        for key in ('before', 'after'):
            row = value[key]
            assert row['generation'] == 1 and row['live'] in (0, 1)
            if row['live']:
                assert value['registered_seq'] < row['seq'] < value['unregistered_seq']
                assert row['total'] == stop.COUNT and 0 <= row['finished'] <= row['admitted'] <= stop.COUNT
            else:
                assert value['unregistered_seq'] < row['seq']
                assert row['next'] == row['finished'] == row['total'] == row['admitted'] == 0
    if mode == 'queue-exhausted':
        assert (value['hold_enter_seq'] < value['ready_seq'] < value['pump_seq'] < value['before']['seq'] <
                value['after']['seq'] < value['release_seq'] < value['hold_exit_seq'] < value['final_pool']['seq'])
        assert value['supervisor_wait'] == 258 and value['joined_before_stop'] == 0
        for key in ('before', 'after'):
            row = value[key]
            assert row['live'] == 1 and row['admitted'] == row['total'] == stop.COUNT
            assert row['next'] >= stop.COUNT and row['finished'] < stop.COUNT
        assert completed == final['admitted'] == stop.COUNT
    else:
        assert all(value[key] == 0 for key in ('ready_seq', 'hold_enter_seq', 'hold_exit_seq', 'release_seq'))
    return value


def strict_verdict(status, exit_code):
    state, error = None, None
    try:
        state = stop.stop_status(status, 128, stop.COUNT)
    except AssertionError as exc:
        error = repr(exc)
    if exit_code:
        error = (error or '') + '; observer exit ' + str(exit_code)
    return {'strict_stop_status': 'PASS' if state is not None and exit_code == 0 else 'FAIL',
            'strict_state': state, 'strict_error': error}


def completed_from_status(status, mode):
    matches = re.findall(r'Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.', status)
    if matches:
        assert mode != 'fresh' and len(set(matches)) == 1
        completed, total = map(int, matches[0])
        assert 0 < completed <= total == stop.COUNT
        return completed, 'stopped_summary_checked_against_exact_outputs'
    assert 'NATIVE_BATCH_SUCCESS' in status and 'NATIVE_BATCH_FAILED' not in status
    return stop.COUNT, 'exact_full_output_inventory'


def classify(mode, status, exit_code, trace, completed):
    assert exit_code in (0, 97), ('observer failed before a complete diagnostic', exit_code)
    assert 'Batch workers: requested 128, started 128, input files 512' in status
    validate_trace(trace, mode, completed)
    if mode == 'fresh':
        assert exit_code == 0 and 'NATIVE_BATCH_SUCCESS' in status and 'NATIVE_BATCH_FAILED' not in status
        assert 'NATIVE_STOP_REQUEST' not in status and completed == stop.COUNT
        return {'status': 'EXACT_FULL_REPLAY_VALIDATED', 'strict_stop_status': 'NOT_REQUESTED'}
    result = strict_verdict(status, exit_code)
    requests = re.findall(r'^NATIVE_STOP_REQUEST current=(\d+) total=(\d+)$', status, re.M)
    assert requests == [(str(trace['stop_current']), str(stop.COUNT))]
    if result['strict_state'] is not None:
        assert result['strict_state']['completed'] == completed
    if mode == 'queue-exhausted':
        assert result['strict_stop_status'] == 'FAIL' and result['strict_state'] is None
        assert completed == stop.COUNT and exit_code == 0
        assert 'NATIVE_BATCH_FAILED' in status and 'NATIVE_BATCH_SUCCESS' not in status
        assert 'NATIVE_SUPERVISOR_JOINED' in status
        assert ('NATIVE_STOP_OUTCOME issued=1 stopped=1 completed=1 success=0 current=' +
                str(trace['stop_current']) + ' total=512') in status
        assert 'Stopped by user after 512 of 512 input files.' in status
        timing = re.findall(r'^NATIVE_STOP_TIMING request_to_finished_ms=(\d+) request_to_join_ms=(\d+)$', status, re.M)
        assert len(timing) == 1 and max(map(int, timing[0])) <= 300000
        return {'status': 'EXPECTED_STRICT_STOP_FAILURE_CONTROL_VALIDATED', **result,
                'mechanism': 'all files admitted before original Stop store while final admitted file remained held',
                'historical_cause_proven': False}
    return {'status': 'NATURAL_STOP_EVIDENCE_COMPLETE', **result,
            'admitted_all_before_stop': bool(trace['before']['live'] and trace['before']['admitted'] == stop.COUNT),
            'historical_cause_proven': False}


@contextmanager
def invocation_environment(tracefile, mode):
    previous = {key: value for key, value in os.environ.items() if key.startswith('JPEGSNOOP_TEST_')}
    for key in previous:
        os.environ.pop(key)
    os.environ[TRACE_ENV] = str(tracefile)
    if mode != 'fresh':
        os.environ['JPEGSNOOP_TEST_ACTIVE_STOP'] = '1'
    if mode == 'queue-exhausted':
        os.environ[CONTROL_ENV] = mode
    try:
        yield
    finally:
        for key in list(os.environ):
            if key.startswith('JPEGSNOOP_TEST_'):
                os.environ.pop(key)
        os.environ.update(previous)


def collect_trial(out, source, expected, label, mode, role):
    folder = out / 'observations' / label; folder.mkdir(parents=True, exist_ok=False)
    work = out / 'owned-work' / label; work.mkdir(parents=True, exist_ok=False)
    exports, logs = work / 'EXTRACTED', work / 'logs'
    exports.mkdir(); logs.mkdir()
    statusfile, tracefile = work / 'native_status.txt', folder / 'pool-trace.json'
    executable = out / 'binaries' / (role + '.exe')
    command = [str(executable), str(source), str(logs), str(exports), 'JPG', '128', '0', '0', str(statusfile)]
    result = {'label': label, 'mode': mode, 'role': role, 'status': 'INCOMPLETE_DIAGNOSTIC',
              'command': command, 'process_timeout_seconds': 300, 'memory': {},
              'qualification_claimed': False, 'historical_cause_proven': False}
    batch.save(folder / 'result.json', result)
    retention_complete = False
    try:
        with invocation_environment(tracefile, mode):
            process = native.run_with_windows_memory(command, 300, result['memory'], stop.LIMIT)
        result['exit_code'] = process.returncode
        (folder / 'stdout.log').write_bytes(process.stdout)
        (folder / 'stderr.log').write_bytes(process.stderr)
        status = statusfile.read_text(encoding='utf-8-sig')
        completed, count_source = completed_from_status(status, mode)
        result['completed'] = completed; result['completion_count_source'] = count_source
        # These existing oracles inspect every real export and per-input report.
        files, names = stop.subset_outputs(exports, expected, completed)
        result['files'] = files
        result['reports'] = stop.report_outputs(logs, names)
        assert not any('.writing' in path.name for path in work.rglob('*'))
        result['trace'] = load(tracefile)
        result.update(classify(mode, status, process.returncode, result['trace'], completed))
    except BaseException:
        result['status'] = 'DIAGNOSTIC_ERROR_NOT_QUALIFICATION'
        result['error'] = traceback.format_exc()
        raise
    finally:
        # This directory is unique to this invocation. Partial output names and
        # bytes remain attributable even when the process/oracle fails early.
        original_error = sys.exception()
        try:
            if statusfile.is_file():
                shutil.copyfile(statusfile, folder / 'status.txt')
                result['status_identity'] = batch.info(folder / 'status.txt')
            if tracefile.is_file():
                result['trace_identity'] = batch.info(tracefile)
            shutil.copytree(logs, folder / 'reports')
            result['retained_reports'] = batch.manifest(folder / 'reports')
            retained, costs = retention.retain_unique_with_costs(exports, out / 'blobs')
            batch.save(folder / 'actual-exports.json', retained)
            result['retained_exports'] = retained; result['retention_costs'] = costs
            if 'files' in result:
                assert retained == {name: {key: row[key] for key in ('bytes', 'sha256')}
                                    for name, row in result['files'].items()}
            retention_complete = True
        except BaseException:
            result['status'] = 'RETENTION_ERROR_NOT_QUALIFICATION'
            result['retention_error'] = traceback.format_exc()
            result['original_error'] = ''.join(traceback.format_exception(original_error)) if original_error else None
            raise
        finally:
            batch.save(folder / 'result.json', result)
            # If retention itself fails, keep the raw work tree for upload.
            if retention_complete:
                shutil.rmtree(work)
    return result


def check_inventory(report, files, retained, completed, blobs):
    image = report['jpeg_payload']
    expected = report['expected']
    assert len(expected) == stop.COUNT
    assert retained == {name: {key: row[key] for key in ('bytes', 'sha256')} for name, row in files.items()}
    counts = Counter()
    for name, row in files.items():
        assert name.startswith('JPG/') and name.endswith('.jpg') and '..' not in Path(name).parts
        source = row['source']
        assert source in expected and '_' + source + '.' in name
        assert retained[name] == expected[source] == image
        assert blobs[image['sha256']] == image
        engine = 'modern' if '.carver.export.' in name else 'legacy'
        assert engine == 'modern' or '.legacy.export.' in name
        assert row['engine'] == engine
        counts[source, engine] += 1
    names = {name for name, _ in counts}
    assert len(names) == completed
    assert counts == Counter({(name, engine): 2 for name in names for engine in ('modern', 'legacy')})
    return names


def run(out, original, arch):
    assert os.name == 'nt' and os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower() == arch.lower()
    before = scope()
    original_receipt = verify_original(original)
    out.mkdir(parents=True, exist_ok=False)
    report = {'schema': POLICY, 'status': 'RUNNING_DIAGNOSTIC_NOT_QUALIFICATION',
        'architecture': arch, 'run': run_identity(), 'source': before,
        'qualification_claimed': False, 'release_ready': False, 'historical_cause_proven': False,
        'original_gate_status': 'BLOCKED_UNWAIVED', 'plan': [list(row) for row in PLAN],
        'original': original_receipt, 'observations': [], 'replays': [],
        'measurement_limits': 'Snapshots read individual atomic counters in sequence, not a transactional state. '
            'Admitted is incremented after the second original Stop check, so admission straddling Stop cannot '
            'prove a newly ignored flag. Start is an observer timestamp, not work start. Fresh joined means '
            'synchronous RunBatch returned. Instrumented results do not qualify uninstrumented binaries.'}
    shutil.copytree(original, out / 'original')
    batch.save(out / 'report.json', report)
    try:
        report['build'] = build_observers(out, arch)
        source = out / 'inputs'; expected = stop.fixture(source)
        report['expected'] = expected; report['inputs'] = batch.manifest(source)
        payload = next(source.rglob('*.bin')).read_bytes()
        (out / 'fixture-payload.bin').write_bytes(payload)
        report['fixture_payload'] = batch.info(out / 'fixture-payload.bin')
        report['jpeg_payload'] = next(iter(expected.values()))
        assert all(value == report['jpeg_payload'] for value in expected.values())
        assert all(value == report['fixture_payload'] for value in report['inputs'].values())
        batch.save(out / 'report.json', report)
        for index, (mode, role) in enumerate(PLAN):
            label = f'{index:02}-{mode}-{role}'
            row = collect_trial(out, source, expected, label, mode, role)
            report['observations'].append(row)
            batch.save(out / 'report.json', report)
            print(json.dumps({'label': label, 'status': row['status'], 'strict_stop_status': row['strict_stop_status'],
                'completed': row['completed'], 'before': row['trace']['before'], 'after': row['trace']['after']}), flush=True)
        for role in stop.ROLES:
            row = collect_trial(out, source, expected, 'fresh-' + role, 'fresh', role)
            report['replays'].append(row); batch.save(out / 'report.json', report)
        assert report['replays'][0]['files'] == report['replays'][1]['files']
        full = {row['role']: row['files'] for row in report['replays']}
        for row in report['observations']:
            assert stop.difference(row['files'], {name: full[row['role']][name] for name in row['files']})['status'] == 'PASS'
        assert batch.manifest(source) == report['inputs']
        shutil.rmtree(source)
        report['status'] = COMPLETE
    except BaseException:
        report['status'] = 'STOP_POOL_DIAGNOSTIC_ERROR_NOT_QUALIFICATION'
        report['error'] = traceback.format_exc()
        raise
    finally:
        report['strict_natural_failures'] = [row['label'] for row in report['observations']
            if row['mode'] == 'natural' and row['strict_stop_status'] != 'PASS']
        try:
            report['source_after'] = scope()
            assert report['source_after'] == before
            report['source_unchanged'] = True
        except BaseException:
            report['source_unchanged'] = False
            report['source_check_error'] = traceback.format_exc()
            report['status'] = 'SOURCE_IDENTITY_ERROR_NOT_QUALIFICATION'
            raise
        finally:
            report['blobs'] = batch.manifest(out / 'blobs')
            batch.save(out / 'report.json', report)
    return replay(out, arch)


def replay(out, arch):
    """Read retained evidence on Linux; never hydrate inputs or execute EXEs."""
    report = load(out / 'report.json')
    assert report['schema'] == POLICY and report['status'] == COMPLETE
    assert report['architecture'] == arch and report['source'] == report['source_after'] == scope()
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        assert report['run'] == run_identity()
    assert report['source_unchanged'] and report['original_gate_status'] == 'BLOCKED_UNWAIVED'
    assert report['qualification_claimed'] is report['release_ready'] is report['historical_cause_proven'] is False
    assert report['original'] == verify_original(out / 'original')
    assert report['plan'] == [list(row) for row in PLAN]
    provenance = load(out / 'build-provenance.json')
    assert provenance == report['build'] and provenance['qualification_claimed'] is False
    assert provenance['original_reference_pin'] == forensic.PIN and provenance['candidate_source_parent'] == PARENT
    assert provenance['generated_only_changes'] is True
    frozen = load(out / 'frozen-source.json')
    assert batch.info(out / 'frozen-source.json') == provenance['frozen_source']
    assert frozen == {'pin': forensic.PIN, 'files': forensic.frozen_manifest()}
    generated = out / 'generated'
    assert batch.manifest(generated) == provenance['generated']
    assert (generated / 'N02StopPoolCore.h').read_text(encoding='utf-8') == CORE
    for name, (original, modified) in rendered_sources(load(generated / 'context.json')).items():
        assert (generated / (name + '.original.txt')).read_text(encoding='utf-8') == original
        assert (generated / (name + '.generated.cpp')).read_text(encoding='utf-8') == modified
        patch = ''.join(difflib.unified_diff(original.splitlines(True), modified.splitlines(True),
                    fromfile=name + '.original', tofile=name + '.generated'))
        assert (generated / (name + '.patch')).read_text(encoding='utf-8') == patch
    for role in stop.ROLES:
        binary = provenance['instrumented_binaries'][role]
        assert pe_identity(out / 'binaries' / (role + '.exe'), arch) == {key: binary[key] for key in
            ('file', 'architecture', 'pe_machine', 'resource_sections', 'resource_scope')}
        assert batch.info(out / 'binaries' / (role + '-imports.txt')) == binary['imports_report']
    payload = (out / 'fixture-payload.bin').read_bytes()
    assert batch.info(out / 'fixture-payload.bin') == report['fixture_payload']
    image = report['jpeg_payload']; size = image['bytes']
    assert len(payload) == size * 2 + 3 and payload[size:size+3] == b'GAP' and payload[:size] == payload[size+3:]
    assert hashlib.sha256(payload[:size]).hexdigest() == image['sha256']
    assert report['expected'] == {f'stop{i:04}.bin': image for i in range(stop.COUNT)}
    assert report['inputs'] == {('nested_Тест' if i % 2 else 'nested_数据') + f'/stop{i:04}.bin':
                              report['fixture_payload'] for i in range(stop.COUNT)}
    blobs = batch.manifest(out / 'blobs')
    assert blobs == report['blobs'] and all(name == value['sha256'] for name, value in blobs.items())
    assert len(report['observations']) == len(PLAN) and len(report['replays']) == len(stop.ROLES)
    all_rows = report['observations'] + report['replays']
    declared = [(f'{index:02}-{mode}-{role}', mode, role) for index, (mode, role) in enumerate(PLAN)]
    declared += [('fresh-' + role, 'fresh', role) for role in stop.ROLES]
    for row, (label, mode, role) in zip(all_rows, declared, strict=True):
        assert (row['label'], row['mode'], row['role']) == (label, mode, role)
        assert row['process_timeout_seconds'] == 300
        assert row['memory']['private_limit_bytes'] == stop.LIMIT and row['memory']['samples'] > 0
        assert max(row['memory'][key] for key in ('peak_private_bytes', 'peak_pagefile_bytes')) <= stop.LIMIT
        folder = out / 'observations' / label
        assert load(folder / 'result.json') == row
        assert batch.info(folder / 'status.txt') == row['status_identity']
        assert batch.info(folder / 'pool-trace.json') == row['trace_identity']
        assert load(folder / 'pool-trace.json') == row['trace']
        status = (folder / 'status.txt').read_text(encoding='utf-8-sig')
        assert completed_from_status(status, mode) == (row['completed'], row['completion_count_source'])
        verdict = classify(mode, status, row['exit_code'], row['trace'], row['completed'])
        assert all(row[key] == value for key, value in verdict.items())
        retained = load(folder / 'actual-exports.json')
        assert retained == row['retained_exports']
        names = check_inventory(report, row['files'], retained, row['completed'], blobs)
        assert stop.report_outputs(folder / 'reports', names) == row['reports'] == row['retained_reports']
    full = {row['role']: row['files'] for row in report['replays']}
    assert full['reference'] == full['candidate']
    for row in report['observations']:
        assert stop.difference(row['files'], {name: full[row['role']][name] for name in row['files']})['status'] == 'PASS'
    failures = [row['label'] for row in report['observations'] if row['mode'] == 'natural' and row['strict_stop_status'] != 'PASS']
    assert failures == report['strict_natural_failures']
    return {'schema': POLICY, 'status': 'STOP_POOL_DIAGNOSTIC_REPLAY_COMPLETE_NOT_QUALIFICATION',
        'architecture': arch, 'run': report['run'], 'source_commit': report['source']['commit'],
        'natural_trials': 4, 'strict_natural_failures': failures,
        'expected_strict_failure_controls': 2, 'full_exact_replays': 2,
        'historical_cause_proven': False, 'original_gate_status': 'BLOCKED_UNWAIVED',
        'qualification_claimed': False, 'release_ready': False}


CORE_PREFLIGHT = r'''
#include "N02StopPoolCore.h"
#include <cassert>
#include <future>
#include <iostream>
#include <string>
#include <thread>
using namespace std::chrono_literals;
int main(int argc, char** argv) {
    assert(argc == 2);
    const std::string mode = argv[1];
    n02pool::Configure(mode != "natural-lifetime", 10000);
    std::atomic<bool> read{true}, sawDead{false};
    std::thread reader([&] {
        while (read.load()) {
            auto snapshot = n02pool::Capture();
            if (snapshot.live) assert(snapshot.generation == 1 && snapshot.total == 4);
            else if (snapshot.generation == 1) sawDead = true;
            std::this_thread::yield();
        }
    });
    {
        std::atomic<unsigned> next{4}, finished{0};
        n02pool::Registration registration(next, finished, 4);
        if (mode == "natural-lifetime") {
            for (unsigned i = 0; i < 4; ++i) { n02pool::Admitted(i, 4); ++finished; }
            auto snapshot = n02pool::Capture();
            assert(snapshot.live == 1 && snapshot.admitted == 4 && snapshot.finished == 4);
            assert(n02pool::state.holdEnterSeq == 0);
        } else if (mode == "late-lower-admission") {
            n02pool::Admitted(0, 4); ++finished;
            n02pool::Admitted(1, 4); ++finished;
            std::thread last([&] { n02pool::Admitted(3, 4); ++finished; });
            const auto holdDeadline = std::chrono::steady_clock::now() + 5s;
            for (;;) {
                bool held;
                { const std::lock_guard<std::mutex> lock(n02pool::state.mutex); held = n02pool::state.held == 1; }
                if (held) break;
                assert(std::chrono::steady_clock::now() < holdDeadline);
                std::this_thread::yield();
            }
            std::promise<void> entering;
            auto entered = entering.get_future();
            bool ready = false;
            const auto started = std::chrono::steady_clock::now();
            std::thread waiter([&] { entering.set_value(); ready = n02pool::AwaitReady(5000); });
            entered.wait(); std::this_thread::sleep_for(30ms);
            // The final index is already held; a lower index reaches the
            // admission hook last. Its notification must wake AwaitReady.
            n02pool::Admitted(2, 4); ++finished;
            waiter.join();
            const auto elapsed = std::chrono::steady_clock::now() - started;
            assert(ready && elapsed < 3s);
            auto before = n02pool::Capture();
            assert(before.admitted == 4 && before.finished == 3 && before.next == 4);
            std::atomic<bool> stop{false}; stop.store(true);
            auto after = n02pool::Capture();
            assert(before.seq < after.seq && after.finished == 3);
            n02pool::Release(); last.join();
            assert(finished == 4 && n02pool::state.readySeq < before.seq);
            assert(after.seq < n02pool::state.releaseSeq && n02pool::state.releaseSeq < n02pool::state.holdExitSeq);
        } else if (mode == "timeout-release") {
            std::thread last([&] { n02pool::Admitted(3, 4); ++finished; });
            assert(!n02pool::AwaitReady(30));
            last.join();
            assert(n02pool::state.readyTimeouts == 1 && n02pool::state.holdTimeouts == 0);
            assert(n02pool::state.held == 0 && finished == 1);
        } else return 2;
    }
    // The reader keeps calling Capture after the stack atomics are destroyed.
    // The guard must have withdrawn their pointers before that destruction.
    const auto until = std::chrono::steady_clock::now() + 500ms;
    while (!sawDead && std::chrono::steady_clock::now() < until) std::this_thread::yield();
    read = false; reader.join();
    auto final = n02pool::Capture();
    assert(sawDead && final.live == 0 && final.total == 0);
    assert(n02pool::state.registrations == 1 && n02pool::state.unregistrations == 1);
    assert(n02pool::state.finalPool.seq < n02pool::state.unregisteredSeq);
    assert(n02pool::state.unregisteredSeq < final.seq);
    std::cout << mode << " PASS\n";
}
'''


def example_trace(mode):
    controlled = mode == 'queue-exhausted'
    def pool(seq, finished, admitted):
        return {'seq': seq, 'live': 1, 'generation': 1, 'next': 640 if controlled else admitted,
                'finished': finished, 'total': stop.COUNT, 'admitted': admitted}
    value = {'messages': [
        {'seq': 6, 'dispatch_tick_ms': 100, 'message_tick_32': 90, 'queue_age_ms': 10,
         'kind': 1, 'current': 24, 'total': stop.COUNT},
        {'seq': 13, 'dispatch_tick_ms': 110, 'message_tick_32': 110, 'queue_age_ms': 0,
         'kind': 2, 'current': 0, 'total': 0}],
        'messages_seen': 2, 'messages_retained': 2, 'start_seq': 1, 'joined_seq': 14, 'pump_seq': 5,
        'start_tick_ms': 80, 'before_tick_ms': 100, 'after_tick_ms': 100, 'joined_tick_ms': 110,
        'stop_current': 24, 'stop_total': stop.COUNT, 'stop_queue_age_ms': 10,
        'supervisor_wait': 258, 'supervisor_error': 0, 'joined_before_stop': 0,
        'before': pool(7, 511 if controlled else 24, 512 if controlled else 128),
        'after': pool(8, 511 if controlled else 24, 512 if controlled else 129),
        'controlled': controlled, 'registrations': 1, 'unregistrations': 1, 'live_at_write': 0,
        'registered_seq': 2, 'unregistered_seq': 12, 'ready_seq': 4 if controlled else 0,
        'hold_enter_seq': 3 if controlled else 0, 'hold_exit_seq': 10 if controlled else 0,
        'release_seq': 9 if controlled else 0, 'held_at_write': 0, 'ready_timeouts': 0, 'hold_timeouts': 0,
        'final_pool': pool(11, 512 if controlled else 129, 512 if controlled else 129)}
    return value


def preflight(out):
    import copy
    out.mkdir(parents=True, exist_ok=False)
    rendered = rendered_sources({'root': ROOT.as_posix(), 'out': out.as_posix(),
                                 'snapshot': (out / 'frozen').as_posix()})
    for name, (original, modified) in rendered.items():
        audited_source(out, name, original, modified)
        if name.endswith('worker'):
            assert modified.count('n02pool::Registration poolObservation(') == 1
            assert modified.count('n02pool::Admitted(index, pool.total);') == 1
            changed = original.replace('pool.next.fetch_add(1)', 'pool.next.fetch_add(2)')
            # The insertion anchor intentionally includes both original checks.
            assert 'pool.next.fetch_add(1)' in modified
            try:
                worker_hooks(changed.replace('// The user may have pressed Stop during the queue claim above.', '// changed queue semantics'), out / 'core.h')
            except AssertionError:
                pass
            else:
                raise AssertionError('Changed worker anchor accepted')
        else:
            assert modified.count('n02pool::trace.BeforeStop(') == modified.count('n02pool::trace.AfterStop()') == 1
            assert modified.count('n02pool::trace.Write()') == 1
    (out / 'N02StopPoolCore.h').write_text(CORE, encoding='utf-8')
    (out / 'core-preflight.cpp').write_text(CORE_PREFLIGHT, encoding='utf-8')
    compiler = shutil.which('g++'); assert compiler, 'portable core preflight requires g++'
    executable = out / 'core-preflight'
    forensic.run([compiler, '-std=c++23', '-O2', '-Wall', '-Wextra', '-Werror', '-pthread',
                  out / 'core-preflight.cpp', '-o', executable], out / 'core-build.log', 120)
    checks = []
    for mode in ('natural-lifetime', 'late-lower-admission', 'timeout-release'):
        forensic.run([executable, mode], out / (mode + '.log'), 20)
        checks.append('compiled-core-' + mode)
    status = ('Batch workers: requested 128, started 128, input files 512\n'
        'NATIVE_STOP_REQUEST current=24 total=512\n'
        'Stopped by user after 512 of 512 input files. Existing exports and reports were preserved.\n'
        'NATIVE_BATCH_FAILED\nNATIVE_SUPERVISOR_JOINED\n'
        'NATIVE_STOP_OUTCOME issued=1 stopped=1 completed=1 success=0 current=24 total=512\n'
        'NATIVE_STOP_TIMING request_to_finished_ms=10 request_to_join_ms=10\n')
    controlled = example_trace('queue-exhausted')
    result = classify('queue-exhausted', status, 0, controlled, 512)
    assert result['strict_stop_status'] == 'FAIL' and result['historical_cause_proven'] is False
    checks.append('declared-control-retains-original-strict-failure')
    natural = example_trace('natural')
    natural_status = status.replace('after 512', 'after 129')
    assert classify('natural', natural_status, 0, natural, 129)['strict_stop_status'] == 'PASS'
    all_done = copy.deepcopy(controlled)
    all_done.update(controlled=False, ready_seq=0, hold_enter_seq=0, hold_exit_seq=0, release_seq=0)
    assert classify('natural', status, 0, all_done, 512)['strict_stop_status'] == 'FAIL'
    checks.append('natural-all-complete-cannot-be-promoted-to-pass')
    late = copy.deepcopy(all_done)
    late.update(joined_seq=13, joined_before_stop=1, supervisor_wait=4294967295,
                before_tick_ms=120, after_tick_ms=120)
    late['messages'][0]['dispatch_tick_ms'] = 120; late['messages'][1]['dispatch_tick_ms'] = 120
    late['messages'][0]['seq'] = 14; late['messages'][1]['seq'] = 17
    for key, seq in (('before', 15), ('after', 16)):
        late[key] = dict(seq=seq, live=0, generation=1, next=0, finished=0, total=0, admitted=0)
    late_status = ('Batch workers: requested 128, started 128, input files 512\n'
                   'NATIVE_STOP_REQUEST current=24 total=512\nNATIVE_SUPERVISOR_JOINED\nNATIVE_BATCH_SUCCESS\n')
    assert classify('natural', late_status, 97, late, 512)['strict_stop_status'] == 'FAIL'
    checks.append('late-queued-stop-after-unregister-and-join-kept-as-strict-failure')
    rejected = []
    for label, change in (
        ('released-before-stop', lambda v: v.update(release_seq=6)),
        ('hold-exited-before-stop', lambda v: v.update(hold_exit_seq=6)),
        ('missing-live-unregister', lambda v: v.update(unregistrations=0)),
        ('dangling-pool-at-write', lambda v: v.update(live_at_write=1)),
        ('timeout-cannot-be-control-success', lambda v: v.update(ready_timeouts=1)),
        ('not-all-admitted-before-stop', lambda v: v['before'].update(admitted=511)),
    ):
        bad = copy.deepcopy(controlled); change(bad)
        try:
            classify('queue-exhausted', status, 0, bad, 512)
        except AssertionError:
            rejected.append(label)
        else:
            raise AssertionError(('Invalid control evidence accepted', label))
    previous = {key: value for key, value in os.environ.items() if key.startswith('JPEGSNOOP_TEST_')}
    try:
        os.environ['JPEGSNOOP_TEST_ACTIVE_STOP'] = '1'
        os.environ[CONTROL_ENV] = 'stale'
        with invocation_environment(out / 'fresh.json', 'fresh'):
            assert 'JPEGSNOOP_TEST_ACTIVE_STOP' not in os.environ and CONTROL_ENV not in os.environ
            assert os.environ[TRACE_ENV] == str(out / 'fresh.json')
        assert os.environ['JPEGSNOOP_TEST_ACTIVE_STOP'] == '1' and os.environ[CONTROL_ENV] == 'stale'
        checks.append('fresh-replay-clears-stop-and-restores-inherited-environment')
    finally:
        for key in list(os.environ):
            if key.startswith('JPEGSNOOP_TEST_'):
                os.environ.pop(key)
        os.environ.update(previous)
    result = {'schema': POLICY, 'status': 'PASS_PORTABLE_STOP_POOL_DIAGNOSTIC_GUARDS',
              'checks': checks, 'expected_rejections': rejected, 'product_executions': 0,
              'qualification_claimed': False, 'historical_cause_proven': False,
              'original_gate_status': 'BLOCKED_UNWAIVED', 'release_ready': False}
    batch.save(out / 'preflight.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'original', 'run', 'replay'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--arch', choices=('x64', 'ARM64'), default='x64')
    parser.add_argument('--prior', type=Path)
    parser.add_argument('--original', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if args.action == 'preflight':
        result = preflight(out)
    elif args.action == 'original':
        assert args.prior
        result = retain_original(args.prior.resolve(), out)
    elif args.action == 'run':
        assert args.original
        result = run(out, args.original.resolve(), args.arch)
    else:
        result = replay(out, args.arch)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
