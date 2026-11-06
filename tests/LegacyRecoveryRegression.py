"""Execute production legacy source bodies with portable MFC shims and UBSan.

This is not a native MFC/WIC integration test. It executes the unchanged
production Buf/BufX, DHT validation, thumbnail parser and export writer bodies.
GNU-compatible C++17 compiler required; no source file is modified.
"""
from pathlib import Path
import os
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
def source(name):
    return (root / 'source' / name).read_bytes().decode('cp1252').replace('\r\n', '\n')
window = source('WindowBuf.cpp')
image = source('ImgDecode.cpp')
jfif = source('JfifDecode.cpp')
jfif_header = source('JfifDecode.h')
# The portable shim must preserve the production declarations, especially
# Windows' distinct unsigned versus unsigned-long types of equal width.
for member in ('m_nPos', 'm_nPosFileEnd', 'm_nPosEmbedStart', 'm_nPosEmbedEnd'):
    assert re.search(r'\bunsigned\s+long\s+' + member + r'\s*;', jfif_header), member
for member in ('m_nPosSos', 'm_nImgExifThumbOffset', 'm_nImgExifThumbLen'):
    assert re.search(r'\bunsigned\s+' + member + r'\s*;', jfif_header), member
assert re.search(r'\bBuf\(unsigned\s+long\s+nOffset', jfif_header)
assert re.search(r'\bReadBE16\(unsigned\s+long\s+nOffset', jfif_header)

def between(text, begin, end):
    start = text.index(begin)
    return text[start:text.index(end, start)]

buf = between(window, 'inline BYTE CwindowBuf::Buf(', '// Replaces the direct buffer access')
bufx = between(window, 'unsigned CwindowBuf::BufX(', 'unsigned char CwindowBuf::BufRdAdv1(')
checked = between(window, 'bool CwindowBuf::BufReadExportSpanChecked(', 'bool CwindowBuf::BufReadCachedBE16(')
thumb = between(jfif, 'void CjfifDecode::DecodeEmbeddedThumb()', '// Lookup the EXIF marker name')
exports = between(jfif, 'class LegacyJpegExport {', '// ====================================================================================\n// JFIF Decoder Constants')
dht_start = image.index('\tfor (unsigned nClass=DHT_CLASS_DC;nClass<=DHT_CLASS_AC;nClass++) {', image.index('// Now check DHT tables'))
dht = image[dht_start:image.index('\n\tif (!bDhtReady)', dht_start)]

code = r'''
#include "SafeExport.h"
#include "LegacyExportSpan.h"
#include "LegacyThumbnailBounds.h"
#include <algorithm>
#include <cassert>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <random>
#include <stdexcept>
extern "C" std::size_t __real_fwrite(const void*,std::size_t,std::size_t,FILE*);
extern "C" int __real_fflush(FILE*);
extern "C" int __real_fclose(FILE*);
bool failWrite=false, failFlush=false, failClose=false;
extern "C" std::size_t __wrap_fwrite(const void* p,std::size_t size,std::size_t count,FILE* f) {
    return failWrite ? 0 : __real_fwrite(p,size,count,f);
}
extern "C" int __wrap_fflush(FILE* f) {
    return failFlush ? EOF : __real_fflush(f);
}
extern "C" int __wrap_fclose(FILE* f) {
    const int result=__real_fclose(f);
    return failClose ? EOF : result;
}
using BYTE = unsigned char;
using LPCWSTR = const wchar_t*;
using LPCTSTR = const wchar_t*;
using std::min;
#define _T(x) L##x
#define ASSERT(x) assert(x)
#define DHT_CLASS_DC 0
#define DHT_CLASS_AC 1
#define MAX_DHT_DEST_ID 4
#define EXPORT_BUF_SIZE 131072
#define JFIF_DHT_FAKE_SZ 4
#define JFIF_SOI 0xd8
#define JFIF_EOI 0xd9
#define JFIF_TEM 0x01
#define JFIF_SOS 0xda
#define JFIF_DQT 0xdb
#define JFIF_SOF0 0xc0
#define JFIF_RST0 0xd0
#define JFIF_RST1 0xd1
#define JFIF_RST2 0xd2
#define JFIF_RST3 0xd3
#define JFIF_RST4 0xd4
#define JFIF_RST5 0xd5
#define JFIF_RST6 0xd6
#define JFIF_RST7 0xd7
void AfxMessageBox(const wchar_t*) {}
struct CString {
    std::wstring value;
    CString() = default;
    CString(const wchar_t* text): value(text) {}
    operator const wchar_t*() const { return value.c_str(); }
    bool IsEmpty() const { return value.empty(); }
    void Format(const wchar_t*, ...) {}
    CString& operator+=(const CString& b) { value += b.value; return *this; }
    bool operator==(const CString& b) const { return value == b.value; }
};
using CStringW = CString;
struct Log {
    unsigned errors = 0;
    void AddLine(const CString&) {}
    void AddLineHdr(const CString&) {}
    void AddLineWarn(const CString&) { ++errors; }
    void AddLineErr(const CString&) { ++errors; }
};
struct Image {
    bool SetDqtEntry(unsigned,unsigned,unsigned,unsigned) { return true; }
};
struct CFileException { void Delete() { delete this; } };
class CwindowBuf {
public:
    std::vector<BYTE> bytes;
    BYTE* m_pBuffer = nullptr;
    unsigned long m_nBufWinStart=0, m_nBufWinSize=0, m_nPosEof=0;
    bool m_bBufOK=true;
    unsigned m_nOverlayNum = 0;
    void* m_pBufFile = this;
    struct Overlay {bool bEn=false;unsigned long nStart=0,nLen=0;BYTE anData[8]={};};
    Overlay* m_psOverlay[4]={};
    bool fail=false, throwRead=false;
    unsigned reads=0;
    explicit CwindowBuf(std::vector<BYTE> data): bytes(std::move(data)) {
        m_pBuffer=bytes.data(); m_nBufWinSize=bytes.size(); m_nPosEof=bytes.size();
    }
    void BufLoadWindow(unsigned long) {
        ++reads;m_bBufOK=false;m_nBufWinStart=0;m_nBufWinSize=0;
        if(throwRead)throw new CFileException;
        if(fail)return;
        m_pBuffer=bytes.data();m_nBufWinSize=bytes.size();m_bBufOK=true;
    }
    BYTE Buf(unsigned long,bool=false);
    unsigned BufX(unsigned long,unsigned,bool);
    bool BufReadExportSpanChecked(unsigned long,BYTE*,unsigned long,bool=false);
};
''' + buf + bufx + checked + r'''
bool dhtReady(int dc, int ac, bool defined=true) {
    unsigned m_nNumSosComps=1;
    int m_anDhtTblSel[2][5] = {};
    unsigned m_anDhtLookupSize[2][4] = {};
    m_anDhtTblSel[0][1]=dc; m_anDhtTblSel[1][1]=ac;
    if (defined) for (auto& row : m_anDhtLookupSize) for(auto& v:row) v=1;
    bool bDhtReady=true;
''' + dht + r'''
    return bDhtReady;
}
unsigned glb_anZigZag[64], glb_anUnZigZag[64];
class CjfifDecode {
public:
    // Keep production CjfifDecode's distinct offset types. Unsigned long is
    // 32-bit on Windows and 64-bit on LP64 hosts; it must never be substituted
    // with unsigned merely because their widths happen to match on Windows.
    unsigned long m_nPos=0, m_nPosFileEnd=0;
    unsigned m_nImgExifThumbOffset=0, m_nImgExifThumbLen=0, m_nImgExifThumbComp=6;
    unsigned m_anImgThumbDqt[4][64] = {}, m_anImgDqtTbl[4][64] = {};
    bool m_abImgDqtThumbSet[4] = {};
    unsigned m_nImgThumbNumLines=0, m_nImgThumbSampsPerLine=0;
    CString m_strHashThumb, m_strHashThumbRot;
    Log log; Log* m_pLog=&log;
    Image image; Image* m_pImgDec=&image;
    std::vector<BYTE> bytes;
    bool signature=false;
    BYTE Buf(unsigned long at) {
        assert(at < bytes.size());
        assert(at >= m_nImgExifThumbOffset);
        assert(at - m_nImgExifThumbOffset < m_nImgExifThumbLen);
        return bytes[at];
    }
    unsigned ReadBE16(unsigned long at) { return (unsigned(Buf(at))<<8) | Buf(at+1); }
    void DecodeErrCheck(bool) {}
    void PrepareSignatureThumb() { signature=true; }
    void GetMarkerName(unsigned,CString&) {}
    void DecodeEmbeddedThumb();
    bool m_bStateSoi=true;
    unsigned long m_nPosEmbedStart=0, m_nPosEmbedEnd=0;
    unsigned m_nPosSos=0;
    CwindowBuf* m_pWBuf=nullptr;
    BYTE m_abMJPGDHTSeg[JFIF_DHT_FAKE_SZ] = {0xff,0xc4,0,2};
    void SetStatusText(const CString&) {}
    bool ExportJpegDo(CString,CString&,unsigned long,bool,bool,bool,bool);
    bool ExportJpegDoRange(CString,CString,unsigned long,unsigned long);
};
''' + thumb + exports + r'''
std::vector<BYTE> read(const std::filesystem::path& p) {
    std::ifstream f(p,std::ios::binary);
    return std::vector<BYTE>(std::istreambuf_iterator<char>(f),{});
}
void noTemporary(const std::filesystem::path& root) {
    for (const auto& item : std::filesystem::directory_iterator(root))
        assert(item.path().filename().string().find(".writing.") == std::string::npos);
}
int main(int argc,char** argv) {
    assert(argc==2);
    const std::filesystem::path root=argv[1];
    CwindowBuf b({0xff,0x12,0x34,0xab,0xcd,0xef});
    assert(b.BufX(2,4,false)==0x34abcdefu);
    assert(b.BufX(2,4,true)==0xefcdab34u);
    assert(b.BufX(4,2,false)==0xcdefu);
    assert(b.BufX(5,1,false)==0xefu);
    assert(b.BufX(0,4,false)==0xff1234abu);
    assert(b.BufX(3,4,false)==0 && !b.m_bBufOK);
    BYTE copy[8]={};
    // Execute the real Buf() body: EOF lookahead leaves valid cached bytes
    // with a sticky false status; a cached read does not reset that status.
    assert(b.Buf(b.bytes.size())==0 && !b.m_bBufOK);
    assert(b.Buf(0)==0xff && !b.m_bBufOK);
    assert(b.BufReadExportSpanChecked(0,copy,6) && std::memcmp(copy,b.bytes.data(),6)==0);
    assert(b.m_bBufOK);
    assert(!b.BufReadExportSpanChecked(0,copy,7));
    assert(!b.BufReadExportSpanChecked(std::numeric_limits<unsigned long>::max(),copy,2));
    // Force original Buf accessor for overlays and trigger a persistent read failure.
    b.m_nOverlayNum=1; b.fail=true;b.m_bBufOK=false;
    assert(!b.BufReadExportSpanChecked(0,copy,1));
    b.fail=false; b.throwRead=true; b.m_bBufOK=false;
    assert(!b.BufReadExportSpanChecked(0,copy,1));
    for (int dc=-2;dc<20;++dc) for(int ac=-2;ac<20;++ac) {
        const bool valid=dc>=0 && dc<4 && ac>=0 && ac<4;
        assert(dhtReady(dc,ac)==valid);
        assert(!dhtReady(dc,ac,false));
    }
    for(unsigned i=0;i<64;++i) glb_anZigZag[i]=glb_anUnZigZag[i]=i;
    // Entire production thumbnail parser: malformed lengths and missing marker
    // must terminate and restore the main JPEG parser position without overreads.
    auto thumbnail=[](std::vector<BYTE> data,unsigned declared,bool expected) {
        CjfifDecode d; d.bytes=std::move(data); d.m_nPosFileEnd=d.bytes.size();
        d.m_nImgExifThumbLen=declared; d.m_nPos=17;
        d.DecodeEmbeddedThumb(); assert(d.m_nPos==17); assert(d.signature==expected);
    };
    thumbnail({0xff,0xd8,0xff,0xda,0,2,1,2,3,4,5},11,false);
    thumbnail({0xff,0xd8,0xff,0xda,0,2,1,2,3,4,5},1000,false);
    thumbnail({0xff,0xd8,0xff,0xda,0,2,1,2,3,0xff},10,false);
    thumbnail({0xff,0xd8,0xff,0xda,0,2,1,0xff,0,0xff,0xd0,0xff,0xd9},13,true);
    thumbnail({0xff,0xd8,0xff,0xe1,0,0},6,false);
    thumbnail({0xff,0xd8,0xff,0xe1,0xff,0xff},6,false);
    thumbnail({0xff,0xd8},0,false);
    thumbnail({0xff,0xd8,0xff,0xd9},4,true);
    std::vector<BYTE> table={0xff,0xd8,0xff,0xdb,0,131,0x10};
    for(unsigned i=1;i<=64;++i) { table.push_back(0);table.push_back(BYTE(i)); }
    table.insert(table.end(),{0xff,0xd9});
    thumbnail(table,table.size(),true);
    table.erase(table.end()-3); thumbnail(table,table.size(),false);
    // Test the real unsigned-long position with an unsigned end, reproducing
    // Windows' distinct types while keeping LP64 tests within the 32-bit range.
    unsigned long position=0xfffffffdUL;
    unsigned reads=0;
    assert(!modernjpeg::SkipLegacyThumbnailEntropy(position,0xffffffffu,[&](unsigned long at) {
        assert(at < 0xffffffffUL);++reads;return 1u;
    }));
    assert(reads<=2 && position>=0xfffffffdUL && position<=0xffffffffUL);
    // Actual production writer + range copier: normal copy, exact one-byte
    // remainder, DHT/SOI/EOI insertion, no overwrite, failed read cleanup.
    std::vector<BYTE> original(2*EXPORT_BUF_SIZE+1);
    for(std::size_t i=0;i<original.size();++i) original[i]=BYTE(i*17+3);
    CwindowBuf source(original);
    CjfifDecode d; d.m_pWBuf=&source; d.m_nPosEmbedEnd=original.size();
    d.m_nPosFileEnd=original.size();d.m_nPosSos=EXPORT_BUF_SIZE+1;
    CString wanted((root/L"out.jpg").wstring().c_str());
    assert(d.ExportJpegDo(_T("input.bin"),wanted,original.size(),false,false,false,false));
    assert(read(wanted.value)==original);
    CString second((root/L"out.jpg").wstring().c_str());
    assert(d.ExportJpegDo(_T("input.bin"),second,original.size(),false,false,false,false));
    assert(second.value!=wanted.value && read(second.value)==original);
    // A valid JPEG ending exactly at EOF can trigger decoder lookahead.
    // Its complete raw byte range must still be exported, byte for byte.
    assert(source.Buf(original.size())==0 && !source.m_bBufOK);
    assert(source.Buf(0)==original[0] && !source.m_bBufOK);
    CString afterEof((root/L"after-parser-eof.jpg").wstring().c_str());
    assert(d.ExportJpegDo(_T("input.bin"),afterEof,original.size(),false,false,false,false));
    assert(read(afterEof.value)==original);
    d.m_bStateSoi=false;
    CString fixed((root/L"fixed.jpg").wstring().c_str());
    assert(d.ExportJpegDo(_T("input.bin"),fixed,original.size(),false,true,true,true));
    std::vector<BYTE> expected={0xff,0xd8};
    expected.insert(expected.end(),original.begin(),original.begin()+d.m_nPosSos);
    expected.insert(expected.end(),d.m_abMJPGDHTSeg,d.m_abMJPGDHTSeg+4);
    expected.insert(expected.end(),original.begin()+d.m_nPosSos,original.end());
    expected.insert(expected.end(),{0xff,0xd9}); assert(read(fixed.value)==expected);
    CString one((root/L"one.jpg").wstring().c_str());
    assert(d.ExportJpegDoRange(_T("input.bin"),one,3,3));
    assert(read(one.value)==std::vector<BYTE>{original[3]});
    source.m_nOverlayNum=1;source.fail=true;source.m_bBufOK=false;
    CString failed((root/L"failed.jpg").wstring().c_str());
    assert(!d.ExportJpegDo(_T("input.bin"),failed,original.size(),true,false,false,false));
    assert(!std::filesystem::exists(failed.value));noTemporary(root);
    source.fail=false;source.throwRead=true;source.m_bBufOK=false;
    CString thrown((root/L"thrown.jpg").wstring().c_str());
    assert(!d.ExportJpegDo(_T("input.bin"),thrown,original.size(),true,false,false,false));
    assert(!std::filesystem::exists(thrown.value));noTemporary(root);
    source.throwRead=false;source.BufLoadWindow(0);
    for (unsigned mode=0;mode<3;++mode) {
        failWrite=mode==0;failFlush=mode==1;failClose=mode==2;
        CString diskError((root/(L"disk-error-"+std::to_wstring(mode)+L".jpg")).wstring().c_str());
        assert(!d.ExportJpegDo(_T("input.bin"),diskError,original.size(),false,false,false,false));
        assert(!std::filesystem::exists(diskError.value));noTemporary(root);
        failWrite=failFlush=failClose=false;
    }
    std::puts("Legacy recovery: exact EOF, DHT bounds, bounded thumbnails, transactional export and exact bytes PASS");
}
'''
with tempfile.TemporaryDirectory(prefix='jpegsnoop-legacy-regression-') as temp:
    work = Path(temp)
    cpp = work / 'legacy.cpp'
    cpp.write_text(code)
    executable = work / 'legacy'
    compiler = shlex.split(os.environ.get('CXX', 'c++'))
    subprocess.run(compiler + ['-std=c++17', '-O1', '-g', '-fsanitize=undefined',
        '-fno-sanitize-recover=all', '-I' + str(root / 'source'), str(cpp), '-Wl,--wrap=fwrite,--wrap=fflush,--wrap=fclose', '-o', str(executable)], check=True)
    subprocess.run([str(executable), str(work)], check=True, timeout=15)
