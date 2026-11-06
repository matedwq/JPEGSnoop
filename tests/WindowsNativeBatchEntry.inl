// Test-only replacement for InitInstance in a generated build tree. All
// processing, codecs, MFC file access and worker code remain production code.
int RunNativeBatchHarness(int argc, wchar_t** argv);

BOOL CJPEGsnoopApp::InitInstance()
{
    InitCommonControls();
    CWinApp::InitInstance();
    if (!AfxOleInit()) ::ExitProcess(90);
    m_pAppConfig->UseDefaults();
    m_pAppConfig->bGuiMode = false;
    m_pAppConfig->bInteractive = false;
    m_pAppConfig->bEulaAccepted = true;
    int argc = 0;
    wchar_t** argv = ::CommandLineToArgvW(::GetCommandLineW(), &argc);
    int result = argv ? RunNativeBatchHarness(argc, argv) : 91;
    if (argv) ::LocalFree(argv);
    // The normal destructor persists preferences. A test process must not
    // read or write the runner's/user's application registry settings.
    ::ExitProcess(static_cast<UINT>(result));
    return FALSE;
}
