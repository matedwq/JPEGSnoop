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
	, m_nExportLimitMb(200)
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
	DDX_Text(pDX, IDC_EDIT_EXPORT_LIMIT_MB, m_nExportLimitMb);
	DDV_MinMaxUInt(pDX, m_nExportLimitMb, 0, 1048576);
	DDX_Check(pDX, IDC_CHECK_JPEG_AUTO_REPAIR, m_bAutoRepair);
	DDX_Check(pDX, IDC_CHECK_REPAIR_EXISTING, m_bRepairExisting);
}


BEGIN_MESSAGE_MAP(CBatchDlg, CDialog)
	ON_BN_CLICKED(IDC_BTN_DIR_SRC_BROWSE, &CBatchDlg::OnBnClickedBtnDirSrcBrowse)
	ON_BN_CLICKED(IDC_BTN_DIR_DST_BROWSE, &CBatchDlg::OnBnClickedBtnDirDstBrowse)
	ON_BN_CLICKED(IDC_BTN_DIR_EXTRACT_BROWSE, &CBatchDlg::OnBnClickedBtnDirExtractBrowse)
	ON_BN_CLICKED(IDC_BTN_FORMATS, &CBatchDlg::OnBnClickedBtnFormats)
	ON_BN_CLICKED(IDC_CHECK_REPAIR_EXISTING, &CBatchDlg::OnBnClickedRepairExisting)
END_MESSAGE_MAP()


// CBatchDlg message handlers

void CBatchDlg::OnBnClickedRepairExisting()
{
	if (!UpdateData(TRUE)) return;
	GetDlgItem(IDC_BTN_FORMATS)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_CHECK_JPEG_AUTO_REPAIR)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_EDIT_FORMATS)->EnableWindow(!m_bRepairExisting);
	GetDlgItem(IDC_EDIT_EXPORT_LIMIT_MB)->EnableWindow(!m_bRepairExisting);
}


void CBatchDlg::OnBnClickedBtnDirSrcBrowse()
{
	CFolderDialog	myFolderDlg(NULL);
	LPCITEMIDLIST	myItemIdList;
	CString			strPath;
	// Save fields first
	UpdateData(true);
	// Now request new path
	myFolderDlg.SetStartPath(m_strDirSrc);
	myItemIdList = myFolderDlg.BrowseForFolder(_T("Select input image folder"),0,0,false);
	strPath = myFolderDlg.GetPathName(myItemIdList);
	if (!strPath.IsEmpty()) {
		m_strDirSrc = strPath;
		// Also default the output log directory to same as input
		m_strDirDst = strPath;
		UpdateData(false);
	}
}


void CBatchDlg::OnBnClickedBtnDirDstBrowse()
{
	CFolderDialog	myFolderDlg(NULL);
	LPCITEMIDLIST	myItemIdList;
	CString			strPath;
	// Save fields first
	UpdateData(true);
	// Now request new path
	myFolderDlg.SetStartPath(m_strDirDst);
	myItemIdList = myFolderDlg.BrowseForFolder(_T("Select output log folder"),0,0,false);
	strPath = myFolderDlg.GetPathName(myItemIdList);
	if (!strPath.IsEmpty()) {
		m_strDirDst = strPath;
		UpdateData(false);
	}
}

void CBatchDlg::OnBnClickedBtnDirExtractBrowse()
{
	CFolderDialog folder(NULL);
	UpdateData(TRUE);
	folder.SetStartPath(m_strDirExtract);
	LPCITEMIDLIST selected = folder.BrowseForFolder(_T("Select extracted image destination"), 0, 0, false);
	CString path = folder.GetPathName(selected);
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

void CBatchDlg::OnOK()
{
	if (!UpdateData(TRUE))
		return;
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
	if (!m_bRepairExisting && m_strDirSrc.CompareNoCase(m_strDirExtract) == 0) {
		AfxMessageBox(_T("The extraction destination must be different from the input directory."));
		return;
	}
	m_bExtractAll = TRUE; // Recovery is never optional, including damaged input.
	CDialog::OnOK();
}
