// P3.5: actual old CSnoopConfig versus the native configuration and services.
// GPL-2.0-or-later. Observer adapted from the qualified P21 registry suite.
// CReg cache-only checks are excluded: the production configuration uses neither
// CReg nor its cache. All configuration/migration/raw-storage checks are retained.
#ifdef P35_NATIVE
#include "../source/native_app/Win32Configuration.h"
using Config = jpegsnoop::app::Configuration;
Config makeConfig(){return Config(jpegsnoop::app::WindowsConfigurationServices());}
#else
#include "stdafx.h"
#include "SnoopConfig.h"
CWinApp theApp;
using Config = CSnoopConfig;
Config makeConfig(){return Config();}
#endif
#include "NativeRegistry.h"
#include <sddl.h>
#include <iostream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <vector>
#include <string>
#include <string_view>
#include <cstring>
#include <limits>
#define CHECK(x) do { if (!(x)) throw std::runtime_error("line "+std::to_string(__LINE__)+": "+#x); } while(false)
#ifdef P35_NATIVE
std::wstring_view view(const std::wstring& value){return value;}
#else
std::wstring_view view(const CString& value){return {value.GetString(),static_cast<std::size_t>(value.GetLength())};}
#endif
static constexpr wchar_t Prefix[]=L"Software\\ImpulseAdventure\\JPEGsnoop\\";
static constexpr wchar_t Product[]=L"Software\\ImpulseAdventure\\JPEGsnoop";
struct Key {
    HKEY h=nullptr;
    Key()=default;
    Key(const Key&)=delete;
    Key& operator=(const Key&)=delete;
    ~Key(){if(h) RegCloseKey(h);}
};
static std::wstring full(const wchar_t* k){return std::wstring(Prefix)+k;}
static std::pair<std::wstring,std::wstring> split(const wchar_t* k){
    auto f=full(k);auto p=f.find_last_of(L'\\');
    return {f.substr(0,p),f.substr(p+1)};
}
static void create(HKEY root,const std::wstring& path,Key& k){
    CHECK(RegCreateKeyExW(root,path.c_str(),0,nullptr,REG_OPTION_NON_VOLATILE,KEY_ALL_ACCESS,nullptr,&k.h,nullptr)==ERROR_SUCCESS);
}
static void put(HKEY root,const wchar_t* k,DWORD type,const void* data,DWORD size){
    auto [path,name]=split(k);Key key;create(root,path,key);
    CHECK(RegSetValueExW(key.h,name.c_str(),0,type,static_cast<const BYTE*>(data),size)==ERROR_SUCCESS);
}
static void num(HKEY root,const wchar_t* k,DWORD n){put(root,k,REG_DWORD,&n,sizeof(n));}
static void str(HKEY root,const wchar_t* k,const wchar_t* v){
    put(root,k,REG_SZ,v,static_cast<DWORD>((wcslen(v)+1)*sizeof(wchar_t)));
}
struct Value{DWORD type;std::vector<BYTE> data;};
static Value get(HKEY root,const wchar_t* k){
    auto [path,name]=split(k);Key key;
    CHECK(RegOpenKeyExW(root,path.c_str(),0,KEY_QUERY_VALUE,&key.h)==ERROR_SUCCESS);
    DWORD type=0,n=0;CHECK(RegQueryValueExW(key.h,name.c_str(),nullptr,&type,nullptr,&n)==ERROR_SUCCESS);
    Value v{type,std::vector<BYTE>(n)};
    CHECK(RegQueryValueExW(key.h,name.c_str(),nullptr,&v.type,v.data.data(),&n)==ERROR_SUCCESS);
    CHECK(n==v.data.size());return v;
}
static void absent(HKEY root,const wchar_t* k){
    auto [path,name]=split(k);Key key;
    auto rc=RegOpenKeyExW(root,path.c_str(),0,KEY_QUERY_VALUE,&key.h);
    if(rc==ERROR_FILE_NOT_FOUND)return;
    CHECK(rc==ERROR_SUCCESS);
    CHECK(RegQueryValueExW(key.h,name.c_str(),nullptr,nullptr,nullptr,nullptr)==ERROR_FILE_NOT_FOUND);
}
static std::string hex(const void* data,size_t n){
    auto p=static_cast<const BYTE*>(data);std::ostringstream out;
    out<<std::hex<<std::setfill('0');
    for(size_t i=0;i<n;++i)out<<std::setw(2)<<static_cast<unsigned>(p[i]);
    return out.str();
}
static void verify_num(HKEY root,const wchar_t* k,DWORD n){
    auto v=get(root,k);CHECK(v.type==REG_DWORD && v.data.size()==sizeof(n));
    CHECK(memcmp(v.data.data(),&n,sizeof(n))==0);
    std::cout<<hex(k,wcslen(k)*2)<<" DWORD "<<hex(v.data.data(),v.data.size())<<"\n";
}
static void verify_str(HKEY root,const wchar_t* k,std::wstring_view s){
    auto v=get(root,k);auto n=(s.size()+1)*sizeof(wchar_t);
    const std::wstring terminated(s);
    CHECK(v.type==REG_SZ && v.data.size()==n);
    CHECK(memcmp(v.data.data(),terminated.c_str(),n)==0);
    std::cout<<hex(k,wcslen(k)*2)<<" SZ "<<hex(v.data.data(),v.data.size())<<"\n";
}
static void store_verify(HKEY root,Config& c,const char* label){
    std::cout<<"CASE "<<label<<"\n";
    c.Dirty(true);c.RegistryStore();CHECK(!c.bDirty);
#define FIELD_Str(k,v) verify_str(root,k,view(c.v));
#define FIELD_Bool(k,v) verify_num(root,k,c.v?1:0);
#define FIELD_Uint(k,v) verify_num(root,k,c.v);
#include "P21RegistrySchema.inl"
#undef FIELD_Str
#undef FIELD_Bool
#undef FIELD_Uint
    auto copy=makeConfig();copy.RegistryLoad();
#define FIELD_Str(k,v) CHECK(copy.v==c.v);
#define FIELD_Bool(k,v) CHECK(copy.v==c.v);
#define FIELD_Uint(k,v) CHECK(copy.v==c.v);
#include "P21RegistrySchema.inl"
#undef FIELD_Str
#undef FIELD_Bool
#undef FIELD_Uint
}
static void reset(HKEY root){
    auto rc=RegDeleteTreeW(root,Product);
    CHECK(rc==ERROR_SUCCESS||rc==ERROR_FILE_NOT_FOUND);
    // Seed only the environment-dependent DB directory and date. No real
    // profile or file system lookup is needed for deterministic schema cases.
    str(root,L"General\\UserDbPath",L"C:\\isolated\\db");
    str(root,L"General\\UpdateLastChk",L"20000102");
}
static void defaults(const Config& c){
    CHECK(c.nBatchWorkers==1 && c.nBatchExportLimitMb==200);
    CHECK(c.nBatchMinExportValue==2048 && c.nBatchMinExportUnit==0);
    CHECK(c.nBatchMaxExportValue==200 && c.nBatchMaxExportUnit==2);
    CHECK(c.nBatchVideoMinValue==2048 && c.nBatchVideoMinUnit==0);
    CHECK(c.nBatchVideoMaxValue==20 && c.nBatchVideoMaxUnit==3);
    CHECK(!c.bBatchAutoRepair && c.strBatchRecoverFormats==L"*");
    CHECK(c.strBatchLastInput==L"C:\\" && c.strBatchLastOutput==L"C:\\");
    CHECK(c.strBatchExtensions==L".jpg,.jpeg");
    CHECK(c.nUpdateAutoDays==14 && !c.bUpdateAuto && !c.bDbSubmitNet);
    CHECK(c.bSigSearch && c.bDecodeScanImg && c.bExifHideUnknown && !c.bEulaAccepted);
    CHECK(c.nErrMaxDecodeScan==20 && c.bCoachReprocessAuto && c.bCoachDecodeIdct);
}
static void state(Config& c,const char* label){
    std::cout << "STATE " << label << "\n";
#define FIELD_Str(k,v) { const auto text=view(c.v); std::cout << #v << " " << hex(text.data(),text.size()*2) << "\n"; }
#define FIELD_Bool(k,v) std::cout << #v << " " << c.v << "\n";
#define FIELD_Uint(k,v) std::cout << #v << " " << c.v << "\n";
#include "P21RegistrySchema.inl"
#undef FIELD_Str
#undef FIELD_Bool
#undef FIELD_Uint
    std::cout << "bInteractive " << c.bInteractive << "\n";
    std::cout << "bGuiMode " << c.bGuiMode << "\n";
    std::cout << "bCmdLineOpenEn " << c.bCmdLineOpenEn << "\n";
    std::cout << "bCmdLineOutputEn " << c.bCmdLineOutputEn << "\n";
    std::cout << "bCmdLineBatchEn " << c.bCmdLineBatchEn << "\n";
    std::cout << "bCmdLineBatchRec " << c.bCmdLineBatchRec << "\n";
    std::cout << "bCmdLineBatchSrch " << c.bCmdLineBatchSrch << "\n";
    std::cout << "bCmdLineExtractEn " << c.bCmdLineExtractEn << "\n";
    std::cout << "bCmdLineExtractDhtAvi " << c.bCmdLineExtractDhtAvi << "\n";
    std::cout << "bCmdLineDoneMsg " << c.bCmdLineDoneMsg << "\n";
    std::cout << "bCmdLineHelp " << c.bCmdLineHelp << "\n";
    std::cout << "bIsWindowsNTorLater " << c.bIsWindowsNTorLater << "\n";
    std::cout << "bIsWindowsXPorLater " << c.bIsWindowsXPorLater << "\n";
    std::cout << "bDirty " << c.bDirty << "\n";
    std::cout << "bStatClipEn " << c.bStatClipEn << "\n";
    std::cout << "bDecodeColorConvert " << c.bDecodeColorConvert << "\n";
    std::cout << "bDebugLogEnable " << c.bDebugLogEnable << "\n";
    std::cout << "nPosStart " << c.nPosStart << "\n";
    std::cout << "nCmdLineOffsetPos " << c.nCmdLineOffsetPos << "\n";
    std::cout << "eCmdLineOffset " << static_cast<unsigned>(c.eCmdLineOffset) << "\n";
    { const auto text=view(c.strCmdLineOpenFname); std::cout << "strCmdLineOpenFname " << hex(text.data(),text.size()*2) << "\n"; }
    { const auto text=view(c.strCmdLineOutputFname); std::cout << "strCmdLineOutputFname " << hex(text.data(),text.size()*2) << "\n"; }
    { const auto text=view(c.strCmdLineBatchDirName); std::cout << "strCmdLineBatchDirName " << hex(text.data(),text.size()*2) << "\n"; }
    { const auto text=view(c.strCurFname); std::cout << "strCurFname " << hex(text.data(),text.size()*2) << "\n"; }
    { const auto text=view(c.strDebugLogFname); std::cout << "strDebugLogFname " << hex(text.data(),text.size()*2) << "\n"; }
}
static void cases(HKEY root){
    {
        auto c=makeConfig();state(c,"constructed");
        c.nBatchWorkers=17;c.nErrMaxDecodeScan=31;c.bCoachReprocessAuto=false;c.bCoachDecodeIdct=false;
        c.strBatchExtensions=L".custom";c.Dirty(false);c.UseDefaults();state(c,"use_defaults_noop");
        CHECK(c.nBatchWorkers==17 && c.nErrMaxDecodeScan==31 && !c.bDirty && !c.bCoachDecodeIdct);
        c.CoachReset();state(c,"coach_reset");
        CHECK(c.bCoachReprocessAuto && c.bCoachDecodeIdct && c.bDirty);
    }

    reset(root);
    {auto c=makeConfig();c.RegistryLoad();defaults(c);store_verify(root,c,"defaults");}
    reset(root);
    {num(root,L"General\\BatchWorkers",4);num(root,L"General\\BatchJpegExportLimitMb",731);
     auto c=makeConfig();c.RegistryLoad();
     std::cout<<"OBS legacy_missing "<<c.nBatchWorkers<<" "<<c.nBatchExportLimitMb<<" "<<c.nBatchMaxExportValue<<"\n";
     CHECK(c.nBatchWorkers==1 && c.nBatchExportLimitMb==731 && c.nBatchMaxExportValue==731);
     absent(root,L"General\\BatchMaxExportValue");
     store_verify(root,c,"legacy_limit");verify_num(root,L"General\\BatchWorkers",4);verify_num(root,L"General\\BatchJpegExportLimitMb",731);}
    reset(root);
    {num(root,L"General\\BatchJpegExportLimitMb",731);num(root,L"General\\BatchMaxExportValue",731);
     auto c=makeConfig();c.RegistryLoad();
     std::cout<<"OBS legacy_equal "<<c.nBatchWorkers<<" "<<c.nBatchExportLimitMb<<" "<<c.nBatchMaxExportValue<<"\n";
     CHECK(c.nBatchWorkers==1 && c.nBatchExportLimitMb==731 && c.nBatchMaxExportValue==731);
     verify_num(root,L"General\\BatchMaxExportValue",731);
     store_verify(root,c,"legacy_equal");}
    reset(root);
    {num(root,L"General\\BatchJpegExportLimitMb",731);num(root,L"General\\BatchExportLimitMb",0);
     num(root,L"General\\BatchMaxExportValue",333);num(root,L"General\\BatchMaxExportUnit",3);
     num(root,L"General\\BatchWorkersV2",128);num(root,L"General\\BatchAutoRepair",7);
     auto c=makeConfig();c.RegistryLoad();CHECK(c.nBatchExportLimitMb==0 && c.nBatchMaxExportValue==333 && c.nBatchMaxExportUnit==3);
     CHECK(c.nBatchWorkers==128 && c.bBatchAutoRepair);store_verify(root,c,"new_override");}
    for(DWORD workers: {0u,129u,0xffffffffu}){
        reset(root);num(root,L"General\\BatchWorkersV2",workers);
        num(root,L"General\\BatchExportLimitMb",1048577);
        for(auto k:{L"General\\BatchMinExportUnit",L"General\\BatchMaxExportUnit",L"General\\BatchVideoMinUnit",L"General\\BatchVideoMaxUnit"})num(root,k,4);
        auto c=makeConfig();c.RegistryLoad();defaults(c);
        auto label=std::string("invalid_")+std::to_string(workers);store_verify(root,c,label.c_str());
    }
    reset(root);
    {str(root,L"General\\BatchLastInput",L"C:\\\u041f\u0440\u0438\u043c\u0435\u0440\\\u4e2d\u6587\\\U0001F4F7");
     str(root,L"General\\BatchLastOutput",L"D:\\\u049a\u0430\u0437\u0430\u049b");
     str(root,L"General\\BatchExtensions",L"");num(root,L"General\\EulaAccepted",999);
     num(root,L"Report\\ErrMaxDecodeScan",0xffffffffu);
     num(root,L"General\\UpdateAuto",1);num(root,L"General\\DbSubmitNet",1);
     auto c=makeConfig();c.RegistryLoad();CHECK(c.strBatchLastInput==L"C:\\\u041f\u0440\u0438\u043c\u0435\u0440\\\u4e2d\u6587\\\U0001F4F7");
     CHECK(c.strBatchExtensions==L".jpg,.jpeg" && !c.bEulaAccepted && c.nErrMaxDecodeScan==0xffffffffu);
     CHECK(c.bUpdateAuto && c.bDbSubmitNet);store_verify(root,c,"unicode_sentinels");}
    reset(root);
    {auto c=makeConfig();c.RegistryLoad();c.Dirty(false);c.RegistryStore();absent(root,L"General\\BatchWorkersV2");
     c.nBatchWorkers=17;c.Dirty(true);c.RegistryStore();verify_num(root,L"General\\BatchWorkersV2",17);
     c.nBatchWorkers=4;c.Dirty(false);c.RegistryStore();verify_num(root,L"General\\BatchWorkersV2",17);
     std::cout<<"PASS dirty_skip\n";}
    // Intentional correction: missing maximum inherits the old MiB pair.
    for(DWORD unit:{0u,1u,2u,3u,4u}){
        reset(root);num(root,L"General\\BatchJpegExportLimitMb",731);
        num(root,L"General\\BatchMaxExportUnit",unit);
        auto c=makeConfig();c.RegistryLoad();CHECK(c.nBatchMaxExportValue==731&&c.nBatchMaxExportUnit==2);
        absent(root,L"General\\BatchMaxExportValue");
        c.Dirty(true);c.RegistryStore();
        auto again=makeConfig();again.RegistryLoad();CHECK(again.nBatchMaxExportValue==731&&again.nBatchMaxExportUnit==2);
    }
    std::cout<<"PASS missing_max_mib_pair\n";
    for(DWORD unit:{0u,1u,2u,3u,4u}){
        reset(root);num(root,L"General\\BatchJpegExportLimitMb",731);
        num(root,L"General\\BatchMaxExportValue",731);num(root,L"General\\BatchMaxExportUnit",unit);
        auto c=makeConfig();c.RegistryLoad();CHECK(c.nBatchMaxExportValue==731&&c.nBatchMaxExportUnit==(unit>3?2:unit));
    }
    std::cout<<"PASS explicit_equal_units\n";
    reset(root);
    {num(root,L"General\\BatchExportLimitMb",0);auto c=makeConfig();c.RegistryLoad();
     CHECK(c.nBatchMaxExportValue==0&&c.nBatchMaxExportUnit==2);
     num(root,L"General\\BatchMaxExportValue",0);num(root,L"General\\BatchMaxExportUnit",3);
     c.RegistryLoad();CHECK(c.nBatchMaxExportValue==0&&c.nBatchMaxExportUnit==3);}
    std::cout<<"PASS zero_unlimited\n";
    reset(root);
    {num(root,L"General\\BatchJpegExportLimitMb",731);str(root,L"General\\BatchMaxExportValue",L"invalid");
     num(root,L"General\\BatchMaxExportUnit",3);
     // RegSetValueExW may normalize the supplied string. Determine actual
     // stored bytes before judging the service, not just the input buffer.
     const wchar_t* field=L"General\\BatchExtensions";
     const wchar_t unterminated[]={L'A',L'B',L'\0'};
     put(root,field,REG_SZ,unterminated,sizeof(wchar_t));
     auto raw=get(root,field);CHECK(raw.type==REG_SZ);
     auto bytes=hex(raw.data.data(),raw.data.size());
     CHECK(bytes=="4100"||bytes=="41000000");
     std::wstring observed=L"unchanged";
     auto status=jpeg_registry::read_string(HKEY_CURRENT_USER,full(field),observed);
     auto c=makeConfig();c.RegistryLoad();CHECK(c.nBatchMaxExportValue==731&&c.nBatchMaxExportUnit==2);
     if(bytes=="4100"){
         CHECK(status==ERROR_INVALID_DATA&&observed==L"unchanged"&&c.strBatchExtensions==L".jpg,.jpeg");
         std::cout<<"OBS short_string 4100 rejected\n";
     }else{
         CHECK(status==ERROR_SUCCESS&&observed==L"A"&&c.strBatchExtensions==L"A");
         std::cout<<"OBS short_string 41000000 normalized\n";
     }
     // Independently verify malformed data remains malformed in storage.
     const wchar_t embedded[]={L'A',L'\0',L'B',L'\0'};
     put(root,field,REG_SZ,embedded,sizeof(embedded));
     raw=get(root,field);CHECK(raw.type==REG_SZ&&hex(raw.data.data(),raw.data.size())=="4100000042000000");
     observed=L"unchanged";
     CHECK(jpeg_registry::read_string(HKEY_CURRENT_USER,full(field),observed)==ERROR_INVALID_DATA&&observed==L"unchanged");
     auto invalid=makeConfig();invalid.RegistryLoad();
     CHECK(invalid.strBatchExtensions==L".jpg,.jpeg");
     CHECK(invalid.nBatchMaxExportValue==731&&invalid.nBatchMaxExportUnit==2);
     std::cout<<"OBS embedded_nul 4100000042000000 rejected\n";
     num(root,field,42);
     raw=get(root,field);CHECK(raw.type==REG_DWORD&&hex(raw.data.data(),raw.data.size())=="2a000000");
     observed=L"unchanged";
     CHECK(jpeg_registry::read_string(HKEY_CURRENT_USER,full(field),observed)==ERROR_DATATYPE_MISMATCH&&observed==L"unchanged");
     auto wrongType=makeConfig();wrongType.RegistryLoad();CHECK(wrongType.strBatchExtensions==L".jpg,.jpeg");
     std::cout<<"OBS wrong_type 2a000000 rejected\n";}
    std::cout<<"PASS malformed_config\n";
    reset(root);
    {num(root,L"Denied\\Probe",42);Key key;create(root,full(L"Denied"),key);
     PSECURITY_DESCRIPTOR sd=nullptr;
     CHECK(ConvertStringSecurityDescriptorToSecurityDescriptorW(L"D:P(D;;0x3;;;WD)(A;;KA;;;WD)",SDDL_REVISION_1,&sd,nullptr));
     CHECK(RegSetKeySecurity(key.h,DACL_SECURITY_INFORMATION,sd)==ERROR_SUCCESS);LocalFree(sd);
     // The already-open key remains usable for verification and restoration.
     Key probe;CHECK(RegOpenKeyExW(root,full(L"Denied").c_str(),0,KEY_QUERY_VALUE,&probe.h)==ERROR_ACCESS_DENIED);
     auto c=makeConfig();unsigned n=123;c.RegistryLoadUint(L"Denied\\Probe",999,n);CHECK(n==123);
     c.RegistryStoreUint(L"Denied\\Probe",77);
     DWORD v=0,sz=sizeof(v),type=0;
     CHECK(RegQueryValueExW(key.h,L"Probe",nullptr,&type,reinterpret_cast<BYTE*>(&v),&sz)==ERROR_SUCCESS && v==42);
     sd=nullptr;CHECK(ConvertStringSecurityDescriptorToSecurityDescriptorW(L"D:P(A;;KA;;;WD)",SDDL_REVISION_1,&sd,nullptr));
     CHECK(RegSetKeySecurity(key.h,DACL_SECURITY_INFORMATION,sd)==ERROR_SUCCESS);LocalFree(sd);
     std::cout<<"PASS access_denied\n";}
}
int wmain(){
    try{
        #ifndef P35_NATIVE
        CHECK(AfxWinInit(GetModuleHandleW(nullptr),nullptr,GetCommandLineW(),0));
#endif
        auto path=std::wstring(L"Software\\JPEGsnoop-P35-Test-")+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64());
        Key root;create(HKEY_CURRENT_USER,path,root);
        CHECK(RegOverridePredefKey(HKEY_CURRENT_USER,root.h)==ERROR_SUCCESS);
        try{cases(root.h);}
        catch(...){RegOverridePredefKey(HKEY_CURRENT_USER,nullptr);RegDeleteTreeW(HKEY_CURRENT_USER,path.c_str());throw;}
        CHECK(RegOverridePredefKey(HKEY_CURRENT_USER,nullptr)==ERROR_SUCCESS);
        CHECK(RegDeleteTreeW(HKEY_CURRENT_USER,path.c_str())==ERROR_SUCCESS);
        std::cout<<"PASS isolated_cleanup\nPASS native_configuration_pair\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
