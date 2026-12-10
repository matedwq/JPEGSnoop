// Test-only replacement for InitInstance in a generated build tree. All
// processing, codecs, MFC file access and worker code remain production code.
#include "DbSigs.h"
#include <cstdio>
int RunNativeBatchHarness(int argc, wchar_t** argv);

static int DumpSignatureDb(const wchar_t* path)
{
    CDbSigs db;
    FILE* file = nullptr;
    if (_wfopen_s(&file,path,L"wb") || !file) return 130;
    const unsigned count=db.GetNumSigsInternal();
    bool ok=fwrite(&count,sizeof(count),1,file)==1;
    for(unsigned i=0;i<count && ok;++i) {
        CompSig row{};
        if(!db.GetDBEntry(i,&row)) {ok=false;break;}
        const unsigned editor=static_cast<unsigned>(row.eEditor);
        ok=fwrite(&editor,sizeof(editor),1,file)==1;
        const CString* fields[]={&row.strXMake,&row.strXModel,&row.strUmQual,&row.strCSig,
            &row.strCSigRot,&row.strXSubsamp,&row.strMSwTrim,&row.strMSwDisp};
        for(auto* field:fields) {
            const unsigned size=static_cast<unsigned>(field->GetLength());
            ok=ok && fwrite(&size,sizeof(size),1,file)==1 &&
                fwrite(field->GetString(),sizeof(TCHAR),size,file)==size;
        }
        // Check exact signature lookup including both orientations.
        const bool normal=db.SearchSignatureExactInternal(row.strXMake,row.strXModel,row.strCSig);
        const bool rotated=db.SearchSignatureExactInternal(row.strXMake,row.strXModel,row.strCSigRot);
        const unsigned found=(normal?1:0)|(rotated?2:0);
        ok=ok && fwrite(&found,sizeof(found),1,file)==1 && found==3;
    }
    if(fclose(file)!=0) ok=false;
    return ok?0:131;
}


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
    int result = argv ? (argc==3 && wcscmp(argv[1],L"--signature-db")==0 ?
        DumpSignatureDb(argv[2]) : RunNativeBatchHarness(argc, argv)) : 91;
    if (argv) ::LocalFree(argv);
    // The normal destructor persists preferences. A test process must not
    // read or write the runner's/user's application registry settings.
    ::ExitProcess(static_cast<UINT>(result));
    return FALSE;
}
