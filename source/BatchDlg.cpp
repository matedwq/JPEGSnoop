// JPEGsnoop - JPEG Image Decoder & Analysis Utility
// Copyright (C) 2017 - Calvin Hass
// http://www.impulseadventure.com/photo/jpeg-snoop.html
//
//    This program is free software: you can redistribute it and/or modify
//    it under the terms of the GNU General Public License as published by
//    the Free Software Foundation, either version 2 of the License, or
//    (at your option) any later version.
//
//    This program is distributed in the hope that it will be useful,
//    but WITHOUT ANY WARRANTY; without even the implied warranty of
//    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
//    GNU General Public License for more details.
//
//    You should have received a copy of the GNU General Public License
//    along with this program.  If not, see <http://www.gnu.org/licenses/>.
//

// BatchDlg.cpp : implementation file
//

#include "stdafx.h"
#include "JPEGsnoop.h"
#include "BatchDlg.h"
#include "FormatSelectDlg.h"
#include "VideoRangeDlg.h"
#include "ExportSizeRange.h"
#include "NativeShell.h"

#include <new>
#include <string>
#include <vector>

namespace {

// Translate allocation failure at the existing MFC UI boundary.
CString BrowseBatchDirectory(LPCWSTR title, const CString& initial)
{
	try {
		std::wstring selected;
		if (jpeg_shell::browse_batch(title,
			std::wstring_view(initial.GetString(), static_cast<std::size_t>(initial.GetLength())),
			selected) == jpeg_shell::FolderStatus::selected) {
			return CString(selected.data(), static_cast<int>(selected.size()));
		}
	} catch (const std::bad_alloc&) {
		AfxThrowMemoryException();
	}
	return CString();
}

// Resolve existing directory junctions (including an existing ancestor of a
// not-yet-created output directory). A lexical path comparison alone is not
// sufficient: C:\\input and C:\\alias-to-input may be the same directory.
std::wstring CanonicalBatchDirectory(const CString& value)
{
	const CStringW requested(value);
	const DWORD needed = ::GetFullPathNameW(requested, 0, NULL, NULL);
	if (!needed) return std::wstring();
	std::vector<wchar_t> full(needed + 1, 0);
	const DWORD length = ::GetFullPathNameW(requested,
		static_cast<DWORD>(full.size()), full.data(), NULL);
	if (!length || length >= full.size()) return std::wstring();
	std::wstring ancestor(full.data(), length);
	std::vector<std::wstring> missing;
	while (::GetFileAttributesW(ancestor.c_str()) == INVALID_FILE_ATTRIBUTES) {
		const std::size_t slash = ancestor.find_last_of(L"\\/");
		if (slash == std::wstring::npos || slash + 1 == ancestor.size())
			return std::wstring();
		missing.push_back(ancestor.substr(slash + 1));
		// Preserve the drive root C:\\; "C:" alone is drive-relative.
		ancestor.resize(slash == 2 && ancestor.size() >= 3 &&
			ancestor[1] == L':' ? 3 : slash);
	}
	HANDLE handle = ::CreateFileW(ancestor.c_str(), FILE_READ_ATTRIBUTES,
		FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
		OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
	if (handle == INVALID_HANDLE_VALUE) return std::wstring();
	const DWORD resolvedLength = ::GetFinalPathNameByHandleW(handle, NULL, 0,
		FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
	std::vector<wchar_t> resolved(resolvedLength + 1, 0);
	const DWORD copied = resolvedLength ? ::GetFinalPathNameByHandleW(handle,
		resolved.data(), static_cast<DWORD>(resolved.size()),
		FILE_NAME_NORMALIZED | VOLUME_NAME_DOS) : 0;
	::CloseHandle(handle);
	if (!copied || copied >= resolved.size()) return std::wstring();
	std::wstring result(resolved.data(), copied);
	if (result.compare(0, 8, L"\\\\?\\UNC\\") == 0)
		result = L"\\\\" + result.substr(8);
	else if (result.compare(0, 4, L"\\\\?\\") == 0)
		result.erase(0, 4);
	for (auto it = missing.rbegin(); it != missing.rend(); ++it) {
		if (!result.empty() && result.back() != L'\\') result += L'\\';
		result += *it;
	}
	while (result.size() > 3 && result.back() == L'\\') result.pop_back();
	return result;
}

bool IsSameOrSubdirectory(const std::wstring& parent,
	const std::wstring& possibleChild)
{
	if (parent.empty() || possibleChild.empty()) return false;
	if (::CompareStringOrdinal(parent.c_str(), static_cast<int>(parent.size()),
		possibleChild.c_str(), static_cast<int>(possibleChild.size()), TRUE) == CSTR_EQUAL)
		return true;
	std::wstring prefix(parent);
	if (prefix.back() != L'\\') prefix += L'\\';
	return possibleChild.size() > prefix.size() &&
		::CompareStringOrdinal(prefix.c_str(), static_cast<int>(prefix.size()),
			possibleChild.c_str(), static_cast<int>(prefix.size()), TRUE) == CSTR_EQUAL;
}

} // namespace


// CBatchDlg dialog

IMPLEMENT_DYNAMIC(CBatchDlg, CDialog)
CBatchDlg::CBatchDlg(CWnd* pParent /*=NULL*/)
	: CDialog(CBatchDlg::IDD, pParent)
	, m_bProcessSubdir(TRUE)
	, m_bExtractAll(TRUE)
	, m_strDirSrc(_T(""))
	, m_strDirDst(_T(""))
	, m_strDirExtract(_T(""))
	, m_strFormats(_T("*"))
	, m_nWorkers(1)
	, m_nMinExportValue(2048)
	, m_nMaxExportValue(200)
	, m_nMinExportUnit(modernexport::Bytes)
	, m_nMaxExportUnit(modernexport::MiB)
	, m_bAutoRepair(FALSE)
	, m_bRepairExisting(FALSE)
{
}

CBatchDlg::~CBatchDlg()
{
}

void CBatchDlg::DoDataExchange(CDataExchange* pDX)
{
	CDialog::DoDataExchange(pDX);
	DDX_Check(pDX, IDC_CHECK_SUBDIRS, m_bProcessSubdir);
	DDX_Text(pDX, IDC_EDIT_DIR_SRC, m_strDirSrc);
	DDX_Text(pDX, IDC_EDIT_DIR_DST, m_strDirDst);
	DDX_Text(pDX, IDC_EDIT_DIR_EXTRACT, m_strDirExtract);
	DDX_Text(pDX, IDC_EDIT_FORMATS, m_strFormats);
	DDX_Text(pDX, IDC_EDIT_WORKERS, m_nWorkers);
	DDV_MinMaxUInt(pDX, m_nWorkers, 1, 128);
	DDX_Text(pDX, IDC_EDIT_MIN_EXPORT_VALUE, m_nMinExportValue);
	DDX_Text(pDX, IDC_EDIT_EXPORT_LIMIT_MB, m_nMaxExportValue);
	DDX_CBIndex(pDX, IDC_COMBO_MIN_EXPORT_UNIT, m_nMinExportUnit);
	DDX_CBIndex(pDX, IDC_COMBO_MAX_EXPORT_UNIT, m_nMaxExportUnit);
	DDX_Check(pDX, IDC_CHECK_JPEG_AUTO_REPAIR, m_bAutoRepair);
	DDX_Check(pDX, IDC_CHECK_REPAIR_EXISTING, m_bRepairExisting);
}


BEGIN_MESSAGE_MAP(CBatchDlg, CDialog)
    ON_BN_CLICKED(IDC_BTN_VIDEO_RANGE, &CBatchDlg::OnVideoRange)
	ON_BN_CLICKED(IDC_BTN_DIR_SRC_BROWSE, &CBatchDlg::OnBnClickedBtnDirSrcBrowse)
	ON_BN_CLICKED(IDC_BTN_DIR_DST_BROWSE, &CBatchDlg::OnBnClickedBtnDirDstBrowse)
	ON_BN_CLICKED(IDC_BTN_DIR_EXTRACT_BROWSE, &CBatchDlg::OnBnClickedBtnDirExtractBrowse)
	ON_BN_CLICKED(IDC_BTN_FORMATS, &CBatchDlg::OnBnClickedBtnFormats)
	ON_BN_CLICKED(IDC_CHECK_REPAIR_EXISTING, &CBatchDlg::OnBnClickedRepairExisting)
END_MESSAGE_MAP()

BOOL CBatchDlg::OnInitDialog()
{
	CDialog::OnInitDialog();
	const TCHAR* const labels[] = { _T("Bytes (B)"), _T("KiB"), _T("MiB"), _T("GiB") };
	CComboBox* const minimum = static_cast<CComboBox*>(GetDlgItem(IDC_COMBO_MIN_EXPORT_UNIT));
	CComboBox* const maximum = static_cast<CComboBox*>(GetDlgItem(IDC_COMBO_MAX_EXPORT_UNIT));
	for (unsigned i = 0; i < 4; ++i) {
		minimum->AddString(labels[i]);
		maximum->AddString(labels[i]);
	}
	minimum->SetCurSel(m_nMinExportUnit);
	maximum->SetCurSel(m_nMaxExportUnit);
	return TRUE;
}


// CBatchDlg message handlers

void CBatchDlg::OnBnClickedRepairExisting()
{
	if (!UpdateData(TRUE)) return;
	GetDlgItem(IDC_BTN_FORMATS)->EnableWindow(!m_bRepairExisting);
    GetDlgItem(IDC_BTN_VIDEO_RANGE)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_CHECK_JPEG_AUTO_REPAIR)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_EDIT_FORMATS)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_EDIT_EXPORT_LIMIT_MB)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_EDIT_MIN_EXPORT_VALUE)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_COMBO_MIN_EXPORT_UNIT)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_COMBO_MAX_EXPORT_UNIT)->EnableWindow(!m_bRepairExisting);
}


void CBatchDlg::OnBnClickedBtnDirSrcBrowse()
{
	// Save fields first
	UpdateData(true);
	// Now request new path
	const CString strPath = BrowseBatchDirectory(L"Select input image folder", m_strDirSrc);
	if (!strPath.IsEmpty()) {
		m_strDirSrc = strPath;
		// Also default the output log directory to same as input
		m_strDirDst = strPath;
		UpdateData(false);
	}
}


void CBatchDlg::OnBnClickedBtnDirDstBrowse()
{
	// Save fields first
	UpdateData(true);
	// Now request new path
	const CString strPath = BrowseBatchDirectory(L"Select output log folder", m_strDirDst);
	if (!strPath.IsEmpty()) {
		m_strDirDst = strPath;
		UpdateData(false);
	}
}

void CBatchDlg::OnBnClickedBtnDirExtractBrowse()
{
	UpdateData(TRUE);
	const CString path = BrowseBatchDirectory(L"Select extracted image destination", m_strDirExtract);
	if (!path.IsEmpty()) {
		m_strDirExtract = path;
		UpdateData(FALSE);
	}
}

void CBatchDlg::OnBnClickedBtnFormats()
{
	UpdateData(TRUE);
	CFormatSelectDlg dlg(this);
	dlg.m_selection = m_strFormats;
	if (dlg.DoModal() == IDOK) {
		m_strFormats = dlg.m_selection;
		UpdateData(FALSE);
	}
}

void CBatchDlg::OnVideoRange()
{
    CVideoRangeDlg dlg(this);
    dlg.minimumValue=m_nVideoMinValue;dlg.maximumValue=m_nVideoMaxValue;
    dlg.minimumUnit=m_nVideoMinUnit;dlg.maximumUnit=m_nVideoMaxUnit;
    if(dlg.DoModal()==IDOK) {
        m_nVideoMinValue=dlg.minimumValue;m_nVideoMaxValue=dlg.maximumValue;
        m_nVideoMinUnit=dlg.minimumUnit;m_nVideoMaxUnit=dlg.maximumUnit;
    }
}

void CBatchDlg::OnOK()
{
	if (!UpdateData(TRUE))
		return;
	if (m_nMinExportUnit < 0 || m_nMaxExportUnit < 0 ||
		!modernexport::ValidUnit(m_nMinExportUnit) ||
		!modernexport::ValidUnit(m_nMaxExportUnit)) {
		AfxMessageBox(_T("Select a valid export size unit for both limits."));
		return;
	}
	const std::uint64_t minimumBytes = modernexport::ToBytes(
		m_nMinExportValue, m_nMinExportUnit);
	const std::uint64_t maximumBytes = modernexport::ToBytes(
		m_nMaxExportValue, m_nMaxExportUnit);
	if (!m_bRepairExisting && maximumBytes && minimumBytes > maximumBytes) {
		AfxMessageBox(_T("Minimum extracted file size cannot exceed the maximum."));
		return;
	}
    const auto videoMinimum=modernexport::ToBytes(m_nVideoMinValue,m_nVideoMinUnit);
    const auto videoMaximum=modernexport::ToBytes(m_nVideoMaxValue,m_nVideoMaxUnit);
    if(!m_bRepairExisting && videoMaximum && videoMinimum>videoMaximum) {
        AfxMessageBox(_T("Check the separate Video export range: minimum exceeds maximum."));return;
    }
	m_strDirSrc.Trim();
	m_strDirDst.Trim();
	m_strDirExtract.Trim();
	if (m_strDirSrc.IsEmpty() || m_strDirExtract.IsEmpty() ||
		(!m_bRepairExisting && m_strDirDst.IsEmpty())) {
		AfxMessageBox(m_bRepairExisting ?
			_T("JPEG Repair requires an input JPG folder and an extraction destination.") :
			_T("Select input, log and extraction directories."));
		return;
	}
	if (m_bRepairExisting && m_strDirDst.IsEmpty())
		m_strDirDst = m_strDirSrc; // Not used by repair; CSV goes to REPORTS.
	if (!m_bRepairExisting) {
		const std::wstring source = CanonicalBatchDirectory(m_strDirSrc);
		const std::wstring exportRoot = CanonicalBatchDirectory(m_strDirExtract);
		if (source.empty() || exportRoot.empty()) {
			AfxMessageBox(_T("Unable to resolve the input or extraction directory. Check that the paths are accessible."));
			return;
		}
		if (IsSameOrSubdirectory(source, exportRoot) ||
			IsSameOrSubdirectory(exportRoot, source)) {
			AfxMessageBox(_T("Input and extraction directories must not overlap (including junctions and symbolic links). Choose an independent output folder."));
			return;
		}
	}
	m_bExtractAll = TRUE; // Recovery is never optional, including damaged input.
	CDialog::OnOK();
}
