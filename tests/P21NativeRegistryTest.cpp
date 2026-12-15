// P2.1b standalone Win32 test; no MFC or ATL.
#include "P21NativeRegistry.h"
#include <sddl.h>
#include <iostream>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <cstring>
#include <filesystem>
#include <iomanip>
#include <algorithm>
namespace reg=jpeg_registry;
#define CHECK(x) do{if(!(x))throw std::runtime_error("line "+std::to_string(__LINE__)+": "+#x);}while(false)
static constexpr wchar_t prefix[]=L"Software\\ImpulseAdventure\\JPEGsnoop\\";
static std::wstring path(std::wstring_view name){return std::wstring(prefix)+std::wstring(name);}
static std::vector<BYTE> unhex(const std::string& s){
    CHECK(s.size()%2==0);
    std::vector<BYTE> data;
    for(size_t i=0;i<s.size();i+=2)data.push_back(static_cast<BYTE>(std::stoul(s.substr(i,2),nullptr,16)));
    return data;
}
static std::wstring wide(const std::vector<BYTE>& b){
    CHECK(b.size()%sizeof(wchar_t)==0);
    std::wstring s(b.size()/sizeof(wchar_t),L'\0');
    if(!b.empty())memcpy(s.data(),b.data(),b.size());
    return s;
}
static void raw_write(HKEY root,const std::wstring& full,DWORD type,const std::vector<BYTE>& data){
    auto p=full.find_last_of(L'\\');CHECK(p!=std::wstring::npos);
    reg::Key key;
    CHECK(RegCreateKeyExW(root,full.substr(0,p).c_str(),0,nullptr,0,KEY_ALL_ACCESS,nullptr,key.receive(),nullptr)==ERROR_SUCCESS);
    CHECK(RegSetValueExW(key.get(),full.substr(p+1).c_str(),0,type,data.data(),static_cast<DWORD>(data.size()))==ERROR_SUCCESS);
}
static std::vector<BYTE> raw_read(HKEY root,const std::wstring& full,DWORD expected){
    auto p=full.find_last_of(L'\\');reg::Key k;
    CHECK(RegOpenKeyExW(root,full.substr(0,p).c_str(),0,KEY_QUERY_VALUE,k.receive())==ERROR_SUCCESS);
    DWORD type=0,n=0;auto name=full.substr(p+1);
    CHECK(RegQueryValueExW(k.get(),name.c_str(),nullptr,&type,nullptr,&n)==ERROR_SUCCESS);
    CHECK(type==expected);std::vector<BYTE> b(n);
    CHECK(RegQueryValueExW(k.get(),name.c_str(),nullptr,&type,b.data(),&n)==ERROR_SUCCESS);
    CHECK(type==expected&&n==b.size());return b;
}
static void fixtures(HKEY root,const wchar_t* file){
    std::ifstream f{std::filesystem::path(file)};
    CHECK(f.good());std::string line;unsigned rows=0,cases=0;
    while(std::getline(f,line)){
        if(line.starts_with("CASE ")){++cases;std::cout<<line<<"\n";continue;}
        std::istringstream ss(line);std::string name,type,data,extra;
        CHECK(ss>>name>>type>>data);CHECK(!(ss>>extra));
        auto key=wide(unhex(name));auto bytes=unhex(data);
        auto src=std::wstring(L"Reference\\")+path(key);
        auto dst=std::wstring(L"Candidate\\")+path(key);
        if(type=="DWORD"){
            CHECK(bytes.size()==4);DWORD n=0;memcpy(&n,bytes.data(),4);
            raw_write(root,src,REG_DWORD,bytes);
            DWORD observed=~n;
            CHECK(reg::read_dword(root,src,observed)==ERROR_SUCCESS&&observed==n);
            CHECK(reg::write_dword(root,dst,n)==ERROR_SUCCESS);
            CHECK(raw_read(root,dst,REG_DWORD)==bytes);
            observed=~n;CHECK(reg::read_dword(root,dst,observed)==ERROR_SUCCESS&&observed==n);
        }else{
            CHECK(type=="SZ");auto value=wide(bytes);CHECK(!value.empty()&&value.back()==L'\0');value.pop_back();
            raw_write(root,src,REG_SZ,bytes);
            std::wstring observed=L"unchanged";
            CHECK(reg::read_string(root,src,observed)==ERROR_SUCCESS&&observed==value);
            CHECK(reg::write_string(root,dst,value)==ERROR_SUCCESS);
            CHECK(raw_read(root,dst,REG_SZ)==bytes);
            observed=L"unchanged";CHECK(reg::read_string(root,dst,observed)==ERROR_SUCCESS&&observed==value);
        }
        ++rows;std::cout<<line<<"\n";
    }
    CHECK(f.eof()&&rows==288&&cases==8);
}
static void edge(HKEY root){
    DWORD n=123;std::wstring s=L"unchanged";
    CHECK(reg::missing(reg::read_dword(root,L"Missing\\Value",n))&&n==123);
    CHECK(reg::missing(reg::read_string(root,L"Missing\\Value",s))&&s==L"unchanged");
    {reg::Key k;CHECK(RegOpenKeyExW(root,L"Missing",0,KEY_QUERY_VALUE,k.receive())==ERROR_FILE_NOT_FOUND);}
    std::cout<<"PASS missing_no_create\n";
    auto p=path(L"Probe\\Value");
    for(DWORD v:{0u,1u,999u,0x80000000u,0xffffffffu}){
        CHECK(reg::write_dword(root,p,v)==ERROR_SUCCESS);
        CHECK(reg::read_dword(root,p,n)==ERROR_SUCCESS&&n==v);
    }
    std::cout<<"PASS dword_boundaries\n";
    for(auto v:{std::wstring(),std::wstring(L"???"),std::wstring(L"\u041f\u0440\u0438\u043c\u0435\u0440\\\u4e2d\u6587\\\U0001f4f7"),std::wstring(32768,L'\u0410')}){
        CHECK(reg::write_string(root,p,v)==ERROR_SUCCESS);
        CHECK(reg::read_string(root,p,s)==ERROR_SUCCESS&&s==v);
    }
    std::cout<<"PASS unicode_empty_long\n";
    raw_write(root,p,REG_BINARY,{1,2,3,4});
    n=123;s=L"unchanged";
    CHECK(reg::read_dword(root,p,n)==ERROR_DATATYPE_MISMATCH&&n==123);
    CHECK(reg::read_string(root,p,s)==ERROR_DATATYPE_MISMATCH&&s==L"unchanged");
    raw_write(root,p,REG_DWORD,{1,2});
    CHECK(reg::read_dword(root,p,n)==ERROR_INVALID_DATA&&n==123);
    raw_write(root,p,REG_DWORD,{1,2,3,4,5});
    CHECK(reg::read_dword(root,p,n)==ERROR_MORE_DATA&&n==123);
    std::cout<<"PASS wrong_type_dword_length\n";
    for(auto b:{std::vector<BYTE>{},std::vector<BYTE>{65},std::vector<BYTE>{65,0},std::vector<BYTE>{65,0,0,0,66,0,0,0}}){
        raw_write(root,p,REG_SZ,b);
        CHECK(reg::read_string(root,p,s)==ERROR_INVALID_DATA&&s==L"unchanged");
    }
    raw_write(root,p,REG_EXPAND_SZ,{65,0,0,0});
    CHECK(reg::read_string(root,p,s)==ERROR_DATATYPE_MISMATCH&&s==L"unchanged");
    std::cout<<"PASS malformed_strings\n";
    CHECK(reg::write_string(root,p,std::wstring_view(L"a\0b",3))==ERROR_INVALID_PARAMETER);
    CHECK(reg::write_string(root,p,std::wstring(reg::max_string_bytes/2,L'x'))==ERROR_FILE_TOO_LARGE);
    for(auto bad:{L"",L"OnlyName",L"\\Value",L"Key\\",L"Key\\\\Value"}){
        CHECK(reg::write_dword(root,bad,1)==ERROR_INVALID_PARAMETER);
        CHECK(reg::read_dword(root,bad,n)==ERROR_INVALID_PARAMETER&&n==123);
    }
    CHECK(reg::read_dword(nullptr,p,n)==ERROR_INVALID_PARAMETER&&n==123);
    std::cout<<"PASS invalid_arguments_size\n";
    CHECK(reg::write_dword(root,p,42)==ERROR_SUCCESS);
    reg::Key denied;
    CHECK(RegOpenKeyExW(root,path(L"Probe").c_str(),0,KEY_ALL_ACCESS,denied.receive())==ERROR_SUCCESS);
    PSECURITY_DESCRIPTOR sd=nullptr;
    CHECK(ConvertStringSecurityDescriptorToSecurityDescriptorW(L"D:P(D;;0x3;;;WD)(A;;KA;;;WD)",SDDL_REVISION_1,&sd,nullptr));
    CHECK(RegSetKeySecurity(denied.get(),DACL_SECURITY_INFORMATION,sd)==ERROR_SUCCESS);LocalFree(sd);
    auto read=reg::read_dword(root,p,n);auto write=reg::write_dword(root,p,77);
    auto readstr=reg::read_string(root,p,s);auto writestr=reg::write_string(root,p,L"test");
    sd=nullptr;CHECK(ConvertStringSecurityDescriptorToSecurityDescriptorW(L"D:P(A;;KA;;;WD)",SDDL_REVISION_1,&sd,nullptr));
    CHECK(RegSetKeySecurity(denied.get(),DACL_SECURITY_INFORMATION,sd)==ERROR_SUCCESS);LocalFree(sd);
    CHECK(read==ERROR_ACCESS_DENIED&&write==ERROR_ACCESS_DENIED&&n==123);
    CHECK(readstr==ERROR_ACCESS_DENIED&&writestr==ERROR_ACCESS_DENIED&&s==L"unchanged");
    CHECK(reg::read_dword(root,p,n)==ERROR_SUCCESS&&n==42);
    std::cout<<"PASS access_denied_no_mutation\n";
    // Missing is distinguishable from an explicitly stored value equal to a
    // caller's fallback. No settings migration policy is changed in this trial.
    DWORD old=731,value=old;auto max=path(L"Migration\\Max");
    CHECK(reg::missing(reg::read_dword(root,max,value))&&value==old);
    CHECK(reg::write_dword(root,max,old)==ERROR_SUCCESS);
    CHECK(reg::read_dword(root,max,value)==ERROR_SUCCESS&&value==old);
    CHECK(reg::write_dword(root,max,0)==ERROR_SUCCESS);
    CHECK(reg::read_dword(root,max,value)==ERROR_SUCCESS&&value==0);
    std::cout<<"PASS distinguish_missing_equal_zero\n";
}
int wmain(int argc,wchar_t** argv){
    try{
        CHECK(argc==2);
        auto temp=std::wstring(L"Software\\JPEGsnoop-P21b-Test-")+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64());
        try{
            reg::Key root;DWORD disposition=0;
            CHECK(RegCreateKeyExW(HKEY_CURRENT_USER,temp.c_str(),0,nullptr,0,KEY_ALL_ACCESS,nullptr,root.receive(),&disposition)==ERROR_SUCCESS);
            CHECK(disposition==REG_CREATED_NEW_KEY);
            fixtures(root.get(),argv[1]);edge(root.get());
        }catch(...){RegDeleteTreeW(HKEY_CURRENT_USER,temp.c_str());throw;}
        CHECK(RegDeleteTreeW(HKEY_CURRENT_USER,temp.c_str())==ERROR_SUCCESS);
        std::cout<<"PASS isolated_cleanup\nPASS native_registry\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
