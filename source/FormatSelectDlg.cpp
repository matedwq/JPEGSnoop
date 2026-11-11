#include "stdafx.h"
#include "JPEGsnoop.h"
#include "FormatSelectDlg.h"

namespace {
struct Format {const TCHAR* code; const TCHAR* label; unsigned group;};
const Format kFormats[] = {
    {_T("JPG"),_T("JPG / JPEG"),0}, {_T("PNG"),_T("PNG"),0}, {_T("APNG"),_T("APNG"),0},
    {_T("BMP"),_T("BMP"),0}, {_T("HEIC"),_T("HEIC"),0}, {_T("HEIF"),_T("HEIF"),0},
    {_T("AVIF"),_T("AVIF"),0}, {_T("WEBP"),_T("WebP"),0}, {_T("TIFF"),_T("TIFF / BigTIFF"),0},
    {_T("GIF"),_T("GIF"),0}, {_T("JP2"),_T("JPEG 2000 (JP2)"),0}, {_T("J2K"),_T("JPEG 2000 (J2K)"),0},
    {_T("JXL"),_T("JPEG XL"),0}, {_T("PSD"),_T("Photoshop PSD"),0}, {_T("PSB"),_T("Photoshop PSB"),0},
    {_T("NEF"),_T("NEF"),1}, {_T("DNG"),_T("DNG"),1}, {_T("CR2"),_T("CR2"),1},
    {_T("CR3"),_T("CR3"),1}, {_T("ARW"),_T("ARW"),1}, {_T("RAF"),_T("RAF"),1},
    {_T("ORF"),_T("ORF"),1}, {_T("RW2"),_T("RW2"),1}, {_T("PEF"),_T("PEF"),1}, {_T("SRW"),_T("SRW"),1},
    {_T("H264"),_T("H.264 / AVC (x264)"),2}, {_T("H265"),_T("H.265 / HEVC (x265)"),2},
    {_T("AV1"),_T("AV1 (av01)"),2}, {_T("VP9"),_T("VP9 (vp09 / VP90)"),2}, {_T("VP8"),_T("VP8"),2},
    {_T("MPEG2"),_T("MPEG-1 / MPEG-2"),2}, {_T("MPEG4"),_T("MPEG-4 Visual"),2},
    {_T("VC1"),_T("VC-1 / WMV9"),2}, {_T("MJPEG"),_T("Motion JPEG"),2},
    {_T("OTHER_VIDEO"),_T("Other / unknown video codecs"),2}
};
const int kFormatCount = sizeof(kFormats)/sizeof(kFormats[0]);
}
IMPLEMENT_DYNAMIC(CFormatSelectDlg, CDialog)
CFormatSelectDlg::CFormatSelectDlg(CWnd* parent) : CDialog(IDD_FORMATSELECTDLG,parent),m_selection(_T("*")) {}
CFormatSelectDlg::~CFormatSelectDlg() {}
void CFormatSelectDlg::DoDataExchange(CDataExchange* data) {
    CDialog::DoDataExchange(data);
    DDX_Control(data,IDC_LIST_FORMATS,m_lists[0]);
    DDX_Control(data,IDC_LIST_RAW_FORMATS,m_lists[1]);
    DDX_Control(data,IDC_LIST_VIDEO_FORMATS,m_lists[2]);
}
BEGIN_MESSAGE_MAP(CFormatSelectDlg,CDialog)
    ON_BN_CLICKED(IDC_FORMAT_ALL,&CFormatSelectDlg::OnAllToggle)
    ON_BN_CLICKED(IDC_FORMAT_SELECT_ALL,&CFormatSelectDlg::OnSelectAll)
    ON_BN_CLICKED(IDC_FORMAT_SELECT_NONE,&CFormatSelectDlg::OnSelectNone)
    ON_COMMAND_RANGE(IDC_GROUP_MAIN_ALL,IDC_GROUP_VIDEO_NONE,&CFormatSelectDlg::OnGroupSelect)
END_MESSAGE_MAP()
BOOL CFormatSelectDlg::OnInitDialog() {
    CDialog::OnInitDialog();
    const bool all=m_selection.CompareNoCase(_T("*"))==0;
    CString selected=_T(",")+m_selection+_T(",");selected.MakeUpper();
    for(int i=0;i<kFormatCount;++i) {
        const Format& f=kFormats[i];CCheckListBox& list=m_lists[f.group];
        const int row=list.AddString(f.label);list.SetItemData(row,static_cast<DWORD_PTR>(i));
        const CString token=_T(",")+CString(f.code)+_T(",");
        const bool alias=(_tcscmp(f.code,_T("TIFF"))==0 && selected.Find(_T(",TIF,"))>=0) ||
            (_tcscmp(f.code,_T("JPG"))==0 && selected.Find(_T(",JPEG,"))>=0) ||
            (_tcscmp(f.code,_T("H264"))==0 && selected.Find(_T(",X264,"))>=0) ||
            (_tcscmp(f.code,_T("H265"))==0 && selected.Find(_T(",X265,"))>=0) ||
            (_tcscmp(f.code,_T("AV1"))==0 && selected.Find(_T(",AV01,"))>=0) ||
            (_tcscmp(f.code,_T("VP9"))==0 && selected.Find(_T(",VP90,"))>=0);
        list.SetCheck(row,all || alias || selected.Find(token)>=0 ||
            (f.group==2 && selected.Find(_T(",VIDEO,"))>=0));
    }
    CheckDlgButton(IDC_FORMAT_ALL,all?BST_CHECKED:BST_UNCHECKED);OnAllToggle();return TRUE;
}
void CFormatSelectDlg::OnAllToggle() {
    const BOOL enabled=IsDlgButtonChecked(IDC_FORMAT_ALL)!=BST_CHECKED;
    for(auto& list:m_lists)list.EnableWindow(enabled);
    for(UINT id=IDC_GROUP_MAIN_ALL;id<=IDC_GROUP_VIDEO_NONE;++id)GetDlgItem(id)->EnableWindow(enabled);
    GetDlgItem(IDC_FORMAT_SELECT_ALL)->EnableWindow(enabled);GetDlgItem(IDC_FORMAT_SELECT_NONE)->EnableWindow(enabled);
}
void CFormatSelectDlg::OnSelectAll() {for(auto& list:m_lists)for(int i=0;i<list.GetCount();++i)list.SetCheck(i,TRUE);}
void CFormatSelectDlg::OnSelectNone() {for(auto& list:m_lists)for(int i=0;i<list.GetCount();++i)list.SetCheck(i,FALSE);}
void CFormatSelectDlg::OnGroupSelect(UINT id) {
    CCheckListBox& list=m_lists[(id-IDC_GROUP_MAIN_ALL)/2];
    for(int i=0;i<list.GetCount();++i)list.SetCheck(i,(id-IDC_GROUP_MAIN_ALL)%2==0);
}
void CFormatSelectDlg::OnOK() {
    if(IsDlgButtonChecked(IDC_FORMAT_ALL)==BST_CHECKED)m_selection=_T("*");
    else {
        CString selected;
        for(auto& list:m_lists)for(int row=0;row<list.GetCount();++row)if(list.GetCheck(row)) {
            const auto index=static_cast<unsigned>(list.GetItemData(row));
            if(index>=static_cast<unsigned>(kFormatCount))continue;
            if(!selected.IsEmpty())selected+=_T(",");selected+=kFormats[index].code;
        }
        if(selected.IsEmpty()){AfxMessageBox(_T("Select at least one format or choose All formats."));return;}
        m_selection=selected;
    }
    CDialog::OnOK();
}
