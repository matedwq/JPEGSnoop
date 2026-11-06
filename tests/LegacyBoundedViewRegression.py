"""Execute the production large-file legacy adapter with a portable CFile shim.

The CFile shim uses real sparse files and the documented MFC virtual signatures.
This checks arithmetic, 64-bit offset translation and handle lifetime; native
Windows/MFC ABI and GUI integration still require the Windows build.
"""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
core = (root / 'source' / 'JPEGsnoopCore.cpp').read_bytes().decode('cp1252').replace('\r\n', '\n')
start = core.index('class CBoundedRecoveryFile : public CFile {')
end = core.index('\n};', start) + len('\n};')
production_class = core[start:end]

code = r'''
#include "LegacyLargeInput.h"
#include <cassert>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <limits>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
using UINT = unsigned int;
using ULONGLONG = std::uint64_t;
using LONGLONG = std::int64_t;
using CString = std::wstring;
struct CFileException { enum { badSeek = 1 }; void Delete() { delete this; } };
[[noreturn]] void AfxThrowFileException(int) { throw new CFileException; }
class CFile {
    FILE* file_ = nullptr;
public:
    enum { begin = 0, current = 1, end = 2, modeRead = 0x10, typeBinary = 0x20, shareDenyNone = 0x40 };
    static int live, opened, closed;
    static bool throwLength, throwRead, throwSeek;
    CFile(const CString& path, UINT) {
        file_=std::fopen(std::string(path.begin(),path.end()).c_str(),"rb");
        if (!file_) throw std::runtime_error("cannot open shim input");
        ++live;++opened;
    }
    virtual ~CFile() { Close(); }
    virtual void Close() { if(file_) { assert(std::fclose(file_)==0);file_=nullptr;--live;++closed; } }
    virtual ULONGLONG GetLength() const {
        if (throwLength) AfxThrowFileException(CFileException::badSeek);
        const auto at=ftello(file_);assert(at>=0);
        assert(fseeko(file_,0,SEEK_END)==0);const auto size=ftello(file_);assert(size>=0);
        assert(fseeko(file_,at,SEEK_SET)==0);return static_cast<ULONGLONG>(size);
    }
    virtual ULONGLONG GetPosition() const {
        const auto at=ftello(file_);assert(at>=0);return static_cast<ULONGLONG>(at);
    }
    virtual UINT Read(void* target,UINT count) {
        if (throwRead) AfxThrowFileException(CFileException::badSeek);
        return static_cast<UINT>(std::fread(target,1,count,file_));
    }
    virtual ULONGLONG Seek(LONGLONG offset,UINT from) {
        if (throwSeek) AfxThrowFileException(CFileException::badSeek);
        const int origin=from==begin?SEEK_SET:from==current?SEEK_CUR:from==end?SEEK_END:-1;
        if (origin<0 || fseeko(file_,static_cast<off_t>(offset),origin)!=0)
            AfxThrowFileException(CFileException::badSeek);
        // Qualify here to model CFile's physical position result. The adapter
        // uses its own relative return value rather than this absolute value.
        return CFile::GetPosition();
    }
};
int CFile::live=0,CFile::opened=0,CFile::closed=0;
bool CFile::throwLength=false,CFile::throwRead=false,CFile::throwSeek=false;
''' + production_class + r'''

template<class Operation> void throwsFile(Operation operation) {
    bool threw=false;
    try { operation(); } catch(CFileException* error) { threw=true;error->Delete(); }
    assert(threw);
}
void sparse(const std::filesystem::path& path,std::uint64_t size) {
    FILE* out=std::fopen(path.string().c_str(),"wb");assert(out);
    assert(size && fseeko(out,static_cast<off_t>(size-1),SEEK_SET)==0);
    assert(std::fputc(0,out)!=EOF);assert(std::fclose(out)==0);
}
void patch(const std::filesystem::path& path,std::uint64_t offset,const std::vector<unsigned char>& bytes) {
    FILE* out=std::fopen(path.string().c_str(),"r+b");assert(out);
    assert(fseeko(out,static_cast<off_t>(offset),SEEK_SET)==0);
    assert(std::fwrite(bytes.data(),1,bytes.size(),out)==bytes.size());assert(std::fclose(out)==0);
}
int main(int argc,char** argv) {
    assert(argc==2);const std::filesystem::path root=argv[1];
    const auto huge=root/"sparse.bin";
    const std::uint64_t physicalSize=0x100000000ULL+0x10000;
    sparse(huge,physicalSize);
    const std::vector<unsigned char> pattern={0xff,0xd8,0xff,0xe1,1,2,3,4,5,6,7,8,9,0xfe,0xfd,0xfc,0xfb};
    for (const std::uint64_t base : {0ULL,0xfffffff8ULL,0x100000037ULL}) {
        patch(huge,base,pattern);
        {
            std::unique_ptr<CFile> file(new CBoundedRecoveryFile(huge.wstring(),base,pattern.size()));
            assert(CFile::live==1 && file->GetLength()==pattern.size() && file->GetPosition()==0);
            unsigned char output[64]={};
            assert(file->Read(output,0)==0 && file->GetPosition()==0);
            assert(file->Read(output,UINT_MAX)==pattern.size());
            assert(std::memcmp(output,pattern.data(),pattern.size())==0);
            assert(file->GetPosition()==pattern.size() && file->Read(output,1)==0);
            assert(file->Seek(-1,CFile::end)==pattern.size()-1);
            assert(file->Read(output,4)==1 && output[0]==pattern.back());
            assert(file->Seek(0,CFile::begin)==0);
            assert(file->Seek(5,CFile::current)==5);
            assert(file->Seek(-2,CFile::current)==3);
            assert(file->Read(output,2)==2 && output[0]==pattern[3] && output[1]==pattern[4]);
            for (const auto offset : {(std::numeric_limits<LONGLONG>::min)(),LONGLONG(-18),LONGLONG(-1)}) {
                const auto before=file->GetPosition();
                throwsFile([&]{file->Seek(offset,CFile::begin);});assert(file->GetPosition()==before);
            }
            for (const auto offset : {(std::numeric_limits<LONGLONG>::max)(),LONGLONG(18)}) {
                const auto before=file->GetPosition();
                throwsFile([&]{file->Seek(offset,CFile::begin);});assert(file->GetPosition()==before);
            }
            throwsFile([&]{file->Seek(0,UINT_MAX);});
            // Compare valid/invalid seeks against a simple signed reference
            // model, including all origins and both relative directions.
            std::mt19937 random(7);
            for(unsigned i=0;i<10000;++i) {
                const UINT from=random()%4;
                const LONGLONG offset=static_cast<LONGLONG>(random()%81)-40;
                const LONGLONG before=static_cast<LONGLONG>(file->GetPosition());
                const LONGLONG origin=from==CFile::begin?0:from==CFile::current?before:from==CFile::end?LONGLONG(pattern.size()):-100;
                const LONGLONG target=origin+offset;
                const bool valid=from<=CFile::end && target>=0 && target<=LONGLONG(pattern.size());
                if(valid) { assert(file->Seek(offset,from)==ULONGLONG(target));assert(file->GetPosition()==ULONGLONG(target)); }
                else { throwsFile([&]{file->Seek(offset,from);});assert(file->GetPosition()==ULONGLONG(before)); }
            }
            file->Seek(0,CFile::begin);CFile::throwRead=true;
            throwsFile([&]{file->Read(output,1);});CFile::throwRead=false;
            file->Close();assert(CFile::live==0);
        }
        assert(CFile::live==0 && CFile::opened==CFile::closed);
    }
    // A zero-length view permits only its sole position and never reads a byte.
    { CBoundedRecoveryFile empty(huge.wstring(),physicalSize,0);
      unsigned char byte=0xcc;assert(empty.GetLength()==0 && empty.GetPosition()==0);
      assert(empty.Read(&byte,UINT_MAX)==0 && byte==0xcc);
      assert(empty.Seek(0,CFile::begin)==0 && empty.Seek(0,CFile::end)==0);
      throwsFile([&]{empty.Seek(1,CFile::current);}); }
    // Failed derived constructors must close their already-open CFile base.
    for(unsigned mode=0;mode<4;++mode) {
        CFile::throwLength=mode==2;CFile::throwSeek=mode==3;
        throwsFile([&]{CBoundedRecoveryFile invalid(huge.wstring(),mode==0?physicalSize+1:physicalSize,mode==1?1:0);});
        CFile::throwLength=CFile::throwSeek=false;
        assert(CFile::live==0 && CFile::opened==CFile::closed);
    }
    // Production exhaustive enumerator: split signatures at both sides of
    // its 1-MiB boundary, overlapping/nested signatures and final offset.
    const auto small=root/"scan.bin";
    const std::uint64_t step=1024*1024, scanSize=2*step+3;
    sparse(small,scanSize);
    patch(small,5,{0xff,0xd8,0xff,0xd8,0xff});
    patch(small,step-2,{0xff,0xd8,0xff});
    patch(small,step+2,{0xff,0xd8,0xff});
    patch(small,scanSize-3,{0xff,0xd8,0xff});
    const std::vector<std::uint64_t> expected={5,7,step-2,step+2,scanSize-3};
    modernjpeg::legacylarge::Statistics stats;
    auto scan=[&](const modernscan::Index* index=nullptr) {
        std::vector<std::uint64_t> found;
        assert(modernjpeg::legacylarge::ForEachCandidateOffset(small.wstring(),[&](std::uint64_t at){found.push_back(at);return true;},stats,index));
        assert(found==expected && stats.candidates==expected.size() && !stats.stopped);
    };
    scan();assert(!stats.usedIndex && stats.bytesRead>=scanSize);
    modernscan::Index index;const unsigned family=static_cast<unsigned>(modernscan::Family::Jpeg);
    index.inputBytes=scanSize;index.offsets[family]=expected;
    scan(&index);assert(stats.usedIndex && stats.bytesRead==0);
    index.saturated[family]=true;scan(&index);assert(!stats.usedIndex);
    index.saturated[family]=false;index.inputBytes=scanSize+1;scan(&index);assert(!stats.usedIndex);
    index.inputBytes=scanSize;index.offsets[family]={5,5};scan(&index);assert(!stats.usedIndex);
    index.offsets[family]={scanSize-2};scan(&index);assert(!stats.usedIndex);
    unsigned callbacks=0;
    assert(modernjpeg::legacylarge::ForEachCandidateOffset(small.wstring(),[&](std::uint64_t at){++callbacks;assert(at==5);return false;},stats));
    assert(callbacks==1 && stats.stopped && stats.candidates==1);
    // A shared exact index must preserve the absolute positions above 4 GiB.
    index.inputBytes=physicalSize;index.offsets[family]={0xfffffff8ULL,0x100000037ULL};
    std::vector<std::uint64_t> found;
    assert(modernjpeg::legacylarge::ForEachCandidateOffset(huge.wstring(),[&](std::uint64_t at){
        found.push_back(at);CBoundedRecoveryFile file(huge.wstring(),at,pattern.size());
        std::vector<unsigned char> bytes(pattern.size());assert(file.Read(bytes.data(),bytes.size())==bytes.size());
        assert(bytes==pattern);return true;
    },stats,&index));
    assert(found==index.offsets[family] && stats.usedIndex && stats.bytesRead==0);
    using modernjpeg::legacylarge::BoundedSpanBytes;
    assert(BoundedSpanBytes(0,200*1024*1024)==0);
    assert(BoundedSpanBytes(2048,200*1024*1024)==2048);
    assert(BoundedSpanBytes(physicalSize,200*1024*1024)==200*1024*1024+1);
    assert(BoundedSpanBytes(physicalSize,0)==0xffffffffULL);
    assert(BoundedSpanBytes(physicalSize,(std::numeric_limits<std::uint64_t>::max)())==0xffffffffULL);
    assert(CFile::live==0 && CFile::opened==CFile::closed);
    std::puts("Legacy bounded view: >4GiB offsets, virtual reads/seeks, EOF, LLONG_MIN, constructor cleanup, exhaustive overlapping SOIs PASS");
}
'''
with tempfile.TemporaryDirectory(prefix='jpegsnoop-bounded-view-') as directory:
    work=Path(directory)
    cpp=work/'bounded.cpp'
    cpp.write_text(code)
    executable=work/'bounded'
    compiler=shlex.split(os.environ.get('CXX','c++'))
    subprocess.run(compiler+['-std=c++17','-O1','-g','-fsanitize=undefined','-fno-sanitize-recover=all',
        '-I'+str(root/'source'),str(cpp),'-o',str(executable)],check=True)
    subprocess.run([str(executable),str(work)],check=True,timeout=20)
