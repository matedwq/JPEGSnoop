// Test-only replacement for InitInstance in a generated build tree. All
// processing, codecs, MFC file access and worker code remain production code.
#include "DecodeDicom.h"
#include "DbSigs.h"
#include <cstdio>
#ifndef JPEGSNOOP_DICOM_CONST_TEST
extern tsDicomTag asDicomTags[];
extern tsDicomTagSpec asTagSpecial[];
#endif
static bool WriteDicomNumber(FILE* f, unsigned n) { return fwrite(&n,sizeof(n),1,f)==1; }
static bool WriteDicomString(FILE* f, const CString& text) {
    const unsigned n=static_cast<unsigned>(text.GetLength());
    return WriteDicomNumber(f,n) && fwrite(text.GetString(),sizeof(TCHAR),n,f)==n;
}
static int DumpDicomTables(const wchar_t* path, bool missing)
{
    CDecodeDicom decoder(nullptr,nullptr);
    if (missing) {
#ifdef JPEGSNOOP_DICOM_CONST_TEST
        for (unsigned group: {0u,0xffffu,0x10000u}) {
            unsigned idx=0xdeadbeef;
            if(decoder.FindTag(group,0x10000u,idx) || idx!=0xdeadbeef) return 142;
        }
        unsigned absent = 0xdeadbeef;
        if(decoder.FindTag(0xffffu,0xffffu,absent) || absent!=0xdeadbeef) return 145;
        CString description(_T("unchanged"));
        if(decoder.LookupEnum(2,0x10,_T("unknown.uid"),description) ||
            description!=_T("unchanged")) return 143;
        return 0;
#else
        return 144;
#endif
    }
    FILE* f=nullptr;
    if(_wfopen_s(&f,path,L"wb") || !f) return 140;
    bool ok=WriteDicomNumber(f,3730);
    for(unsigned i=0;i<3730 && ok;++i) {
        const auto& tag=asDicomTags[i];
        unsigned idx=0xffffffff;
        bool found=decoder.FindTag(tag.nTagGroup,tag.nTagElement,idx);
        ok=found && idx<=i && WriteDicomNumber(f,tag.nTagGroup) &&
            WriteDicomNumber(f,tag.nTagElement) && WriteDicomNumber(f,tag.eTagType) &&
            WriteDicomString(f,tag.strTagName) && WriteDicomNumber(f,idx);
    }
    ok=ok && WriteDicomNumber(f,38);
    for(unsigned i=0;i<38 && ok;++i) {
        const auto& tag=asTagSpecial[i];
        CString desc;
        bool found=decoder.LookupEnum(tag.nTagGroup,tag.nTagElement,tag.strVal,desc);
        ok=found && WriteDicomNumber(f,tag.nTagGroup) && WriteDicomNumber(f,tag.nTagElement) &&
            WriteDicomString(f,tag.strVal) && WriteDicomString(f,tag.strDefinition) &&
            WriteDicomString(f,desc);
    }
    if(fclose(f)!=0)ok=false;
    return ok?0:141;
}

static int TimeDicomLookup(const wchar_t* path)
{
    CDecodeDicom decoder(nullptr,nullptr);
    constexpr unsigned sweeps=100;
    LARGE_INTEGER frequency{},begin{},end{};
    if(!QueryPerformanceFrequency(&frequency))return 146;
    unsigned long long checksum=0;
    QueryPerformanceCounter(&begin);
    for(unsigned repeat=0;repeat<sweeps;++repeat) {
        for(unsigned i=0;i<3730;++i) {
            const auto& tag=asDicomTags[i];
            unsigned idx=0xffffffff;
            if(!decoder.FindTag(tag.nTagGroup,tag.nTagElement,idx) || idx!=i)return 147;
            checksum+=idx;
        }
    }
    QueryPerformanceCounter(&end);
    FILE* f=nullptr;
    if(_wfopen_s(&f,path,L"wb") || !f)return 148;
    const bool ok=fprintf(f,"%.12f %llu\n",double(end.QuadPart-begin.QuadPart)/double(frequency.QuadPart),checksum)>0;
    return fclose(f)==0 && ok?0:149;
}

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


// Test-only entry: exercise the actual legacy JFIF decoder with full AC.
#include "ImgDecode.h"
#include "JfifDecode.h"
#include "WindowBuf.h"
#include "DocLog.h"
#include <memory>
static int DumpLegacyYcc(const wchar_t* input,const wchar_t* output)
{
    auto* config=theApp.m_pAppConfig;
    config->bDecodeScanImg=true;
    config->bDecodeScanImgAc=true;
    config->bHistoEn=false;
    config->bDumpHistoY=false;
    config->bStatClipEn=false;
    config->nPosStart=0;
    CDocLog log;
    log.SetQuickMode(true);
    struct Scope {
        CDocLog* previousLog;
        CSnoopConfig* previousConfig;
        Scope(CDocLog* l,CSnoopConfig* c):previousLog(glb_pDocLog),previousConfig(glb_workerConfig)
        {glb_pDocLog=l;glb_workerConfig=c;}
        ~Scope(){glb_pDocLog=previousLog;glb_workerConfig=previousConfig;}
    } scope(&log,config);
    std::unique_ptr<CwindowBuf> buf(new CwindowBuf);
    std::unique_ptr<CimgDecode> img(new CimgDecode(&log,buf.get()));
    std::unique_ptr<CjfifDecode> jfif(new CjfifDecode(&log,buf.get(),img.get()));
    CFile file;
    if(!file.Open(input,CFile::modeRead|CFile::shareDenyWrite))return 160;
    buf->BufFileSet(&file);buf->BufLoadWindow(0);
    jfif->ProcessFile(&file);
    buf->BufFileUnset();file.Close();
    if(!jfif->GetDecodeStatus() || !img->IsPreviewReady())return 161;
    unsigned w=0,h=0;img->GetImageSize(w,h);
    if(!w || !h || w>256 || h>256)return 162;
    short *y=nullptr,*cb=nullptr,*cr=nullptr;img->GetPixMapPtrs(y,cb,cr);
    if(!y||!cb||!cr)return 163;
    FILE* f=nullptr;
    if(_wfopen_s(&f,output,L"wb") || !f)return 164;
    const unsigned n=w*h;
    const bool ok=fwrite(&w,sizeof(w),1,f)==1 && fwrite(&h,sizeof(h),1,f)==1 &&
        fwrite(y,sizeof(short),n,f)==n && fwrite(cb,sizeof(short),n,f)==n &&
        fwrite(cr,sizeof(short),n,f)==n;
    return fclose(f)==0 && ok?0:165;
}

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
    int result = argv ? (argc==3 && wcscmp(argv[1],L"--dicom-tables")==0 ?
        DumpDicomTables(argv[2],false) : argc==3 && wcscmp(argv[1],L"--dicom-missing")==0 ?
        DumpDicomTables(argv[2],true) : argc==3 && wcscmp(argv[1],L"--dicom-time")==0 ?
        TimeDicomLookup(argv[2]) : argc==3 && wcscmp(argv[1],L"--signature-db")==0 ?
        DumpSignatureDb(argv[2]) : argc==4 && wcscmp(argv[1],L"--legacy-ycc")==0 ?
        DumpLegacyYcc(argv[2],argv[3]) : RunNativeBatchHarness(argc, argv)) : 91;
    if (argv) ::LocalFree(argv);
    // The normal destructor persists preferences. A test process must not
    // read or write the runner's/user's application registry settings.
    ::ExitProcess(static_cast<UINT>(result));
    return FALSE;
}
