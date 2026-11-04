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

// ==========================================================================
// CLASS DESCRIPTION:
// - JPEGsnoop main frame window
// - Splitter window
// - Status bar
//
// ==========================================================================


// MainFrm.h : interface of the CMainFrame class
//


#pragma once

#include <atomic>

#include "JPEGsnoopView.h"
#include "JPEGsnoopViewImg.h"


class CMainFrame : public CFrameWnd
{
	
protected: // create from serialization only
	CMainFrame();
	DECLARE_DYNCREATE(CMainFrame)

// Attributes
public:

// Operations
public:

// Overrides
public:
	virtual BOOL	PreCreateWindow(CREATESTRUCT& cs);
	virtual BOOL	OnCmdMsg(UINT nID, int nCode, void* pExtra, AFX_CMDHANDLERINFO* pHandlerInfo);
	void			SetBatchRunning(bool running);
	bool			IsBatchRunning() const;
	const std::atomic<bool>* BatchStopFlag() const { return &m_batchStopRequested; }

// Implementation
public:
	virtual			~CMainFrame();
#ifdef _DEBUG
	virtual void	AssertValid() const;
	virtual void	Dump(CDumpContext& dc) const;
#endif

private:
	int				FindMenuItem(CMenu* Menu, LPCTSTR MenuString);
protected:
	// Generated message map functions
	afx_msg int		OnCreate(LPCREATESTRUCT lpCreateStruct);
	afx_msg void	OnClose();
	afx_msg void	OnFileStopBatchprocess();
	afx_msg void	OnUpdateFileStopBatchprocess(CCmdUI* pCmdUI);
	afx_msg LRESULT OnBatchProgress(WPARAM wParam, LPARAM lParam);
	afx_msg LRESULT OnBatchFinished(WPARAM wParam, LPARAM lParam);
	virtual BOOL	OnCreateClient(LPCREATESTRUCT lpcs, CCreateContext* pContext);
	DECLARE_MESSAGE_MAP()
private:
	afx_msg void	OnSize(UINT nType, int cx, int cy);

private:
	// Splitter
	CSplitterWnd	m_mainSplitter;
	BOOL			m_bInitSplitter;
	bool			m_bBatchRunning;
	std::atomic<bool> m_batchStopRequested;
	CString			m_strTitleBeforeBatch;

protected:  // control bar embedded members
	CStatusBar		m_wndStatusBar;
	CToolBar		m_wndToolBar;

};


