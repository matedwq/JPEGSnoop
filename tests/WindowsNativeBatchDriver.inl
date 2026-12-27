// Appended to the real JPEGsnoopDoc.cpp translation unit in the generated
// harness project. This calls its actual anonymous-namespace worker.
#include "WindowsNativeBatchStop.h"
#include "WindowsNativeBatchMemory.h"
namespace {
struct NativeBatchNotices {
    batch_test::StopBoundary boundary;
    FILE* log = nullptr;
    bool completed = false;
    bool success = false;
    unsigned stageNotices = 0, rawProgressNotices = 0, invalidStageNotices = 0, finishedNotices = 0;
    CString lastFinished;
    std::atomic<bool>* stopFlag = nullptr;
    bool stopIssued = false, wasStopped = false;
    unsigned stopAt = 0, stopTotal = 0;
    ULONGLONG stopTick = 0, finishedTick = 0, joinedTick = 0;
};

void NativeBatchLog(FILE* log, const CString& value)
{
    const std::string bytes = ToUtf8(value);
    if (std::fwrite(bytes.data(), 1, bytes.size(), log) != bytes.size() ||
        std::fwrite("\n", 1, 1, log) != 1 || std::fflush(log) != 0)
        ::ExitProcess(93);
}

LRESULT CALLBACK NativeBatchWindow(HWND window, UINT message, WPARAM wp, LPARAM lp)
{
    if (message == WM_NCCREATE) {
        ::SetWindowLongPtr(window, GWLP_USERDATA,
            reinterpret_cast<LONG_PTR>(reinterpret_cast<CREATESTRUCT*>(lp)->lpCreateParams));
    }
    NativeBatchNotices* state = reinterpret_cast<NativeBatchNotices*>(
        ::GetWindowLongPtr(window, GWLP_USERDATA));
    if (state && message == WM_JPEGSNOOP_BATCH_PROGRESS) {
        std::unique_ptr<CBatchProgressNotice> notice(reinterpret_cast<CBatchProgressNotice*>(lp));
        // Inspect actual messages delivered through the Win32 window queue.
        // These checks use the common old/new notice type, so the same test
        // driver continues compiling against frozen production references.
        if (notice->filename.Left(7) == _T("Stage: ")) {
            ++state->stageNotices;
            if (notice->finishedFile || notice->diagnostic) ++state->invalidStageNotices;
            if (notice->filename.Left(11) == _T("Stage: RAW ")) ++state->rawProgressNotices;
        }
        if (notice->finishedFile) {
            ++state->finishedNotices;
            state->lastFinished = notice->filename;
        }
        // Opt-in active Stop probe: a real delivered progress notice must
        // show work completed and work remaining before requesting Stop.
        if (state->stopFlag && !state->stopIssued && !notice->diagnostic &&
            notice->current > 0 && notice->current < notice->total) {
            state->stopIssued = true;
            state->stopAt = notice->current;
            state->stopTotal = notice->total;
            state->boundary.BeforeStop();
            state->stopTick = ::GetTickCount64();
            state->stopFlag->store(true);
            state->boundary.AfterStop();
            CString marker;
            marker.Format(_T("NATIVE_STOP_REQUEST current=%u total=%u"), state->stopAt, state->stopTotal);
            NativeBatchLog(state->log, marker);
        }
        NativeBatchLog(state->log, notice->filename);
#ifdef JPEGSNOOP_BATCH_ACTIVE_STAGE_NOTICE
        if (notice->finishedFile && !notice->activeStage.IsEmpty())
            NativeBatchLog(state->log, _T("NATIVE_REMAINING ") + notice->filename +
                _T(" -> ") + notice->activeStage);
#endif
        return 0;
    }
    if (state && message == WM_JPEGSNOOP_BATCH_FINISHED) {
        std::unique_ptr<CBatchFinishedNotice> notice(reinterpret_cast<CBatchFinishedNotice*>(lp));
        state->completed = true;
        state->wasStopped = notice->stopped;
        if (state->stopFlag) state->finishedTick = ::GetTickCount64();
        state->success = notice->success && !notice->stopped;
        NativeBatchLog(state->log, notice->error);
        NativeBatchLog(state->log, state->success ? _T("NATIVE_BATCH_SUCCESS") : _T("NATIVE_BATCH_FAILED"));
        return 0;
    }
    return ::DefWindowProc(window, message, wp, lp);
}
}

#ifdef JPEGSNOOP_VIDEO_SUPPORT
#include "VideoDialogsNative.inl"
#endif

int RunNativeBatchHarness(int argc, wchar_t** argv)
{
#ifdef JPEGSNOOP_VIDEO_SUPPORT
    if(argc==3 && std::wcscmp(argv[1],L"--video-ui")==0)return VideoDialogSmoke(argv[2]);
#endif
    // INPUT LOGDIR EXTRACTDIR FORMATS WORKERS AUTOREPAIR REPAIREXISTING LOGFILE
    if (argc != 9) return 92;
    NativeBatchNotices state;
    if (_wfopen_s(&state.log, argv[8], L"wb") != 0 || !state.log) return 94;
    // Exercise the real production scope and its restoration, independently
    // of image results. The same driver also builds against frozen b6.
    const bool appPixelBefore = theApp.m_pAppConfig->bDecodeScanImg;
    CSnoopConfig* configBefore = glb_workerConfig;
    CDocLog* logBefore = glb_pDocLog;
    bool batchPixels = false;
    {
        DecoderThreadScope scope;
        batchPixels = scope.config.bDecodeScanImg;
        if (glb_workerConfig != &scope.config || glb_pDocLog != &scope.log)
            ::ExitProcess(98);
    }
    if (glb_workerConfig != configBefore || glb_pDocLog != logBefore ||
        theApp.m_pAppConfig->bDecodeScanImg != appPixelBefore)
        ::ExitProcess(99);
    CString pixelMode;
    pixelMode.Format(_T("NATIVE_PIXEL_MODE batch=%u app_before=%u app_after=%u tls_restored=1"),
        batchPixels ? 1u : 0u, appPixelBefore ? 1u : 0u,
        theApp.m_pAppConfig->bDecodeScanImg ? 1u : 0u);
    NativeBatchLog(state.log, pixelMode);
    WNDCLASS descriptor = {};
    descriptor.lpfnWndProc = NativeBatchWindow;
    descriptor.hInstance = AfxGetInstanceHandle();
    descriptor.lpszClassName = _T("JPEGsnoopNativeBatchRegression");
    if (!::RegisterClass(&descriptor)) { std::fclose(state.log); return 95; }
    HWND window = ::CreateWindowEx(0, descriptor.lpszClassName, _T(""), 0,
        0, 0, 0, 0, HWND_MESSAGE, NULL, descriptor.hInstance, &state);
    if (!window) { std::fclose(state.log); return 96; }
    std::atomic<bool> stopped(false);
    std::unique_ptr<BatchWorkerContext> job(new BatchWorkerContext);
    job->notifyWindow = window;
    job->stopRequested = &stopped;
    job->inputDirectory = argv[1];
    job->logDirectory = argv[2];
    job->extractDirectory = argv[3];
    job->formats = argv[4];
    job->recurse = true;
    const unsigned selectedWorkers = static_cast<unsigned>(_wtoi(argv[5]));
    job->workers = selectedWorkers ? selectedWorkers : theApp.m_pAppConfig->nBatchWorkers;
    job->minExportBytes = modernexport::ToBytes(theApp.m_pAppConfig->nBatchMinExportValue,
        theApp.m_pAppConfig->nBatchMinExportUnit);
    job->maxExportBytes = modernexport::ToBytes(theApp.m_pAppConfig->nBatchMaxExportValue,
        theApp.m_pAppConfig->nBatchMaxExportUnit);
#ifdef JPEGSNOOP_VIDEO_SUPPORT
    wchar_t testLimit[32]={};
    if(::GetEnvironmentVariableW(L"JPEGSNOOP_TEST_VIDEO_MAX",testLimit,32))
        job->videoMaxBytes=_wcstoui64(testLimit,nullptr,10);
#endif
    job->autoRepair = _wtoi(argv[6]) != 0;
    job->repairExisting = _wtoi(argv[7]) != 0;
    CString defaults;
    defaults.Format(_T("NATIVE_DEFAULTS min=%I64u max=%I64u configured_workers=%u requested_workers=%u"),
        static_cast<unsigned __int64>(job->minExportBytes),
        static_cast<unsigned __int64>(job->maxExportBytes),
        theApp.m_pAppConfig->nBatchWorkers, job->workers);
    NativeBatchLog(state.log, defaults);
    // Exactly the production supervisor and production MFC child threads.
    // Messages are drained afterwards; this deliberately small corpus cannot
    // fill the Windows queue. No GUI controls or fake filesystem APIs exist.
    wchar_t activeStop[8] = {};
    const bool stopProbe = ::GetEnvironmentVariableW(L"JPEGSNOOP_TEST_ACTIVE_STOP", activeStop, 8) == 1 &&
        activeStop[0] == L'1';
    MSG message;
    if (stopProbe) {
        // Same MFC supervisor entry point as the product, with a live Win32
        // message pump instead of the ordinary harness's post-run drain.
        state.stopFlag = &stopped;
        state.boundary.Prepare(argv[2]);
        BatchWorkerContext* context = job.release();
        CWinThread* supervisor = AfxBeginThread(RunBatchWorker, context,
            THREAD_PRIORITY_NORMAL, 0, CREATE_SUSPENDED);
        if (!supervisor) { delete context; ::DestroyWindow(window); std::fclose(state.log); return 100; }
        supervisor->m_bAutoDelete = FALSE;
        HANDLE workerHandle = supervisor->m_hThread;
        state.boundary.supervisor = workerHandle;
        if (supervisor->ResumeThread() == static_cast<DWORD>(-1)) ::ExitProcess(101);
        for (;;) {
            while (::PeekMessage(&message, NULL, 0, 0, PM_REMOVE)) {
                ::TranslateMessage(&message);
                ::DispatchMessage(&message);
            }
            DWORD wait = ::MsgWaitForMultipleObjectsEx(1, &workerHandle, 50, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
            if (wait == WAIT_OBJECT_0) break;
            if (wait == WAIT_FAILED) ::ExitProcess(102);
        }
        state.joinedTick = ::GetTickCount64();
        state.boundary.Joined(state.log);
        delete supervisor;
        NativeBatchLog(state.log, _T("NATIVE_SUPERVISOR_JOINED"));
    } else {
        RunBatchWorker(job.release());
    }
    while (::PeekMessage(&message, NULL, 0, 0, PM_REMOVE)) {
        ::TranslateMessage(&message);
        ::DispatchMessage(&message);
    }
    CString delivered;
    delivered.Format(_T("NATIVE_NOTICES stages=%u raw_progress=%u invalid_stage=%u finished=%u"),
        state.stageNotices, state.rawProgressNotices, state.invalidStageNotices, state.finishedNotices);
    NativeBatchLog(state.log, delivered);
    NativeBatchLog(state.log, _T("NATIVE_LAST_FINISHED ") + state.lastFinished);
    ::DestroyWindow(window);
    if (stopProbe) {
        CString outcome;
        outcome.Format(_T("NATIVE_STOP_OUTCOME issued=%u stopped=%u completed=%u success=%u current=%u total=%u"),
            state.stopIssued ? 1u : 0u, state.wasStopped ? 1u : 0u,
            state.completed ? 1u : 0u, state.success ? 1u : 0u, state.stopAt, state.stopTotal);
        NativeBatchLog(state.log, outcome);
        if (state.stopTick && state.finishedTick >= state.stopTick && state.joinedTick >= state.stopTick) {
            CString latency;
            latency.Format(_T("NATIVE_STOP_TIMING request_to_finished_ms=%I64u request_to_join_ms=%I64u"),
                static_cast<unsigned __int64>(state.finishedTick - state.stopTick),
                static_cast<unsigned __int64>(state.joinedTick - state.stopTick));
            NativeBatchLog(state.log, latency);
        }
    }
    const bool flushed = std::fflush(state.log) == 0;
    const bool closed = std::fclose(state.log) == 0;
    const bool expectedOutcome = stopProbe ? state.stopIssued && state.wasStopped && !state.success : state.success;
    if (!(state.completed && expectedOutcome && !state.invalidStageNotices && flushed && closed)) return 97;
    return batch_test::FinishMemoryObservation() ? 0 : 104;
}
