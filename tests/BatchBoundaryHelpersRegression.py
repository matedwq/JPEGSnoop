"""Compile and execute production Batch journal/exception helper bodies.

Portable CString, MFC exception and Win32 enumeration shims check helper syntax
and behavior; the Windows/MFC build remains necessary for native integration.
"""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
source=(root/'source/JPEGsnoopDoc.cpp').read_bytes().decode('cp1252').replace('\r\n','\n')
start=source.index('void MarkBatchFileError(')
end=source.index('void RecordBatchPerformance(',start)
helpers=source[start:end]

code=r'''
#include "SafeExport.h"
#include "VideoRecovery.h"
#include <cassert>
#include <codecvt>
#include <cstring>
#include <fstream>
#include <iterator>
#include <locale>
#include <stdexcept>
#include <thread>
#define _T(x) L##x
using LPCTSTR = const wchar_t*;
using TCHAR = wchar_t;
struct CString {
    std::wstring value;
    CString()=default;
    CString(const wchar_t* s):value(s){}
    CString(const char* s) { while(*s) value+=wchar_t(static_cast<unsigned char>(*s++)); }
    CString(std::wstring s):value(std::move(s)){}
    operator const wchar_t*()const{return value.c_str();}
    int GetLength()const{return static_cast<int>(value.size());}
    bool IsEmpty()const{return value.empty();}
    CString& operator+=(const CString& rhs){value+=rhs.value;return *this;}
};
CString operator+(const CString& a,const CString& b){return CString(a.value+b.value);}
bool throwUtf8=false;
std::string ToUtf8(const CString& s){if(throwUtf8)throw std::runtime_error("journal encoding fault");return std::wstring_convert<std::codecvt_utf8<wchar_t>>().to_bytes(s.value);}
struct CException {
    static unsigned deleted;
    bool message;
    explicit CException(bool has=true):message(has){}
    bool GetErrorMessage(wchar_t* out,unsigned count){if(message){assert(count>=4);std::wcscpy(out,L"mfc");}return message;}
    void Delete(){++deleted;delete this;}
};
unsigned CException::deleted=0;
struct BatchPerformance { std::string status="OK";CString errorDetail; };
struct BatchPool {
    struct Job { CString extractDirectory;void* notifyWindow=nullptr;bool repairExisting=false; } job;
    std::vector<std::string> extraFormats;
    safeexport::ExactContentIndex jpeg2000Index;
    std::atomic<unsigned> finished{0},failures{0};
    unsigned total=0;
    std::mutex auditMutex,videoMutex;
    FILE* videoManifest=nullptr;
    bool videoManifestFailed=false;
    FILE* jpeg2000Journal=nullptr;
    FILE* issueJournal=nullptr;
    bool jpeg2000JournalFailed=false,issueJournalFailed=false;
    ~BatchPool(){if(videoManifest)std::fclose(videoManifest);if(jpeg2000Journal)std::fclose(jpeg2000Journal);if(issueJournal)std::fclose(issueJournal);}
};
void BuildBatchDirectoryPath(const CString&){}
void PostBatchProgress(void*,unsigned,unsigned,const CString&,bool,bool){}
const unsigned FILE_ATTRIBUTE_DIRECTORY=0x10;
struct WIN32_FIND_DATAW {unsigned dwFileAttributes=0;wchar_t cFileName[260]={};};
struct FindState { std::vector<std::pair<std::wstring,unsigned>> entries;std::size_t at=0; };
using HANDLE=FindState*;
const HANDLE INVALID_HANDLE_VALUE=nullptr;
void Fill(FindState* state,WIN32_FIND_DATAW* out){out->dwFileAttributes=state->entries[state->at].second;std::wcscpy(out->cFileName,state->entries[state->at].first.c_str());}
unsigned enumerationCalls=0;
HANDLE FindFirstFileW(const wchar_t* mask,WIN32_FIND_DATAW* out){
    ++enumerationCalls;
    if(std::wstring(mask).find(L"JP2")!=std::wstring::npos){
        auto* state=new FindState{{{L"old.jp2",0},{L"ignore-dir.jp2",FILE_ATTRIBUTE_DIRECTORY},{L"unreadable.jp2",0}},0};
        Fill(state,out);return state;
    }
    return INVALID_HANDLE_VALUE;
}
bool FindNextFileW(HANDLE state,WIN32_FIND_DATAW* out){if(++state->at==state->entries.size())return false;Fill(state,out);return true;}
bool FindClose(HANDLE state){delete state;return true;}
''' + helpers + r'''
std::string contents(const std::string& p){std::ifstream file(p,std::ios::binary);return std::string(std::istreambuf_iterator<char>(file),{});}
void write(const std::string& path,const std::string& bytes){std::ofstream out(path,std::ios::binary);out.write(bytes.data(),bytes.size());assert(out);}
int main(){
    assert(TsvField(_T("a\tb\rc\nd\\e"))=="a\\tb\\rc\\nd\\\\e");
    assert(TsvField(_T("Русский"))==u8"Русский");
    {
        BatchPool video;video.job.extractDirectory=_T("video");
        modernvideo::Recovered part;part.path=L"saved\\movie.mp4";
        part.inspection.format="MP4";part.inspection.codecs=modernvideo::AVC;
        part.inspection.sourceOffset=4294967301ULL;part.inspection.bytes=21474836481ULL;
        part.group=1;part.part=1;part.parts=2;part.partOffset=0;part.bytes=21474834433ULL;
        assert(RecordVideoPart(video,_T("source"),part));
    }
    const auto videoRows=contents("video\\VIDEO\\video_parts.tsv");
    assert(videoRows.find("4294967301\t21474836481\tMP4\tH264")!=std::string::npos);
    assert(videoRows.find("21474834433\tsaved\\\\movie.mp4\tSAVED")!=std::string::npos);
    std::string error;
    assert(TryRecoveryCall([]{return true;},error)&&error.empty());
    assert(!TryRecoveryCall([]{return false;},error)&&error.empty());
    assert(!TryRecoveryCall([]()->bool{throw new CException;},error)&&error=="mfc"&&CException::deleted==1);
    assert(!TryRecoveryCall([]()->bool{throw new CException(false);},error)&&error=="MFC recovery error"&&CException::deleted==2);
    assert(!TryRecoveryCall([]()->bool{throw std::runtime_error("std");},error)&&error=="std");
    assert(!TryRecoveryCall([]()->bool{throw 4;},error)&&error=="Unexpected recovery error");
    std::wstring wide;
    assert(!TryRecoveryCall([]()->bool{throw std::runtime_error("wide");},wide)&&wide==L"wide");
    {
        BatchPool pool;pool.job.extractDirectory=_T("journal");BatchPerformance perf;
        ContinueRecoveryStage(pool,perf,_T("stage"),[]{throw std::runtime_error("bad");});
        assert(pool.failures.load()==1 && perf.status=="ERROR" && perf.errorDetail.value==L"stage: bad");
        bool continued=false;ContinueRecoveryStage(pool,perf,_T("later"),[&]{continued=true;});assert(continued);
        std::vector<std::thread> threads;
        for(unsigned i=0;i<10;++i)threads.emplace_back([&]{RecordBatchIssue(pool,_T("source\tname"),_T("TEST"),_T("detail\nline"));});
        for(auto& t:threads)t.join();
        assert(!pool.issueJournalFailed && pool.failures.load()==1);
    }
    const auto rows=contents("journal\\recovery_issues.tsv");
    const std::string row="source\\tname\tTEST\tdetail\\nline\r\n";
    assert(rows=="source_file\tstatus\tdetail\r\n"+row+row+row+row+row+row+row+row+row+row);
    {
        BatchPool second;second.job.extractDirectory=_T("journal");
        RecordBatchIssue(second,_T("second"),_T("TEST"),_T("kept"));
    }
    assert(contents("journal\\recovery_issues.tsv")==rows);
    assert(contents("journal\\recovery_issues.run000001.tsv").find("second\tTEST\tkept\r\n")!=std::string::npos);
    const std::string image="bytes of existing JPEG 2000";
    write("seed\\JP2\\old.jp2",image);write("source.bin",image);
    {
        BatchPool seeded;seeded.job.extractDirectory=_T("seed");
        SeedJpeg2000Index(seeded);assert(enumerationCalls==0);
        seeded.extraFormats={"JP2"};seeded.job.repairExisting=true;
        SeedJpeg2000Index(seeded);assert(enumerationCalls==0);
        seeded.job.repairExisting=false;SeedJpeg2000Index(seeded);assert(enumerationCalls==1);
        FILE* source=std::fopen("source.bin","rb");assert(source);
        std::wstring actual;bool reused=false;
        assert(seeded.jpeg2000Index.CopyRange(source,0,image.size(),L"new.jp2",actual,reused));
        assert(reused && actual==L"seed\\JP2\\old.jp2" && !std::ifstream("new.jp2").good());
        seeded.jpeg2000Index.RecordOccurrence(L"source.bin",0,image.size(),actual,true);
        assert(!seeded.jpeg2000JournalFailed && seeded.failures.load()==0);
        // An observer/journal exception must not escape to the image carver.
        throwUtf8=true;seeded.jpeg2000Index.RecordOccurrence(L"source.bin",0,image.size(),actual,true);throwUtf8=false;
        assert(seeded.failures.load()==1);
        assert(seeded.jpeg2000Index.CopyRange(source,0,image.size(),L"still-new.jp2",actual,reused) && reused);
        assert(std::fclose(source)==0);
    }
    const auto journal=contents("seed\\jpeg2000_occurrences.tsv");
    assert(journal.find("source_file\tsource_offset\tbytes\toutput_path\tdecision\r\n")==0);
    assert(journal.find("source.bin\t0\t"+std::to_string(image.size())+"\tseed\\\\JP2\\\\old.jp2\tEXACT_DUPLICATE_REUSED\r\n")!=std::string::npos);
    std::puts("Batch boundary helpers: C++14 syntax, TSV UTF8/escaping, MFC/std/unknown exceptions, stage continuation, concurrent journals, existing JP2 seeding and provenance PASS");
}
'''
with tempfile.TemporaryDirectory(prefix='jpegsnoop-batch-boundaries-') as directory:
    work=Path(directory);cpp=work/'helpers.cpp';cpp.write_text(code);executable=work/'helpers'
    compiler=shlex.split(os.environ.get('CXX','c++'))
    subprocess.run(compiler+['-std=c++14','-O1','-g','-pthread','-fsanitize=undefined','-fno-sanitize-recover=all',
        '-I'+str(root/'source'),str(cpp),str(root/'source/VideoRecovery.cpp'),'-o',str(executable)],check=True)
    subprocess.run([str(executable)],cwd=work,check=True,timeout=20)
