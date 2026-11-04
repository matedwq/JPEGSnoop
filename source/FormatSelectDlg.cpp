#include "stdafx.h"
#include "JPEGsnoop.h"
#include "FormatSelectDlg.h"

namespace {
const TCHAR* const kFormats[] = {
	_T("JPG"), _T("PNG"), _T("APNG"), _T("HEIC"), _T("HEIF"), _T("AVIF"),
	_T("WEBP"), _T("TIFF"), _T("DNG"), _T("NEF"), _T("CR2"),
	_T("CR3"), _T("ARW"), _T("RAF"), _T("ORF"), _T("RW2"),
	_T("PEF"), _T("SRW"),
	_T("GIF"), _T("BMP"), _T("JP2"), _T("J2K"), _T("JXL"),
	_T("PSD"), _T("PSB")
};
const int kFormatCount = sizeof(kFormats) / sizeof(kFormats[0]);
}

IMPLEMENT_DYNAMIC(CFormatSelectDlg, CDialog)

CFormatSelectDlg::CFormatSelectDlg(CWnd* parent)
	: CDialog(CFormatSelectDlg::IDD, parent), m_selection(_T("*"))
{
}

CFormatSelectDlg::~CFormatSelectDlg()
{
}

void CFormatSelectDlg::DoDataExchange(CDataExchange* data)
{
	CDialog::DoDataExchange(data);
	DDX_Control(data, IDC_LIST_FORMATS, m_list);
}

BEGIN_MESSAGE_MAP(CFormatSelectDlg, CDialog)
	ON_BN_CLICKED(IDC_FORMAT_ALL, &CFormatSelectDlg::OnAllToggle)
	ON_BN_CLICKED(IDC_FORMAT_SELECT_ALL, &CFormatSelectDlg::OnSelectAll)
	ON_BN_CLICKED(IDC_FORMAT_SELECT_NONE, &CFormatSelectDlg::OnSelectNone)
END_MESSAGE_MAP()

BOOL CFormatSelectDlg::OnInitDialog()
{
	CDialog::OnInitDialog();
	const bool all = m_selection.CompareNoCase(_T("*")) == 0;
	for (int i = 0; i < kFormatCount; ++i) {
		m_list.AddString(kFormats[i]);
		CString needle;
		needle.Format(_T(",%s,"), kFormats[i]);
		CString haystack = _T(",") + m_selection + _T(",");
		haystack.MakeUpper();
		const bool oldTifSelection = _tcscmp(kFormats[i], _T("TIFF")) == 0 &&
			haystack.Find(_T(",TIF,")) >= 0;
		m_list.SetCheck(i, all || haystack.Find(needle) >= 0 || oldTifSelection);
	}
	CheckDlgButton(IDC_FORMAT_ALL, all ? BST_CHECKED : BST_UNCHECKED);
	OnAllToggle();
	return TRUE;
}

void CFormatSelectDlg::OnAllToggle()
{
	const BOOL all = IsDlgButtonChecked(IDC_FORMAT_ALL) == BST_CHECKED;
	m_list.EnableWindow(!all);
	GetDlgItem(IDC_FORMAT_SELECT_ALL)->EnableWindow(!all);
	GetDlgItem(IDC_FORMAT_SELECT_NONE)->EnableWindow(!all);
}

void CFormatSelectDlg::OnSelectAll()
{
	for (int i = 0; i < kFormatCount; ++i)
		m_list.SetCheck(i, TRUE);
}

void CFormatSelectDlg::OnSelectNone()
{
	for (int i = 0; i < kFormatCount; ++i)
		m_list.SetCheck(i, FALSE);
}

void CFormatSelectDlg::OnOK()
{
	if (IsDlgButtonChecked(IDC_FORMAT_ALL) == BST_CHECKED) {
		m_selection = _T("*");
	} else {
		CString selected;
		for (int i = 0; i < kFormatCount; ++i) {
			if (!m_list.GetCheck(i))
				continue;
			if (!selected.IsEmpty())
				selected += _T(",");
			selected += kFormats[i];
		}
		if (selected.IsEmpty()) {
			AfxMessageBox(_T("Select at least one format or choose All formats."));
			return;
		}
		m_selection = selected;
	}
	CDialog::OnOK();
}
