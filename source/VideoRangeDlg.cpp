#include "stdafx.h"
#include "VideoRangeDlg.h"
#include "ExportSizeRange.h"
CVideoRangeDlg::CVideoRangeDlg(CWnd* parent) : CDialog(IDD_VIDEO_RANGE,parent) {}
void CVideoRangeDlg::DoDataExchange(CDataExchange* data) {
    CDialog::DoDataExchange(data);
    DDX_Text(data,IDC_VIDEO_MIN_VALUE,minimumValue);
    DDX_Text(data,IDC_VIDEO_MAX_VALUE,maximumValue);
    DDX_CBIndex(data,IDC_VIDEO_MIN_UNIT,minimumUnit);
    DDX_CBIndex(data,IDC_VIDEO_MAX_UNIT,maximumUnit);
}
BOOL CVideoRangeDlg::OnInitDialog() {
    CDialog::OnInitDialog();
    const TCHAR* labels[]={_T("Bytes (B)"),_T("KiB"),_T("MiB"),_T("GiB")};
    auto* minimum=static_cast<CComboBox*>(GetDlgItem(IDC_VIDEO_MIN_UNIT));
    auto* maximum=static_cast<CComboBox*>(GetDlgItem(IDC_VIDEO_MAX_UNIT));
    for(auto label:labels){minimum->AddString(label);maximum->AddString(label);}
    minimum->SetCurSel(minimumUnit);maximum->SetCurSel(maximumUnit);
    return TRUE;
}
void CVideoRangeDlg::OnOK() {
    if(!UpdateData(TRUE))return;
    if(!modernexport::ValidUnit(minimumUnit) || !modernexport::ValidUnit(maximumUnit)) {
        AfxMessageBox(_T("Select valid video size units."));return;
    }
    const auto minimum=modernexport::ToBytes(minimumValue,minimumUnit);
    const auto maximum=modernexport::ToBytes(maximumValue,maximumUnit);
    if(maximum && minimum>maximum) {
        AfxMessageBox(_T("The video minimum cannot exceed the video maximum."));return;
    }
    CDialog::OnOK();
}
