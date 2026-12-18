// JPEGsnoop native registry service trial. GPL-2.0-or-later.
// Independent of MFC/ATL. The caller owns the root handle.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <string>
#include <string_view>
#include <vector>
#include <utility>

namespace jpeg_registry {
inline constexpr DWORD max_string_bytes=1024u*1024u;
class Key final {
    HKEY handle_=nullptr;
public:
    Key()=default;
    ~Key(){if(handle_) RegCloseKey(handle_);}
    Key(const Key&)=delete;
    Key& operator=(const Key&)=delete;
    HKEY get() const noexcept{return handle_;}
    HKEY* receive() noexcept{return &handle_;}
};
struct Address {
    std::wstring storage;
    size_t split=0;
    const wchar_t* path() const noexcept{return storage.c_str();}
    const wchar_t* name() const noexcept{return storage.c_str()+split+1;}
};
inline bool address(std::wstring_view full,Address& out){
    auto p=full.find_last_of(L'\\');
    if(p==std::wstring_view::npos||p==0||p+1==full.size()||
       full.front()==L'\\'||full.find(L'\0')!=std::wstring_view::npos||
       full.find(L"\\\\")!=std::wstring_view::npos)return false;
    out.storage.assign(full);
    out.storage[p]=L'\0';
    out.split=p;
    return true;
}
inline bool missing(LSTATUS s) noexcept {
    return s==ERROR_FILE_NOT_FOUND||s==ERROR_PATH_NOT_FOUND;
}
inline LSTATUS read_dword(HKEY root,std::wstring_view full,DWORD& result){
    Address a;if(!root||!address(full,a))return ERROR_INVALID_PARAMETER;
    Key k;auto rc=RegOpenKeyExW(root,a.path(),0,KEY_QUERY_VALUE,k.receive());
    if(rc!=ERROR_SUCCESS)return rc;
    DWORD v=0,type=0,bytes=sizeof(v);
    rc=RegQueryValueExW(k.get(),a.name(),nullptr,&type,reinterpret_cast<BYTE*>(&v),&bytes);
    if(rc!=ERROR_SUCCESS)return rc;
    if(type!=REG_DWORD)return ERROR_DATATYPE_MISMATCH;
    if(bytes!=sizeof(v))return ERROR_INVALID_DATA;
    result=v;return ERROR_SUCCESS;
}
inline LSTATUS read_string(HKEY root,std::wstring_view full,std::wstring& result){
    Address a;if(!root||!address(full,a))return ERROR_INVALID_PARAMETER;
    Key k;auto rc=RegOpenKeyExW(root,a.path(),0,KEY_QUERY_VALUE,k.receive());
    if(rc!=ERROR_SUCCESS)return rc;
    // Bounded retries if another process changes the value between queries.
    for(unsigned attempt=0;attempt<3;++attempt){
        DWORD type=0,bytes=0;
        rc=RegQueryValueExW(k.get(),a.name(),nullptr,&type,nullptr,&bytes);
        if(rc!=ERROR_SUCCESS)return rc;
        if(type!=REG_SZ)return ERROR_DATATYPE_MISMATCH;
        if(bytes>max_string_bytes)return ERROR_FILE_TOO_LARGE;
        if(bytes<sizeof(wchar_t)||bytes%sizeof(wchar_t))return ERROR_INVALID_DATA;
        std::wstring data(bytes/sizeof(wchar_t),L'\0');
        DWORD actual=bytes;
        rc=RegQueryValueExW(k.get(),a.name(),nullptr,&type,reinterpret_cast<BYTE*>(data.data()),&actual);
        if(rc==ERROR_MORE_DATA)continue;
        if(rc!=ERROR_SUCCESS)return rc;
        if(type!=REG_SZ)return ERROR_DATATYPE_MISMATCH;
        if(actual<sizeof(wchar_t)||actual>bytes||actual%sizeof(wchar_t))return ERROR_INVALID_DATA;
        size_t n=actual/sizeof(wchar_t);
        if(data[n-1]!=L'\0')return ERROR_INVALID_DATA;
        std::wstring_view v(data.data(),n-1);
        if(v.find(L'\0')!=std::wstring_view::npos)return ERROR_INVALID_DATA;
        data.resize(n-1);
        result.swap(data);return ERROR_SUCCESS;
    }
    return ERROR_MORE_DATA;
}
inline LSTATUS write_raw(HKEY root,const Address& a,DWORD type,const BYTE* data,DWORD bytes){
    Key k;auto rc=RegCreateKeyExW(root,a.path(),0,nullptr,REG_OPTION_NON_VOLATILE,
                                KEY_SET_VALUE,nullptr,k.receive(),nullptr);
    if(rc!=ERROR_SUCCESS)return rc;
    return RegSetValueExW(k.get(),a.name(),0,type,data,bytes);
}
inline LSTATUS write_dword(HKEY root,std::wstring_view full,DWORD value){
    Address a;if(!root||!address(full,a))return ERROR_INVALID_PARAMETER;
    return write_raw(root,a,REG_DWORD,reinterpret_cast<const BYTE*>(&value),sizeof(value));
}
inline LSTATUS write_string(HKEY root,std::wstring_view full,std::wstring_view value){
    Address a;if(!root||!address(full,a)||value.find(L'\0')!=std::wstring_view::npos)return ERROR_INVALID_PARAMETER;
    if(value.size()>max_string_bytes/sizeof(wchar_t)-1)return ERROR_FILE_TOO_LARGE;
    std::wstring terminated(value);
    return write_raw(root,a,REG_SZ,reinterpret_cast<const BYTE*>(terminated.c_str()),
                     static_cast<DWORD>((terminated.size()+1)*sizeof(wchar_t)));
}
}
