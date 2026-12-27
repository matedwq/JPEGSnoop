// Native Windows observer of the actual app::RunBatch owner.
// The frozen MFC worker is built independently with the same Stop observer.
// GPL-2.0-or-later.
#include "../source/native_app/Batch.h"
#include "../source/native_app/Document.h"
#include "../source/native_app/NativePaths.h"
#include "../source/ExportSizeRange.h"
#include "../source/PngRecovery.h"
#include "../source/ExtraImageRecovery.h"
#include "P51Report.h"
#include "WindowsNativeBatchStop.h"
#include "WindowsNativeBatchMemory.h"
#include <atomic>
#include <cstdio>
#include <memory>
#include <mutex>
#include <sstream>
#include <thread>
#include <windows.h>
#include <objbase.h>

namespace {
namespace app = jpegsnoop::app;
constexpr UINT ProgressMessage = WM_APP + 101;
constexpr UINT FinishedMessage = WM_APP + 102;
struct Observer {
    batch_test::StopBoundary boundary;
    HWND window = nullptr;
    FILE* log = nullptr;
    FILE* validationLog = nullptr;
    FILE* validationCalls = nullptr;
    FILE* repairChecks = nullptr;
    std::mutex validationMutex;
    std::atomic<bool> deliveryFailed{false};
    std::atomic<bool>* stop = nullptr;
    bool completed = false, success = false, stopped = false, stopIssued = false;
    unsigned stages = 0, rawStages = 0, invalidStages = 0, finished = 0;
    unsigned stopAt = 0, stopTotal = 0;
    ULONGLONG stopTick = 0, finishedTick = 0, joinedTick = 0;
    std::wstring lastFinished;
};
void Log(Observer& o, std::wstring_view value) {
    const auto text = app::ToUtf8(value);
    if (std::fwrite(text.data(), 1, text.size(), o.log) != text.size() ||
        std::fputc('\n', o.log) == EOF || std::fflush(o.log)) ExitProcess(93);
}
void Report(void* context, const app::BatchProgress& progress) noexcept {
    auto& o = *static_cast<Observer*>(context);
    try {
        auto copy = std::make_unique<app::BatchProgress>(progress);
        if (PostMessageW(o.window, ProgressMessage, 0, reinterpret_cast<LPARAM>(copy.get()))) copy.release();
        else o.deliveryFailed = true;
    } catch (...) { o.deliveryFailed = true; }
}
void Complete(Observer& o, app::BatchResult result) {
    auto copy = std::make_unique<app::BatchResult>(std::move(result));
    if (PostMessageW(o.window, FinishedMessage, 0, reinterpret_cast<LPARAM>(copy.get()))) copy.release();
    else o.deliveryFailed = true;
}
void Validation(void* context, std::wstring_view path, const app::NativeValidation& value) noexcept {
    auto& o = *static_cast<Observer*>(context);
    if (!o.validationLog) return;
    try {
        std::ostringstream line;
        line << "{\"path\":"; p51::quoted(line,app::ToUtf8(path));
        line << ",\"family\":" << static_cast<unsigned>(value.family)
             << ",\"admitted\":" << std::boolalpha << value.admitted << ",\"native\":";
        p51::report(line,value.evidence); line << "}\n";
        const auto text = line.str();
        std::lock_guard lock(o.validationMutex);
        if (std::fwrite(text.data(),1,text.size(),o.validationLog) != text.size()) o.deliveryFailed = true;
    } catch (...) { o.deliveryFailed = true; }
}
void ValidationCall(void* context, const app::ValidationCall& value) noexcept {
    auto& o = *static_cast<Observer*>(context);
    if (!o.validationCalls) return;
    try {
        std::ostringstream line;
        line << "{\"path\":"; p51::quoted(line,app::ToUtf8(value.path));
        line << ",\"phase\":"; p51::quoted(line,value.phase==app::ValidationCallPhase::primary?"PRIMARY":"REPAIR_OUTCOME");
        line << ",\"route\":"; p51::quoted(line,app::RouteInfo(value.route).name);
        line << ",\"verifier\":"; p51::quoted(line,app::VerifierName(value.verifier));
        line << ",\"status\":"; p51::quoted(line,value.status);
        line << ",\"backend\":"; p51::quoted(line,value.backend);
        line << ",\"native\":";
        if (value.native) p51::report(line,value.native->evidence);
        else line << "null";
        line << "}\n";
        const auto text=line.str();
        std::lock_guard lock(o.validationMutex);
        if (std::fwrite(text.data(),1,text.size(),o.validationCalls)!=text.size()) o.deliveryFailed=true;
    } catch (...) { o.deliveryFailed=true; }
}
void RepairCheck(void* context, const modernrepair::Verification& value) noexcept {
    auto& o = *static_cast<Observer*>(context);
    if (!o.repairChecks) return;
    try {
        std::ostringstream line;
        line << "{\"family\":"; p51::quoted(line,value.family);
        line << ",\"phase\":"; p51::quoted(line,value.phase==modernrepair::Phase::source?"SOURCE":"CANDIDATE");
        line << ",\"original\":"; p51::quoted(line,app::ToUtf8(value.original));
        line << ",\"checked\":"; p51::quoted(line,app::ToUtf8(value.checked));
        line << ",\"status\":"; p51::quoted(line,value.status);
        line << ",\"backend\":"; p51::quoted(line,value.backend);
        line << "}\n";
        const auto text=line.str();
        std::lock_guard lock(o.validationMutex);
        if (std::fwrite(text.data(),1,text.size(),o.repairChecks)!=text.size()) o.deliveryFailed=true;
    } catch (...) { o.deliveryFailed=true; }
}
LRESULT CALLBACK ObserveWindow(HWND window, UINT message, WPARAM wp, LPARAM lp) {
    if (message == WM_NCCREATE) SetWindowLongPtrW(window, GWLP_USERDATA,
        reinterpret_cast<LONG_PTR>(reinterpret_cast<CREATESTRUCTW*>(lp)->lpCreateParams));
    auto* o = reinterpret_cast<Observer*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (o && message == ProgressMessage) {
        std::unique_ptr<app::BatchProgress> notice(reinterpret_cast<app::BatchProgress*>(lp));
        if (notice->filename.starts_with(L"Stage: ")) {
            ++o->stages;
            if (notice->finishedFile || notice->diagnostic) ++o->invalidStages;
            if (notice->filename.starts_with(L"Stage: RAW ")) ++o->rawStages;
        }
        if (notice->finishedFile) { ++o->finished; o->lastFinished = notice->filename; }
        if (o->stop && !o->stopIssued && !notice->diagnostic && notice->current && notice->current < notice->total) {
            o->stopIssued = true; o->stopAt = notice->current; o->stopTotal = notice->total;
            o->boundary.BeforeStop();
            o->stopTick = GetTickCount64(); o->stop->store(true);
            o->boundary.AfterStop();
            Log(*o, jpegsnoop::forensic::Format(L"NATIVE_STOP_REQUEST current=%u total=%u", o->stopAt, o->stopTotal));
        }
        Log(*o, notice->filename);
        if (notice->finishedFile && !notice->activeStage.empty())
            Log(*o, L"NATIVE_REMAINING " + notice->filename + L" -> " + notice->activeStage);
        return 0;
    }
    if (o && message == FinishedMessage) {
        std::unique_ptr<app::BatchResult> result(reinterpret_cast<app::BatchResult*>(lp));
        o->completed = true; o->stopped = result->completion == app::BatchCompletion::stopped;
        o->success = result->Succeeded(); o->finishedTick = GetTickCount64();
        const auto& validation = result->validation;
        Log(*o, jpegsnoop::forensic::Format(
            L"NATIVE_CODEC_VALIDATION requests=%I64u admitted=%I64u complete=%I64u partial=%I64u unavailable=%I64u failed=%I64u fallbacks=%I64u input_bytes=%I64u maximum_native=%u",
            validation.requests, validation.admitted, validation.complete, validation.partial,
            validation.unavailable, validation.failed, validation.fallbacks, validation.inputBytesRead,
            validation.maximumNativeConcurrency));
        Log(*o, result->error);
        Log(*o, o->success ? L"NATIVE_BATCH_SUCCESS" : L"NATIVE_BATCH_FAILED");
        return 0;
    }
    return DefWindowProcW(window, message, wp, lp);
}
void Drain() {
    MSG message{};
    while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
        TranslateMessage(&message); DispatchMessageW(&message);
    }
}
int Probe(int argc, wchar_t** argv) {
    if (argc != 9) return 92;
    Observer state;
    if (_wfopen_s(&state.log, argv[8], L"wb") || !state.log) return 94;
    wchar_t validationPath[32768]{};
    if (GetEnvironmentVariableW(L"JPEGSNOOP_TEST_VALIDATION_EVIDENCE",validationPath,32768)) {
        if (_wfopen_s(&state.validationLog,validationPath,L"wb") || !state.validationLog) return 103;
    }
    wchar_t callsPath[32768]{};
    const auto callsLength=GetEnvironmentVariableW(L"JPEGSNOOP_TEST_VALIDATION_CALLS",callsPath,32768);
    if (callsLength) {
        if (callsLength>=32768 || _wfopen_s(&state.validationCalls,callsPath,L"wb") || !state.validationCalls) return 105;
    }
    wchar_t repairChecksPath[32768]{};
    const auto repairChecksLength=GetEnvironmentVariableW(L"JPEGSNOOP_TEST_REPAIR_CHECKS",repairChecksPath,32768);
    if (repairChecksLength) {
        if (repairChecksLength>=32768 || _wfopen_s(&state.repairChecks,repairChecksPath,L"wb") || !state.repairChecks) return 106;
    }
    app::Configuration configuration;
    configuration.bGuiMode = configuration.bInteractive = false;
    configuration.bEulaAccepted = true;
    const bool pixelsBefore = configuration.bDecodeScanImg;
    jpegsnoop::forensic::SignatureDatabase signatures;
    wchar_t tlsFixtures[32768]{};
    if (GetEnvironmentVariableW(L"JPEGSNOOP_TEST_TLS_FIXTURES",tlsFixtures,32768)) {
        // Exercise the actual public Document owner before calling preserved
        // fallback decoders. Extra/PNG factories must be constructed BEFORE
        // the Batch's JPEG cache, recreating the previously failing TLS order.
        // The fixture paths are supplied only by this ordinary-return gate.
        app::Document owner(configuration,signatures);
        const auto directory = app::FilePath(tlsFixtures);
        const bool extraCache = modernextra::VerifyImage((directory / L"extra.gif").wstring()) == "DECODE_OK";
        std::string detail;
        const bool pngCache = modernpng::VerifyDefaultImage((directory / L"png.png").wstring(),96,80,detail);
        Log(state,jpegsnoop::forensic::Format(L"NATIVE_PRESERVED_TLS png=%u extra=%u",
            pngCache ? 1u : 0u,extraCache ? 1u : 0u));
        if (!pngCache || !extraCache) return 104;
    }
    WNDCLASSW descriptor{};
    descriptor.lpfnWndProc = ObserveWindow; descriptor.hInstance = GetModuleHandleW(nullptr);
    descriptor.lpszClassName = L"JpegsnoopNativeApplicationBatchProbe";
    if (!RegisterClassW(&descriptor)) return 95;
    state.window = CreateWindowExW(0, descriptor.lpszClassName, L"", 0, 0, 0, 0, 0,
        HWND_MESSAGE, nullptr, descriptor.hInstance, &state);
    if (!state.window) return 96;
    std::atomic<bool> stop{false};
    app::BatchRequest request;
    request.inputDirectory = argv[1]; request.logDirectory = argv[2]; request.extractDirectory = argv[3];
    request.formats = argv[4]; request.recurse = true;
    const auto selected = static_cast<unsigned>(_wtoi(argv[5]));
    request.workers = selected ? selected : configuration.nBatchWorkers;
    request.minExportBytes = modernexport::ToBytes(configuration.nBatchMinExportValue, configuration.nBatchMinExportUnit);
    request.maxExportBytes = modernexport::ToBytes(configuration.nBatchMaxExportValue, configuration.nBatchMaxExportUnit);
    request.autoRepair = _wtoi(argv[6]) != 0; request.repairExisting = _wtoi(argv[7]) != 0;
    wchar_t videoMaximum[32]{};
    if (GetEnvironmentVariableW(L"JPEGSNOOP_TEST_VIDEO_MAX", videoMaximum, 32))
        request.videoMaxBytes = _wcstoui64(videoMaximum, nullptr, 10);
    Log(state, jpegsnoop::forensic::Format(
        L"NATIVE_DEFAULTS min=%I64u max=%I64u configured_workers=%u requested_workers=%u",
        request.minExportBytes, request.maxExportBytes, configuration.nBatchWorkers, request.workers));
    wchar_t stopValue[8]{};
    const bool stopping = GetEnvironmentVariableW(L"JPEGSNOOP_TEST_ACTIVE_STOP", stopValue, 8) == 1 && stopValue[0] == L'1';
    const auto run = [&] {
        try { Complete(state, app::RunBatch(request, configuration, signatures, &stop, {&state, Report, Validation, state.validationCalls ? ValidationCall : nullptr,
            {&state, state.repairChecks ? RepairCheck : nullptr}})); }
        catch (const std::exception& error) {
            app::BatchResult failed; failed.completion = app::BatchCompletion::failed;
            failed.error = app::Wide(error.what()); Complete(state, std::move(failed));
        }
    };
    if (stopping) {
        state.stop = &stop;
        state.boundary.Prepare(argv[2]);
        std::thread supervisor(run);
        HANDLE handle = supervisor.native_handle();
        state.boundary.supervisor = handle;
        for (;;) {
            Drain();
            const auto wait = MsgWaitForMultipleObjectsEx(1, &handle, 50, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
            if (wait == WAIT_OBJECT_0) break;
            if (wait == WAIT_FAILED) ExitProcess(102);
        }
        supervisor.join(); state.joinedTick = GetTickCount64();
        state.boundary.Joined(state.log);
        Log(state, L"NATIVE_SUPERVISOR_JOINED");
    } else run();
    Drain();
    // A preceding successful mixed-codec job deliberately leaves all real
    // codec caches alive on this thread. Exercise other terminal outcomes
    // before ordinary CRT return, including callers that release their own
    // apartment reference before the codec TLS destructors are invoked.
    wchar_t terminalMode[16]{};
    bool terminalOkay = true;
    if (GetEnvironmentVariableW(L"JPEGSNOOP_TEST_SHUTDOWN_OUTCOME", terminalMode, 16)) {
        terminalOkay = state.success;
        const std::wstring_view mode(terminalMode);
        if (mode == L"cancel") {
            std::atomic<bool> alreadyStopped{true};
            const auto terminal = app::RunBatch(request, configuration, signatures, &alreadyStopped);
            terminalOkay = terminalOkay && terminal.completion == app::BatchCompletion::stopped &&
                terminal.completedFiles == 0;
        } else if (mode == L"failure") {
            // The existing status file is a real file, so it cannot also be
            // the requested output directory. No synthetic failed result.
            auto failedRequest = request;
            failedRequest.extractDirectory = argv[8];
            const auto terminal = app::RunBatch(failedRequest, configuration, signatures);
            terminalOkay = terminalOkay && terminal.completion == app::BatchCompletion::failed;
        } else if (mode != L"success") terminalOkay = false;
        Log(state, L"NATIVE_SHUTDOWN_OUTCOME " + std::wstring(mode) +
            (terminalOkay ? L" PASS" : L" FAIL"));
    }
    Log(state, jpegsnoop::forensic::Format(
        L"NATIVE_OWNER_MODE app_before=%u app_after=%u explicit_worker_owners=1",
        pixelsBefore ? 1u : 0u, configuration.bDecodeScanImg ? 1u : 0u));
    Log(state, jpegsnoop::forensic::Format(L"NATIVE_NOTICES stages=%u raw_progress=%u invalid_stage=%u finished=%u",
        state.stages, state.rawStages, state.invalidStages, state.finished));
    Log(state, L"NATIVE_LAST_FINISHED " + state.lastFinished);
    DestroyWindow(state.window);
    if (stopping) {
        Log(state, jpegsnoop::forensic::Format(
            L"NATIVE_STOP_OUTCOME issued=%u stopped=%u completed=%u success=%u current=%u total=%u",
            state.stopIssued ? 1u : 0u, state.stopped ? 1u : 0u, state.completed ? 1u : 0u,
            state.success ? 1u : 0u, state.stopAt, state.stopTotal));
        if (state.stopTick && state.finishedTick >= state.stopTick && state.joinedTick >= state.stopTick)
            Log(state, jpegsnoop::forensic::Format(L"NATIVE_STOP_TIMING request_to_finished_ms=%I64u request_to_join_ms=%I64u",
                state.finishedTick - state.stopTick, state.joinedTick - state.stopTick));
    }
    if (state.validationLog && std::fclose(state.validationLog)) state.deliveryFailed = true;
    if (state.validationCalls && std::fclose(state.validationCalls)) state.deliveryFailed = true;
    if (state.repairChecks && std::fclose(state.repairChecks)) state.deliveryFailed = true;
    const bool closed = std::fclose(state.log) == 0;
    const bool outcome = stopping ? state.stopIssued && state.stopped && !state.success : state.success;
    return state.completed && outcome && terminalOkay && !state.invalidStages && !state.deliveryFailed && closed &&
           configuration.bDecodeScanImg == pixelsBefore ? 0 : 97;
}
}
int wmain(int argc, wchar_t** argv) {
    wchar_t apartment[8]{};
    GetEnvironmentVariableW(L"JPEGSNOOP_TEST_CALLER_APARTMENT", apartment, 8);
    const bool noCallerApartment = std::wstring_view(apartment) == L"none";
    const HRESULT initialized = noCallerApartment ? E_FAIL : CoInitializeEx(nullptr,
        std::wstring_view(apartment) == L"mta" ? COINIT_MULTITHREADED : COINIT_APARTMENTTHREADED);
    int result = 1;
    try { result = Probe(argc, argv); }
    catch (const std::exception& error) { std::fprintf(stderr, "%s\n", error.what()); }
    if (SUCCEEDED(initialized)) CoUninitialize();
    if (result == 0 && !batch_test::FinishMemoryObservation()) return 104;
    return result;
}
