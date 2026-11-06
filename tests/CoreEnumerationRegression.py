"""Execute actual Core directory enumeration bodies with portable Win32 shims.

Models MFC FindNextFile's last valid result and configurable metadata/listing
permissions. This is a source-body regression, not a real Windows junction test.
"""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
core=(root/'source/JPEGsnoopCore.cpp').read_bytes().decode('cp1252').replace('\r\n','\n')
def extract(begin,end):
    start=core.index(begin)
    return core[start:core.index(end,start)]
entry=extract('void CJPEGsnoopCore::GenBatchFileList(', '// Initialize one private decoder')
recurse=extract('void CJPEGsnoopCore::GenBatchFileListRecurse(', '// Perform processing on file selected')
code=r'''
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cwchar>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>
#define _T(x) L##x
using BOOL=bool;
using DWORD=std::uint32_t;
using ULONGLONG=std::uint64_t;
using LPCTSTR=const wchar_t*;
struct CString {
    std::wstring value;
    CString()=default;
    CString(const wchar_t* s):value(s){}
    CString(std::wstring s):value(std::move(s)){}
    operator LPCTSTR()const{return value.c_str();}
    bool IsEmpty()const{return value.empty();}
    void Format(const wchar_t* format,...) {
        std::wstring adjusted(format);
        for(std::size_t at=0;(at=adjusted.find(L"%s",at))!=std::wstring::npos;at+=3)adjusted.replace(at,2,L"%ls");
        wchar_t out[2048]={};va_list args;va_start(args,format);
        assert(std::vswprintf(out,2048,adjusted.c_str(),args)>=0);va_end(args);value=out;
    }
};
CString operator+(const CString&a,const CString&b){return CString(a.value+b.value);}
struct CStringArray {std::vector<CString> values;void RemoveAll(){values.clear();}void Add(const CString& s){values.push_back(s);}};
const DWORD FILE_ATTRIBUTE_DIRECTORY=0x10,FILE_ATTRIBUTE_REPARSE_POINT=0x400,INVALID_FILE_ATTRIBUTES=0xffffffff;
const DWORD FILE_READ_ATTRIBUTES=0x80,FILE_SHARE_READ=1,FILE_SHARE_WRITE=2,FILE_SHARE_DELETE=4,OPEN_EXISTING=3,FILE_FLAG_BACKUP_SEMANTICS=0x2000000;
const DWORD ERROR_SUCCESS=0,ERROR_FILE_NOT_FOUND=2,ERROR_ACCESS_DENIED=5,ERROR_NO_MORE_FILES=18;
struct Item {std::wstring name;bool directory=false;ULONGLONG length=1;};
struct Node {
    bool openMetadata=true,info=true;
    DWORD attributes=FILE_ATTRIBUTE_DIRECTORY;
    ULONGLONG identity=1;
    std::vector<Item> items;
    DWORD listFailure=ERROR_SUCCESS,endFailure=ERROR_NO_MORE_FILES;
    unsigned failAfter=0;
};
std::map<std::wstring,Node> tree;
DWORD lastError=ERROR_SUCCESS;
unsigned metadataOpened=0,metadataClosed=0,listOpened=0,listClosed=0,recursionBudget=0;
using HANDLE=Node*;
const HANDLE INVALID_HANDLE_VALUE=nullptr;
struct BY_HANDLE_FILE_INFORMATION {DWORD dwVolumeSerialNumber=1,nFileIndexHigh=0,nFileIndexLow=0;};
HANDLE CreateFile(LPCTSTR path,DWORD,DWORD,void*,DWORD,DWORD,void*){
    assert(++recursionBudget<100);auto it=tree.find(path);
    if(it==tree.end()||!it->second.openMetadata){lastError=ERROR_ACCESS_DENIED;return INVALID_HANDLE_VALUE;}
    ++metadataOpened;return &it->second;
}
bool GetFileInformationByHandle(HANDLE handle,BY_HANDLE_FILE_INFORMATION* out){
    assert(handle);if(!handle->info){lastError=ERROR_ACCESS_DENIED;return false;}
    out->nFileIndexHigh=static_cast<DWORD>(handle->identity>>32);out->nFileIndexLow=static_cast<DWORD>(handle->identity);return true;
}
bool CloseHandle(HANDLE handle){assert(handle);++metadataClosed;return true;}
DWORD GetFileAttributes(LPCTSTR path){auto it=tree.find(path);return it==tree.end()?INVALID_FILE_ATTRIBUTES:it->second.attributes;}
DWORD GetLastError(){return lastError;}
class CFileFind {
    Node* node=nullptr;std::wstring directory;unsigned next=0;Item current;bool active=false;
public:
    ~CFileFind(){Close();}
    BOOL FindFile(const CString& mask){
        const auto slash=mask.value.find_last_of(L'\\');assert(slash!=std::wstring::npos);directory=mask.value.substr(0,slash);
        auto it=tree.find(directory);assert(it!=tree.end());node=&it->second;
        if(node->listFailure){lastError=node->listFailure;return false;}
        if(node->items.empty()){lastError=ERROR_FILE_NOT_FOUND;return false;}
        next=0;active=true;++listOpened;return true;
    }
    BOOL FindNextFile(){
        assert(active&&next<node->items.size());current=node->items[next++];
        if(node->failAfter&&next>=node->failAfter){lastError=node->endFailure;return false;}
        if(next==node->items.size()){lastError=node->endFailure;return false;}
        lastError=ERROR_SUCCESS;return true;
    }
    bool IsDots()const{return current.name==L"."||current.name==L"..";}
    CString GetFilePath()const{return directory+L"\\"+current.name;}
    CString GetFileName()const{return current.name;}
    bool IsDirectory()const{return current.directory;}
    ULONGLONG GetLength()const{return current.length;}
    void Close(){if(active){active=false;++listClosed;}}
};
class CJPEGsnoopCore {
public:
    std::set<std::pair<DWORD,ULONGLONG>> m_batchVisitedDirectories;
    std::vector<CString> m_batchEnumerationErrors;
    std::uint64_t m_inputViewStart=0,m_inputViewBytes=0;
    CStringArray m_asBatchDest,m_asBatchFiles,m_asBatchOutputs;
    void GenBatchFileList(CString,CString,bool,bool);
    void GenBatchFileListRecurse(CString,CString,CString,bool,bool);
    void GenBatchFileListSingle(CString root,CString,CString relative,bool){
        m_asBatchFiles.Add(root+_T("\\")+relative);m_asBatchDest.Add(relative);m_asBatchOutputs.Add(relative);
    }
};
''' + entry + recurse + r'''
std::vector<std::wstring> files(const CJPEGsnoopCore& core){std::vector<std::wstring> result;for(const auto& s:core.m_asBatchFiles.values)result.push_back(s.value);return result;}
void balanced(){assert(metadataOpened==metadataClosed&&listOpened==listClosed);}
void reset(){tree.clear();recursionBudget=0;metadataOpened=metadataClosed=listOpened=listClosed=0;lastError=ERROR_SUCCESS;}
int main(){
    for(unsigned denied=0;denied<2;++denied){
        reset();Node parent;parent.openMetadata=denied!=0;parent.info=false;parent.items={{L"first.bin"},{L"child",true},{L"last.bin"},{L"zero.bin",false,0}};
        Node child;child.identity=2;child.items={{L"inside.bin"}};tree[L"root"]=parent;tree[L"root\\child"]=child;
        CJPEGsnoopCore core;core.GenBatchFileList(_T("root"),_T("out"),true,true);
        assert(files(core)==std::vector<std::wstring>({L"root\\first.bin",L"root\\child\\inside.bin",L"root\\last.bin"}));
        assert(core.m_batchEnumerationErrors.empty());balanced();
    }
    reset();Node parent;parent.identity=0x100000000ULL+7;parent.items={{L"first.bin"},{L"loop",true},{L"child",true},{L"last.bin"}};
    Node loop;loop.identity=parent.identity;loop.attributes|=FILE_ATTRIBUTE_REPARSE_POINT;loop.items={{L"first.bin"},{L"loop",true}};
    Node child;child.identity=8;child.items={{L"inside.bin"}};
    tree[L"root"]=parent;tree[L"root\\loop"]=loop;tree[L"root\\child"]=child;
    CJPEGsnoopCore core;core.GenBatchFileList(_T("root"),_T("out"),true,true);
    const auto expected=std::vector<std::wstring>({L"root\\first.bin",L"root\\child\\inside.bin",L"root\\last.bin"});
    assert(files(core)==expected&&core.m_batchEnumerationErrors.empty());balanced();
    // Reusing a catalog must clear directory identities, stale errors, arrays
    // and prior bounded-view offsets before enumeration.
    core.m_inputViewStart=0x100000000ULL;core.m_inputViewBytes=200;core.m_batchEnumerationErrors.push_back(_T("stale"));
    core.GenBatchFileList(_T("root"),_T("out"),true,true);
    assert(files(core)==expected&&core.m_batchEnumerationErrors.empty());
    assert(core.m_asBatchDest.values.size()==3&&core.m_asBatchOutputs.values.size()==3);
    assert(core.m_inputViewStart==0&&core.m_inputViewBytes==0);balanced();
    reset();Node damaged;damaged.identity=4;damaged.items={{L"first.bin"},{L"last-valid.bin"},{L"unreadable.bin"}};
    damaged.failAfter=2;damaged.endFailure=ERROR_ACCESS_DENIED;tree[L"root"]=damaged;
    core.GenBatchFileList(_T("root"),_T("out"),true,true);
    assert(files(core)==std::vector<std::wstring>({L"root\\first.bin",L"root\\last-valid.bin"}));
    assert(core.m_batchEnumerationErrors.size()==1&&core.m_batchEnumerationErrors[0].value==L"root");balanced();
    // Without a junction identity, keep its enumerable direct files and report
    // that descendant traversal was blocked instead of claiming full coverage.
    reset();Node unresolved;unresolved.openMetadata=false;unresolved.attributes|=FILE_ATTRIBUTE_REPARSE_POINT;
    unresolved.items={{L"available.bin"},{L"descendant",true}};tree[L"root"]=unresolved;
    core.GenBatchFileList(_T("root"),_T("out"),true,true);
    assert(files(core)==std::vector<std::wstring>({L"root\\available.bin"})&&core.m_batchEnumerationErrors.size()==1);balanced();
    reset();Node denied;denied.listFailure=ERROR_ACCESS_DENIED;tree[L"root"]=denied;
    core.GenBatchFileList(_T("root"),_T("out"),true,true);
    assert(files(core).empty()&&core.m_batchEnumerationErrors.size()==1);balanced();
    std::puts("Core directory enumeration: metadata-denied listing retained, last valid result, junction identity cycle, catalog reuse and explicit enumeration errors PASS");
}
'''
with tempfile.TemporaryDirectory(prefix='jpegsnoop-core-enumeration-') as directory:
    work=Path(directory);cpp=work/'enumeration.cpp';cpp.write_text(code);executable=work/'enumeration'
    compiler=shlex.split(os.environ.get('CXX','c++'))
    subprocess.run(compiler+['-std=c++14','-O1','-g','-fsanitize=undefined','-fno-sanitize-recover=all',str(cpp),'-o',str(executable)],check=True)
    subprocess.run([str(executable)],cwd=work,check=True,timeout=15)
