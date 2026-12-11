// Included only in an isolated Windows native harness, never production.
#include "FormatSelectDlg.h"
#include "VideoRangeDlg.h"
#include "AboutDlg.h"
#include "BatchDlg.h"
#include <cstdlib>

namespace {
bool P12Enabled() {
    wchar_t value[4]={};
    return ::GetEnvironmentVariableW(L"JPEGSNOOP_P12_UI",value,4)==1 && value[0]==L'1';
}
bool CaptureControlState(CWnd& window,const CString& path) {
    HWND parent=window.GetSafeHwnd();
    RECT client={};::GetClientRect(parent,&client);
    using DpiFn=UINT(WINAPI*)(HWND);
    auto dpi=reinterpret_cast<DpiFn>(::GetProcAddress(::GetModuleHandleW(L"user32.dll"),"GetDpiForWindow"));
    HDC dc=::GetDC(parent);
    UINT actualDpi=dpi?dpi(parent):(dc?::GetDeviceCaps(dc,LOGPIXELSX):0);
    if(dc)::ReleaseDC(parent,dc);
    CString all,line;
    line.Format(L"window\t%ld\t%ld\t%u\t%d\r\n",client.right,client.bottom,actualDpi,
        ::GetDlgCtrlID(::GetFocus()));
    all+=line;
    for(HWND h=::GetWindow(parent,GW_CHILD);h;h=::GetWindow(h,GW_HWNDNEXT)) {
        RECT rect={};::GetWindowRect(h,&rect);
        ::MapWindowPoints(HWND_DESKTOP,parent,reinterpret_cast<POINT*>(&rect),2);
        wchar_t klass[256]={};::GetClassNameW(h,klass,256);
        CString text;
        int n=::GetWindowTextLengthW(h);
        if(n>0)::GetWindowTextW(h,text.GetBuffer(n+1),n+1),text.ReleaseBuffer();
        text.Replace(L"\\",L"\\\\");text.Replace(L"\r",L"\\r");text.Replace(L"\n",L"\\n");text.Replace(L"\t",L"\\t");
        LOGFONTW font={};
        HFONT hf=reinterpret_cast<HFONT>(::SendMessageW(h,WM_GETFONT,0,0));
        if(hf)::GetObjectW(hf,sizeof(font),&font);
        const LRESULT state=(_wcsicmp(klass,L"Button")==0)?::SendMessageW(h,BM_GETCHECK,0,0):
            ((_wcsicmp(klass,L"ComboBox")==0)?::SendMessageW(h,CB_GETCURSEL,0,0):-1);
        line.Format(L"%d\t%s\t%ld\t%ld\t%ld\t%ld\t%08lX\t%08lX\t%d\t%d\t%lld\t%ld\t%ld\t%s\t%s\r\n",
            ::GetDlgCtrlID(h),klass,rect.left,rect.top,rect.right,rect.bottom,
            static_cast<unsigned long>(::GetWindowLongPtrW(h,GWL_STYLE)),
            static_cast<unsigned long>(::GetWindowLongPtrW(h,GWL_EXSTYLE)),
            ::IsWindowEnabled(h)!=FALSE,::IsWindowVisible(h)!=FALSE,static_cast<long long>(state),
            font.lfHeight,font.lfWeight,font.lfFaceName,text.GetString());
        all+=line;
    }
    CFile file;
    if(!file.Open(path+L".controls.tsv",CFile::modeCreate|CFile::modeWrite|CFile::typeBinary))return false;
    file.Write(all.GetString(),static_cast<UINT>(all.GetLength()*sizeof(wchar_t)));file.Close();
    return actualDpi!=0;
}
// P1.2-only capture: do not rely on PrintWindow's boolean result on
// service desktops. Render real window content into a cleared DIB section,
// inspect actual pixels, and record which native rendering API succeeded.
unsigned P12DistinctColors(const unsigned char* bytes,int width,int height,DWORD stride) {
    unsigned colors[9]={};unsigned count=0;
    for(int y=0;y<height;++y) {
        const auto* row=bytes+static_cast<size_t>(y)*stride;
        for(int x=0;x<width;++x) {
            const auto* p=row+3*x;
            const unsigned color=unsigned(p[0])|(unsigned(p[1])<<8)|(unsigned(p[2])<<16);
            unsigned i=0;while(i<count && colors[i]!=color)++i;
            if(i==count) {colors[count++]=color;if(count==9)return count;}
        }
    }
    return count;
}
bool CaptureP12Dialog(CWnd& window,const CString& path) {
    const HWND hwnd=window.GetSafeHwnd();
    window.ShowWindow(SW_SHOW);
    ::RedrawWindow(hwnd,nullptr,nullptr,RDW_INVALIDATE|RDW_ERASE|RDW_FRAME|RDW_ALLCHILDREN|RDW_UPDATENOW);
    CRect rect;window.GetWindowRect(&rect);
    const int width=rect.Width(),height=rect.Height();
    if(width<=100 || height<=60 || width>10000 || height>10000)return false;
    const DWORD stride=(width*3+3)&~3;
    const size_t length=static_cast<size_t>(stride)*height;
    BITMAPINFO info={};
    info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth=width;info.bmiHeader.biHeight=height;
    info.bmiHeader.biPlanes=1;info.bmiHeader.biBitCount=24;info.bmiHeader.biCompression=BI_RGB;
    HDC memory=::CreateCompatibleDC(nullptr);
    if(!memory)return false;
    void* bits=nullptr;
    HBITMAP bitmap=::CreateDIBSection(memory,&info,DIB_RGB_COLORS,&bits,nullptr,0);
    if(!bitmap || !bits) {if(bitmap)::DeleteObject(bitmap);::DeleteDC(memory);return false;}
    HGDIOBJ old=::SelectObject(memory,bitmap);
    if(!old || old==HGDI_ERROR) {::DeleteObject(bitmap);::DeleteDC(memory);return false;}
    const wchar_t* method=L"NONE";
    const wchar_t* names[]={L"PrintWindow",L"PrintWindowFullContent",L"WM_PRINT"};
    unsigned counts[3]={};int attempted=0;
    for(int i=0;i<3;++i) {
        ::GdiFlush();::ZeroMemory(bits,length);
        BOOL apiOkay=TRUE;
        if(i<2)apiOkay=::PrintWindow(hwnd,memory,i==0?0:2);
        else ::SendMessageW(hwnd,WM_PRINT,reinterpret_cast<WPARAM>(memory),
            PRF_NONCLIENT|PRF_CLIENT|PRF_ERASEBKGND|PRF_CHILDREN);
        ::GdiFlush();
        counts[i]=P12DistinctColors(static_cast<const unsigned char*>(bits),width,height,stride);
        attempted=i+1;
        if(apiOkay && counts[i]>=9) {method=names[i];break;}
    }
    // Even a failed render is retained for diagnosis; Python checks both
    // the method marker and actual image pixels for all five states.
    FILE* file=nullptr;
    bool okay=false;
    if(_wfopen_s(&file,path,L"wb")==0 && file) {
        BITMAPFILEHEADER header={};header.bfType=0x4d42;
        header.bfOffBits=sizeof(header)+sizeof(info.bmiHeader);
        header.bfSize=header.bfOffBits+static_cast<DWORD>(length);
        okay=std::fwrite(&header,sizeof(header),1,file)==1 &&
            std::fwrite(&info.bmiHeader,sizeof(info.bmiHeader),1,file)==1 &&
            std::fwrite(bits,1,length,file)==length;
        if(std::fclose(file))okay=false;
    }
    ::SelectObject(memory,old);::DeleteObject(bitmap);::DeleteDC(memory);
    CString metadata;metadata.Format(L"%s\t%d\t%u\t%u\t%u\r\n",method,attempted,counts[0],counts[1],counts[2]);
    CFile meta;
    if(!meta.Open(path+L".render.tsv",CFile::modeCreate|CFile::modeWrite|CFile::typeBinary))return false;
    meta.Write(metadata.GetString(),static_cast<UINT>(metadata.GetLength()*sizeof(wchar_t)));meta.Close();
    return okay && CaptureControlState(window,path);
}
bool CaptureVideoDialog(CWnd& window,const CString& path) {
    if(P12Enabled())return CaptureP12Dialog(window,path);
    window.ShowWindow(SW_SHOW);window.UpdateWindow();
    CRect rect;window.GetWindowRect(&rect);
    const int width=rect.Width(),height=rect.Height();
    HDC source=::GetWindowDC(window.GetSafeHwnd());
    HDC memory=::CreateCompatibleDC(source);
    HBITMAP bitmap=::CreateCompatibleBitmap(source,width,height);
    if(!source || !memory || !bitmap)return false;
    const HGDIOBJ old=::SelectObject(memory,bitmap);
    const bool captured=::PrintWindow(window.GetSafeHwnd(),memory,0)!=0;
    BITMAPINFO info={};info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth=width;info.bmiHeader.biHeight=height;
    info.bmiHeader.biPlanes=1;info.bmiHeader.biBitCount=24;info.bmiHeader.biCompression=BI_RGB;
    const DWORD stride=(width*3+3)&~3;
    std::vector<unsigned char> pixels(static_cast<std::size_t>(stride)*height);
    ::SelectObject(memory,old);
    bool okay=captured && ::GetDIBits(memory,bitmap,0,height,pixels.data(),&info,DIB_RGB_COLORS)!=0;
    ::DeleteObject(bitmap);::DeleteDC(memory);::ReleaseDC(window.GetSafeHwnd(),source);
    FILE* file=nullptr;
    if(okay && _wfopen_s(&file,path,L"wb")==0 && file) {
        BITMAPFILEHEADER header={};header.bfType=0x4d42;
        header.bfOffBits=sizeof(header)+sizeof(info.bmiHeader);
        header.bfSize=header.bfOffBits+static_cast<DWORD>(pixels.size());
        okay=std::fwrite(&header,sizeof(header),1,file)==1 &&
            std::fwrite(&info.bmiHeader,sizeof(info.bmiHeader),1,file)==1 &&
            std::fwrite(pixels.data(),1,pixels.size(),file)==pixels.size();
        if(std::fclose(file))okay=false;
    } else okay=false;
    return okay && (!P12Enabled() || CaptureControlState(window,path));
}
class NativeFormatDialog : public CFormatSelectDlg {
    CString capture_;
public:
    bool verified=false;
    explicit NativeFormatDialog(const CString& path):capture_(path){m_selection=_T("JPG,DNG,H264");}
protected:
    BOOL OnInitDialog() override {
        CFormatSelectDlg::OnInitDialog();
        verified=m_lists[0].GetCount()==15 && m_lists[1].GetCount()==10 && m_lists[2].GetCount()==10;
        verified=verified && CaptureVideoDialog(*this,capture_);
        // Group commands act only on their own section.
        SendMessage(WM_COMMAND,IDC_GROUP_VIDEO_ALL);
        for(int i=0;i<m_lists[2].GetCount();++i)verified=verified && m_lists[2].GetCheck(i);
        SendMessage(WM_COMMAND,IDC_GROUP_VIDEO_NONE);
        for(int i=0;i<m_lists[2].GetCount();++i)verified=verified && !m_lists[2].GetCheck(i);
        // Restore one Video item by item data rather than visual row order.
        for(int i=0;i<m_lists[2].GetCount();++i)
            if(m_lists[2].GetTextLen(i)>0) {
                CString label;m_lists[2].GetText(i,label);
                if(label.Find(_T("H.264"))==0)m_lists[2].SetCheck(i,TRUE);
            }
        PostMessage(WM_COMMAND,IDOK);return TRUE;
    }
};
class NativeRangeDialog : public CVideoRangeDlg {
    CString capture_;
public:
    bool verified=false;
    explicit NativeRangeDialog(const CString& path):capture_(path){}
protected:
    BOOL OnInitDialog() override {
        CVideoRangeDlg::OnInitDialog();
        verified=GetDlgItemInt(IDC_VIDEO_MIN_VALUE)==2048 && GetDlgItemInt(IDC_VIDEO_MAX_VALUE)==20 &&
            static_cast<CComboBox*>(GetDlgItem(IDC_VIDEO_MIN_UNIT))->GetCurSel()==0 &&
            static_cast<CComboBox*>(GetDlgItem(IDC_VIDEO_MAX_UNIT))->GetCurSel()==3;
        verified=verified && CaptureVideoDialog(*this,capture_);
        SetDlgItemInt(IDC_VIDEO_MIN_VALUE,4);SetDlgItemInt(IDC_VIDEO_MAX_VALUE,8);
        static_cast<CComboBox*>(GetDlgItem(IDC_VIDEO_MIN_UNIT))->SetCurSel(1);
        PostMessage(WM_COMMAND,IDOK);return TRUE;
    }
};
class NativeAboutDialog : public CAboutDlg {
    CString capture_;
public:
    bool verified=false;
    explicit NativeAboutDialog(const CString& path):capture_(path){}
protected:
    BOOL OnInitDialog() override {
        const BOOL defaultFocus=CAboutDlg::OnInitDialog();
#ifdef IDC_ABOUT_LICENSE
        CString version, license;
        GetDlgItemText(IDC_VER_NUM,version);
        GetDlgItemText(IDC_ABOUT_LICENSE,license);
        auto* edit=static_cast<CEdit*>(GetDlgItem(IDC_ABOUT_LICENSE));
        int begin=-1,end=-1;edit->GetSel(begin,end);
#if defined(_M_ARM64)
        const TCHAR* arch=_T("ARM64");
#else
        const TCHAR* arch=_T("AMD64");
#endif
        verified=version.Find(arch)>=0 && version.Find(VERSION_STR)>=0 &&
            license.Find(_T("GNU GENERAL PUBLIC LICENSE"))>=0 && license.GetLength()>17000 &&
            begin==0 && end==0 && ::GetFocus()==GetDlgItem(IDOK)->GetSafeHwnd() &&
            (edit->GetStyle() & ES_READONLY)!=0 && CaptureVideoDialog(*this,capture_);
        CFile text;
        if (verified && text.Open(capture_ + _T(".license.txt"), CFile::modeCreate | CFile::modeWrite | CFile::typeBinary)) {
            text.Write(license.GetString(), static_cast<UINT>(license.GetLength() * sizeof(TCHAR)));
            text.Close();
        } else verified = false;
        // Only the current source has the new license control. The frozen
        // reference must remain buildable without changing its resources.
#else
        verified=CaptureVideoDialog(*this,capture_);
#endif
        PostMessage(WM_COMMAND,IDOK);return defaultFocus;
    }
};
class P12BatchDialog : public CBatchDlg {
    CString folder_;
public:
    bool verified=false;
    explicit P12BatchDialog(const CString& folder):folder_(folder){}
protected:
    BOOL OnInitDialog() override {
        BOOL focus=CBatchDlg::OnInitDialog();
        // Defaults before any actual batch or registry writes.
        verified=IsDlgButtonChecked(IDC_CHECK_SUBDIRS)==BST_CHECKED &&
            IsDlgButtonChecked(IDC_CHECK_JPEG_AUTO_REPAIR)==BST_UNCHECKED &&
            IsDlgButtonChecked(IDC_CHECK_REPAIR_EXISTING)==BST_UNCHECKED &&
            GetDlgItemInt(IDC_EDIT_WORKERS)==1 &&
            GetDlgItemInt(IDC_EDIT_MIN_EXPORT_VALUE)==2048 &&
            GetDlgItemInt(IDC_EDIT_EXPORT_LIMIT_MB)==200 &&
            SendDlgItemMessage(IDC_COMBO_MIN_EXPORT_UNIT,CB_GETCURSEL)==0 &&
            SendDlgItemMessage(IDC_COMBO_MAX_EXPORT_UNIT,CB_GETCURSEL)==2;
        const int controlled[]={IDC_BTN_FORMATS,IDC_BTN_VIDEO_RANGE,IDC_CHECK_JPEG_AUTO_REPAIR,
            IDC_EDIT_FORMATS,IDC_EDIT_EXPORT_LIMIT_MB,IDC_EDIT_MIN_EXPORT_VALUE,
            IDC_COMBO_MIN_EXPORT_UNIT,IDC_COMBO_MAX_EXPORT_UNIT};
        for(int id:controlled)verified=verified && GetDlgItem(id)->IsWindowEnabled();
        verified=verified && CaptureVideoDialog(*this,folder_+L"\\batch.bmp");
        SendDlgItemMessage(IDC_CHECK_REPAIR_EXISTING,BM_CLICK);
        verified=verified && IsDlgButtonChecked(IDC_CHECK_REPAIR_EXISTING)==BST_CHECKED;
        for(int id:controlled)verified=verified && !GetDlgItem(id)->IsWindowEnabled();
        verified=verified && CaptureVideoDialog(*this,folder_+L"\\batch-repair.bmp");
        SendDlgItemMessage(IDC_CHECK_REPAIR_EXISTING,BM_CLICK);
        verified=verified && IsDlgButtonChecked(IDC_CHECK_REPAIR_EXISTING)==BST_UNCHECKED;
        for(int id:controlled)verified=verified && GetDlgItem(id)->IsWindowEnabled();
        PostMessage(WM_COMMAND,IDCANCEL);
        return focus;
    }
};
int VideoDialogSmoke(const CString& folder) {
    if(P12Enabled()) {
        P12BatchDialog batch(folder);
        if(batch.DoModal()!=IDCANCEL || !batch.verified)return 116;
    }
    NativeFormatDialog formats(folder+_T("\\formats.bmp"));
    if(formats.DoModal()!=IDOK || !formats.verified || formats.m_selection!=_T("JPG,DNG,H264"))return 111;
    const auto& config=*theApp.m_pAppConfig;
    const unsigned beforeMin=config.nBatchMinExportValue,beforeMax=config.nBatchMaxExportValue;
    if(config.nBatchVideoMinValue!=2048 || config.nBatchVideoMinUnit!=0 ||
       config.nBatchVideoMaxValue!=20 || config.nBatchVideoMaxUnit!=3)return 112;
    NativeRangeDialog range(folder+_T("\\video-range.bmp"));
    if(range.DoModal()!=IDOK || !range.verified || range.minimumValue!=4 || range.minimumUnit!=1 ||
       range.maximumValue!=8 || range.maximumUnit!=3)return 113;
    if(config.nBatchMinExportValue!=beforeMin || config.nBatchMaxExportValue!=beforeMax)return 114;
    NativeAboutDialog about(folder+_T("\\about.bmp"));
    if(about.DoModal()!=IDOK || !about.verified)return 115;
    return 0;
}
}
