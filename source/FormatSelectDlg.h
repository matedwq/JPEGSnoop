// Image format selection UI for the modern batch processing workflow.
// Based on JPEGsnoop (GPL-2.0-or-later); modifications are distributed
// under the same license as the upstream project.
#pragma once

#include "resource.h"

class CFormatSelectDlg : public CDialog
{
	DECLARE_DYNAMIC(CFormatSelectDlg)

public:
	explicit CFormatSelectDlg(CWnd* parent = NULL);
	virtual ~CFormatSelectDlg();
	CString m_selection; // "*" = all; otherwise comma-separated extensions

protected:
	enum { IDD = IDD_FORMATSELECTDLG };
	CCheckListBox m_lists[3];
	virtual BOOL OnInitDialog();
	virtual void DoDataExchange(CDataExchange* data);
	virtual void OnOK();
	afx_msg void OnAllToggle();
	afx_msg void OnSelectAll();
	afx_msg void OnSelectNone();
    afx_msg void OnGroupSelect(UINT id);
	DECLARE_MESSAGE_MAP()
};
