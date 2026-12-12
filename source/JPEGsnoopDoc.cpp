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

// JPEGsnoopDoc.cpp : implementation of the CJPEGsnoopDoc class
//

#include "stdafx.h"
#include "JPEGsnoop.h"

#include "JPEGsnoopDoc.h"
#include "MainFrm.h"
#include "BatchNotifications.h"
#include "BatchActiveStages.h"
#include "JpegCarver.h"
#include "JpegIntegrity.h"
#include "JpegRepair.h"
#include "JpegPerformance.h"
#include "PngRecovery.h"  // PNG/APNG module; JPEG decoders remain unchanged.
#include "WebpRecovery.h" // Independent WebP module; no JPEG/PNG decoder changes.
#include "TiffDngRecovery.h" // Independent TIFF/BigTIFF/DNG module.
#include "CameraRawRecovery.h" // Independent camera RAW forensic module.
#include "HeifAvifRecovery.h" // Independent HEIC/HEIF/AVIF ISO BMFF module.
#include "VideoRecovery.h"
#include "ExtraImageRecovery.h" // GIF/BMP/PSD/PSB/JPEG 2000/JPEG XL module.
#include "UnifiedSignatureScanner.h" // Shared conservative candidate index.
#include "ExportSizeRange.h"
#include "SafeExport.h"
#include "LegacyLargeInput.h"
#include <memory>
#include <exception>
#include <atomic>
#include <vector>
#include <mutex>
#include <cstdio>
#include <cstring>
#include <string>
#include <cerrno>
#include <chrono>
#include <stdexcept>
#include "CntrItem.h"

#include "OffsetDlg.h"
#include "DbSubmitDlg.h"
#include "NoteDlg.h"
#include "OverlayBufDlg.h"
#include "LookupDlg.h"
#include "ExportDlg.h"
#include "DecodeDetailDlg.h"
#include "ExportTiffDlg.h"

//#include "OperationDlg.h"

#include "General.h"

#include "FileTiff.h"



#ifdef _DEBUG
#define new DEBUG_NEW
#endif


// CJPEGsnoopDoc

IMPLEMENT_DYNCREATE(CJPEGsnoopDoc, CRichEditDoc)

BEGIN_MESSAGE_MAP(CJPEGsnoopDoc, CRichEditDoc)
	// Enable default OLE container implementation
	ON_COMMAND(ID_OLE_EDIT_LINKS, CRichEditDoc::OnEditLinks)
	ON_UPDATE_COMMAND_UI(ID_OLE_EDIT_LINKS, CRichEditDoc::OnUpdateEditLinksMenu)
	ON_UPDATE_COMMAND_UI_RANGE(ID_OLE_VERB_FIRST, ID_OLE_VERB_LAST, CRichEditDoc::OnUpdateObjectVerbMenu)

	ON_COMMAND(ID_FILE_SAVE_AS, OnFileSaveAs)
	//ON_COMMAND(ID_FILE_OPENIMAGE, OnFileOpenimage)
	ON_COMMAND(ID_FILE_OFFSET, OnFileOffset)
	ON_COMMAND(ID_FILE_REPROCESS, OnFileReprocess)
	ON_COMMAND(ID_TOOLS_ADDCAMERATODB, OnToolsAddcameratodb)
	ON_COMMAND(ID_TOOLS_SEARCHFORWARD, OnToolsSearchforward)
	ON_COMMAND(ID_TOOLS_SEARCHREVERSE, OnToolsSearchreverse)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_ADDCAMERATODB, OnUpdateToolsAddcameratodb)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_SEARCHFORWARD, OnUpdateToolsSearchforward)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_SEARCHREVERSE, OnUpdateToolsSearchreverse)

	ON_COMMAND_RANGE(ID_PREVIEW_RGB,ID_PREVIEW_CR,OnPreviewRng)
	ON_UPDATE_COMMAND_UI_RANGE(ID_PREVIEW_RGB,ID_PREVIEW_CR,OnUpdatePreviewRng)

	ON_COMMAND_RANGE(ID_IMAGEZOOM_ZOOMIN,ID_IMAGEZOOM_800,OnZoomRng)
	ON_UPDATE_COMMAND_UI_RANGE(ID_IMAGEZOOM_ZOOMIN,ID_IMAGEZOOM_800,OnUpdateZoomRng)


	ON_COMMAND(ID_TOOLS_SEARCHEXECUTABLEFORDQT, OnToolsSearchexecutablefordqt)
	ON_UPDATE_COMMAND_UI(ID_FILE_REPROCESS, OnUpdateFileReprocess)
	ON_UPDATE_COMMAND_UI(ID_FILE_SAVE_AS, OnUpdateFileSaveAs)
	ON_COMMAND(ID_TOOLS_EXTRACTEMBEDDEDJPEG, OnToolsExtractembeddedjpeg)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_EXTRACTEMBEDDEDJPEG, OnUpdateToolsExtractembeddedjpeg)
	ON_COMMAND(ID_TOOLS_FILEOVERLAY, OnToolsFileoverlay)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_FILEOVERLAY, OnUpdateToolsFileoverlay)
	ON_COMMAND(ID_TOOLS_LOOKUPMCUOFFSET, OnToolsLookupmcuoffset)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_LOOKUPMCUOFFSET, OnUpdateToolsLookupmcuoffset)
	ON_COMMAND(ID_OVERLAYS_MCUGRID, OnOverlaysMcugrid)
	ON_UPDATE_COMMAND_UI(ID_OVERLAYS_MCUGRID, OnUpdateOverlaysMcugrid)



	ON_UPDATE_COMMAND_UI(ID_INDICATOR_YCC, OnUpdateIndicatorYcc)
	ON_UPDATE_COMMAND_UI(ID_INDICATOR_MCU, OnUpdateIndicatorMcu)
	ON_UPDATE_COMMAND_UI(ID_INDICATOR_FILEPOS, OnUpdateIndicatorFilePos)
	ON_COMMAND(ID_SCANSEGMENT_DETAILEDDECODE, OnScansegmentDetaileddecode)
	ON_UPDATE_COMMAND_UI(ID_SCANSEGMENT_DETAILEDDECODE, OnUpdateScansegmentDetaileddecode)
	ON_COMMAND(ID_TOOLS_EXPORTTIFF, OnToolsExporttiff)
	ON_UPDATE_COMMAND_UI(ID_TOOLS_EXPORTTIFF, OnUpdateToolsExporttiff)
END_MESSAGE_MAP()


// CJPEGsnoopDoc construction/destruction

// Constructor allocates dynamic structures and resets state
CJPEGsnoopDoc::CJPEGsnoopDoc()
: m_pView(NULL)
{
	m_batchInteractiveSaved = false;

	// Ideally this would be passed by constructor, but simply access
	// directly for now.
	CJPEGsnoopApp*	pApp;
	pApp = (CJPEGsnoopApp*)AfxGetApp();
	ASSERT(pApp);
    m_pAppConfig = pApp->m_pAppConfig;
	ASSERT(m_pAppConfig);

	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::CJPEGsnoopDoc() Begin"));

	// Allocate the processing core
	m_pCore = new CJPEGsnoopCore;
	ASSERT(m_pCore);
	if (!m_pCore) {
		AfxMessageBox(_T("ERROR: Not enough memory for Processing Core"));
		exit(1);
	}

	// Setup link to CDocument for document log
	ASSERT(glb_pDocLog);
	glb_pDocLog->SetDoc(this);
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::CJPEGsnoopDoc() Checkpoint 1"));
	
    // Reset all members
	Reset();

	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::CJPEGsnoopDoc() Checkpoint 5"));

	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::CJPEGsnoopDoc() End"));
}

// Cleanup all of the allocated classes
CJPEGsnoopDoc::~CJPEGsnoopDoc()
{

	if (m_pCore != NULL) {
		delete m_pCore;
		m_pCore = NULL;
	}

	// Sever link to CDocument in log
	ASSERT(glb_pDocLog);
	glb_pDocLog->SetDoc(NULL);

}

// Reset is only called by the constructor, New and Open
// - Clear all major document state
// - Clear log
//
void CJPEGsnoopDoc::Reset()
{
	// Reset all members
	m_pFile = NULL;
	m_lFileSize = 0L;

	// No log data available until we open & process a file
	m_strPathNameOpened = _T("");

	// Indicate to JFIF ProcessFile() that document has changed
	// and that the scan decode needs to be redone if it
	// is to be displayed.
	m_pCore->J_ImgSrcChanged();

	// Clean up the quick log
	glb_pDocLog->Clear();

}

// NOTE
// Currently, the status bar assignment is done in both the
// OnNewDocument() and OnOpenDocument(). There is probably a
// single entrypoint that would be more suitable to use (one
// that guarantees that the window has been created, not in
// the constructor).


// Main entry point for creation of a new document
BOOL CJPEGsnoopDoc::OnNewDocument()
{
	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::OnNewDocument() Start"));
	if (!CRichEditDoc::OnNewDocument())
		return FALSE;

	// TODO: add reinitialization code here
	// (SDI documents will reuse this document)
	Reset();

	// ---------------------------------------
	// Get the status bar and configure the decoder to link up to it
	CStatusBar* pStatBar;
	pStatBar = GetStatusBar();

	// Hook up the status bar
	m_pCore->J_SetStatusBar(pStatBar);
	m_pCore->I_SetStatusBar(pStatBar);
	// ---------------------------------------

	if (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopDoc::OnNewDocument() End"));

	return TRUE;
}

// Default CreateClientItem() implementation
CRichEditCntrItem* CJPEGsnoopDoc::CreateClientItem(REOBJECT* preo) const
{
	return new CJPEGsnoopCntrItem(preo, const_cast<CJPEGsnoopDoc*>(this));
}




// CJPEGsnoopDoc serialization
//
// NOTE:
// - This is called during the standard OnOpenDocument() and presumably
//   OnSaveDocument(). Currently it is not implemented.
//
void CJPEGsnoopDoc::Serialize(CArchive& ar)
{
	if (ar.IsStoring())
	{
		// TODO: add storing code here
	}
	else
	{
		// TODO: add loading code here
	}

	// Calling the base class CRichEditDoc enables serialization
	//  of the container document's COleClientItem objects.
	// TODO: set CRichEditDoc::m_bRTF = FALSE if you are serializing as text
	CRichEditDoc::Serialize(ar);
}


// CJPEGsnoopDoc diagnostics

#ifdef _DEBUG
void CJPEGsnoopDoc::AssertValid() const
{
	CRichEditDoc::AssertValid();
}

void CJPEGsnoopDoc::Dump(CDumpContext& dc) const
{
	CRichEditDoc::Dump(dc);
}
#endif //_DEBUG


// CJPEGsnoopDoc commands


// Add a line to the end of the log
//
// PRE:
// - m_pView (view from RichEdit must already be established)
//
int CJPEGsnoopDoc::AppendToLog(CString strTxt, COLORREF sColor)
{

	ASSERT(m_pView);
	if (!m_pView) return -1;
	CRichEditCtrl* pCtrl = &m_pView->GetRichEditCtrl();
	ASSERT(pCtrl);
	if (!pCtrl) return -1;
	int nOldLines = 0, nNewLines = 0, nScroll = 0;
	long nInsertionPoint = 0;
	CHARFORMAT cf;

	// Save number of lines before insertion of new text
	nOldLines = pCtrl->GetLineCount();
	// Initialize character format structure
	cf.cbSize = sizeof(CHARFORMAT);
	cf.dwMask = CFM_COLOR;
	cf.dwEffects = 0; // To disable CFE_AUTOCOLOR
	cf.crTextColor = sColor;
	// Set insertion point to end of text
	nInsertionPoint = pCtrl->GetWindowTextLength();
	pCtrl->SetSel(nInsertionPoint, -1);
	// Set the character format
	pCtrl->SetSelectionCharFormat(cf);
	// Replace selection. Because we have nothing 
	// selected, this will simply insert
	// the string at the current caret position.
	pCtrl->ReplaceSel(strTxt);
	// Get new line count
	nNewLines = pCtrl->GetLineCount();
	// Scroll by the number of lines just inserted
	nScroll = nNewLines - nOldLines;
	//pCtrl->LineScroll(nScroll);

	// **********************************************************
	// Very important that we mark the RichEdit log as not
	// being modified. Otherwise we will be asked to save
	// changes... If the user hit Yes, they may overwrite their
	// image file with the log file!
	SetModifiedFlag(false); // Mark as not modified
	// **********************************************************

	return 0;
}

// Call RedrawWindow() on RichEdit window
void CJPEGsnoopDoc::RedrawLog()
{
	ASSERT(m_pView);
	if (!m_pView) return;
	CRichEditCtrl* pCtrl = &m_pView->GetRichEditCtrl();
	ASSERT(pCtrl);

	pCtrl->RedrawWindow();
}

// Transfer the contents of the QuickLog buffer to the RichEdit control
// for display.
//
// In command-line nogui mode we skip this step as there may not be a
// RichEdit control assigned (m_pView will be NULL). Instead, we will
// later call DoLogSave() to release the buffer.
//
// PRE:
// - m_pView (view from RichEdit must already be established)
//
int CJPEGsnoopDoc::InsertQuickLog()
{

	// Assume we are in GUI mode
	if (!theApp.m_pAppConfig->bGuiMode) {
		ASSERT(false);
		return 0;
	}

	ASSERT(m_pView);
	if (!m_pView) return -1;
	CRichEditCtrl* pCtrl = &m_pView->GetRichEditCtrl();
	ASSERT(pCtrl);
	if (!pCtrl) return -1;
	int nOldLines = 0, nNewLines = 0, nScroll = 0;
	long nInsertionPoint = 0;


	CHARFORMAT cf;

	// Save number of lines before insertion of new text
	nOldLines = pCtrl->GetLineCount();


	// Set insertion point to end of text
	nInsertionPoint = pCtrl->GetWindowTextLength();
	pCtrl->SetSel(nInsertionPoint, -1);


	// Replace selection. Because we have nothing 
	// selected, this will simply insert
	// the string at the current caret position.


	pCtrl->SetRedraw(false);
	unsigned nQuickLines = glb_pDocLog->GetNumLinesLocal();
	COLORREF nCurCol = RGB(0,0,0);
	COLORREF nLastCol = RGB(255,255,255);

	for (unsigned nLine=0;nLine<nQuickLines;nLine++)
	{
		CString		strTxt;
		COLORREF	sCol;
		glb_pDocLog->GetLineLogLocal(nLine,strTxt,sCol);
		nCurCol = sCol;

		if (nCurCol != nLastCol) {
			// Initialize character format structure
			cf.cbSize = sizeof(CHARFORMAT);
			cf.dwMask = CFM_COLOR;
			cf.dwEffects = 0; // To disable CFE_AUTOCOLOR
			cf.crTextColor = nCurCol;
			// Set the character format
			pCtrl->SetSelectionCharFormat(cf);
		}
		pCtrl->ReplaceSel(strTxt);

	}
	pCtrl->SetRedraw(true);
	pCtrl->RedrawWindow();
 
	// Empty the quick log since we've used it now
	glb_pDocLog->Clear();
  
	// Get new line count
	nNewLines = pCtrl->GetLineCount();
	// Scroll by the number of lines just inserted
	nScroll = nNewLines - nOldLines;
	//pCtrl->LineScroll(nScroll);

	// Scroll to the top of the window
	pCtrl->LineScroll(-nNewLines);

	// **********************************************************
	// Very important that we mark the RichEdit log as not
	// being modified. Otherwise we will be asked to save
	// changes... If the user hit Yes, they may overwrite their
	// image file with the log file!
	SetModifiedFlag(false); // Mark as not modified
	// **********************************************************

	return 0;
}

// Save the view pointer (from View init)
void CJPEGsnoopDoc::SetupView(CRichEditView* pView)
{
	m_pView = pView;
}

// ***************************************

// Fetch a pointer to the frame's status bar
//
// RETURN:
// - Pointer to the main frame's status bar
//
CStatusBar* CJPEGsnoopDoc::GetStatusBar()
{
	CWnd *pMainWnd = AfxGetMainWnd();
	if (!pMainWnd) return NULL;

	if (pMainWnd->IsKindOf(RUNTIME_CLASS(CFrameWnd)))
	{
		CWnd* pMessageBar = ((CFrameWnd*)pMainWnd)->GetMessageBar();
		return DYNAMIC_DOWNCAST(CStatusBar,pMessageBar);
	}
	else
		return DYNAMIC_DOWNCAST(CStatusBar,pMainWnd->GetDescendantWindow(AFX_IDW_STATUS_BAR));
}

// NOTE:
// - When calling AnalyzeClose() from CDocument, may need to address the following:
//     // Mark the doc as clean so that we don't get questioned to save anytime
//     // we change the file or quit.
//     SetModifiedFlag(false);


// Read a line from the current opened file (m_pFile)
// UNUSED
BOOL CJPEGsnoopDoc::ReadLine(CString& strLine,
							 int nLength,
							 LONG lOffset /* = -1L */)
{
	ULONGLONG lPosition;

	if (lOffset != -1L)
		lPosition = m_pFile->Seek(lOffset,CFile::begin);
	else
		lPosition = m_pFile->GetPosition();

	if (lPosition == -1L)
	{
		TRACE2("CJPEGsnoopDoc::ReadLine returns FALSE Seek (%8.8lX, %8.8lX)\n",
			lOffset, lPosition);
		return FALSE;
	}

	BYTE* pszBuffer = new BYTE[nLength];
	if (!pszBuffer) {
		AfxMessageBox(_T("ERROR: Not enough memory for Document ReadLine"));
		exit(1);
	}

	int nReturned = m_pFile->Read(pszBuffer, nLength);
	
	// The Read is supposed to only return a maximum of nLength bytes
	// This check helps avoid a Read Overrun Code Analysis warning below
	//   warning : C6385: Reading invalid data from 'pszBuffer':  the readable size
	//   is 'nLength*1' bytes, but '2' bytes may be read.
	if (nReturned > nLength) {
		return FALSE;
	}

	if (nReturned <= 0)
	{
		TRACE2("CJPEGsnoopDoc::ReadLine returns FALSE Read (%d, %d)\n",
			nLength,
			nReturned);
		if (pszBuffer) {
			delete [] pszBuffer;
		}
		return FALSE;
	}

	CString strTemp;
	CString strCharsIn;

	strTemp.Format(_T("%8.8I64X - "), lPosition);
	strLine = strTemp;

	for (int nIndex = 0; nIndex < nReturned; nIndex++)
	{
		if (nIndex == 0)
			strTemp.Format(_T("%2.2X"), pszBuffer[nIndex]);
		else if (nIndex %16 == 0)
			strTemp.Format(_T("=%2.2X"), pszBuffer[nIndex]);
		else if (nIndex %8 == 0)
			strTemp.Format(_T("-%2.2X"), pszBuffer[nIndex]);
		else
			strTemp.Format(_T(" %2.2X"), pszBuffer[nIndex]);

		if (_istprint(pszBuffer[nIndex]))
			strCharsIn += pszBuffer[nIndex];
		else
			strCharsIn += _T('.');
		strLine += strTemp;	
	}

	if (nReturned < nLength)
	{
		CString strPadding(_T(' '),3*(nLength-nReturned));
		strLine += strPadding;
	}

	strLine += _T("  ");
	strLine += strCharsIn;

	if (pszBuffer) {
		delete [] pszBuffer;
	}

	return TRUE;
}


// --------------------------------------------------------------------
// --- START OF BATCH PROCESSING
// --------------------------------------------------------------------



// The root of the batch recursion. It simply jumps into the
// recursion loop but initializes the search to start with an
// empty search result.
//
// INPUT:
// - strBatchDir		The root folder of the batch process
// - bRecSubdir			Flag to descend recursively into sub-directories
// - bExtractAll		Flag to extract all JPEGs from files
//
namespace {

struct BatchWorkerContext
{
	HWND notifyWindow;
	const std::atomic<bool>* stopRequested;
	CString inputDirectory;
	CString logDirectory;
	CString extractDirectory;
	CString formats;
	bool recurse;
	unsigned workers;
	std::uint64_t minExportBytes;
	std::uint64_t maxExportBytes;
    std::uint64_t videoMinBytes=modernvideo::DefaultMinimum;
    std::uint64_t videoMaxBytes=modernvideo::DefaultMaximum;
	bool autoRepair;
	bool repairExisting;
};

// The upstream decoder was single-instance because its log and config were
// global. Give each worker thread its own instances instead. The shared
// signature database stays read-only while the GUI blocks editing commands.
struct DecoderThreadScope
{
	CSnoopConfig config;
	CDocLog log;
	CSnoopConfig* previousConfig;
	CDocLog* previousLog;

	DecoderThreadScope()
		: config(*theApp.m_pAppConfig), previousConfig(glb_workerConfig),
		  previousLog(glb_pDocLog)
	{
		config.bInteractive = false;
		// Batch exports use the marker pass and original source spans.
		// Skip only the legacy Huffman/IDCT preview pass; WIC integrity and
		// Repair still run independently. This is a worker-local config copy.
		config.bDecodeScanImg = false;
		// The legacy JPEG decoder still extracts every candidate, but no
		// longer accumulates an unused per-file TXT journal in worker RAM.
		log.Disable();
		glb_workerConfig = &config;
		glb_pDocLog = &log;
	}
	~DecoderThreadScope()
	{
		glb_pDocLog = previousLog;
		glb_workerConfig = previousConfig;
	}
};

// Exactly the same filesystem operation as CJPEGsnoopCore::BuildDirPath,
// without constructing the entire legacy JPEG parser to create folders for
// PNG/RAW/HEIF-only batches.
void BuildBatchDirectoryPath(const CString& outputFile)
{
	std::vector<TCHAR> path(static_cast<std::size_t>(outputFile.GetLength()) + 1, 0);
	_tcscpy_s(path.data(), path.size(), static_cast<LPCTSTR>(outputFile));
	::PathRemoveFileSpec(path.data());
	::SHCreateDirectoryEx(NULL, path.data(), NULL);
}

void PostBatchProgress(HWND window, unsigned current, unsigned total,
	const CString& file, bool finishedFile, bool diagnostic = false,
    const CString& activeStage = CString())
{
	std::unique_ptr<CBatchProgressNotice> notice(new CBatchProgressNotice);
	notice->current = current;
	notice->total = total;
	notice->finishedFile = finishedFile;
	notice->diagnostic = diagnostic;
	notice->filename = file;
    notice->activeStage = activeStage;
	if (::PostMessage(window, WM_JPEGSNOOP_BATCH_PROGRESS, 0,
		reinterpret_cast<LPARAM>(notice.get())))
		notice.release();
}

struct BatchPool
{
    BatchActiveStages<CString> activeStages;
	BatchWorkerContext& job;
	CJPEGsnoopCore& catalog;
	unsigned total;
	bool extractJpg;
	bool extractPng;
	bool extractApng;
	bool extractWebp;
	bool extractTiff;
	bool extractDng;
	std::vector<std::string> rawFormats;
	std::vector<std::string> heifFormats;
	std::vector<std::string> extraFormats;
    std::vector<std::string> videoFormats;
    modernvideo::ExactIndex videoIndex;
    std::mutex videoMutex;
    FILE* videoManifest=nullptr;
    bool videoManifestFailed=false;
    std::atomic<std::uint64_t> videoStreams{0},videoParts{0},videoReused{0},videoSkipped{0};
	std::mutex unifiedReportMutex;
	FILE* unifiedReport;
	CString unifiedReportPath;
	std::atomic<unsigned> unifiedScanned;
	std::atomic<unsigned> unifiedFallbacks;
	std::atomic<unsigned> unifiedBypasses;
	std::atomic<unsigned> next;
	std::atomic<unsigned> finished;
	std::atomic<unsigned> failures;
	std::atomic<std::uint64_t> jpegSizeSkippedModern;
	std::atomic<std::uint64_t> jpegSizeSkippedLegacy;
	std::atomic<std::uint64_t> otherSizeSkipped;
	std::atomic<std::uint64_t> repairedSizeSkipped;
	std::atomic<DWORD> lastNotice;
	std::atomic<DWORD> lastStageNotice;
	std::atomic<unsigned> integrityChecked;
	std::atomic<unsigned> integrityPassed;
	std::atomic<unsigned> repairAttempted;
	std::atomic<unsigned> repairSaved;
	std::atomic<unsigned> repairRejected;
	std::mutex integrityReportMutex;
	FILE* integrityReport;
	CString integrityReportPath;
	std::mutex recoveryReportMutex;
	FILE* recoveryReport;
	CString recoveryReportPath;
	std::mutex performanceMutex;
	FILE* performanceReport;
	CString performanceReportPath;
	FILE* manifestReport;
	CString manifestReportPath;
	unsigned manifestRowsWritten;
	std::uint64_t manifestInputBytes;
	std::uint64_t manifestSkippedPng;
	std::uint64_t manifestSkippedWebp;
	std::uint64_t manifestSkippedTiff;
	std::uint64_t manifestSkippedRaw;
	std::uint64_t manifestSkippedHeif;
	std::uint64_t manifestSkippedExtra;
	std::mutex pngReportMutex;
	FILE* pngReport;
	CString pngReportPath;
	std::atomic<unsigned> pngChecked;
	std::atomic<unsigned> pngRepaired;
	std::atomic<unsigned> pngExtracted;
	std::atomic<unsigned> apngExtracted;
	std::mutex webpReportMutex;
	FILE* webpReport;
	CString webpReportPath;
	std::atomic<unsigned> webpChecked;
	std::atomic<unsigned> webpExtracted;
	std::atomic<unsigned> webpAnimated;
	std::atomic<unsigned> webpRepaired;
	std::mutex tiffReportMutex;
	FILE* tiffReport;
	CString tiffReportPath;
	std::atomic<unsigned> tiffExtracted;
	std::atomic<unsigned> dngExtracted;
	std::atomic<unsigned> tiffChecked;
	std::atomic<unsigned> tiffRepaired;
	std::mutex rawReportMutex;
	FILE* rawReport;
	CString rawReportPath;
	std::atomic<unsigned> rawExtracted;
	std::atomic<unsigned> rawChecked;
	std::atomic<unsigned> rawRepaired;
	std::mutex heifReportMutex;
	FILE* heifReport;
	CString heifReportPath;
	std::atomic<unsigned> heifExtracted;
	std::atomic<unsigned> heifChecked;
	std::atomic<unsigned> heifRepaired;
	std::mutex extraReportMutex;
	FILE* extraReport;
	CString extraReportPath;
	std::atomic<unsigned> extraExtracted;
	std::atomic<unsigned> extraChecked;
	std::atomic<unsigned> extraRepaired;
    safeexport::ExactContentIndex jpeg2000Index;
    std::atomic<std::uint64_t> jpeg2000Duplicates{0};
    std::atomic<unsigned> unverifiedCopies{0};
    std::mutex auditMutex;
    FILE* jpeg2000Journal = nullptr;
    FILE* issueJournal = nullptr;
    bool jpeg2000JournalFailed = false;
    bool issueJournalFailed = false;
	unsigned startedWorkers;
	unsigned measuredFiles;
	unsigned modernExtracted;
	unsigned legacyExtracted;
	unsigned measuredRepaired;
	double measuredCpuMs;
	double measuredWallMs;
	double modernMs;
	double legacyMs;
	double indexMs;
	double pngMs;
	double webpMs;
	double tiffMs;
	double rawMs;
	double heifMs;
	double extraMs;
	double legacyInitialMs;
	double legacySearchMs;
	double legacyParseMs;
	double legacyExportMs;
	double legacyLogMs;
	std::uint64_t legacySearchCalls;
	std::uint64_t legacyParseCalls;
	std::uint64_t legacySignatureSkipBytes;
	double integrityMs;
	double jpegIntegrityMs;
	double pngIntegrityMs;
	double webpIntegrityMs;
	double tiffIntegrityMs;
	double rawIntegrityMs;
	double heifIntegrityMs;
	double extraIntegrityMs;
	double repairMs;

	BatchPool(BatchWorkerContext& owner, CJPEGsnoopCore& core)
		: job(owner), catalog(core), total(core.GetBatchFileCount()),
		  extractJpg(false), extractPng(false), extractApng(false), extractWebp(false),
		  extractTiff(false), extractDng(false),
		  unifiedReport(NULL), unifiedScanned(0), unifiedFallbacks(0),
		  unifiedBypasses(0),
		  next(0), finished(0), failures(0),
		  jpegSizeSkippedModern(0), jpegSizeSkippedLegacy(0),
		  otherSizeSkipped(0), repairedSizeSkipped(0), lastNotice(0), lastStageNotice(0),
		  integrityChecked(0), integrityPassed(0), repairAttempted(0),
		  repairSaved(0), repairRejected(0), integrityReport(NULL),
		  recoveryReport(NULL), performanceReport(NULL), manifestReport(NULL),
		  manifestRowsWritten(0), manifestInputBytes(0),
		  manifestSkippedPng(0), manifestSkippedWebp(0),
		  manifestSkippedTiff(0), manifestSkippedRaw(0),
		  manifestSkippedHeif(0), manifestSkippedExtra(0), pngReport(NULL),
		  pngChecked(0), pngRepaired(0), pngExtracted(0), apngExtracted(0),
		  webpReport(NULL), webpChecked(0), webpExtracted(0),
		  webpAnimated(0), webpRepaired(0), tiffReport(NULL),
		  tiffExtracted(0), dngExtracted(0), tiffChecked(0), tiffRepaired(0),
		  rawReport(NULL), rawExtracted(0), rawChecked(0), rawRepaired(0),
		  heifReport(NULL), heifExtracted(0), heifChecked(0), heifRepaired(0),
		  extraReport(NULL), extraExtracted(0), extraChecked(0), extraRepaired(0),
		  startedWorkers(0),
		  measuredFiles(0), modernExtracted(0), legacyExtracted(0),
		  measuredRepaired(0), measuredCpuMs(0), measuredWallMs(0),
		  modernMs(0), legacyMs(0), indexMs(0), pngMs(0), webpMs(0),
		  tiffMs(0), rawMs(0), heifMs(0), extraMs(0),
		  legacyInitialMs(0), legacySearchMs(0),
		  legacyParseMs(0), legacyExportMs(0), legacyLogMs(0),
		  legacySearchCalls(0), legacyParseCalls(0),
		  legacySignatureSkipBytes(0), integrityMs(0),
		  jpegIntegrityMs(0), pngIntegrityMs(0), webpIntegrityMs(0),
		  tiffIntegrityMs(0), rawIntegrityMs(0), heifIntegrityMs(0),
		  extraIntegrityMs(0), repairMs(0) {}
	~BatchPool() {
        if(videoManifest)std::fclose(videoManifest);
		if (integrityReport) std::fclose(integrityReport);
		if (recoveryReport) std::fclose(recoveryReport);
		if (performanceReport) std::fclose(performanceReport);
		if (manifestReport) std::fclose(manifestReport);
		if (pngReport) std::fclose(pngReport);
		if (webpReport) std::fclose(webpReport);
		if (tiffReport) std::fclose(tiffReport);
		if (rawReport) std::fclose(rawReport);
		if (heifReport) std::fclose(heifReport);
		if (extraReport) std::fclose(extraReport);
			if (jpeg2000Journal) std::fclose(jpeg2000Journal);
			if (issueJournal) std::fclose(issueJournal);
		if (unifiedReport) std::fclose(unifiedReport);
	}
};

std::uint64_t ExportLimitBytes(const BatchPool& pool)
{
	return pool.job.maxExportBytes;
}

std::uint64_t ExportMinBytes(const BatchPool& pool)
{
	return pool.job.minExportBytes;
}

// Index construction reads the input once. Below the adaptive threshold the
// original full scanners are cheaper; above it, one index avoids repeatedly
// reading entire signature-free files across multiple image families.
// A null/failed index always leaves all original full scanners enabled.
bool ShouldBuildSignatureIndex(const BatchPool& pool, std::uint64_t inputBytes)
{
	const unsigned selectedFamilies =
		(pool.extractJpg ? 1u : 0u) +
		(pool.extractPng || pool.extractApng ? 1u : 0u) +
		(pool.extractWebp ? 1u : 0u) +
		(pool.extractTiff || pool.extractDng ? 1u : 0u) +
		(!pool.rawFormats.empty() ? 1u : 0u) +
		(!pool.heifFormats.empty() ? 1u : 0u) +
		(!pool.extraFormats.empty() ? 1u : 0u);
	if (selectedFamilies < 2) return false;
	const std::uint64_t minimumBytes = selectedFamilies >= 4 ?
		512ULL * 1024 : selectedFamilies >= 3 ?
		1024ULL * 1024 : 8ULL * 1024 * 1024;
	return inputBytes >= minimumBytes;
}

std::string ToUtf8(const CString& value)
{
	const int required = ::WideCharToMultiByte(CP_UTF8, 0, value, value.GetLength(),
		NULL, 0, NULL, NULL);
	if (required <= 0) return std::string();
	std::string output(static_cast<std::size_t>(required), '\0');
	::WideCharToMultiByte(CP_UTF8, 0, value, value.GetLength(), &output[0],
		required, NULL, NULL);
	return output;
}

std::string QuoteCsv(const std::string& value)
{
	std::string result = "\"";
	for (std::size_t i = 0; i < value.size(); ++i) {
		if (value[i] == '"') result += "\"\"";
		else if (value[i] == '\r' || value[i] == '\n') result += ' ';
		else result += value[i];
	}
	return result + '"';
}

// Per-file timing is deliberately independent of the worker's GUI progress.
// Wall-clock stages are *inclusive*, and a batch sum across parallel workers
// may exceed actual batch wall time. CPU time is Windows user+kernel thread
// time, not estimated from AVX2 instruction counts or wall-clock duration.
struct BatchPerformance
{
	CString file;
	CString errorDetail;
	std::string indexMode = "DIRECT_SCAN";
	unsigned index = 0;
	DWORD threadId = 0;
	std::uint64_t inputBytes = 0;
	std::uint64_t modernBytes = 0;
	std::uint64_t candidates = 0;
	std::uint64_t rejected = 0;
	unsigned modernFiles = 0;
	unsigned legacyFiles = 0;
	unsigned pngFiles = 0;
	unsigned apngFiles = 0;
	unsigned webpFiles = 0;
	unsigned tiffFiles = 0;
	unsigned dngFiles = 0;
	unsigned rawFiles = 0;
	unsigned heifFiles = 0;
	unsigned extraFiles = 0;
	unsigned recoveredCopies = 0;
	std::uint64_t skippedModern = 0;
	std::uint64_t skippedLegacy = 0;
	std::uint64_t skippedPng = 0;
	std::uint64_t skippedWebp = 0;
	std::uint64_t skippedTiff = 0;
	std::uint64_t skippedRaw = 0;
	std::uint64_t skippedHeif = 0;
	std::uint64_t skippedExtra = 0;
	std::uint64_t skippedRepair = 0;
	unsigned checked = 0;
	unsigned repaired = 0;
	bool avx2 = false;
	bool legacyIdctAvx2 = false;
	std::string status = "OK";
	double modernMs = 0;
	double indexMs = 0;
	double pngMs = 0;
	double webpMs = 0;
	double tiffMs = 0;
	double rawMs = 0;
	double heifMs = 0;
	double extraMs = 0;
	double modernReadMs = 0;
	double modernScanMs = 0;
	double modernParseMs = 0;
	double modernCopyMs = 0;
	double legacyMs = 0;
	double legacyInitialMs = 0;
	double legacySearchMs = 0;
	double legacyParseMs = 0;
	double legacyExportMs = 0;
	double legacyLogMs = 0;
	std::uint64_t legacySearchCalls = 0;
	std::uint64_t legacyParseCalls = 0;
	std::uint64_t legacySignatureSkipBytes = 0;
	double integrityMs = 0;
	double jpegIntegrityMs = 0;
	double pngIntegrityMs = 0;
	double webpIntegrityMs = 0;
	double tiffIntegrityMs = 0;
	double rawIntegrityMs = 0;
	double heifIntegrityMs = 0;
	double extraIntegrityMs = 0;
	double structureMs = 0;
	double wicMs = 0;
	double repairMs = 0;
	double repairWriteMs = 0;
	double cpuMs = 0;
	double wallMs = 0;
};

double CurrentThreadCpuMilliseconds()
{
	FILETIME created = {}, exited = {}, kernel = {}, user = {};
	if (!::GetThreadTimes(::GetCurrentThread(), &created, &exited, &kernel, &user))
		return -1.0;
	ULARGE_INTEGER k = {}, u = {};
	k.LowPart = kernel.dwLowDateTime; k.HighPart = kernel.dwHighDateTime;
	u.LowPart = user.dwLowDateTime; u.HighPart = user.dwHighDateTime;
	return static_cast<double>(k.QuadPart + u.QuadPart) / 10000.0;
}

void MarkBatchFileError(BatchPerformance& perf, const CString& stage,
	const CString& detail)
{
	perf.status = "ERROR";
	if (!perf.errorDetail.IsEmpty()) perf.errorDetail += _T(" | ");
	perf.errorDetail += stage;
	if (!detail.IsEmpty()) perf.errorDetail += _T(": ") + detail;
}

std::string TsvField(const CString& value)
{
    std::string text = ToUtf8(value), result;
    for (char c : text) {
        if (c == '\t') result += "\\t";
        else if (c == '\r') result += "\\r";
        else if (c == '\n') result += "\\n";
        else if (c == '\\') result += "\\\\";
        else result += c;
    }
    return result;
}

FILE* OpenBatchJournal(const CString& directory, const wchar_t* leaf,
    const char* header)
{
    const std::wstring wanted = static_cast<LPCTSTR>(directory + _T("\\") + leaf);
    BuildBatchDirectoryPath(CString(wanted.c_str()));
    for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
        const std::wstring name = safeexport::detail::CandidateName(wanted, attempt);
        int error = 0;
        safeexport::detail::File file = safeexport::detail::OpenNew(name, error);
        if (file) {
            if (std::fputs(header, file.get()) < 0 || std::fflush(file.get())) return nullptr;
            return file.release();
        }
        if (error != EEXIST) break;
    }
    return nullptr;
}

void RecordBatchIssue(BatchPool& pool, const CString& source,
    const CString& status, const CString& detail)
{
    std::lock_guard<std::mutex> guard(pool.auditMutex);
    if (pool.issueJournalFailed) return;
    if (!pool.issueJournal) pool.issueJournal = OpenBatchJournal(pool.job.extractDirectory,
        L"recovery_issues.tsv", "source_file\tstatus\tdetail\r\n");
    if (!pool.issueJournal) {
        pool.issueJournalFailed = true; ++pool.failures;
        PostBatchProgress(pool.job.notifyWindow, pool.finished.load(), pool.total,
            _T("Cannot create recovery_issues.tsv; recovery continues, see Batch errors."), false, true);
        return;
    }
    const std::string row = TsvField(source) + "\t" + TsvField(status) + "\t" +
        TsvField(detail) + "\r\n";
    if (std::fwrite(row.data(), 1, row.size(), pool.issueJournal) != row.size() ||
        std::fflush(pool.issueJournal)) { pool.issueJournalFailed = true; ++pool.failures; }
}

bool RecordVideoPart(BatchPool& pool,const CString& source,const modernvideo::Recovered& r)
{
    std::lock_guard<std::mutex> lock(pool.videoMutex);
    if(pool.videoManifestFailed)return false;
    if(!pool.videoManifest)pool.videoManifest=OpenBatchJournal(pool.job.extractDirectory+_T("\\VIDEO"),
        L"video_parts.tsv", "source_file\tsource_offset\tstream_bytes\tformat\tcodecs\tstructure\tgroup\tpart\tparts\tpart_offset\tbytes\toutput_path\tdecision\r\n");
    if(!pool.videoManifest){pool.videoManifestFailed=true;return false;}
    const auto& i=r.inspection;
    const std::string row=TsvField(source)+"\t"+std::to_string(i.sourceOffset)+"\t"+std::to_string(i.bytes)+"\t"+
        i.format+"\t"+modernvideo::CodecNames(i.codecs)+"\t"+
        (i.complete?"STRUCTURE_COMPLETE":i.elementary?"ELEMENTARY_FRAGMENT":"CONTAINER_FRAGMENT")+"\t"+
        std::to_string(r.group)+"\t"+std::to_string(r.part)+"\t"+std::to_string(r.parts)+"\t"+
        std::to_string(r.partOffset)+"\t"+std::to_string(r.bytes)+"\t"+TsvField(CString(r.path.c_str()))+"\t"+
        (r.reused?"EXACT_DUPLICATE_REUSED":"SAVED")+"\r\n";
    if(std::fwrite(row.data(),1,row.size(),pool.videoManifest)!=row.size() || std::fflush(pool.videoManifest)) {
        pool.videoManifestFailed=true;return false;
    }
    return true;
}

void RecordJpeg2000Occurrence(BatchPool& pool, const std::wstring& source,
    std::uint64_t offset, std::uint64_t bytes, const std::wstring& output, bool reused)
{
    std::lock_guard<std::mutex> guard(pool.auditMutex);
    if (pool.jpeg2000JournalFailed) return;
    if (!pool.jpeg2000Journal) pool.jpeg2000Journal = OpenBatchJournal(pool.job.extractDirectory,
        L"jpeg2000_occurrences.tsv", "source_file\tsource_offset\tbytes\toutput_path\tdecision\r\n");
    if (!pool.jpeg2000Journal) {
        pool.jpeg2000JournalFailed = true; ++pool.failures;
        PostBatchProgress(pool.job.notifyWindow, pool.finished.load(), pool.total,
            _T("Cannot create JPEG 2000 occurrence journal; image recovery continues."), false, true);
        return;
    }
    const std::string row = TsvField(CString(source.c_str())) + "\t" + std::to_string(offset) +
        "\t" + std::to_string(bytes) + "\t" + TsvField(CString(output.c_str())) + "\t" +
        (reused ? "EXACT_DUPLICATE_REUSED" : "SAVED") + "\r\n";
    if (std::fwrite(row.data(), 1, row.size(), pool.jpeg2000Journal) != row.size() ||
        std::fflush(pool.jpeg2000Journal)) { pool.jpeg2000JournalFailed = true; ++pool.failures; }
}

void SeedJpeg2000Index(BatchPool& pool)
{
    pool.jpeg2000Index.SetObserver([&pool](const std::wstring& source, std::uint64_t offset,
        std::uint64_t bytes, const std::wstring& output, bool reused) {
        try { RecordJpeg2000Occurrence(pool, source, offset, bytes, output, reused); }
        catch (...) { ++pool.failures; } // A journal failure never suppresses image outputs.
    });
    if (pool.job.repairExisting) return;
    for (const wchar_t* format : {L"JP2", L"J2K"}) {
        const std::string code = format[1] == L'P' ? "JP2" : "J2K";
        if (std::find(pool.extraFormats.begin(), pool.extraFormats.end(), code) ==
            pool.extraFormats.end()) continue;
        const CString directory = pool.job.extractDirectory + _T("\\") + format;
        const CString mask = directory + _T("\\*.") + format;
        WIN32_FIND_DATAW found = {};
        HANDLE search = ::FindFirstFileW(mask, &found);
        if (search == INVALID_HANDLE_VALUE) continue;
        do {
            if (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
            const std::wstring path = static_cast<LPCTSTR>(directory + _T("\\") + found.cFileName);
            // Unreadable old outputs never cause candidates to be discarded.
            // They simply cannot serve as an exact-duplicate match.
            pool.jpeg2000Index.AddExisting(path);
        } while (::FindNextFileW(search, &found));
        ::FindClose(search);
    }
}

inline void SetRecoveryError(std::string& target, const CString& value) { target = ToUtf8(value); }
inline void SetRecoveryError(std::wstring& target, const CString& value) {
    target.assign(static_cast<LPCTSTR>(value), value.GetLength());
}

template<class Action, class Error>
bool TryRecoveryCall(const Action& action, Error& error)
{
    try { return action(); }
    catch (CException* ex) {
        TCHAR detail[512] = {};
        const CString message = ex->GetErrorMessage(detail, 512) ? CString(detail) : CString(_T("MFC recovery error"));
        ex->Delete(); SetRecoveryError(error, message);
    } catch (const std::exception& ex) { SetRecoveryError(error, CString(ex.what())); }
    catch (...) { SetRecoveryError(error, CString(_T("Unexpected recovery error"))); }
    return false;
}

template<class Action>
void ContinueRecoveryStage(BatchPool& pool, BatchPerformance& perf,
    const CString& stage, const Action& action)
{
    std::string error;
    if (!TryRecoveryCall([&]() { action(); return true; }, error)) {
        MarkBatchFileError(perf, stage, CString(error.c_str())); ++pool.failures;
    }
}

void RecordBatchPerformance(BatchPool& pool, const BatchPerformance& perf)
{
	std::lock_guard<std::mutex> guard(pool.performanceMutex);
    if (perf.status != "OK" || !perf.errorDetail.IsEmpty()) {
        RecordBatchIssue(pool, perf.file, CString(perf.status.c_str()), perf.errorDetail);
        if (perf.status == "ERROR" || perf.status == "MISSING")
            PostBatchProgress(pool.job.notifyWindow, pool.finished.load(), pool.total,
                perf.file + _T(": ") + perf.errorDetail, false, true);
    }
	++pool.measuredFiles;
	pool.modernExtracted += perf.modernFiles;
	pool.legacyExtracted += perf.legacyFiles;
	pool.measuredRepaired += perf.repaired;
	if (perf.cpuMs >= 0) pool.measuredCpuMs += perf.cpuMs;
	pool.measuredWallMs += perf.wallMs;
	pool.modernMs += perf.modernMs;
	pool.legacyMs += perf.legacyMs;
	pool.indexMs += perf.indexMs;
	pool.pngMs += perf.pngMs;
	pool.webpMs += perf.webpMs;
	pool.tiffMs += perf.tiffMs;
	pool.rawMs += perf.rawMs;
	pool.heifMs += perf.heifMs;
	pool.extraMs += perf.extraMs;
	pool.legacyInitialMs += perf.legacyInitialMs;
	pool.legacySearchMs += perf.legacySearchMs;
	pool.legacyParseMs += perf.legacyParseMs;
	pool.legacyExportMs += perf.legacyExportMs;
	pool.legacyLogMs += perf.legacyLogMs;
	pool.legacySearchCalls += perf.legacySearchCalls;
	pool.legacyParseCalls += perf.legacyParseCalls;
	pool.legacySignatureSkipBytes += perf.legacySignatureSkipBytes;
	pool.integrityMs += perf.integrityMs;
	pool.jpegIntegrityMs += perf.jpegIntegrityMs;
	pool.pngIntegrityMs += perf.pngIntegrityMs;
	pool.webpIntegrityMs += perf.webpIntegrityMs;
	pool.tiffIntegrityMs += perf.tiffIntegrityMs;
	pool.rawIntegrityMs += perf.rawIntegrityMs;
	pool.heifIntegrityMs += perf.heifIntegrityMs;
	pool.extraIntegrityMs += perf.extraIntegrityMs;
	pool.repairMs += perf.repairMs;
	pool.manifestInputBytes += perf.inputBytes;
	pool.manifestSkippedPng += perf.skippedPng;
	pool.manifestSkippedWebp += perf.skippedWebp;
	pool.manifestSkippedTiff += perf.skippedTiff;
	pool.manifestSkippedRaw += perf.skippedRaw;
	pool.manifestSkippedHeif += perf.skippedHeif;
	pool.manifestSkippedExtra += perf.skippedExtra;
	// One compact manifest per batch, one row per input. It replaces the
	// millions of optional per-format TXT/CSV diagnostic files, not the
	// required JPEG *_report.txt files.
	if (pool.manifestReport) {
		const std::string row = QuoteCsv(ToUtf8(perf.file)) + "," +
			QuoteCsv(perf.status) + "," + QuoteCsv(ToUtf8(perf.errorDetail)) + "," +
			std::to_string(perf.inputBytes) + "," +
			std::to_string(perf.modernFiles) + "," +
			std::to_string(perf.legacyFiles) + "," +
			std::to_string(perf.pngFiles) + "," +
			std::to_string(perf.apngFiles) + "," +
			std::to_string(perf.webpFiles) + "," +
			std::to_string(perf.tiffFiles) + "," +
			std::to_string(perf.dngFiles) + "," +
			std::to_string(perf.rawFiles) + "," +
			std::to_string(perf.heifFiles) + "," +
			std::to_string(perf.extraFiles) + "," +
			std::to_string(perf.recoveredCopies) + "," +
			std::to_string(perf.skippedModern) + "," +
			std::to_string(perf.skippedLegacy) + "," +
			std::to_string(perf.skippedPng) + "," +
			std::to_string(perf.skippedWebp) + "," +
			std::to_string(perf.skippedTiff) + "," +
			std::to_string(perf.skippedRaw) + "," +
			std::to_string(perf.skippedHeif) + "," +
			std::to_string(perf.skippedExtra) + "," +
			std::to_string(perf.skippedRepair) + "," +
			std::to_string(perf.wallMs) + "," +
			QuoteCsv(perf.indexMode) + "," +
			std::to_string(perf.indexMs) + "," +
			std::to_string(perf.modernMs) + "," +
			std::to_string(perf.legacyMs) + "," +
			std::to_string(perf.pngMs) + "," +
			std::to_string(perf.webpMs) + "," +
			std::to_string(perf.tiffMs) + "," +
			std::to_string(perf.rawMs) + "," +
			std::to_string(perf.heifMs) + "," +
			std::to_string(perf.extraMs) + "," +
			std::to_string(perf.integrityMs) + "," +
			std::to_string(perf.repairMs) + "," +
			std::to_string(perf.jpegIntegrityMs) + "," +
			std::to_string(perf.pngIntegrityMs) + "," +
			std::to_string(perf.webpIntegrityMs) + "," +
			std::to_string(perf.tiffIntegrityMs) + "," +
			std::to_string(perf.rawIntegrityMs) + "," +
			std::to_string(perf.heifIntegrityMs) + "," +
			std::to_string(perf.extraIntegrityMs) + "," +
			std::to_string(perf.legacyInitialMs) + "," +
			std::to_string(perf.legacySearchMs) + "," +
			std::to_string(perf.legacyParseMs) + "," +
			std::to_string(perf.legacyExportMs) + "," +
			std::to_string(perf.legacyLogMs) + "," +
			std::to_string(perf.legacySearchCalls) + "," +
			std::to_string(perf.legacyParseCalls) + "," +
			std::to_string(perf.legacySignatureSkipBytes) + "\r\n";
		if (std::fwrite(row.data(), 1, row.size(), pool.manifestReport) != row.size() ||
			(++pool.manifestRowsWritten % 128 == 0 &&
			std::fflush(pool.manifestReport) != 0)) ++pool.failures;
	}
	if (!pool.performanceReport) return;
	std::string row = QuoteCsv(ToUtf8(perf.file)) + "," +
		std::to_string(perf.index) + "," + QuoteCsv(perf.status) + "," +
		std::to_string(perf.threadId) + "," +
		std::to_string(perf.inputBytes) + "," +
		std::to_string(perf.modernFiles) + "," +
		std::to_string(perf.legacyFiles) + "," +
		std::to_string(perf.modernBytes) + "," +
		std::to_string(perf.candidates) + "," +
		std::to_string(perf.rejected) + "," +
		std::to_string(perf.checked) + "," +
		std::to_string(perf.repaired) + "," +
		(perf.avx2 ? "1" : "0") + "," +
		std::to_string(perf.modernMs) + "," +
		std::to_string(perf.modernReadMs) + "," +
		std::to_string(perf.modernScanMs) + "," +
		std::to_string(perf.modernParseMs) + "," +
		std::to_string(perf.modernCopyMs) + "," +
		std::to_string(perf.legacyMs) + "," +
		std::to_string(perf.integrityMs) + "," +
		std::to_string(perf.structureMs) + "," +
		std::to_string(perf.wicMs) + "," +
		std::to_string(perf.repairMs) + "," +
		std::to_string(perf.repairWriteMs) + "," +
		std::to_string(perf.cpuMs) + "," +
		std::to_string(perf.wallMs) + "," +
		(perf.legacyIdctAvx2 ? "1" : "0") + "," +
		std::to_string(perf.legacyInitialMs) + "," +
		std::to_string(perf.legacySearchMs) + "," +
		std::to_string(perf.legacyParseMs) + "," +
		std::to_string(perf.legacyExportMs) + "," +
		std::to_string(perf.legacyLogMs) + "," +
		std::to_string(perf.legacySearchCalls) + "," +
		std::to_string(perf.legacyParseCalls) + "," +
		std::to_string(perf.legacySignatureSkipBytes) + "\r\n";
	if (std::fwrite(row.data(), 1, row.size(), pool.performanceReport) != row.size())
		++pool.failures;
}

struct BatchPerformanceScope
{
	BatchPool& pool;
	BatchPerformance perf;
	modernjpeg::PerfClock::time_point start;
	double cpuStart;

	BatchPerformanceScope(BatchPool& owner, unsigned index, const CString& filename)
		: pool(owner), start(modernjpeg::PerfClock::now()),
		  cpuStart(CurrentThreadCpuMilliseconds())
	{
		perf.file = filename;
		perf.index = index;
		perf.threadId = ::GetCurrentThreadId();
	}
	~BatchPerformanceScope()
	{
		perf.wallMs = modernjpeg::ElapsedMilliseconds(start);
		const double cpuEnd = CurrentThreadCpuMilliseconds();
		perf.cpuMs = cpuStart < 0 || cpuEnd < 0 ? -1.0 :
			(cpuEnd >= cpuStart ? cpuEnd - cpuStart : 0.0);
		try { RecordBatchPerformance(pool, perf); }
		catch (...) { ++pool.failures; } // Measurement must never interrupt extraction.
	}
};

modernjpeg::IntegrityResult CheckRecoveredJpeg(BatchPool& pool,
	const CString& source, const CString& recovered)
{
	modernjpeg::IntegrityResult result;
	modernjpeg::AnalyzeIntegrity(static_cast<LPCTSTR>(recovered), result);
	++pool.integrityChecked;
	if (result.verdict == "DECODE_OK") ++pool.integrityPassed;
	if (!pool.integrityReport) return result;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(recovered)) + "," + QuoteCsv(result.verdict) + "," +
		QuoteCsv(result.decoder) + "," + std::to_string(result.width) + "," +
		std::to_string(result.height) + "," + std::to_string(result.bytes) + "," +
		std::to_string(result.markerSegments) + "," + std::to_string(result.scans) + "," +
		std::to_string(result.restartMarkers) + "," +
		std::to_string(result.quantizationTables) + "," +
		std::to_string(result.huffmanTables) + "," +
		std::to_string(result.decodedRows) + "," +
		(result.errorOffset == UINT64_MAX ? std::string() : std::to_string(result.errorOffset)) +
		"," + QuoteCsv(result.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.integrityReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.integrityReport) != row.size())
		++pool.failures;
	return result;
}

void RecordRepair(BatchPool& pool, const CString& source,
	const modernjpeg::RepairResult& result)
{
	++pool.repairAttempted;
	if (result.status == "REPAIRED") ++pool.repairSaved;
	if (result.status == "UNVERIFIED") ++pool.repairRejected;
	if (!pool.recoveryReport) return;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(result.status) + "," + QuoteCsv(result.method) + "," +
		QuoteCsv(result.before.verdict) + "," + QuoteCsv(result.before.decoder) + "," +
		QuoteCsv(result.after.verdict) + "," + QuoteCsv(result.after.decoder) + "," +
		QuoteCsv(ToUtf8(CString(result.outputPath.c_str()))) + "," +
		std::to_string(result.before.width) + "," +
		std::to_string(result.before.height) + "," +
		std::to_string(result.before.bytes) + "," +
		QuoteCsv(result.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.recoveryReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.recoveryReport) != row.size())
		++pool.failures;
}

// Independent PNG/APNG integrity and repair reporting. JPEG's existing
// recovery/integrity CSV format and behavior are not modified.
// Every integrity decode contributes to the existing total AND its own
// format column in the one-file Batch manifest. These are elapsed timings
// summed across workers, not additional work and not global wall time.
struct ScopedBatchIntegrity
{
	double& total;
	double& family;
	modernjpeg::PerfClock::time_point start;
	ScopedBatchIntegrity(double& totalMs, double& familyMs)
		: total(totalMs), family(familyMs), start(modernjpeg::PerfClock::now()) {}
	~ScopedBatchIntegrity() {
		const double duration = modernjpeg::ElapsedMilliseconds(start);
		total += duration;
		family += duration;
	}
	ScopedBatchIntegrity(const ScopedBatchIntegrity&) = delete;
	ScopedBatchIntegrity& operator=(const ScopedBatchIntegrity&) = delete;
};

void RecordPng(BatchPool& pool, const CString& source,
	const modernpng::Recovered& image, const std::string& decode,
	const modernpng::RepairResult& repair)
{
	if (!pool.pngReport) return;
	const modernpng::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(CString(image.path.c_str()))) + "," +
		(info.animated ? "APNG" : "PNG") + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decode) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.chunks) + "," +
		std::to_string(info.frames) + "," + std::to_string(info.crcErrors) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(CString(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.pngReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.pngReport) != row.size())
		++pool.failures;
}

void InspectAndRepairPng(BatchPool& pool,
	const CString& source, const modernpng::Recovered& image,
	BatchPerformance& perf)
{
	++pool.pngChecked;
	std::string decodeDetail;
	bool decoded = false;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.pngIntegrityMs);
		decoded = modernpng::VerifyDefaultImage(image.path,
			image.inspection.width, image.inspection.height, decodeDetail);
	}
	modernpng::RepairResult repair;
	if (!image.inspection.complete || image.inspection.crcErrors) {
		CString stem;
		stem.Format(_T("%s\\PNG_RECOVERED\\%s.recovered.export"),
			(LPCTSTR)pool.job.extractDirectory,
			(LPCTSTR)CString(PathFindFileName(image.path.c_str())));
		BuildBatchDirectoryPath(stem + _T(".png"));
		{
			modernjpeg::ScopedMilliseconds timer(perf.repairMs);
			if (!modernpng::AttemptRepair(image, (LPCTSTR)stem, repair,
				ExportLimitBytes(pool), ExportMinBytes(pool))) {
				MarkBatchFileError(perf, _T("PNG repair"), CString(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED") {
			++pool.pngRepaired; ++perf.recoveredCopies;
		}
	}
	if (!decoded && repair.status == "NO_CHANGE")
		repair.detail = "Default image decoder rejected this PNG; no safe automatic fix";
	RecordPng(pool, source, image, decodeDetail, repair);
}

// WebP's RIFF container has no CRC field. Decode results and conservative
// RIFF-size repairs use a separate CSV and never alter existing JPEG/PNG logs.
void RecordWebp(BatchPool& pool, const CString& source,
	const modernwebp::Recovered& image, const std::string& decode,
	const modernwebp::RepairResult& repair)
{
	if (!pool.webpReport) return;
	const modernwebp::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(CString(image.path.c_str()))) + "," +
		(info.animated ? "ANIMATED_WEBP" : "WEBP") + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decode) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.chunks) + "," +
		std::to_string(info.frames) + "," +
		std::to_string(info.declaredRiffSize) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(CString(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.webpReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.webpReport) != row.size())
		++pool.failures;
}

void InspectAndRepairWebp(BatchPool& pool,
	const CString& source, const modernwebp::Recovered& image,
	BatchPerformance& perf)
{
	++pool.webpChecked;
	std::string decoded;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.webpIntegrityMs);
		decoded = modernwebp::VerifyImage(image.path,
			image.inspection.width, image.inspection.height,
			image.inspection.animated, image.inspection.frames);
	}
	modernwebp::RepairResult repair;
	if (image.inspection.riffLengthMismatch && image.inspection.containerOk) {
		CString stem;
		stem.Format(_T("%s\\WEBP_RECOVERED\\%s.recovered.export"),
			(LPCTSTR)pool.job.extractDirectory,
			(LPCTSTR)CString(PathFindFileName(image.path.c_str())));
		BuildBatchDirectoryPath(stem + _T(".webp"));
		{
			modernjpeg::ScopedMilliseconds timer(perf.repairMs);
			if (!modernwebp::AttemptRepair(image, (LPCTSTR)stem, repair,
				ExportLimitBytes(pool), ExportMinBytes(pool))) {
				MarkBatchFileError(perf, _T("WebP repair"), CString(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.webpRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"WebP codec unavailable; RIFF/frame structural checks performed" :
			(decoded == "DECODE_SKIPPED_SIZE" ?
			"Image exceeds safe decode allocation cap; original preserved" :
			"Image decode failed; compressed pixel data preserved without alteration");
	RecordWebp(pool, source, image, decoded, repair);
}

// TIFF, BigTIFF and DNG are scanned by an independent IFD-aware module.
// The JPEG, PNG and WebP integrity and recovery paths are intentionally intact.
void RecordTiffDng(BatchPool& pool, const CString& source,
	const moderntiff::Recovered& image, const std::string& decoded,
	const moderntiff::RepairResult& repair)
{
	if (!pool.tiffReport) return;
	const moderntiff::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(CString(image.path.c_str()))) + "," +
		(info.dng ? "DNG" : (info.bigTiff ? "BIGTIFF" : "TIFF")) + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decoded) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.ifds) + "," +
		std::to_string(info.segments) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(CString(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.tiffReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.tiffReport) != row.size())
		++pool.failures;
}

void InspectAndRepairTiffDng(BatchPool& pool,
	const CString& source, const moderntiff::Recovered& image,
	BatchPerformance& perf)
{
	++pool.tiffChecked;
	std::string decoded;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.tiffIntegrityMs);
		decoded = moderntiff::VerifyImage(image.path,
			image.inspection.width, image.inspection.height);
	}
	moderntiff::RepairResult repair;
	if (image.inspection.invalidNextIfd) {
		CString stem;
		stem.Format(_T("%s\\%s\\%s.recovered.export"),
			(LPCTSTR)pool.job.extractDirectory,
			image.inspection.dng ? _T("DNG_RECOVERED") : _T("TIFF_RECOVERED"),
			(LPCTSTR)CString(PathFindFileName(image.path.c_str())));
		BuildBatchDirectoryPath(stem + (image.inspection.dng ? _T(".dng") : _T(".tif")));
		{
			modernjpeg::ScopedMilliseconds timer(perf.repairMs);
			if (!moderntiff::AttemptRepair(image, (LPCTSTR)stem, repair,
				ExportLimitBytes(pool), ExportMinBytes(pool))) {
				MarkBatchFileError(perf, _T("TIFF/DNG repair"), CString(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.tiffRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"No Windows codec; TIFF/DNG directory and image-span checks completed" :
			"Pixel decode not verified; original preserved; no safe automatic fix";
	RecordTiffDng(pool, source, image, decoded, repair);
}

// Camera RAW is independent of all earlier JPEG/PNG/WebP/TIFF/DNG modules.
// The original RAW mosaic is never modified, even when no Windows codec exists.
void RecordCameraRaw(BatchPool& pool, const CString& source,
	const modernraw::Recovered& image, const std::string& decode,
	const modernraw::RepairResult& repair)
{
	if (!pool.rawReport) return;
	const modernraw::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(CString(image.path.c_str()))) + "," +
		QuoteCsv(info.format) + "," + QuoteCsv(info.verdict) + "," +
		QuoteCsv(decode) + "," +
		std::to_string(info.width) + "," + std::to_string(info.height) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.ifds) + "," +
		std::to_string(info.segments) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(CString(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.rawReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.rawReport) != row.size())
		++pool.failures;
}

void InspectAndRepairCameraRaw(BatchPool& pool,
	const CString& source, const modernraw::Recovered& image,
	BatchPerformance& perf)
{
	++pool.rawChecked;
	std::string decoded;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.rawIntegrityMs);
		decoded = modernraw::VerifyImage(image.path,
			image.inspection.width, image.inspection.height);
	}
	modernraw::RepairResult repair;
	if (image.inspection.invalidNextIfd || image.inspection.invalidRafLength) {
		const CString kind(image.inspection.format.c_str());
		CString stem;
		stem.Format(_T("%s\\%s_RECOVERED\\%s.recovered.export"),
			(LPCTSTR)pool.job.extractDirectory, (LPCTSTR)kind,
			(LPCTSTR)CString(PathFindFileName(image.path.c_str())));
		BuildBatchDirectoryPath(stem + _T(".raw"));
		{
			modernjpeg::ScopedMilliseconds timer(perf.repairMs);
			if (!modernraw::AttemptRepair(image, (LPCTSTR)stem, repair,
				ExportLimitBytes(pool), ExportMinBytes(pool))) {
				MarkBatchFileError(perf, _T("RAW repair"), CString(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.rawRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"No matching Windows RAW pixel decoder; container checks completed" :
			"RAW pixel decode was not verified; original mosaic preserved";
	RecordCameraRaw(pool, source, image, decoded, repair);
}

// HEIC/HEIF/AVIF use an independent ISO BMFF scanner. WIC has priority;
// the bundled decoder verifies primary pixels if WIC cannot decode them.
void RecordHeifAvif(BatchPool& pool, const CString& source,
	const modernheif::Recovered& image, const std::string& decoded,
	const std::string& backend, const modernheif::RepairResult& repair)
{
	if (!pool.heifReport) return;
	const modernheif::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(CString(image.path.c_str()))) + "," +
		QuoteCsv(info.format) + "," + QuoteCsv(info.majorBrand) + "," +
		QuoteCsv(info.verdict) + "," + QuoteCsv(decoded) + "," +
		QuoteCsv(backend) + "," +
		std::to_string(info.bytes) + "," + std::to_string(info.boxes) + "," +
		std::to_string(info.metaBoxes) + "," +
		std::to_string(info.itemExtents) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(CString(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.heifReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.heifReport) != row.size())
		++pool.failures;
}

void InspectAndRepairHeifAvif(BatchPool& pool,
	const CString& source, const modernheif::Recovered& image,
	BatchPerformance& perf)
{
	++pool.heifChecked;
	std::string decoded;
	std::string decodeBackend;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.heifIntegrityMs);
		decoded = modernheif::VerifyImage(image.path, &decodeBackend);
	}
	modernheif::RepairResult repair;
	if (image.inspection.brokenLastBoxSize) {
		const CString type(image.inspection.format.c_str());
		CString stem;
		stem.Format(_T("%s\\%s_RECOVERED\\%s.recovered.export"),
			(LPCTSTR)pool.job.extractDirectory, (LPCTSTR)type,
			(LPCTSTR)CString(PathFindFileName(image.path.c_str())));
		BuildBatchDirectoryPath(stem + _T(".heif"));
		{
			modernjpeg::ScopedMilliseconds timer(perf.repairMs);
			if (!modernheif::AttemptRepair(image, (LPCTSTR)stem, repair,
				ExportLimitBytes(pool), ExportMinBytes(pool))) {
				MarkBatchFileError(perf, _T("HEIF/AVIF repair"), CString(repair.detail.c_str()));
				++pool.failures;
			}
		}
		if (repair.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repair.status == "REPAIRED" ||
			repair.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.heifRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repair.status == "NO_CHANGE")
		repair.detail = decoded == "CODEC_UNAVAILABLE" ?
			"HEIC/AVIF pixel codec unavailable; run Setup_Codecs.cmd once" :
			"Image pixel decode not verified; original file preserved";
	RecordHeifAvif(pool, source, image, decoded, decodeBackend, repair);
}

void RecordExtraImage(BatchPool& pool, const CString& source,
	const modernextra::Recovered& image, const std::string& decoded,
	const modernextra::RepairResult& repair)
{
	if (!pool.extraReport) return;
	const modernextra::Inspection& info = image.inspection;
	const std::string row = QuoteCsv(ToUtf8(source)) + "," +
		QuoteCsv(ToUtf8(CString(image.path.c_str()))) + "," +
		QuoteCsv(info.format) + "," + QuoteCsv(info.verdict) + "," +
		QuoteCsv(decoded) + "," + std::to_string(info.bytes) + "," +
		std::to_string(info.sourceOffset) + "," +
		QuoteCsv(repair.status) + "," + QuoteCsv(repair.method) + "," +
		QuoteCsv(ToUtf8(CString(repair.outputPath.c_str()))) + "," +
		QuoteCsv(repair.detail.empty() ? info.detail : repair.detail) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.extraReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.extraReport) != row.size())
		++pool.failures;
}

void InspectAndRepairExtraImage(BatchPool& pool,
	const CString& source, const modernextra::Recovered& image,
	BatchPerformance& perf)
{
	++pool.extraChecked;
	std::string decoded;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.extraIntegrityMs);
		decoded = modernextra::VerifyImage(image.path);
	}
	modernextra::RepairResult repaired;
	if (image.inspection.repairable) {
		const CString type(image.inspection.format.c_str());
		CString stem;
		stem.Format(_T("%s\\%s_RECOVERED\\%s.recovered.export"),
			(LPCTSTR)pool.job.extractDirectory, (LPCTSTR)type,
			(LPCTSTR)CString(PathFindFileName(image.path.c_str())));
		BuildBatchDirectoryPath(stem + _T(".extra"));
		{
			modernjpeg::ScopedMilliseconds timer(perf.repairMs);
			if (!modernextra::AttemptRepair(image, (LPCTSTR)stem, repaired,
				ExportLimitBytes(pool), ExportMinBytes(pool))) {
				MarkBatchFileError(perf, _T("Extra image repair"), CString(repaired.detail.c_str()));
				++pool.failures;
			}
		}
		if (repaired.status == "SKIPPED_SIZE_LIMIT") {
			++pool.repairedSizeSkipped; ++perf.skippedRepair;
		}
		if (repaired.status == "REPAIRED" ||
			repaired.status == "REPAIRED_STRUCTURE_ONLY") {
			++pool.extraRepaired; ++perf.recoveredCopies;
		}
	}
	if (decoded != "DECODE_OK" && repaired.status == "NO_CHANGE")
		repaired.detail = decoded == "CODEC_UNAVAILABLE" ?
			"No compatible Windows pixel codec; structural inspection only" :
			"Pixel decode did not pass; original preserved";
	RecordExtraImage(pool, source, image, decoded, repaired);
}

// Called immediately after EACH extraction, inside the same worker thread.
// The Deep result is reused: a valid JPEG is inspected only once, and a
// candidate is fully decoded only when an actual repair was attempted.
modernjpeg::RepairResult TryAutoRepair(BatchPool& pool,
	const CString& exported,
	const modernjpeg::IntegrityResult& inspection)
{
	CString stem;
	stem.Format(_T("%s\\JPG_RECOVERED\\%s.recovered.export"),
		(LPCTSTR)pool.job.extractDirectory,
		(LPCTSTR)CString(PathFindFileName(exported)));
	// Directory creation is idempotent across independent batch workers.
	BuildBatchDirectoryPath(stem + _T(".jpg"));
	modernjpeg::RepairResult repair;
	if (!modernjpeg::RepairExistingJpeg((LPCTSTR)exported, (LPCTSTR)stem,
		repair, &inspection, ExportLimitBytes(pool), ExportMinBytes(pool)))
		++pool.failures;
	if (repair.status == "SKIPPED_SIZE_LIMIT") ++pool.repairedSizeSkipped;
	// The recovery report refers to the extracted JPEG, NOT the raw disk
	// image, so every attempt can be traced to its exact exported bytes.
	RecordRepair(pool, exported, repair);
	return repair;
}

// A decoded image is checked once here, then the immutable inspection result
// is passed to the repair engine. Time both actions separately for diagnostics.
void InspectAndRepair(BatchPool& pool,
	const CString& source, const CString& exported, BatchPerformance& perf)
{
	modernjpeg::IntegrityResult inspection;
	{
		ScopedBatchIntegrity timer(perf.integrityMs, perf.jpegIntegrityMs);
		inspection = CheckRecoveredJpeg(pool, source, exported);
	}
	++perf.checked;
	perf.structureMs += inspection.structureMs;
	perf.wicMs += inspection.decoderMs;
	modernjpeg::RepairResult repair;
	{
		modernjpeg::ScopedMilliseconds timer(perf.repairMs);
		repair = TryAutoRepair(pool, exported, inspection);
	}
	perf.repairWriteMs += repair.writeMs;
	perf.wicMs += repair.after.decoderMs;
	if (repair.status == "UNVERIFIED" && !repair.outputPath.empty()) {
        ++pool.unverifiedCopies;
        RecordBatchIssue(pool, exported, _T("UNVERIFIED_COPY"), CString(repair.outputPath.c_str()));
    }
    if (repair.status == "IO_ERROR")
		MarkBatchFileError(perf, _T("JPEG repair"), CString(repair.detail.c_str()));
	if (repair.status == "SKIPPED_SIZE_LIMIT") ++perf.skippedRepair;
	if (repair.status == "REPAIRED") {
		++perf.repaired; ++perf.recoveredCopies;
	}
}

void PostBatchThrottled(BatchPool& pool, unsigned current, const CString& file,
	bool completed, bool stageTransition = false, bool statusOnly = false)
{
    const DWORD worker = ::GetCurrentThreadId();
    if (completed) pool.activeStages.Finish(worker);
    else if (statusOnly) pool.activeStages.Update(worker, file);
	const DWORD now = ::GetTickCount();
	std::atomic<DWORD>& clock = statusOnly ? pool.lastStageNotice : pool.lastNotice;
	DWORD previous = clock.load();
    const bool lastRemaining = completed && current < pool.total && pool.total - current == 1;
	if (stageTransition || current == pool.total || lastRemaining || now - previous >= 150) {
		if (stageTransition) clock.store(now);
        if (stageTransition || current == pool.total || lastRemaining || clock.compare_exchange_strong(previous, now)) {
            const auto active = pool.activeStages.Read(worker);
            CString label = active.label;
            if (active.count > 1) {
                CString suffix;
                suffix.Format(_T(" | active: %u"), static_cast<unsigned>(active.count));
                label += suffix;
            }
            PostBatchProgress(pool.job.notifyWindow, current, pool.total, file, completed, false, label);
        }
	}
}

// Status-only notices never become file-completion events or output reports.
// Large inputs force finite major-stage transitions, so a preceding quick phase
// cannot hide the next long phase. Small-file batches retain a bounded status
// rate. Their separate clock does not suppress existing completion notices.
void PostBatchStage(BatchPool& pool, const CString& file, LPCTSTR stage, std::uint64_t inputBytes)
{
    try {
        const bool force = inputBytes >= 64ULL * 1024 * 1024;
        const CString label = _T("Stage: ") + CString(stage) + _T(" | ") +
            CString(PathFindFileName(static_cast<LPCTSTR>(file)));
        // Keep the latest phase even when its UI notice is throttled. Another
        // worker finishing must not hide the input that is still processing.
        pool.activeStages.Update(::GetCurrentThreadId(), label);
        if (!force && ::GetTickCount() - pool.lastStageNotice.load() < 150) return;
        PostBatchThrottled(pool, pool.finished.load(), label, false, force, true);
    } catch (CException* error) {
        error->Delete();
    } catch (...) {
        // Diagnostic allocation/transport failure cannot interrupt recovery.
    }
}

struct RawBatchProgressContext {
    BatchPool* pool;
    const CString* file;
    bool forceFirst;
    bool sentAny;
};

void ReportRawBatchProgress(const modernraw::Progress& progress, void* opaque)
{
    try {
        RawBatchProgressContext& context = *static_cast<RawBatchProgressContext*>(opaque);
        const bool force = context.forceFirst && !context.sentAny;
        if (!force && ::GetTickCount() - context.pool->lastStageNotice.load() < 150) return;
        CString detail;
        const char* stage = progress.stage ? progress.stage : "";
        if (std::strncmp(stage, "scratch-", 8) == 0) {
            detail.Format(_T("Stage: RAW %hs work=%I64u/%I64u rehash=%I64u tempIO=%I64u/%I64uMiB"),
                stage, static_cast<unsigned __int64>(progress.scratchDone),
                static_cast<unsigned __int64>(progress.scratchTotal),
                static_cast<unsigned __int64>(progress.scratchRehashes),
                static_cast<unsigned __int64>(progress.scratchReadBytes / (1024 * 1024)),
                static_cast<unsigned __int64>(progress.scratchWriteBytes / (1024 * 1024)));
        } else if (std::strcmp(stage, "subifds") == 0) {
            detail.Format(_T("Stage: RAW %hs array=%I64u/%I64u pending=%I64u visited=%I64u IFD=%I64u"),
                stage, static_cast<unsigned __int64>(progress.arrayIndex),
                static_cast<unsigned __int64>(progress.arrayCount),
                static_cast<unsigned __int64>(progress.pending), static_cast<unsigned __int64>(progress.visited),
                static_cast<unsigned __int64>(progress.ifdOffset));
        } else if (progress.candidateActive || std::strcmp(stage, "candidate-leave") == 0) {
            detail.Format(_T("Stage: RAW %hs IFD=%I64u entry=%I64u/%I64u pending=%I64u visited=%I64u"),
                stage, static_cast<unsigned __int64>(progress.ifdOffset),
                static_cast<unsigned __int64>(progress.entryIndex), static_cast<unsigned __int64>(progress.entryCount),
                static_cast<unsigned __int64>(progress.pending), static_cast<unsigned __int64>(progress.visited));
        } else {
            detail.Format(_T("Stage: RAW %hs source=%I64u/%I64u"), stage,
                static_cast<unsigned __int64>(progress.absoluteOffset),
                static_cast<unsigned __int64>(progress.inputBytes));
        }
        CString candidate;
        candidate.Format(_T(" | candidate@%I64u | "), static_cast<unsigned __int64>(progress.candidateOffset));
        const CString label = detail + candidate +
            CString(PathFindFileName(static_cast<LPCTSTR>(*context.file)));
        context.sentAny = true;
        PostBatchThrottled(*context.pool, context.pool->finished.load(), label, false, force, true);
    } catch (CException* error) {
        error->Delete();
    } catch (...) {
        // This adapter owns MFC exceptions; the portable parser need not know
        // their pointer ownership convention, and recovery always continues.
    }
}

// Screen-only HEIF progress; no per-input diagnostic files are opened.
void ReportHeifBatchProgress(const modernheif::Progress& progress, void* opaque)
{
    try {
        RawBatchProgressContext& context = *static_cast<RawBatchProgressContext*>(opaque);
        const bool force = context.forceFirst && !context.sentAny;
        if (!force && ::GetTickCount() - context.pool->lastStageNotice.load() < 150) return;
        CString detail;
        detail.Format(_T("Stage: HEIF %hs values=%I64u/%I64u box=%hs@%I64u candidate@%I64u | %s"),
            progress.stage ? progress.stage : "", static_cast<unsigned __int64>(progress.arrayIndex),
            static_cast<unsigned __int64>(progress.arrayCount), progress.boxType,
            static_cast<unsigned __int64>(progress.candidateOffset + progress.boxRelative),
            static_cast<unsigned __int64>(progress.candidateOffset),
            PathFindFileName(static_cast<LPCTSTR>(*context.file)));
        context.sentAny = true;
        PostBatchThrottled(*context.pool, context.pool->finished.load(), detail, false, force, true);
    } catch (CException* error) { error->Delete(); }
    catch (...) {} // Screen transport cannot interrupt extraction.
}

// Every input is scanned, including TXT files containing report-like headers.
// Output roots are kept separate by the Batch dialog; file content is not an exclusion rule.
struct UnifiedOutputCounts
{
	unsigned jpegModern = 0;
	unsigned jpegLegacy = 0;
	unsigned pngApng = 0;
	unsigned webp = 0;
	unsigned tiffDng = 0;
	unsigned cameraRaw = 0;
	unsigned heifAvif = 0;
	unsigned extra = 0;
};

// Flush the SCAN row before invoking any potentially fragile image parser.
// The DONE row records how many originals each family actually extracted.
void RecordUnifiedSignature(BatchPool& pool, const CString& source,
	unsigned index, const char* phase, bool indexed,
	const modernscan::Index& signatureIndex,
	const modernscan::Statistics& scan,
	const UnifiedOutputCounts& outputs, const std::string& status,
	double wallMs)
{
	if (!pool.unifiedReport) return;
	std::string row = QuoteCsv(ToUtf8(source)) + "," +
		std::to_string(index) + "," +
		std::to_string(::GetCurrentThreadId()) + "," +
		QuoteCsv(phase) + "," + (indexed ? "UNIFIED" : "LEGACY_FALLBACK") + "," +
		std::to_string(scan.inputBytes) + "," +
		std::to_string(scan.bytesRead) + "," +
		std::to_string(scan.scanBlocks) + "," +
		std::to_string(scan.scanMs);
	for (unsigned f = 0; f < modernscan::kFamilies; ++f) {
		const auto family = static_cast<modernscan::Family>(f);
		row += "," + std::to_string(signatureIndex.Count(family));
		row += "," + std::to_string(signatureIndex.saturated[f] ? 1 : 0);
		row += "," + std::to_string(signatureIndex.occupiedBlocks[f]);
		row += "," + std::to_string(indexed &&
			scan.scanBlocks >= signatureIndex.occupiedBlocks[f] ?
			scan.scanBlocks - signatureIndex.occupiedBlocks[f] : 0);
	}
	row += "," + std::to_string(outputs.jpegModern) +
		"," + std::to_string(outputs.jpegLegacy) +
		"," + std::to_string(outputs.pngApng) +
		"," + std::to_string(outputs.webp) +
		"," + std::to_string(outputs.tiffDng) +
		"," + std::to_string(outputs.cameraRaw) +
		"," + std::to_string(outputs.heifAvif) +
		"," + std::to_string(outputs.extra) +
		"," + std::to_string(wallMs) +
		"," + QuoteCsv(status) + "," + QuoteCsv(scan.error) + "\r\n";
	std::lock_guard<std::mutex> guard(pool.unifiedReportMutex);
	if (std::fwrite(row.data(), 1, row.size(), pool.unifiedReport) != row.size() ||
		std::fflush(pool.unifiedReport) != 0) ++pool.failures;
}

class ActiveBatchFileScope {
    BatchPool& pool_;
    const DWORD worker_ = ::GetCurrentThreadId();
public:
    ActiveBatchFileScope(BatchPool& pool, const CString& file) : pool_(pool) {
        pool_.activeStages.Start(worker_, _T("Stage: Starting | ") +
            CString(PathFindFileName(static_cast<LPCTSTR>(file))));
    }
    ~ActiveBatchFileScope() { pool_.activeStages.Finish(worker_); }
};

struct VideoBatchProgressContext {BatchPool* pool;const CString* file;};
void ReportVideoBatchProgress(const modernvideo::Progress& p,void* opaque)
{
    try {
        auto& c=*static_cast<VideoBatchProgressContext*>(opaque);
        CString label;
        label.Format(_T("Stage: Video %s %s offset=%I64u/%I64u candidate@%I64u part=%I64u | %s"),
            static_cast<LPCTSTR>(CString(p.stage)),static_cast<LPCTSTR>(CString(p.format)),
            p.position,p.total,p.candidate,p.part,PathFindFileName(static_cast<LPCTSTR>(*c.file)));
        PostBatchThrottled(*c.pool,c.pool->finished.load(),label,false,false,true);
    } catch(CException* error) {error->Delete();} catch(...) {}
}

UINT AFX_CDECL RunBatchChild(LPVOID parameter)
{
	BatchPool& pool = *static_cast<BatchPool*>(parameter);
	try {
	// Non-JPEG batches only use standalone carvers. Allocating the legacy
	// parser, its window buffer, pixel decoder, and thread-local log for each
	// PNG/RAW/HEIF worker adds no output and wastes RAM/initialization time.
	std::unique_ptr<DecoderThreadScope> decoderScope;
	std::unique_ptr<CJPEGsnoopCore> legacyDecoder;
	if (pool.extractJpg || pool.job.repairExisting) {
		decoderScope.reset(new DecoderThreadScope());
		legacyDecoder.reset(new CJPEGsnoopCore());
		legacyDecoder->SetStatusBar(NULL);
		legacyDecoder->B_SetStatusBar(NULL);
	}
	const bool legacyIdctAvx2 = legacyDecoder && legacyDecoder->UsesLegacyAvx2Idct();
	for (;;) {
		if (pool.job.stopRequested && pool.job.stopRequested->load()) break;
		const unsigned index = pool.next.fetch_add(1);
		if (index >= pool.total) break;
		// The user may have pressed Stop during the queue claim above.
		if (pool.job.stopRequested && pool.job.stopRequested->load()) break;
		const CString file = pool.catalog.GetBatchFileInfo(index);
        ActiveBatchFileScope activeFile(pool, file);
		PostBatchThrottled(pool, pool.finished.load(), file, false);
		BatchPerformanceScope measure(pool, index, file);
		measure.perf.legacyIdctAvx2 = legacyIdctAvx2;

		try {

			// If an entire EXTRACTED tree was selected, never repair earlier
			// recovered copies again (which would otherwise grow every run).
			if (pool.job.repairExisting) {
				const CString recoveredDir = pool.job.extractDirectory + _T("\\JPG_RECOVERED\\");
				if (file.Left(recoveredDir.GetLength()).CompareNoCase(recoveredDir) == 0) {
					measure.perf.status = "SKIPPED_RECOVERED";
					const unsigned done = ++pool.finished;
					PostBatchThrottled(pool, done, file, true);
					continue;
				}
			}
			CFileStatus status;
			if (!CFile::GetStatus(file, status)) {
				measure.perf.status = "MISSING";
				measure.perf.errorDetail = _T("Input file disappeared before processing");
				++pool.failures;
				const unsigned done = ++pool.finished;
				PostBatchThrottled(pool, done, file, true);
				continue;
			}
			if (status.m_size == 0) { // File became empty after list enumeration.
				measure.perf.status = "EMPTY";
				const unsigned done = ++pool.finished;
				PostBatchThrottled(pool, done, file, true);
				continue;
			}
			measure.perf.inputBytes = static_cast<std::uint64_t>(status.m_size);
			const std::uint64_t exportLimitBytes = ExportLimitBytes(pool);
			const std::uint64_t minExportBytes = ExportMinBytes(pool);
			if (pool.job.repairExisting) {
				PostBatchStage(pool, file, _T("JPEG standalone repair"), measure.perf.inputBytes);
				CString stem;
				stem.Format(_T("%s\\JPG_RECOVERED\\%08u_%s.recovered.export"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				BuildBatchDirectoryPath(stem + _T(".jpg"));
				modernjpeg::RepairResult result;
				{
					modernjpeg::ScopedMilliseconds timer(measure.perf.repairMs);
					if (!modernjpeg::RepairExistingJpeg((LPCTSTR)file, (LPCTSTR)stem, result)) {
						MarkBatchFileError(measure.perf, _T("Standalone JPEG repair"),
							CString(result.detail.c_str()));
						++pool.failures;
					}
				}
				measure.perf.repairWriteMs += result.writeMs;
				measure.perf.structureMs += result.before.structureMs + result.after.structureMs;
				measure.perf.wicMs += result.before.decoderMs + result.after.decoderMs;
				measure.perf.checked++;
				if (result.status == "REPAIRED") {
					++measure.perf.repaired; ++measure.perf.recoveredCopies;
				}
				RecordRepair(pool, file, result);
				const unsigned done = ++pool.finished;
				PostBatchThrottled(pool, done, file, true);
				continue;
			}
			CString relative = file.Mid(pool.job.inputDirectory.GetLength());
			if (!relative.IsEmpty() && relative[0] != _T('\\'))
				relative = _T("\\") + relative;
			const auto unifiedStart = std::chrono::steady_clock::now();
			modernscan::Index signatureIndex;
			modernscan::Statistics signatureStats;
			UnifiedOutputCounts unifiedOutputs;
			const bool attemptIndex = ShouldBuildSignatureIndex(pool,
				measure.perf.inputBytes);
			bool indexed = false;
			if (attemptIndex) {
					PostBatchStage(pool, file, _T("Signature index"), measure.perf.inputBytes);
				modernjpeg::ScopedMilliseconds timer(measure.perf.indexMs);
				indexed = TryRecoveryCall([&]() { return modernscan::ScanFile((LPCTSTR)file,
					signatureIndex, signatureStats); }, signatureStats.error);
				if (indexed) {
					++pool.unifiedScanned;
					measure.perf.indexMode = "UNIFIED";
				} else {
					++pool.unifiedFallbacks; // Full scans preserve every candidate.
					measure.perf.indexMode = "INDEX_FAILED_FULL_SCAN";
					measure.perf.errorDetail = _T("Signature index fallback: ") +
						CString(signatureStats.error.c_str());
				}
			} else {
				++pool.unifiedBypasses;
				signatureStats.inputBytes = measure.perf.inputBytes;
			}
			const modernscan::Index* signatureHints = indexed ? &signatureIndex : NULL;
			// Only a completed, non-saturated index can prove that an image
			// family has no candidates. Retain both JPEG engines unconditionally:
			// the legacy forensic decoder has independent recovery semantics.
			const auto hasCandidates = [signatureHints](modernscan::Family family) {
				return !signatureHints || signatureHints->HasCandidates(family);
			};
			RecordUnifiedSignature(pool, file, index, "SCAN", indexed,
				signatureIndex, signatureStats, unifiedOutputs,
				indexed ? "INDEX_READY" : measure.perf.indexMode, 0);
			// The ONLY per-input TXT: the modern 64-bit JPEG carver's report.
			// No report is created if JPG was not selected.
			CString modernLog = pool.job.logDirectory + relative + _T("_report.txt");
			CString prefix;
			prefix.Format(_T("%s\\JPG\\%08u_%s.carver.export"),
				(LPCTSTR)pool.job.extractDirectory, index,
				(LPCTSTR)CString(PathFindFileName(file)));

			// Every worker owns an independent decoder. Folder creation is
			// idempotent even when workers encounter the same subdirectory.
			if (pool.extractJpg)
				BuildBatchDirectoryPath(modernLog);
			if (pool.extractJpg)
				BuildBatchDirectoryPath(prefix + _T(".jpg"));

			modernjpeg::Statistics stats;
			std::vector<std::wstring> modernOutputs;
			std::vector<CString> legacyOutputs;
			if (pool.extractJpg) {
					PostBatchStage(pool, file, _T("JPEG modern"), measure.perf.inputBytes);
				{
					modernjpeg::ScopedMilliseconds timer(measure.perf.modernMs);
					if (!TryRecoveryCall([&]() { return modernjpeg::RecoverFile((LPCTSTR)file, (LPCTSTR)prefix,
						(LPCTSTR)modernLog, stats, &modernOutputs, signatureHints,
						exportLimitBytes, minExportBytes); }, stats.error)) {
						MarkBatchFileError(measure.perf, _T("Modern JPEG"),
							CString(stats.error.c_str()));
						++pool.failures;
					}
				}
				if (!stats.reportError.empty()) {
                        MarkBatchFileError(measure.perf, _T("JPEG report (images preserved)"),
                            CString(stats.reportError.c_str())); ++pool.failures;
                    }
                    measure.perf.modernFiles = static_cast<unsigned>(stats.recovered + stats.incomplete);
				measure.perf.skippedModern = stats.skippedSize;
				pool.jpegSizeSkippedModern.fetch_add(stats.skippedSize);
				unifiedOutputs.jpegModern = static_cast<unsigned>(modernOutputs.size());
				measure.perf.modernBytes = stats.exportedBytes;
				measure.perf.candidates = stats.candidates;
				measure.perf.rejected = stats.rejected;
				measure.perf.avx2 = stats.avx2;
				measure.perf.modernReadMs = stats.readMs;
				measure.perf.modernScanMs = stats.scanMs;
				measure.perf.modernParseMs = stats.parseMs;
				measure.perf.modernCopyMs = stats.copyMs;
				// Inspect the modern carver's outputs immediately, even if the
				// subsequent legacy forensic decoder encounters a bad input.
				if (pool.job.autoRepair) {
						if (!modernOutputs.empty()) PostBatchStage(pool, file, _T("JPEG modern repair"), measure.perf.inputBytes);
					for (std::size_t i = 0; i < modernOutputs.size(); ++i) {
						const CString exported(modernOutputs[i].c_str());
						ContinueRecoveryStage(pool, measure.perf, _T("JPEG repair"), [&]() { InspectAndRepair(pool, file, exported, measure.perf); });
					}
				}
			}

            if (pool.extractJpg) {
                PostBatchStage(pool, file, _T("JPEG legacy"), measure.perf.inputBytes);
                modernjpeg::ScopedMilliseconds timer(measure.perf.legacyMs);
                const auto runLegacy = [&](std::uint64_t offset, std::uint64_t viewBytes) {
                    std::string failure;
                    const bool okay = TryRecoveryCall([&]() {
                        legacyDecoder->SetBatchSingleFile(file, modernLog, offset, viewBytes);
                        legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg,
                            pool.job.extractDirectory, pool.job.formats, index,
                            &legacyOutputs, exportLimitBytes, minExportBytes);
                        return legacyDecoder->GetLegacyIoFailures() == 0;
                    }, failure);
                    if (!okay) {
                        if (failure.empty()) failure = "Cannot read or export a legacy JPEG candidate";
                        MarkBatchFileError(measure.perf, _T("Legacy JPEG"), CString(failure.c_str()));
                        ++pool.failures;
                    }
                    const unsigned skipped = legacyDecoder->GetLegacySizeLimitSkipped();
                    measure.perf.skippedLegacy += skipped;
                    pool.jpegSizeSkippedLegacy.fetch_add(skipped);
                    const modernjpeg::LegacyStageTimings stages = legacyDecoder->GetLegacyStageTimings();
                    measure.perf.legacyInitialMs += stages.initialMs;
                    measure.perf.legacySearchMs += stages.searchMs;
                    measure.perf.legacyParseMs += stages.parseMs;
                    measure.perf.legacyExportMs += stages.exportMs;
                    measure.perf.legacyLogMs += stages.logMs;
                    measure.perf.legacySearchCalls += stages.searchCalls;
                    measure.perf.legacyParseCalls += stages.parseCalls;
                    measure.perf.legacySignatureSkipBytes += stages.signatureSkipBytes;
                };
                if (status.m_size <= 0xFFFFFFFFULL) runLegacy(0, 0);
                else {
                    modernjpeg::legacylarge::Statistics largeStats;
                    const bool okay = TryRecoveryCall([&]() {
                        return modernjpeg::legacylarge::ForEachCandidateOffset(
                            static_cast<LPCTSTR>(file), [&](std::uint64_t offset) {
                                const std::uint64_t bytes = modernjpeg::legacylarge::BoundedSpanBytes(
                                    largeStats.inputBytes - offset, exportLimitBytes);
                                runLegacy(offset, bytes);
                                return true;
                            }, largeStats, signatureHints);
                    }, largeStats.error);
                    if (!okay) {
                        MarkBatchFileError(measure.perf, _T("Large-file legacy JPEG scan"), CString(largeStats.error.c_str()));
                        ++pool.failures;
                    }
                }
                measure.perf.legacyFiles = static_cast<unsigned>(legacyOutputs.size());
                unifiedOutputs.jpegLegacy = static_cast<unsigned>(legacyOutputs.size());
            }

			if (pool.job.autoRepair) {
					if (!legacyOutputs.empty()) PostBatchStage(pool, file, _T("JPEG legacy repair"), measure.perf.inputBytes);
				for (std::size_t i = 0; i < legacyOutputs.size(); ++i) {
					ContinueRecoveryStage(pool, measure.perf, _T("Legacy JPEG repair"), [&]() { InspectAndRepair(pool, file, legacyOutputs[i], measure.perf); });
				}
			}
			// New independent PNG/APNG module. Runs only when selected and only
			// after both original JPEG extractors have finished this input.
			if ((pool.extractPng || pool.extractApng) &&
				hasCandidates(modernscan::Family::Png)) {
					PostBatchStage(pool, file, _T("PNG/APNG"), measure.perf.inputBytes);
				CString pngPrefix;
				pngPrefix.Format(_T("%s\\PNG\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				BuildBatchDirectoryPath(pngPrefix + _T(".png"));
				modernpng::Statistics pngStats;
				std::vector<modernpng::Recovered> pngOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.pngMs);
				if (!TryRecoveryCall([&]() { return modernpng::CarveFile((LPCTSTR)file, (LPCTSTR)pngPrefix,
					std::wstring(), pool.extractPng, pool.extractApng,
					pool.job.autoRepair, pngStats, &pngOutputs, signatureHints,
					exportLimitBytes, minExportBytes); }, pngStats.error)) {
					MarkBatchFileError(measure.perf, _T("PNG/APNG"),
						CString(pngStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedPng = pngStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(pngStats.skippedSize);
				for (const auto& entry : pngOutputs) {
					if (entry.inspection.animated) {
						++pool.apngExtracted; ++measure.perf.apngFiles;
					} else {
						++pool.pngExtracted; ++measure.perf.pngFiles;
					}
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, _T("PNG repair"), [&]() { InspectAndRepairPng(pool, file, entry, measure.perf); });
				}
				unifiedOutputs.pngApng = static_cast<unsigned>(pngOutputs.size());
			}
			// WebP is a separate RIFF scanner. Do not route it through either
			// JPEG decoder, and preserve its original file bytes and naming.
			if (pool.extractWebp && hasCandidates(modernscan::Family::Webp)) {
					PostBatchStage(pool, file, _T("WebP"), measure.perf.inputBytes);
				CString webpPrefix;
				webpPrefix.Format(_T("%s\\WEBP\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				BuildBatchDirectoryPath(webpPrefix + _T(".webp"));
				modernwebp::Statistics webpStats;
				std::vector<modernwebp::Recovered> webpOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.webpMs);
				if (!TryRecoveryCall([&]() { return modernwebp::CarveFile((LPCTSTR)file, (LPCTSTR)webpPrefix,
					std::wstring(), pool.job.autoRepair, webpStats, &webpOutputs,
					signatureHints, exportLimitBytes, minExportBytes); }, webpStats.error)) {
					MarkBatchFileError(measure.perf, _T("WebP"),
						CString(webpStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedWebp = webpStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(webpStats.skippedSize);
				for (const auto& entry : webpOutputs) {
					++pool.webpExtracted; ++measure.perf.webpFiles;
					if (entry.inspection.animated) ++pool.webpAnimated;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, _T("WebP repair"), [&]() { InspectAndRepairWebp(pool, file, entry, measure.perf); });
				}
				unifiedOutputs.webp = static_cast<unsigned>(webpOutputs.size());
			}
			// Independent TIFF / BigTIFF / DNG forensic extraction, including
			// images embedded inside disk dumps and arbitrary input files.
			if ((pool.extractTiff || pool.extractDng) &&
				hasCandidates(modernscan::Family::Tiff)) {
					PostBatchStage(pool, file, _T("TIFF/DNG"), measure.perf.inputBytes);
				CString tiffPrefix, dngPrefix;
				tiffPrefix.Format(_T("%s\\TIFF\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				dngPrefix.Format(_T("%s\\DNG\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				if (pool.extractTiff) BuildBatchDirectoryPath(tiffPrefix + _T(".tif"));
				if (pool.extractDng) BuildBatchDirectoryPath(dngPrefix + _T(".dng"));
				moderntiff::Statistics tiffStats;
				std::vector<moderntiff::Recovered> tiffOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.tiffMs);
				if (!TryRecoveryCall([&]() { return moderntiff::CarveFile((LPCTSTR)file, (LPCTSTR)tiffPrefix,
					(LPCTSTR)dngPrefix, std::wstring(),
					pool.extractTiff, pool.extractDng,
					pool.job.autoRepair, tiffStats, &tiffOutputs, signatureHints,
					exportLimitBytes, minExportBytes); }, tiffStats.error)) {
					MarkBatchFileError(measure.perf, _T("TIFF/DNG"),
						CString(tiffStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedTiff = tiffStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(tiffStats.skippedSize);
				for (const auto& entry : tiffOutputs) {
					if (entry.inspection.dng) {
						++pool.dngExtracted; ++measure.perf.dngFiles;
					} else {
						++pool.tiffExtracted; ++measure.perf.tiffFiles;
					}
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, _T("TIFF repair"), [&]() { InspectAndRepairTiffDng(pool, file, entry, measure.perf); });
				}
				unifiedOutputs.tiffDng = static_cast<unsigned>(tiffOutputs.size());
			}
			// Camera RAW formats share one signature pass per input. No
			// single-image splitting and no replacement of any older decoder.
			if (!pool.rawFormats.empty() &&
				hasCandidates(modernscan::Family::Raw)) {
					PostBatchStage(pool, file, _T("Camera RAW"), measure.perf.inputBytes);
				CString rawPrefix;
				rawPrefix.Format(_T("%s\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				for (const auto& fmt : pool.rawFormats) {
					const CString type(fmt.c_str());
					const CString folder = pool.job.extractDirectory + _T("\\") +
						type + _T("\\dummy.export.raw");
					BuildBatchDirectoryPath(folder);
				}
				modernraw::Statistics rawStats;
				std::vector<modernraw::Recovered> rawOutputs;
					RawBatchProgressContext rawProgress = { &pool, &file, measure.perf.inputBytes >= 64ULL * 1024 * 1024, false };
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.rawMs);
				if (!TryRecoveryCall([&]() { return modernraw::CarveFile((LPCTSTR)file, (LPCTSTR)rawPrefix,
					std::wstring(), pool.rawFormats, pool.job.autoRepair,
					rawStats, &rawOutputs, signatureHints, exportLimitBytes,
						minExportBytes, &ReportRawBatchProgress, &rawProgress); }, rawStats.error)) {
					MarkBatchFileError(measure.perf, _T("Camera RAW"),
						CString(rawStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedRaw = rawStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(rawStats.skippedSize);
				for (const auto& entry : rawOutputs) {
					++pool.rawExtracted; ++measure.perf.rawFiles;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, _T("RAW repair"), [&]() { InspectAndRepairCameraRaw(pool, file,
							entry, measure.perf); });
				}
				unifiedOutputs.cameraRaw = static_cast<unsigned>(rawOutputs.size());
			}
			// HEIC/HEIF/AVIF share one ISO BMFF scan with TXT output disabled.
			if (!pool.heifFormats.empty() &&
				hasCandidates(modernscan::Family::Heif)) {
					PostBatchStage(pool, file, _T("HEIC/HEIF/AVIF"), measure.perf.inputBytes);
				CString heifPrefix;
				heifPrefix.Format(_T("%s\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				for (const auto& fmt : pool.heifFormats) {
					const CString type(fmt.c_str());
					BuildBatchDirectoryPath(pool.job.extractDirectory + _T("\\") +
						type + _T("\\dummy.export.heif"));
				}
				modernheif::Statistics heifStats;
				std::vector<modernheif::Recovered> heifOutputs;
                RawBatchProgressContext heifProgress = { &pool, &file,
                    measure.perf.inputBytes >= 64ULL * 1024 * 1024, false };
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.heifMs);
				if (!TryRecoveryCall([&]() { return modernheif::CarveFile((LPCTSTR)file, (LPCTSTR)heifPrefix,
					std::wstring(), pool.heifFormats, pool.job.autoRepair,
					heifStats, &heifOutputs, signatureHints, exportLimitBytes,
					minExportBytes, &ReportHeifBatchProgress, &heifProgress); }, heifStats.error)) {
					MarkBatchFileError(measure.perf, _T("HEIC/HEIF/AVIF"),
						CString(heifStats.error.c_str()));
					++pool.failures;
				}
				}
				measure.perf.skippedHeif = heifStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(heifStats.skippedSize);
                if (pool.job.autoRepair && !heifOutputs.empty())
                    PostBatchStage(pool, file, _T("HEIF/AVIF repair"), measure.perf.inputBytes);
				for (const auto& entry : heifOutputs) {
					++pool.heifExtracted; ++measure.perf.heifFiles;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, _T("HEIF repair"), [&]() { InspectAndRepairHeifAvif(pool, file,
							entry, measure.perf); });
				}
				unifiedOutputs.heifAvif = static_cast<unsigned>(heifOutputs.size());
			}
			// Independent extra formats: GIF, BMP, PSD/PSB, JPEG 2000 and JXL.
			// The existing JPEG/PNG/WebP/TIFF/RAW/HEIF paths are unchanged.
			if (!pool.extraFormats.empty() &&
				hasCandidates(modernscan::Family::Extra)) {
					PostBatchStage(pool, file, _T("Extra images"), measure.perf.inputBytes);
				CString extraPrefix;
				extraPrefix.Format(_T("%s\\%08u_%s"),
					(LPCTSTR)pool.job.extractDirectory, index,
					(LPCTSTR)CString(PathFindFileName(file)));
				for (const auto& fmt : pool.extraFormats) {
					const CString type(fmt.c_str());
					BuildBatchDirectoryPath(pool.job.extractDirectory + _T("\\") +
						type + _T("\\dummy.export.extra"));
				}
				modernextra::Statistics extraStats;
				std::vector<modernextra::Recovered> extraOutputs;
				{
				modernjpeg::ScopedMilliseconds timer(measure.perf.extraMs);
				if (!TryRecoveryCall([&]() { return modernextra::CarveFile((LPCTSTR)file, (LPCTSTR)extraPrefix,
					std::wstring(), pool.extraFormats, extraStats, &extraOutputs,
					signatureHints, exportLimitBytes, minExportBytes, &pool.jpeg2000Index); }, extraStats.error)) {
					MarkBatchFileError(measure.perf, _T("Additional images"),
						CString(extraStats.error.c_str()));
					++pool.failures;
				}
				}
				pool.jpeg2000Duplicates.fetch_add(extraStats.duplicates);
				measure.perf.skippedExtra = extraStats.skippedSize;
				pool.otherSizeSkipped.fetch_add(extraStats.skippedSize);
				for (const auto& entry : extraOutputs) {
					++pool.extraExtracted; ++measure.perf.extraFiles;
					if (pool.job.autoRepair)
						ContinueRecoveryStage(pool, measure.perf, _T("Additional image repair"), [&]() { InspectAndRepairExtraImage(pool, file,
							entry, measure.perf); });
				}
				unifiedOutputs.extra = static_cast<unsigned>(extraOutputs.size());
			}
            if(!pool.videoFormats.empty()) {
                PostBatchStage(pool,file,_T("Video"),measure.perf.inputBytes);
                CString videoPrefix;
                videoPrefix.Format(_T("%s\\VIDEO\\%08u_%s"),static_cast<LPCTSTR>(pool.job.extractDirectory),
                    index,PathFindFileName(static_cast<LPCTSTR>(file)));
                BuildBatchDirectoryPath(videoPrefix+_T(".mp4"));
                modernvideo::Statistics video;
                VideoBatchProgressContext context={&pool,&file};
                const bool okay=TryRecoveryCall([&]() {
                    return modernvideo::CarveFile(static_cast<LPCTSTR>(file),static_cast<LPCTSTR>(videoPrefix),
                        pool.videoFormats,video,pool.job.videoMaxBytes,pool.job.videoMinBytes,
                        [&](const modernvideo::Recovered& r) {return RecordVideoPart(pool,file,r);},
                        &pool.videoIndex,&ReportVideoBatchProgress,&context);
                },video.error);
                pool.videoStreams.fetch_add(video.streams);pool.videoParts.fetch_add(video.parts);
                pool.videoReused.fetch_add(video.reused);pool.videoSkipped.fetch_add(video.skippedSize);
                if(!okay) {
                    MarkBatchFileError(measure.perf,_T("Video"),CString(video.error.c_str()));++pool.failures;
                    RecordBatchIssue(pool,file,_T("VIDEO_ERROR"),CString(video.error.c_str()));
                }
            }
			const double unifiedWallMs = std::chrono::duration<double, std::milli>(
				std::chrono::steady_clock::now() - unifiedStart).count();
			RecordUnifiedSignature(pool, file, index, "DONE", indexed,
				signatureIndex, signatureStats, unifiedOutputs,
				measure.perf.status, unifiedWallMs);
		} catch (CException* ex) {
			TCHAR buffer[512] = {};
			const CString detail = ex->GetErrorMessage(buffer, 512) ?
				CString(buffer) : CString(_T("MFC exception"));
			ex->Delete();
			MarkBatchFileError(measure.perf, _T("Batch input"), detail);
			++pool.failures;
		} catch (const std::exception& ex) {
			MarkBatchFileError(measure.perf, _T("Batch input"), CString(ex.what()));
			++pool.failures;
		} catch (...) {
			MarkBatchFileError(measure.perf, _T("Batch input"),
				_T("Unexpected exception during processing"));
			++pool.failures;
		}
		const unsigned done = ++pool.finished;
		PostBatchThrottled(pool, done, file, true);
	}
	} catch (CException* ex) {
		ex->Delete();
		++pool.failures;
	} catch (...) {
		++pool.failures;
	}
	return 0;
}

struct BatchChildThreads
{
	std::vector<CWinThread*> threads;
	void Join()
	{
		for (std::size_t i = 0; i < threads.size(); ++i) {
			::WaitForSingleObject(threads[i]->m_hThread, INFINITE);
			delete threads[i];
		}
		threads.clear();
	}
	~BatchChildThreads() { Join(); }
};

void FinishBatchManifest(BatchPool& pool, bool stopped, double wallMs)
{
	if (!pool.manifestReport) return;
	const unsigned completed = pool.finished.load();
	const unsigned failures = pool.failures.load();
	CString details;
	details.Format(_T("Processed %u of %u input files; %u errors"),
		completed, pool.total, failures);
	const std::uint64_t repaired =
		static_cast<std::uint64_t>(pool.measuredRepaired) +
		pool.pngRepaired.load() + pool.webpRepaired.load() +
		pool.tiffRepaired.load() + pool.rawRepaired.load() +
		pool.heifRepaired.load() + pool.extraRepaired.load();
	const std::string row =
		"\"__TOTAL__\"," + std::string(stopped ? "STOPPED" :
			(failures ? "FAILED" : "COMPLETED")) + "," +
		QuoteCsv(ToUtf8(details)) + "," +
		std::to_string(pool.manifestInputBytes) + "," +
		std::to_string(pool.modernExtracted) + "," +
		std::to_string(pool.legacyExtracted) + "," +
		std::to_string(pool.pngExtracted.load()) + "," +
		std::to_string(pool.apngExtracted.load()) + "," +
		std::to_string(pool.webpExtracted.load()) + "," +
		std::to_string(pool.tiffExtracted.load()) + "," +
		std::to_string(pool.dngExtracted.load()) + "," +
		std::to_string(pool.rawExtracted.load()) + "," +
		std::to_string(pool.heifExtracted.load()) + "," +
		std::to_string(pool.extraExtracted.load()) + "," +
		std::to_string(repaired) + "," +
		std::to_string(pool.jpegSizeSkippedModern.load()) + "," +
		std::to_string(pool.jpegSizeSkippedLegacy.load()) + "," +
		std::to_string(pool.manifestSkippedPng) + "," +
		std::to_string(pool.manifestSkippedWebp) + "," +
		std::to_string(pool.manifestSkippedTiff) + "," +
		std::to_string(pool.manifestSkippedRaw) + "," +
		std::to_string(pool.manifestSkippedHeif) + "," +
		std::to_string(pool.manifestSkippedExtra) + "," +
		std::to_string(pool.repairedSizeSkipped.load()) + "," +
		std::to_string(wallMs) + ",\"TOTAL\"," +
		std::to_string(pool.indexMs) + "," +
		std::to_string(pool.modernMs) + "," +
		std::to_string(pool.legacyMs) + "," +
		std::to_string(pool.pngMs) + "," +
		std::to_string(pool.webpMs) + "," +
		std::to_string(pool.tiffMs) + "," +
		std::to_string(pool.rawMs) + "," +
		std::to_string(pool.heifMs) + "," +
		std::to_string(pool.extraMs) + "," +
		std::to_string(pool.integrityMs) + "," +
		std::to_string(pool.repairMs) + "," +
		std::to_string(pool.jpegIntegrityMs) + "," +
		std::to_string(pool.pngIntegrityMs) + "," +
		std::to_string(pool.webpIntegrityMs) + "," +
		std::to_string(pool.tiffIntegrityMs) + "," +
		std::to_string(pool.rawIntegrityMs) + "," +
		std::to_string(pool.heifIntegrityMs) + "," +
		std::to_string(pool.extraIntegrityMs) + "," +
		std::to_string(pool.legacyInitialMs) + "," +
		std::to_string(pool.legacySearchMs) + "," +
		std::to_string(pool.legacyParseMs) + "," +
		std::to_string(pool.legacyExportMs) + "," +
		std::to_string(pool.legacyLogMs) + "," +
		std::to_string(pool.legacySearchCalls) + "," +
		std::to_string(pool.legacyParseCalls) + "," +
		std::to_string(pool.legacySignatureSkipBytes) + "\r\n";
	if (std::fwrite(row.data(), 1, row.size(), pool.manifestReport) != row.size() ||
		std::fflush(pool.manifestReport) != 0) ++pool.failures;
}

// On Windows 10 / Server 2019 and earlier, newly created threads inherit
// one processor group (at most 64 logical CPUs). A pool of 128 threads alone
// therefore does not use all groups. Discover their REAL active masks and
// assign suspended MFC workers across groups before resuming them. Windows
// 11 / Server 2022 can distribute groups automatically, but explicit even
// distribution also works there. Do nothing when there is just one group.
#if defined(_WIN64)
std::vector<GROUP_AFFINITY> EnumerateActiveProcessorGroups()
{
	std::vector<GROUP_AFFINITY> groups;
	DWORD required = 0;
	::GetLogicalProcessorInformationEx(RelationGroup, NULL, &required);
	if (!required || ::GetLastError() != ERROR_INSUFFICIENT_BUFFER)
		return groups;
	std::vector<BYTE> buffer(required);
	if (!::GetLogicalProcessorInformationEx(RelationGroup,
		reinterpret_cast<PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX>(buffer.data()),
		&required))
		return groups;
	const SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX* info =
		reinterpret_cast<const SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX*>(buffer.data());
	if (info->Relationship != RelationGroup || info->Size > required)
		return groups;
	const WORD count = info->Group.ActiveGroupCount;
	if (!count || info->Size < sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX) +
		static_cast<std::size_t>(count - 1) * sizeof(PROCESSOR_GROUP_INFO))
		return groups;
	for (WORD g = 0; g < count; ++g) {
		const KAFFINITY mask = info->Group.GroupInfo[g].ActiveProcessorMask;
		if (!mask) continue;
		GROUP_AFFINITY affinity = {};
		affinity.Group = g;
		affinity.Mask = mask;
		groups.push_back(affinity);
	}
	return groups;
}
#endif // _WIN64

UINT AFX_CDECL RunBatchWorker(LPVOID parameter)
{
	std::unique_ptr<BatchWorkerContext> job(static_cast<BatchWorkerContext*>(parameter));
	bool success = true;
	bool stopped = false;
	CString error;
	const modernjpeg::PerfClock::time_point batchStart = modernjpeg::PerfClock::now();

	try {
		DecoderThreadScope catalogScope;
		// This core builds a read-only file list. Each child creates a
		// separate decoder for full parallel analysis and extraction.
		CJPEGsnoopCore core;
		core.SetStatusBar(NULL);
		core.B_SetStatusBar(NULL);
		if (job->repairExisting) {
			// Selecting EXTRACTED itself is convenient: prefer its original
			// JPG directory rather than re-reading JPG_RECOVERED copies.
			const CString jpgDir = job->inputDirectory + _T("\\JPG");
			const DWORD attributes = ::GetFileAttributes(jpgDir);
			if (attributes != INVALID_FILE_ATTRIBUTES &&
				(attributes & FILE_ATTRIBUTE_DIRECTORY))
				job->inputDirectory = jpgDir;
		}
		const modernjpeg::PerfClock::time_point catalogStart = modernjpeg::PerfClock::now();
		core.GenBatchFileList(job->inputDirectory, job->logDirectory,
			job->recurse, !job->repairExisting);
		const double catalogMs = modernjpeg::ElapsedMilliseconds(catalogStart);
		BatchPool pool(*job, core);
		pool.lastNotice = ::GetTickCount() - 200;
		pool.lastStageNotice = ::GetTickCount() - 200;
		CString formats = _T(",") + job->formats + _T(",");
		formats.MakeUpper();
		pool.extractJpg = job->formats == _T("*") ||
			formats.Find(_T(",JPG,")) >= 0 || formats.Find(_T(",JPEG,")) >= 0;
		pool.extractPng = !job->repairExisting &&
			(job->formats == _T("*") || formats.Find(_T(",PNG,")) >= 0);
		pool.extractApng = !job->repairExisting &&
			(job->formats == _T("*") || formats.Find(_T(",APNG,")) >= 0);
		pool.extractWebp = !job->repairExisting &&
			(job->formats == _T("*") || formats.Find(_T(",WEBP,")) >= 0);
		pool.extractTiff = !job->repairExisting &&
			(job->formats == _T("*") || formats.Find(_T(",TIF,")) >= 0 ||
			formats.Find(_T(",TIFF,")) >= 0);
		pool.extractDng = !job->repairExisting &&
			(job->formats == _T("*") || formats.Find(_T(",DNG,")) >= 0);
        if(!job->repairExisting) {
            if(job->formats==_T("*"))pool.videoFormats.push_back("VIDEO");
            else {
                const char* codes[]={"VIDEO","H264","H265","AV1","VP9","VP8","MPEG2","MPEG4","VC1","MJPEG","OTHER_VIDEO","X264","X265","AV01","VP90"};
                for(auto code:codes) {
                    const CString token=_T(",")+CString(code)+_T(",");
                    if(formats.Find(token)>=0)pool.videoFormats.push_back(code);
                }
            }
        }
		// All supported camera RAW formats are found in a single independent
		// scan of each input. The selection dialog controls the format filter.
		if (!job->repairExisting) {
			const TCHAR* const rawLabels[] = {
				_T("NEF"), _T("CR2"), _T("ARW"), _T("RAF"),
				_T("ORF"), _T("RW2"), _T("PEF"), _T("SRW"), _T("CR3")
			};
			const char* const rawCodes[] = {
				"NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3"
			};
			for (unsigned i = 0; i < sizeof(rawLabels) / sizeof(rawLabels[0]); ++i) {
				CString needle;
				needle.Format(_T(",%s,"), rawLabels[i]);
				if (job->formats == _T("*") || formats.Find(needle) >= 0)
					pool.rawFormats.push_back(rawCodes[i]);
			}
		}
		if (!job->repairExisting) {
			const TCHAR* const heifLabels[] = {
				_T("HEIC"), _T("HEIF"), _T("AVIF")
			};
			const char* const heifCodes[] = { "HEIC", "HEIF", "AVIF" };
			for (unsigned i = 0; i < sizeof(heifLabels) / sizeof(heifLabels[0]); ++i) {
				CString needle;
				needle.Format(_T(",%s,"), heifLabels[i]);
				if (job->formats == _T("*") || formats.Find(needle) >= 0)
					pool.heifFormats.push_back(heifCodes[i]);
			}
		}
		// Legacy diagnostic CSV files are intentionally excluded from the
		// production build. Automatic Repair still executes for every format.
#if 0
		if (job->autoRepair && !pool.heifFormats.empty()) {
			const CString path = job->extractDirectory +
				_T("\\REPORTS\\heif_avif_integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\heif_avif_integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.heifReport, candidate, L"wbx");
				if (!err && pool.heifReport) {
					pool.heifReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.heifReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("HEIC/HEIF/AVIF: unable to create a new integrity report"),
					false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,exported_file,format,major_brand,structure_verdict,image_decode,decode_backend,bytes,boxes,meta_boxes,item_extents,repair_status,repair_method,repaired_file,detail\r\n";
				std::fwrite(bom, 1, 3, pool.heifReport);
				std::fwrite(header, 1, std::strlen(header), pool.heifReport);
			}
		}
#endif // HEIF integrity CSV disabled.
		if (!job->repairExisting) {
			const TCHAR* const extraLabels[] = {
				_T("GIF"), _T("BMP"), _T("PSD"), _T("PSB"),
				_T("JP2"), _T("J2K"), _T("JXL")
			};
			const char* const extraCodes[] = {
				"GIF", "BMP", "PSD", "PSB", "JP2", "J2K", "JXL"
			};
			for (unsigned i = 0; i < sizeof(extraLabels) / sizeof(extraLabels[0]); ++i) {
				CString needle;
				needle.Format(_T(",%s,"), extraLabels[i]);
				if (job->formats == _T("*") || formats.Find(needle) >= 0)
					pool.extraFormats.push_back(extraCodes[i]);
			}
		}
#if 0
		if (job->autoRepair && !pool.extraFormats.empty()) {
			const CString path = job->extractDirectory +
				_T("\\REPORTS\\extra_image_integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\extra_image_integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.extraReport, candidate, L"wbx");
				if (!err && pool.extraReport) {
					pool.extraReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.extraReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("Extra image formats: unable to create integrity report"),
					false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,exported_file,format,structure_verdict,image_decode,bytes,source_offset,repair_status,repair_method,repaired_file,detail\r\n";
				std::fwrite(bom, 1, 3, pool.extraReport);
				std::fwrite(header, 1, std::strlen(header), pool.extraReport);
			}
		}
		if (job->autoRepair && !pool.rawFormats.empty()) {
			const CString path = job->extractDirectory +
				_T("\\REPORTS\\camera_raw_integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\camera_raw_integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.rawReport, candidate, L"wbx");
				if (!err && pool.rawReport) {
					pool.rawReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.rawReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("Camera RAW: unable to create a new integrity report"),
					false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,exported_file,format,structure_verdict,image_decode,width,height,bytes,ifds,segments,repair_status,repair_method,repaired_file,detail\r\n";
				std::fwrite(bom, 1, 3, pool.rawReport);
				std::fwrite(header, 1, std::strlen(header), pool.rawReport);
			}
		}
		if (job->autoRepair && (pool.extractTiff || pool.extractDng)) {
			const CString path = job->extractDirectory + _T("\\REPORTS\\tiff_dng_integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\tiff_dng_integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.tiffReport, candidate, L"wbx");
				if (!err && pool.tiffReport) {
					pool.tiffReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.tiffReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("TIFF/DNG: unable to create a new integrity report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,exported_file,format,structure_verdict,image_decode,width,height,bytes,ifds,segments,repair_status,repair_method,repaired_file,detail\r\n";
				std::fwrite(bom, 1, 3, pool.tiffReport);
				std::fwrite(header, 1, std::strlen(header), pool.tiffReport);
			}
		}
		if (job->autoRepair && pool.extractWebp) {
			const CString path = job->extractDirectory + _T("\\REPORTS\\webp_integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\webp_integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.webpReport, candidate, L"wbx");
				if (!err && pool.webpReport) {
					pool.webpReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.webpReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("WebP: unable to create a new integrity report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,exported_file,format,structure_verdict,image_decode,width,height,bytes,chunks,frames,declared_riff_size,repair_status,repair_method,repaired_file,detail\r\n";
				std::fwrite(bom, 1, 3, pool.webpReport);
				std::fwrite(header, 1, std::strlen(header), pool.webpReport);
			}
		}
		if (!job->repairExisting && job->autoRepair &&
			(pool.extractPng || pool.extractApng)) {
			const CString path = job->extractDirectory + _T("\\REPORTS\\png_integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\png_integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.pngReport, candidate, L"wbx");
				if (!err && pool.pngReport) {
					pool.pngReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.pngReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("PNG/APNG: unable to create a new integrity report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,exported_file,format,structure_verdict,default_image_decode,width,height,bytes,chunks,frames,crc_errors,repair_status,repair_method,repaired_file,detail\r\n";
				std::fwrite(bom, 1, 3, pool.pngReport);
				std::fwrite(header, 1, std::strlen(header), pool.pngReport);
			}
		}
		{
			CString path = job->extractDirectory + _T("\\REPORTS\\performance_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\performance_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t openError = _wfopen_s(&pool.performanceReport, candidate, L"wbx");
				if (!openError && pool.performanceReport) {
					pool.performanceReportPath = candidate;
					break;
				}
				if (openError != EEXIST) break;
			}
			if (!pool.performanceReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("Performance Diagnostics: unable to create a new report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,file_index,status,thread_id,input_bytes,modern_jpeg,legacy_jpeg,modern_export_bytes,carver_candidates,carver_rejected,integrity_checked,repaired_jpeg,avx2,modern_ms,carver_read_ms,carver_scan_ms,carver_parse_ms,carver_copy_ms,legacy_ms,integrity_ms,structure_ms,wic_decode_ms,repair_ms,repair_write_ms,thread_cpu_ms,file_wall_ms,legacy_idct_avx2,legacy_initial_ms,legacy_signature_search_ms,legacy_frame_parse_ms,legacy_export_ms,legacy_log_ms,legacy_search_calls,legacy_parse_calls,legacy_signature_skip_bytes\r\n";
				std::fwrite(bom, 1, 3, pool.performanceReport);
				std::fwrite(header, 1, std::strlen(header), pool.performanceReport);
			}
		}
		if (job->repairExisting || job->autoRepair) {
			CString path = job->extractDirectory + _T("\\REPORTS\\recovery_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\recovery_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.recoveryReport, candidate, L"wbx");
				if (!err && pool.recoveryReport) {
					pool.recoveryReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.recoveryReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("JPEG Repair: unable to create a new recovery report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header = "source_file,status,method,before_verdict,before_decoder,after_verdict,after_decoder,recovered_file,width,height,original_bytes,detail\r\n";
				std::fwrite(bom, 1, 3, pool.recoveryReport);
				std::fwrite(header, 1, std::strlen(header), pool.recoveryReport);
			}
		}
		if (job->autoRepair) {
			CString path = job->extractDirectory + _T("\\REPORTS\\integrity_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\integrity_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t openError = _wfopen_s(&pool.integrityReport, candidate, L"wbx");
				if (!openError && pool.integrityReport) {
					pool.integrityReportPath = candidate;
					break;
				}
				if (openError != EEXIST) break;
			}
			if (!pool.integrityReport) {
				++pool.failures; // Keep extracting, but record the missing report.
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("JPEG Integrity Analysis: unable to create a new integrity report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header = "source_file,recovered_file,verdict,decoder,width,height,bytes,marker_segments,scans,restart_markers,dqt_tables,dht_tables,decoded_rows,error_offset,detail\r\n";
				std::fwrite(bom, 1, 3, pool.integrityReport);
				std::fwrite(header, 1, std::strlen(header), pool.integrityReport);
			}
		}
#endif // Historical per-format REPORTS CSV files remain disabled.
		// 1.8.6.5 production: all optional REPORTS/*.csv files are disabled.
		// Keep the shared signature index and the original per-input JPG
		// *_report.txt files EXACTLY as in the proven 1.8.6.4.7.2 baseline.
		// Without this report pool.unifiedReport stays null, so the existing
		// RecordUnifiedSignature calls return before doing any CSV work.
#if 0
		if (!job->repairExisting) {
			const CString path = job->extractDirectory +
				_T("\\REPORTS\\unified_signature_report.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\unified_signature_report.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t err = _wfopen_s(&pool.unifiedReport, candidate, L"wbx");
				if (!err && pool.unifiedReport) {
					pool.unifiedReportPath = candidate;
					break;
				}
				if (err != EEXIST) break;
			}
			if (!pool.unifiedReport) {
				++pool.failures;
				PostBatchProgress(job->notifyWindow, 0, pool.total,
					_T("Unified signature diagnostics: cannot create report"), false, true);
			} else {
				const char* bom = "\xEF\xBB\xBF";
				const char* header =
					"source_file,file_index,thread_id,phase,engine,input_bytes,scan_read_bytes,scan_blocks,scan_ms,"
					"jpeg_candidates,jpeg_saturated,jpeg_blocks,jpeg_skipped,"
					"png_candidates,png_saturated,png_blocks,png_skipped,"
					"webp_candidates,webp_saturated,webp_blocks,webp_skipped,"
					"tiff_candidates,tiff_saturated,tiff_blocks,tiff_skipped,"
					"raw_candidates,raw_saturated,raw_blocks,raw_skipped,"
					"heif_candidates,heif_saturated,heif_blocks,heif_skipped,"
					"extra_candidates,extra_saturated,extra_blocks,extra_skipped,"
					"jpeg_modern,jpeg_legacy,png_apng,webp,tiff_dng,"
					"camera_raw,heif_avif,extra,post_scan_wall_ms,status,scan_error\r\n";
				std::fwrite(bom, 1, 3, pool.unifiedReport);
				std::fwrite(header, 1, std::strlen(header), pool.unifiedReport);
				std::fflush(pool.unifiedReport);
			}
		}
#endif // Experimental unified_signature_report.csv disabled in 1.8.6.5.
		// The full per-input CSV manifest belongs to diagnostic alpha builds.
		// Keep its implementation for regression/debugging, but do not create
		// reports or require a writable REPORTS folder in production 1.8.6.5.9.
#if 0 // Production: all CSV diagnostic reports disabled; alpha 1.8.6.5.9a keeps them.
		{
			const CString path = job->extractDirectory +
				_T("\\REPORTS\\batch_manifest.csv");
			core.BuildDirPath(path);
			for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
				CString candidate = path;
				if (attempt)
					candidate.Format(_T("%s\\REPORTS\\batch_manifest.run%06u.csv"),
						(LPCTSTR)job->extractDirectory, attempt);
				const errno_t openError = _wfopen_s(&pool.manifestReport,
					candidate, L"wbx");
				if (!openError && pool.manifestReport) {
					pool.manifestReportPath = candidate;
					break;
				}
				if (openError != EEXIST) break;
			}
			if (!pool.manifestReport)
				throw std::runtime_error("Cannot create the Batch manifest in EXTRACTED\\REPORTS");
			const char* bom = "\xEF\xBB\xBF";
			const char* header =
				"source_file,status,error_detail,input_bytes,modern_jpeg,legacy_jpeg,"
				"png,apng,webp,tiff,dng,camera_raw,heif_avif,extra,recovered_copies,"
				"skipped_modern,skipped_legacy,skipped_png,skipped_webp,"
				"skipped_tiff,skipped_raw,skipped_heif,skipped_extra,"
				"skipped_repair,file_wall_ms,index_mode,index_ms,modern_ms,"
				"legacy_ms,png_ms,webp_ms,tiff_ms,raw_ms,heif_ms,extra_ms,"
				"integrity_ms,repair_ms,jpeg_integrity_ms,png_integrity_ms,"
				"webp_integrity_ms,tiff_integrity_ms,raw_integrity_ms,"
				"heif_integrity_ms,extra_integrity_ms,"
				"legacy_initial_ms,legacy_search_ms,legacy_parse_ms,"
				"legacy_export_ms,legacy_log_ms,legacy_search_calls,"
				"legacy_parse_calls,legacy_signature_skip_bytes\r\n";
			if (std::fwrite(bom, 1, 3, pool.manifestReport) != 3 ||
				std::fwrite(header, 1, std::strlen(header), pool.manifestReport) !=
				std::strlen(header) || std::fflush(pool.manifestReport) != 0)
				throw std::runtime_error("Cannot write the Batch manifest header");
			PostBatchProgress(job->notifyWindow, 0, pool.total,
				_T("Batch manifest: ") + pool.manifestReportPath, false, true);
		}
#endif // Production Batch does not emit batch_manifest.csv.
		// The supervising MFC thread counts toward the selected limit.
		// Each child uses an independent JPEG decoder and diagnostic log.
        SeedJpeg2000Index(pool);
        for (const CString& folder : core.GetBatchEnumerationErrors()) {
            ++pool.failures;
            RecordBatchIssue(pool, folder, _T("DIRECTORY_REVIEW"), _T("Enumeration failed or junction traversal was incomplete"));
            PostBatchProgress(job->notifyWindow, 0, pool.total,
                _T("Review input directory access/traversal: ") + folder, false, true);
        }
		BatchChildThreads children;
		const unsigned requestedWorkers = max(1u, min(job->workers, 128u));
		const unsigned concurrency = min(requestedWorkers, pool.total);
#if defined(_WIN64)
		const std::vector<GROUP_AFFINITY> processorGroups =
			EnumerateActiveProcessorGroups();
		unsigned groupAssigned = 0;
#endif
		children.threads.reserve(concurrency > 0 ? concurrency - 1 : 0);
		for (unsigned i = 1; i < concurrency; ++i) {
			CWinThread* child = AfxBeginThread(RunBatchChild, &pool,
				THREAD_PRIORITY_NORMAL, 0, CREATE_SUSPENDED);
			if (!child) break;
			child->m_bAutoDelete = FALSE;
#if defined(_WIN64)
			if (processorGroups.size() > 1) {
				const GROUP_AFFINITY& desired =
					processorGroups[i % processorGroups.size()];
				if (::SetThreadGroupAffinity(child->m_hThread, &desired, NULL))
					++groupAssigned;
			}
#endif
			children.threads.push_back(child);
		}
#if defined(_WIN64)
		if (concurrency > 1 && processorGroups.size() > 1) {
			CString cpuGroupStatus;
			cpuGroupStatus.Format(
				_T("CPU groups: %u available, affinity assigned to %u of %u child workers"),
				static_cast<unsigned>(processorGroups.size()), groupAssigned,
				static_cast<unsigned>(children.threads.size()));
			PostBatchProgress(job->notifyWindow, 0, pool.total, cpuGroupStatus,
				false, true);
		}
#endif
		pool.startedWorkers = pool.total ?
			1u + static_cast<unsigned>(children.threads.size()) : 0u;
		CString initialStatus;
		initialStatus.Format(_T("Batch workers: requested %u, started %u, input files %u"),
			requestedWorkers, pool.startedWorkers,
			pool.total);
		PostBatchProgress(job->notifyWindow, 0, pool.total, initialStatus, false, true);
		for (std::size_t i = 0; i < children.threads.size(); ++i)
			children.threads[i]->ResumeThread();
		RunBatchChild(&pool);
		children.Join();
		const unsigned completedSummaryFiles = pool.finished.load();
		stopped = job->stopRequested && job->stopRequested->load();
		FinishBatchManifest(pool, stopped,
			modernjpeg::ElapsedMilliseconds(batchStart));
		if (stopped) {
			success = false;
			error.Format(_T("Stopped by user after %u of %u input files. Existing exports and reports were preserved."),
				pool.finished.load(), pool.total);
			PostBatchProgress(job->notifyWindow, pool.finished.load(), pool.total,
				error, false, true);
		}
		CString performanceSummary;
		performanceSummary.Format(
			_T("Batch summary: wall %.2f s, thread CPU %.2f s, catalog %.2f s; worker stages: carver %.2f s, legacy %.2f s, integrity %.2f s, repair %.2f s; files %u, modern JPEG %u, legacy JPEG %u, repaired %u"),
			modernjpeg::ElapsedMilliseconds(batchStart) / 1000.0,
			pool.measuredCpuMs / 1000.0, catalogMs / 1000.0,
			pool.modernMs / 1000.0, pool.legacyMs / 1000.0,
			pool.integrityMs / 1000.0, pool.repairMs / 1000.0,
			pool.measuredFiles, pool.modernExtracted, pool.legacyExtracted,
			pool.measuredRepaired);
		PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
			performanceSummary, false, true);
		CString carverStageSummary;
		carverStageSummary.Format(
			_T("Batch stages (sum across workers): index %.2f s, PNG %.2f s, WebP %.2f s, TIFF/DNG %.2f s, RAW %.2f s, HEIF/AVIF %.2f s, extra %.2f s"),
			pool.indexMs / 1000.0, pool.pngMs / 1000.0,
			pool.webpMs / 1000.0, pool.tiffMs / 1000.0,
			pool.rawMs / 1000.0, pool.heifMs / 1000.0,
			pool.extraMs / 1000.0);
		PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
			carverStageSummary, false, true);
		if (!job->repairExisting) {
			CString exportLimitSummary;
			exportLimitSummary.Format(
				_T("Export size range: minimum %I64u bytes, maximum %I64u bytes (0=unlimited); skipped outside range: modern JPEG %I64u, legacy JPEG %I64u, other images %I64u, repaired copies %I64u"),
				static_cast<unsigned __int64>(job->minExportBytes),
				static_cast<unsigned __int64>(job->maxExportBytes),
				static_cast<unsigned __int64>(pool.jpegSizeSkippedModern.load()),
				static_cast<unsigned __int64>(pool.jpegSizeSkippedLegacy.load()),
				static_cast<unsigned __int64>(pool.otherSizeSkipped.load()),
				static_cast<unsigned __int64>(pool.repairedSizeSkipped.load()));
			PostBatchProgress(job->notifyWindow, pool.finished.load(), pool.total,
				exportLimitSummary, false, true);
		}
        if(!pool.videoFormats.empty()) {
            CString summary;
            summary.Format(_T("Video: streams %I64u, parts %I64u, exact copies reused %I64u; minimum %I64u bytes, maximum part %I64u bytes; skipped outside range %I64u. Parts: VIDEO/video_parts.tsv"),
                pool.videoStreams.load(),pool.videoParts.load(),pool.videoReused.load(),job->videoMinBytes,job->videoMaxBytes,pool.videoSkipped.load());
            PostBatchProgress(job->notifyWindow,completedSummaryFiles,pool.total,summary,false,true);
        }
		CString legacyDetailSummary;
		legacyDetailSummary.Format(
			_T("Legacy stages (sum of workers): initial %.2f s, signature search %.2f s, JPEG parsing %.2f s, export %.2f s, log %.2f s; non-FF bytes skipped in exact signature search %I64u"),
			pool.legacyInitialMs / 1000.0, pool.legacySearchMs / 1000.0,
			pool.legacyParseMs / 1000.0, pool.legacyExportMs / 1000.0,
			pool.legacyLogMs / 1000.0, pool.legacySignatureSkipBytes);
		PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
			legacyDetailSummary, false, true);
		if (!job->repairExisting) {
			CString unifiedSummary;
			unifiedSummary.Format(
				_T("Adaptive signature engine: indexed %u, direct-scan bypass %u, full-scan error fallback %u"),
				pool.unifiedScanned.load(), pool.unifiedBypasses.load(),
				pool.unifiedFallbacks.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				unifiedSummary, false, true);
		}
		if (pool.extractPng || pool.extractApng) {
			CString summary;
			summary.Format(_T("PNG/APNG: PNG %u, APNG %u, deep checked %u, repaired copies %u"),
				pool.pngExtracted.load(), pool.apngExtracted.load(),
				pool.pngChecked.load(), pool.pngRepaired.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (pool.extractWebp) {
			CString summary;
			summary.Format(_T("WebP: extracted %u, animated %u, deep checked %u, repaired copies %u"),
				pool.webpExtracted.load(), pool.webpAnimated.load(),
				pool.webpChecked.load(), pool.webpRepaired.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (pool.extractTiff || pool.extractDng) {
			CString summary;
			summary.Format(_T("TIFF/DNG: TIFF %u, DNG %u, deep checked %u, repaired copies %u"),
				pool.tiffExtracted.load(), pool.dngExtracted.load(),
				pool.tiffChecked.load(), pool.tiffRepaired.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (!pool.rawFormats.empty()) {
			CString summary;
			summary.Format(_T("Camera RAW: extracted %u, deep checked %u, repaired copies %u"),
				pool.rawExtracted.load(), pool.rawChecked.load(),
				pool.rawRepaired.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (!pool.heifFormats.empty()) {
			CString summary;
			summary.Format(_T("HEIC/HEIF/AVIF: extracted %u, deep checked %u, repaired copies %u"),
				pool.heifExtracted.load(), pool.heifChecked.load(),
				pool.heifRepaired.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (!pool.extraFormats.empty()) {
			CString summary;
			summary.Format(_T("GIF/BMP/PSD/JPEG2000/JXL: extracted %u, checked %u, repaired copies %u"),
				pool.extraExtracted.load(), pool.extraChecked.load(),
				pool.extraRepaired.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total,
				summary, false, true);
		}
		if (job->repairExisting || job->autoRepair) {
			CString summary;
			summary.Format(_T("%s: inspected %u, verified recovered copies %u, discarded candidates %u"),
				job->repairExisting ? _T("JPEG Repair") : _T("JPEG Automatic Repair"),
				pool.repairAttempted.load(), pool.repairSaved.load(),
				pool.repairRejected.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total, summary, false, true);
		}
		if (job->autoRepair) {
			CString summary;
			summary.Format(_T("JPEG Integrity Analysis: checked %u, decoder OK %u, review %u"),
				pool.integrityChecked.load(), pool.integrityPassed.load(),
				pool.integrityChecked.load() - pool.integrityPassed.load());
			PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total, summary, false, true);
		}
        if (pool.jpeg2000Duplicates.load() || pool.unverifiedCopies.load()) {
            CString details;
            details.Format(_T("JPEG 2000 exact duplicate copies reused: %I64u (all locations in jpeg2000_occurrences.tsv); unverified repair copies retained: %u"),
                static_cast<unsigned __int64>(pool.jpeg2000Duplicates.load()), pool.unverifiedCopies.load());
            PostBatchProgress(job->notifyWindow, completedSummaryFiles, pool.total, details, false, true);
        }
		if (pool.failures.load()) {
			success = false;
			CString failureMessage;
			failureMessage.Format(_T("%u files had recovery or analysis errors. See batch status."),
				pool.failures.load());
			if (stopped)
				error += _T(" ") + failureMessage;
			else
				error = failureMessage;
		}
	} catch (CException* ex) {
		TCHAR buffer[512] = { 0 };
		if (ex->GetErrorMessage(buffer, 512))
			error = buffer;
		else
			error = _T("MFC file-processing exception");
		ex->Delete();
		success = false;
	} catch (const std::exception& ex) {
		error = CString(ex.what());
		success = false;
	} catch (...) {
		error = _T("Unexpected error during batch processing");
		success = false;
	}

	CBatchFinishedNotice* notice = new CBatchFinishedNotice;
	notice->success = success;
	notice->stopped = stopped;
	notice->error = error;
	if (!::PostMessage(job->notifyWindow, WM_JPEGSNOOP_BATCH_FINISHED, 0,
		reinterpret_cast<LPARAM>(notice)))
		delete notice;
	return 0;
}

} // namespace

void CJPEGsnoopDoc::DoBatchProcess(CString strBatchDir,bool bRecSubdir,bool bExtractAll)
{
	strBatchDir; // The GUI dialog owns saved input choices.
	bRecSubdir;
	bExtractAll;
	CMainFrame* frame = DYNAMIC_DOWNCAST(CMainFrame, AfxGetMainWnd());
	if (!frame)
		return;
	if (frame->IsBatchRunning()) {
		AfxMessageBox(_T("A batch operation is already running."));
		return;
	}

	CBatchDlg myBatchDlg;
	myBatchDlg.m_bProcessSubdir = TRUE;
	myBatchDlg.m_strDirSrc = m_pAppConfig->strBatchLastInput;
	myBatchDlg.m_strDirDst = m_pAppConfig->strBatchLastOutput;
	myBatchDlg.m_strDirExtract = m_pAppConfig->strBatchExtractOutput;
	myBatchDlg.m_strFormats = m_pAppConfig->strBatchRecoverFormats;
	myBatchDlg.m_nWorkers = m_pAppConfig->nBatchWorkers;
	myBatchDlg.m_nMinExportValue = m_pAppConfig->nBatchMinExportValue;
	myBatchDlg.m_nMinExportUnit = static_cast<int>(m_pAppConfig->nBatchMinExportUnit);
	myBatchDlg.m_nMaxExportValue = m_pAppConfig->nBatchMaxExportValue;
	myBatchDlg.m_nMaxExportUnit = static_cast<int>(m_pAppConfig->nBatchMaxExportUnit);
    myBatchDlg.m_nVideoMinValue=m_pAppConfig->nBatchVideoMinValue;
    myBatchDlg.m_nVideoMinUnit=static_cast<int>(m_pAppConfig->nBatchVideoMinUnit);
    myBatchDlg.m_nVideoMaxValue=m_pAppConfig->nBatchVideoMaxValue;
    myBatchDlg.m_nVideoMaxUnit=static_cast<int>(m_pAppConfig->nBatchVideoMaxUnit);
	myBatchDlg.m_bAutoRepair = m_pAppConfig->bBatchAutoRepair ? TRUE : FALSE;
	myBatchDlg.m_bExtractAll = TRUE;
	if (myBatchDlg.DoModal() != IDOK)
		return;

	m_pAppConfig->strBatchLastInput = myBatchDlg.m_strDirSrc;
	m_pAppConfig->strBatchLastOutput = myBatchDlg.m_strDirDst;
	m_pAppConfig->strBatchExtractOutput = myBatchDlg.m_strDirExtract;
	m_pAppConfig->strBatchRecoverFormats = myBatchDlg.m_strFormats;
	m_pAppConfig->nBatchWorkers = myBatchDlg.m_nWorkers;
	m_pAppConfig->nBatchMinExportValue = myBatchDlg.m_nMinExportValue;
	m_pAppConfig->nBatchMinExportUnit = myBatchDlg.m_nMinExportUnit;
	m_pAppConfig->nBatchMaxExportValue = myBatchDlg.m_nMaxExportValue;
	m_pAppConfig->nBatchMaxExportUnit = myBatchDlg.m_nMaxExportUnit;
	if (myBatchDlg.m_nMaxExportUnit == modernexport::MiB)
		m_pAppConfig->nBatchExportLimitMb = myBatchDlg.m_nMaxExportValue;
    m_pAppConfig->nBatchVideoMinValue=myBatchDlg.m_nVideoMinValue;
    m_pAppConfig->nBatchVideoMinUnit=myBatchDlg.m_nVideoMinUnit;
    m_pAppConfig->nBatchVideoMaxValue=myBatchDlg.m_nVideoMaxValue;
    m_pAppConfig->nBatchVideoMaxUnit=myBatchDlg.m_nVideoMaxUnit;
	m_pAppConfig->bBatchAutoRepair = myBatchDlg.m_bAutoRepair != FALSE;
	m_pAppConfig->Dirty(true);

	std::unique_ptr<BatchWorkerContext> job(new BatchWorkerContext);
	job->notifyWindow = frame->GetSafeHwnd();
	job->stopRequested = frame->BatchStopFlag();
	job->inputDirectory = myBatchDlg.m_strDirSrc;
	job->logDirectory = myBatchDlg.m_strDirDst;
	job->extractDirectory = myBatchDlg.m_strDirExtract;
	job->formats = myBatchDlg.m_strFormats;
	job->recurse = (myBatchDlg.m_bProcessSubdir != 0);
	job->workers = myBatchDlg.m_nWorkers;
	job->minExportBytes = modernexport::ToBytes(myBatchDlg.m_nMinExportValue,
		myBatchDlg.m_nMinExportUnit);
	job->maxExportBytes = modernexport::ToBytes(myBatchDlg.m_nMaxExportValue,
		myBatchDlg.m_nMaxExportUnit);
    job->videoMinBytes=modernexport::ToBytes(myBatchDlg.m_nVideoMinValue,myBatchDlg.m_nVideoMinUnit);
    job->videoMaxBytes=modernexport::ToBytes(myBatchDlg.m_nVideoMaxValue,myBatchDlg.m_nVideoMaxUnit);
	job->autoRepair = myBatchDlg.m_bAutoRepair != FALSE;
	job->repairExisting = myBatchDlg.m_bRepairExisting != FALSE;
	if (job->repairExisting) job->autoRepair = false;

	// The worker never calls RichEdit/status-bar APIs. It sends progress
	// messages to the UI thread, so minimizing the window stays responsive.
	m_batchInteractiveSaved = m_pAppConfig->bInteractive;
	m_pAppConfig->bInteractive = false;
	DeleteContents();
	AppendToLog(_T("Batch processing started...\n"), RGB(1,1,1));
	RedrawLog();
	frame->SetBatchRunning(true);
	BatchWorkerContext* workerContext = job.release();
	CWinThread* worker = AfxBeginThread(RunBatchWorker, workerContext,
		THREAD_PRIORITY_NORMAL);
	if (!worker) {
		delete workerContext;
		frame->SetBatchRunning(false);
		m_pAppConfig->bInteractive = m_batchInteractiveSaved;
		AfxMessageBox(_T("Unable to start the background batch worker."));
		return;
	}
	// The worker owns workerContext from the moment AfxBeginThread starts.
}

void CJPEGsnoopDoc::ReportBatchFileFinished(unsigned completed, unsigned total,
	const CString& filename)
{
	CString status;
	status.Format(_T("Batch processed file %u of %u (%.2f %%): [%s]\n"),
		completed, total, total ? 100.0 * completed / total : 100.0,
		(LPCTSTR)filename);
	AppendToLog(status, RGB(1,1,1));
	RedrawLog();
}

void CJPEGsnoopDoc::ReportBatchInfo(const CString& message)
{
	AppendToLog(message + _T("\n"), RGB(1,1,1));
	RedrawLog();
}

void CJPEGsnoopDoc::ReportBatchFinished(bool success, const CString& error, bool stopped)
{
	// The worker and its private processing core have already been destroyed.
	// Reconnect the legacy global log to the GUI document on this thread.
	glb_pDocLog->SetDoc(this);
	m_pAppConfig->bInteractive = m_batchInteractiveSaved;
	if (success)
		AppendToLog(_T("Batch processing complete\n"), RGB(1,180,1));
	else if (stopped)
		AppendToLog(_T("Batch processing stopped: ") + error + _T("\n"), RGB(160,95,10));
	else
		AppendToLog(_T("Batch processing failed: ") + error + _T("\n"), RGB(220,20,20));
	RedrawLog();
	CWnd* frame = AfxGetMainWnd();
	if (!stopped && m_batchInteractiveSaved && frame && !frame->IsIconic()) {
		AfxMessageBox(success ? _T("Batch Processing Complete!") :
			_T("Batch processing failed. Check the log."));
	}
}


// --------------------------------------------------------------------
// --- END OF BATCH PROCESSING
// --------------------------------------------------------------------



// Menu command for specifying a file offset to start decoding process
// - Present a dialog box that allows user to specify the address
//
// TODO: Perhaps this menu item should be disabled when no file has been analyzed
//
void CJPEGsnoopDoc::OnFileOffset()
{
	COffsetDlg offsetDlg;

	// NOTE: This function assumes that we've previously opened a file
	// Otherwise, there isn't much point in setting the offset value
	// since it gets reset to 0 when we open a new file manually!

	if (!m_pCore->IsAnalyzed()) {
		return;
	}
	if (!m_pCore->AnalyzeOpen()) {
		return;
	}

	offsetDlg.SetOffset(theApp.m_pAppConfig->nPosStart);
	if (offsetDlg.DoModal() == IDOK) {
		theApp.m_pAppConfig->nPosStart = offsetDlg.GetOffset();

		// Clean out document first (especially buffer)
		DeleteContents();
		// Process the file from new offset
		m_pCore->AnalyzeFileDo();
		InsertQuickLog();

		// Indicate that scan data needs to be re-analyzed
		m_pCore->J_ImgSrcChanged();

		// Now try to update all views. This is particularly important
		// for View 2 (ScrollView) as it does not automatically invalidate
		UpdateAllViews(NULL);	
	}

	if (m_pCore->IsAnalyzed()) {
		m_pCore->AnalyzeClose();
	}


}

// Menu command for Adding camera signature to the signature database
// - This command brings up a dialog box to specify the
//   characteristics of the selected image
// - Upon completion, the current signature is added to the database
//
void CJPEGsnoopDoc::OnToolsAddcameratodb()
{
	CDbSubmitDlg	submitDlg;
	unsigned		nUserSrcPre;
	teSource		eUserSrc;
	CString			strUserSoftware;
	CString			strQual;
	CString			strUserNotes;

	// Return values from JfifDec
	CString			strDecHash;
	CString			strDecHashRot;
	CString			strDecImgExifMake;
	CString			strDecImgExifModel;
	CString			strDecImgQualExif;
	CString			strDecSoftware;
	teDbAdd			eDecDbReqSuggest;

	m_pCore->J_GetDecodeSummary(strDecHash,strDecHashRot,strDecImgExifMake,strDecImgExifModel,strDecImgQualExif,strDecSoftware,eDecDbReqSuggest);

	if (strDecHash == _T("NONE"))
	{
		// No valid signature, can't submit!
		CString strTmp = _T("No valid signature could be created, so DB submit is temporarily disabled");
		glb_pDocLog->AddLineErr(strTmp);
		if (m_pAppConfig->bInteractive)
			AfxMessageBox(strTmp);
	
		return;
	}

	submitDlg.m_strExifMake = strDecImgExifMake;
	submitDlg.m_strExifModel = strDecImgExifModel;
	submitDlg.m_strExifSoftware = strDecSoftware;
	submitDlg.m_strUserSoftware = strDecSoftware;
	submitDlg.m_strSig = strDecHash; // Only show unrotated sig
	submitDlg.m_strQual = strDecImgQualExif;

	// Does the image appear to be edited? If so, warn
	// the user before submission...

	if (eDecDbReqSuggest == DB_ADD_SUGGEST_CAM) {
		submitDlg.m_nSource = 0; // Camera
	} else if (eDecDbReqSuggest == DB_ADD_SUGGEST_SW) {
		submitDlg.m_nSource = 1; // Software
	} else {
		submitDlg.m_nSource = 2; // I don't know!
	}


	if (submitDlg.DoModal() == IDOK) {
		strQual = submitDlg.m_strQual;
		nUserSrcPre = submitDlg.m_nSource;
		strUserSoftware = submitDlg.m_strUserSoftware;
		strUserNotes = submitDlg.m_strNotes;

		// Prior to v1.8.0 the nUserSrcPre was compared against the ENUM_SOURCE_* values
		// - This led to an incorrect mapping to the database value
		// - As of v1.8.0 (and DB signature version "03"), this has been corrected
		//   and a "js_vers" parameter is now passed to the external DB to help resolve
		//   the error for older versions.
		switch (nUserSrcPre) {
			case 0:
				eUserSrc = ENUM_SOURCE_CAM;
				break;
			case 1:
				eUserSrc = ENUM_SOURCE_SW;
				break;
			case 2:
				eUserSrc = ENUM_SOURCE_UNSURE;
				break;
			default:
				eUserSrc = ENUM_SOURCE_UNSURE;
				break;

		}

		m_pCore->J_PrepareSendSubmit(strQual,eUserSrc,strUserSoftware,strUserNotes);
	}
}

// Menu enable status for Tools -> Add camera to database
//
void CJPEGsnoopDoc::OnUpdateToolsAddcameratodb(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}

// Menu command for searching forward in file for JPEG
// - The search process looks for the JFIF_SOI marker
//
void CJPEGsnoopDoc::OnToolsSearchforward()
{
	// Search for start:
	unsigned long	nSearchPos = 0;
	unsigned long	nStartPos;
	bool			bSearchResult;
	CString			strTmp;

	// Get status bar pointer
	CStatusBar* pStatBar;
	pStatBar = GetStatusBar();

	// NOTE: m_bFileAnalyzed doesn't actually refer to underlying file....
	//  so therefore it is not reliable.

	// If file got renamed or moved, AnalyzeOpen() will return false
	if (m_pCore->AnalyzeOpen() == false) {
		return;
	}

	nStartPos = theApp.m_pAppConfig->nPosStart;
	m_pCore->J_ImgSrcChanged();

	// Update status bar
	if (pStatBar) {
		strTmp.Format(_T("Searching forward..."));
		pStatBar->SetPaneText(0,strTmp);
	}

	m_pCore->B_SetStatusBar(GetStatusBar());
	bSearchResult = m_pCore->B_BufSearch(nStartPos,0xFFD8FF,3,true,nSearchPos);

	// Update status bar
	if (pStatBar) {
		strTmp.Format(_T("Done"));
		pStatBar->SetPaneText(0,strTmp);
	}

	if (bSearchResult) {
		theApp.m_pAppConfig->nPosStart = nSearchPos;
		Reprocess();
	} else {
		if (m_pAppConfig->bInteractive)
			AfxMessageBox(_T("No SOI Marker found in Forward search"));
	}
	m_pCore->AnalyzeClose();

}

// Menu command for searching reverse in file for JPEG image
// - The search process looks for the JFIF_SOI marker
//
void CJPEGsnoopDoc::OnToolsSearchreverse()
{
	// Search for start:

	unsigned long	nSearchPos = 0;
	unsigned long	nStartPos;
	bool			bSearchResult;
	CString			strTmp;

	// Get status bar pointer
	CStatusBar* pStatBar;
	pStatBar = GetStatusBar();

	// If file got renamed or moved, AnalyzeOpen() will return false
	if (m_pCore->AnalyzeOpen() == false) {
		return;
	}

	nStartPos = theApp.m_pAppConfig->nPosStart;
	m_pCore->J_ImgSrcChanged();

	// Don't attempt to search past start of file
	if (nStartPos > 0) {

		// Update status bar
		if (pStatBar) {
			strTmp.Format(_T("Searching reverse..."));
			pStatBar->SetPaneText(0,strTmp);
		}

		m_pCore->B_SetStatusBar(GetStatusBar());
		bSearchResult = m_pCore->B_BufSearch(nStartPos,0xFFD8FF,3,false,nSearchPos);

		// Update status bar
		if (pStatBar) {
			strTmp.Format(_T("Done"));
			pStatBar->SetPaneText(0,strTmp);
		}

		if (bSearchResult) {
			theApp.m_pAppConfig->nPosStart = nSearchPos;
			Reprocess();
		} else {
			theApp.m_pAppConfig->nPosStart = 0;
			if (m_pAppConfig->bInteractive)
				AfxMessageBox(_T("No SOI Marker found in Reverse search"));
			Reprocess();
		}
	}
	m_pCore->AnalyzeClose();

}

// Menu enable status for Tools -> Search forward
//
void CJPEGsnoopDoc::OnUpdateToolsSearchforward(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}

// Menu enable status for Tools -> Search reverse
//
void CJPEGsnoopDoc::OnUpdateToolsSearchreverse(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}

// Reprocess the current file
// - This command will initiate all processing of the currently-opened file
// - Show a coach message for first time ever
// - Update both views (invalidate and redraw)
//
BOOL CJPEGsnoopDoc::Reprocess()
{
	BOOL	bRet = false;

	// ------------------------------------------------
	// Give coach message
	// ------------------------------------------------

	// Show coach message once
	if (theApp.m_pAppConfig->bDecodeScanImg &&
		theApp.m_pAppConfig->bCoachDecodeIdct) {
		// Show the coaching dialog
		CNoteDlg dlg;
		if (theApp.m_pAppConfig->bDecodeScanImgAc) {
			dlg.strMsg = COACH_DECODE_IDCT_AC;
		} else {
			dlg.strMsg = COACH_DECODE_IDCT_DC;
		}
		dlg.DoModal();
		theApp.m_pAppConfig->bCoachDecodeIdct = !dlg.bCoachOff;
		theApp.m_pAppConfig->Dirty();
	}

	// ------------------------------------------------
	// Reprocess file
	// ------------------------------------------------

	// Clean out document first (especially buffer)
	DeleteContents();
	// Now we can reprocess the file
	bRet = m_pCore->AnalyzeFile(m_strPathName);
	// Insert the log
	InsertQuickLog();

	// ------------------------------------------------
	// Update views
	// ------------------------------------------------

	// Now force a redraw (especially for Img View window)
	// Force a redraw so that we can see animated previews (e.g. AVI)
	// when holding down Fwd/Rev Search hotkey

	POSITION pos = GetFirstViewPosition();
	if (pos != NULL) {
		CView* pFirstView = GetNextView( pos );
		pFirstView->Invalidate();
		pFirstView->RedrawWindow(NULL,0,RDW_UPDATENOW);
	}
	if (pos != NULL) {
		CView* pSecondView = GetNextView( pos );
		pSecondView->Invalidate();
		pSecondView->RedrawWindow(NULL,0,RDW_UPDATENOW);
	}

	return bRet;
}



// Menu command to reprocess the current file
// - This command will initiate all processing of the currently-opened file
//
void CJPEGsnoopDoc::OnFileReprocess()
{
	m_pCore->J_ImgSrcChanged();
	Reprocess();
}

// Trap the end of the JPEGsnoop document in case we want to perform
// any other clearing actions.
void CJPEGsnoopDoc::DeleteContents()
{
	// TODO: Add your specialized code here and/or call the base class
	
	CRichEditDoc::DeleteContents();
}

// Open Document handler
//
// This is called from the File->Open... as well as
// from command-line execution and
// during MRU list invocation:
//   CJPEGsnoopDoc::OnOpenDocument()
//   CSingleDocTemplate::OnOpenDocumentFile()
//   CDocManager::OnOpenDocumentFile()
//   CWinApp::OpenDocumentFile()
//   CWinApp::OnOpenRecentFile()
//   ...
//
// NOTES:
//   Want to avoid automatic StreamIn() and serialization that
//   will attempt to be done on the JPEG file into the RichEditCtrl.
//   However, these probably fail (not RTF) or else relies on the
//   serialize function here to do something.
//
BOOL CJPEGsnoopDoc::OnOpenDocument(LPCTSTR lpszPathName)
{
	// Before entering this function, the default file dialog
	// has already been presented, so we can't override anything.

	// FIXME:
	//     Not sure if we should use the inherited OnOpenDocument() call
	//     as it will try to interpret the file as well as call the
	//     DeleteContents() on the RichEdit.
	if (!CRichEditDoc::OnOpenDocument(lpszPathName))
		return FALSE;

	// Reset internal state
	Reset();

	SetPathName(lpszPathName,true);	// Sets m_strPathName, validate len, sets window title

	// Save mirror of m_strPathName just so that we can add safety
	// check during OnSaveDocument(). By the time OnSaveDocument() is called,
	// the original m_strPathName has already been modified to indicate the
	// log/output filename.
	m_strPathNameOpened = m_strPathName;

	BOOL bStatus;

	// Reset the offset pointer!
	theApp.m_pAppConfig->nPosStart = 0;

	// Save the current filename into the temporary config space
	// This is only done to assist debugging reporting
	m_pAppConfig->strCurFname = m_strPathName;

	// ---------------------------------------
	// Get the status bar and configure the decoder to link up to it
	CStatusBar* pStatBar;
	pStatBar = GetStatusBar();

	// Hook up the status bar
	m_pCore->J_SetStatusBar(pStatBar);
	m_pCore->I_SetStatusBar(pStatBar);
	// ---------------------------------------

	// Now process the file!
	bStatus = Reprocess();

	return bStatus;
}


// Menu comamnd for File -> Save As
// - Brings up a Save As dialog box before saving
void CJPEGsnoopDoc::OnFileSaveAs()
{

	CString		strPathName;
	BOOL		bRTF;

	// Preserve
	strPathName = m_strPathName;
	bRTF = m_bRTF;

	// FIXME:
	// Need to determine the best method to allow user selection between
	// plain-text and RTF formats and have the filename change when they
	// change the drop-down filter type. Currently the user would have
	// to do that manually.
	//
	// Possible solution: Use OnLBSelChangeNotify override in CFileDialog
	//
	// For now, force plain-text output
	//
	m_bRTF = false;
	m_strPathName = m_strPathName + _T(".txt");

	//bool status = 0;
	/*
	TCHAR aszFilter[] =
		_T("Log - Plain Text (*.txt)|*.txt|")\
		//_T("Log - Rich Text (*.rtf)|*.rtf|")\
		_T("All Files (*.*)|*.*||");
	*/
	TCHAR aszFilter[] =
		_T("Log - Plain Text (*.txt)|*.txt|")\
		_T("All Files (*.*)|*.*||");

	CFileDialog FileDlg(FALSE, _T(".txt"), m_strPathName, OFN_OVERWRITEPROMPT, aszFilter);

	CString strTitle;
	CString strFileName;
	VERIFY(strTitle.LoadString(IDS_CAL_FILESAVE));
	FileDlg.m_ofn.lpstrTitle = strTitle;
	
	if( FileDlg.DoModal() == IDOK )
	{
		strFileName = FileDlg.GetPathName();

		// Determine the extension
		// If the user entered an ".rtf" extension, then we allow RTF
		// saving, otherwise we default to plain text
		CString cstrSelFileExt = strFileName.Right(strFileName.GetLength() - strFileName.ReverseFind('.'));
		
		//if (cstrSelFileExt == _T(".rtf")) {
		//	m_bRTF = true;
		//}

		// Perform the save
		DoSave(strFileName,false);

	}

	// Revert
	m_strPathName = strPathName;
	m_bRTF = bRTF;
}



// Menu command for Channel Preview
// - Supports a range in sub-items
//
void CJPEGsnoopDoc::OnPreviewRng(UINT nID)
{
	unsigned nInd;
	nInd = nID - ID_PREVIEW_RGB + PREVIEW_RGB;
	m_pCore->I_SetPreviewMode(nInd);
	UpdateAllViews(NULL);
}

// Menu enable status for Channel Preview
// - Supports a range in sub-items
//
void CJPEGsnoopDoc::OnUpdatePreviewRng(CCmdUI* pCmdUI)
{
	unsigned nID;
	nID = pCmdUI->m_nID - ID_PREVIEW_RGB + PREVIEW_RGB;
	if (m_pCore->I_GetPreviewMode() == nID) {
		pCmdUI->SetCheck(true);
	} else {
		pCmdUI->SetCheck(false);
	}
}

// Menu command for Zoom
// - Supports a range in sub-items
//
void CJPEGsnoopDoc::OnZoomRng(UINT nID)
{
	unsigned nInd;
	if (nID == ID_IMAGEZOOM_ZOOMIN) {
		m_pCore->I_SetPreviewZoom(true,false,false,0);
		UpdateAllViews(NULL);
	} else if (nID == ID_IMAGEZOOM_ZOOMOUT) {
		m_pCore->I_SetPreviewZoom(false,true,false,0);
		UpdateAllViews(NULL);
	} else {
		nInd = nID - ID_IMAGEZOOM_12 + PRV_ZOOM_12;
		m_pCore->I_SetPreviewZoom(false,false,true,nInd);
		UpdateAllViews(NULL);
	}
}

// Menu enable status for Zoom
// - Supports a range in sub-items
//
void CJPEGsnoopDoc::OnUpdateZoomRng(CCmdUI* pCmdUI)
{
	unsigned nID;
	if (pCmdUI->m_nID == ID_IMAGEZOOM_ZOOMIN) {
		// No checkmark
	} else if (pCmdUI->m_nID == ID_IMAGEZOOM_ZOOMOUT) {
		// No checkmark
	} else {
		nID = pCmdUI->m_nID - ID_IMAGEZOOM_12 + PRV_ZOOM_12;
		unsigned nGetZoom;
		nGetZoom = m_pCore->I_GetPreviewZoomMode();
		unsigned nMenuOffset;
		nMenuOffset = pCmdUI->m_nID - ID_IMAGEZOOM_12;
		pCmdUI->SetCheck(m_pCore->I_GetPreviewZoomMode() == nID);
	}
}

// Menu command for Searching an Executable for a DQT table
// - File is already open (and DQT present)
// - Look in another file (exe) to see if a DQT exists
//
void CJPEGsnoopDoc::OnToolsSearchexecutablefordqt()
{

	// Don't need to do AnalyzeOpen() because a file pointer to
	// the executable is created here.

	//bool bStatus = 0;
	TCHAR astrFilter[] =
		_T("Executable (*.exe)|*.exe|")\
		_T("DLL Library (*.dll)|*.dll|")\
		_T("All Files (*.*)|*.*||");

	CFileDialog FileDlg(TRUE, _T(".exe"), NULL, OFN_HIDEREADONLY | OFN_FILEMUSTEXIST, astrFilter);

	CString strTitle;
	CString strFileName;
	CString strPathName;
	VERIFY(strTitle.LoadString(IDS_CAL_EXE_OPEN));
	FileDlg.m_ofn.lpstrTitle = strTitle;
	
	// Extend the maximum filename length
	// Default is 64 for filename, 260 for path
	// Some users have requested support for longer filenames
	LPTSTR	spFilePath;
	spFilePath = new TCHAR[501];
	spFilePath[0] = TCHAR(0);
	FileDlg.m_pOFN->lpstrFile = spFilePath;
	FileDlg.m_pOFN->nMaxFile = 500;
	FileDlg.m_pOFN->nMaxFileTitle = 300;

	if( FileDlg.DoModal() != IDOK )
	{
		return;
	}

	// We selected a file!
	strFileName = FileDlg.GetFileName();
	strPathName = FileDlg.GetPathName();

	CFile*	pFileExe;
	CString	strTmp;


	ASSERT(strFileName != _T(""));
	if (strFileName == _T("")) {
		if (m_pAppConfig->bInteractive)
			AfxMessageBox(_T("ERROR: SearchExe() but strFileName empty"));
		return;
	}

	try
	{
		// Open specified file
		pFileExe = new CFile(strPathName, CFile::modeRead | CFile::typeBinary | CFile::shareDenyNone);
	}
	catch (CFileException* e)
	{
		TCHAR msg[MAX_BUF_EX_ERR_MSG];
		CString strError;
		e->GetErrorMessage(msg,MAX_BUF_EX_ERR_MSG);
		e->Delete();
		strError.Format(_T("ERROR: Couldn't open file [%s]: [%s]"),
			(LPCTSTR)strFileName, (LPCTSTR)msg);
		if (m_pAppConfig->bInteractive)
			AfxMessageBox(strError);
		pFileExe = NULL;

		return; // FALSE;

	}

	// Set the file size variable
	unsigned long lFileSize = (unsigned long)pFileExe->GetLength();

	// Search the file!

	glb_pDocLog->AddLineHdr(_T("*** Searching Executable for DQT ***"));
	strTmp.Format(_T("  Filename: [%s]"),(LPCTSTR)strPathName);
	glb_pDocLog->AddLine(strTmp);
	strTmp.Format(_T("  Size:     [%lu]"),lFileSize);
	glb_pDocLog->AddLine(strTmp);

	CwindowBuf*	pExeBuf;
	pExeBuf = new CwindowBuf();

	ASSERT(pExeBuf);
	if (!pExeBuf) {
		if (m_pAppConfig->bInteractive)
			AfxMessageBox(_T("ERROR: Not enough memory for EXE Search"));
		return;
	}

	pExeBuf->SetStatusBar(GetStatusBar());
	pExeBuf->BufFileSet(pFileExe);
	pExeBuf->BufLoadWindow(0);

	//bool			bDoneFile = false;
	//long			nFileInd = 0;
	unsigned		nEntriesWidth;
	bool			bEntriesByteSwap;
	unsigned long	nFoundPos=0;
	bool			bFound = false;
	//bool			bFoundEntry = false;

	BYTE			abSearchMatrix[(64*4)+4];
	unsigned		nSearchMatrixLen;
	unsigned		nSearchSetMax;

	unsigned		nVal;

	bool			bAllSame = true;
	bool			bBaseline = true;

	nSearchSetMax = 1;
	if (m_pCore->IsAnalyzed()) {
		nVal = m_pCore->I_GetDqtEntry(0,0);
		for (unsigned ind=1;ind<64;ind++) {
			if (m_pCore->I_GetDqtEntry(0,ind) != nVal) {
				bAllSame = false;
			}
			// Are there any DQT entries > 8 bits?
			if (m_pCore->I_GetDqtEntry(0,ind) > 255) {
				bBaseline = false;
			}

		}

		if (bAllSame) {
			strTmp.Format(_T("  NOTE: Because the JPEG's DQT Luminance table is constant nValue (0x%02X),_T("),nVal);
			glb_pDocLog->AddLineWarn(strTmp);
			glb_pDocLog->AddLineWarn(_T(")        matching for this table has been disabled."));
			glb_pDocLog->AddLineWarn(_T("        Please select a different reference image."));
			nSearchSetMax = 1;
		} else {
			nSearchSetMax = 2;
		}
	}


	glb_pDocLog->AddLine(_T("  Searching for DQT Luminance tables:"));
	for (unsigned nZigZagSet=0;nZigZagSet<2;nZigZagSet++) {
		strTmp.Format(_T("    DQT Ordering: %s"),(nZigZagSet?_T("post-zigzag"):_T("pre-zigzag")));
		glb_pDocLog->AddLine(strTmp);
		for (unsigned nSearchSet=0;nSearchSet<nSearchSetMax;nSearchSet++) {
			if (nSearchSet==0) {
				strTmp.Format(_T("      Matching [JPEG Standard]"));
				glb_pDocLog->AddLine(strTmp);
			} else {
				strTmp.Format(_T("      Matching [%s]"),(LPCTSTR)m_strPathName);
				glb_pDocLog->AddLine(strTmp);
			}
	
			// Perform the search using a number of different variations on
			// byteswap and matrix element width
			for (unsigned nSearchPattern=0;nSearchPattern<5;nSearchPattern++) {
	
				switch(nSearchPattern) {
					case 0:
						nEntriesWidth = 1;
						bEntriesByteSwap = false;
						break;
					case 1:
						nEntriesWidth = 2;
						bEntriesByteSwap = false;
						break;
					case 2:
						nEntriesWidth = 2;
						bEntriesByteSwap = true;
						break;
					case 3:
						nEntriesWidth = 4;
						bEntriesByteSwap = false;
						break;
					case 4:
						nEntriesWidth = 4;
						bEntriesByteSwap = true;
						break;
					default:
						nEntriesWidth = 1;
						bEntriesByteSwap = false;
						break;
				}
				if (nEntriesWidth == 1) {
					strTmp.Format(_T("        Searching patterns with %u-byte DQT entries"),
						nEntriesWidth);
					glb_pDocLog->AddLine(strTmp);
					if (!bBaseline) {
						strTmp.Format(_T("          DQT Table is not baseline, skipping 1-byte search"));
						glb_pDocLog->AddLine(strTmp);
						continue;
					}
				} else {
					strTmp.Format(_T("        Searching patterns with %u-byte DQT entries%s"),
						nEntriesWidth,(bEntriesByteSwap)?_T(", endian byteswap"):_T(""));
					glb_pDocLog->AddLine(strTmp);
				}
	
				nSearchMatrixLen = (nEntriesWidth*64);
	
				for (unsigned nInd=0;nInd<nSearchMatrixLen;nInd++) {
					abSearchMatrix[nInd] = 0;
				}
				for (unsigned nInd=0;nInd<64;nInd++) {
	
					// Select between the zig-zag and non-zig-zag element index
					unsigned nDqtInd = m_pCore->J_GetDqtZigZagIndex(nInd,(nZigZagSet!=0));
					if (nSearchSet == 0) {
						// Standard JPEG table
						nVal = m_pCore->J_GetDqtQuantStd(nDqtInd);
					} else {
						// Matching JPEG table
						nVal = m_pCore->I_GetDqtEntry(0,nDqtInd);
					}
	
					for (unsigned nEntryInd=0;nEntryInd<nEntriesWidth;nEntryInd++) {
						abSearchMatrix[(nInd*nEntriesWidth)+nEntryInd] = 0;
					}



					// Handle the various combinations of entry width, coefficient
					// width and byteswap modes. Expand out the combinations to 
					// ensure explicit array bounds are clear.
					if (nEntriesWidth == 1) {
						if (bBaseline) {
							abSearchMatrix[(nInd*1)] = (nVal & 0xFF);
						} else {
							// Shouldn't get here. 2 byte value in 1 byte search
							// Supposed to exit earlier
							ASSERT(false);
						}
					} else if (nEntriesWidth == 2) {
						if (bBaseline) {
							if (bEntriesByteSwap) {
								abSearchMatrix[(nInd*2)+0] = (nVal & 0x00FF);
							} else {
								abSearchMatrix[(nInd*2)+(2-1)] = (nVal & 0x00FF);
							}
						} else {
							if (bEntriesByteSwap) {
								abSearchMatrix[(nInd*2)+0] = (nVal & 0x00FF);
								abSearchMatrix[(nInd*2)+1] = (nVal & 0xFF00) >> 8;
							} else {
								abSearchMatrix[(nInd*2)+(2-1)] = (nVal & 0x00FF);
								abSearchMatrix[(nInd*2)+(2-2)] = (nVal & 0xFF00) >> 8;
							}
						}
					} else if (nEntriesWidth == 4) {
						if (bBaseline) {
							if (bEntriesByteSwap) {
								abSearchMatrix[(nInd*4)+0] = (nVal & 0x00FF);
							} else {
								abSearchMatrix[(nInd*4)+(4-1)] = (nVal & 0x00FF);
							}
						} else {
							if (bEntriesByteSwap) {
								abSearchMatrix[(nInd*4)+0] = (nVal & 0x00FF);
								abSearchMatrix[(nInd*4)+1] = (nVal & 0xFF00) >> 8;
							} else {
								abSearchMatrix[(nInd*4)+(4-1)] = (nVal & 0x00FF);
								abSearchMatrix[(nInd*4)+(4-2)] = (nVal & 0xFF00) >> 8;
							}
						}
					}

				}
	
				bool bDoneAllMatches = false;
				unsigned long nStartOffset = 0;
				while (!bDoneAllMatches) {
	
					bFound = pExeBuf->BufSearchX(nStartOffset,abSearchMatrix,64*nEntriesWidth,true,nFoundPos);
					if (bFound) {
						strTmp.Format(_T("          Found @ 0x%08X"),nFoundPos);
						glb_pDocLog->AddLineGood(strTmp);
						nStartOffset = nFoundPos+1;
					} else {
						bDoneAllMatches = true;
					}
				}
	
	
			} // nSearchPattern
		} // nSearchSet
	} // nZigZagSet

	glb_pDocLog->AddLine(_T("  Done Search"));

	// Since this command can be run without a normal file open, we
	// need to flush the output if we happen to be in quick log mode
	InsertQuickLog();


	if (pExeBuf) {
		delete pExeBuf;
	}
}



// Menu enable status for File->Reprocess
//
void CJPEGsnoopDoc::OnUpdateFileReprocess(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}

// Menu enable status for File->Save As
//
void CJPEGsnoopDoc::OnUpdateFileSaveAs(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}

// NOTE: This routine should ONLY be called if we have selected
// a different name for the file (i.e. not the original JPEG file!)
// The toolbar and menu items are hooked up to Save As, so there
// should be nothing else connected to this.
//
// Just in case, I am checking the filename to see if it matches
// the last opened file. If so, I abort.
BOOL CJPEGsnoopDoc::OnSaveDocument(LPCTSTR lpszPathName)
{
	// Different from opened file, we're ok
	if (lpszPathName != m_strPathNameOpened) {
		return CRichEditDoc::OnSaveDocument(lpszPathName);
	} else {
		// Pretend we were successful so that we don't allow it
		// to try to write the file if not successful!
		AfxMessageBox(_T("NOTE: Attempt to overwrite source file prevented"));
		return true;
	}

	//return CRichEditDoc::OnSaveDocument(lpszPathName);

}




// Menu command to extract embedded JPEGs from a file
//
void CJPEGsnoopDoc::OnToolsExtractembeddedjpeg()
{
	DoGuiExtractEmbeddedJPEG();
}


// Extracts an embedded JPEG from the current file
// Also support extraction of all embedded JPEG from the file (default for non-interactive
// and optional in interactive mode).
//
// NOTE: In "Extract All" mode, all file types are processed.
//
void CJPEGsnoopDoc::DoGuiExtractEmbeddedJPEG()
{
	bool			bAllOk = true;
	CExportDlg		dlgExport;
	CString			strTmp;
	//unsigned int	nFileSize = 0;

	// Original function params
	//bool			bInteractive = true;
	//bool			bInsDhtAvi = false;
	CString			strOutPath = _T("");

	bool			bOverlayEn = false;
	bool			bForceSoi = false;
	bool			bForceEoi = false;
	bool			bIgnoreEoi = false;
	bool			bExtractAllEn = false;
	bool			bDhtAviInsert = false;
	CString			strOffsetStart = _T("");

	// Get operation configuration from user
	// ------------------------------------------

	// Determine if file is AVI
	// If so, default to DHT AVI insert mode
	// NOTE: Calling GetAviMode() requires that the CDocument JFIF decoder
	//       instance has processed the file.
	bool	bIsAvi,bIsMjpeg;
	m_pCore->J_GetAviMode(bIsAvi,bIsMjpeg);
	dlgExport.m_bDhtAviInsert = bIsMjpeg;

	dlgExport.m_bOverlayEn = false;	// Changed default on 08/22/2011
	dlgExport.m_bForceSoi = false;
	dlgExport.m_bForceEoi = false;
	dlgExport.m_bIgnoreEoi = false;
	dlgExport.m_bExtractAllEn = false;
	dlgExport.m_strOffsetStart = strTmp;

	if (dlgExport.DoModal() == IDOK) {
		// OK
		bExtractAllEn = (dlgExport.m_bExtractAllEn != 0);
		bForceSoi = (dlgExport.m_bForceSoi != 0);
		bForceEoi = (dlgExport.m_bForceEoi != 0);
		bIgnoreEoi = (dlgExport.m_bIgnoreEoi != 0);
		bOverlayEn = (dlgExport.m_bOverlayEn != 0);
		bDhtAviInsert = (dlgExport.m_bDhtAviInsert != 0);
	} else {
		bAllOk = false;
	}


	// Confirm output filename
	// ------------------------------------------

	CString		strInputFname;
	CString		strExportFname;

	// Preserve CDocument settings
	BOOL		bSavedRTF = m_bRTF;

	// Override the RTF setting
	m_bRTF = false;

	// Generate default export filename
	strInputFname = m_strPathName;
	strExportFname = strInputFname + _T(".export.jpg");

	// Save File Dialog
	TCHAR aszFilter[] =
		_T("JPEG Image (*.jpg)|*.jpg|")\
		_T("All Files (*.*)|*.*||");

	CFileDialog FileDlg(FALSE, _T(".jpg"), strExportFname, OFN_OVERWRITEPROMPT, aszFilter);

	CString title;
	//VERIFY(title.LoadString(IDS_CAL_FILESAVE));
	title = _T("Save Exported JPEG file as");
	FileDlg.m_ofn.lpstrTitle = title;
	
	INT_PTR nDlgResult = FileDlg.DoModal();
	if (nDlgResult == IDOK) {
		// Update the export filename
		strExportFname = FileDlg.GetPathName();
	}

	// Now revert the CDocument members
	m_bRTF = bSavedRTF;

	if (nDlgResult != IDOK) {
		// User wanted to abort
		strTmp.Format(_T("  User cancelled"));
		glb_pDocLog->AddLineErr(strTmp);

		bAllOk = false;
		return;
	}


	// Extract file operation
	// ------------------------------------------

	// Clear the log as DoExtractEmbeddedJPEG will re-analyze file into log
	DeleteContents();

	m_pCore->DoExtractEmbeddedJPEG(strInputFname,strExportFname,bOverlayEn,bForceSoi,bForceEoi,bIgnoreEoi,bExtractAllEn,bDhtAviInsert,strOutPath);

	// As the extraction adds some status lines, update the log
	InsertQuickLog();

}



// Menu enable status for Tools -> Extract embedded JPEG
void CJPEGsnoopDoc::OnUpdateToolsExtractembeddedjpeg(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}

// Create static wrapper for B_Buf callback function
BYTE CJPEGsnoopDoc::CbWrap_B_Buf(void* pWrapClass,unsigned long nNum,bool bBool)
{
	CJPEGsnoopDoc* mySelf = (CJPEGsnoopDoc*) pWrapClass;
	return mySelf->m_pCore->B_Buf(nNum,bBool);
}



// Menu command for configuring the file overlays
// - This method allows user to specify one or more bytes to
//   temporarily replace the currently active file processing
//
void CJPEGsnoopDoc::OnToolsFileoverlay()
{
	CString		strDlg;

	unsigned	nOffset;
	CString		strValNew;
	unsigned	nValLen;
	BYTE		anValData[16];

	bool		bCurEn;
	BYTE*		pCurData;
	unsigned	nCurLen;
	unsigned	nCurStart;
	CString		strCurDataHex;
	CString		strCurDataBin;
	CString		strTmp;
	CString		strTmpByte;
	unsigned	nTmpByte;

	// NOTE: This function assumes that we've previously opened a file
	// Otherwise, there isn't much point in setting the offset value
	// since it gets reset to 0 when we open a new file manually!

	bool bDone = false;
	while (!bDone) {

		strCurDataHex = _T("");
		strCurDataBin = _T("");

		if (m_pCore->AnalyzeOpen() == false) {
			return;
		}

		// Set overlay dialog starting values...
		bCurEn = m_pCore->B_OverlayGet(0,pCurData,nCurLen,nCurStart);
		// Were any overlays previously defined?
		if (!bCurEn) {
			// If not, don't try to read the buffer! Simply force string
			strCurDataHex = _T("");
			strCurDataBin = _T("");
			nCurStart = 0;
			nCurLen = 0;
		} else {
			for (unsigned nInd=0;nInd<nCurLen;nInd++) {
				strTmp.Format(_T("%02X"),pCurData[nInd]);
				strCurDataHex += strTmp;

				strCurDataBin += Dec2Bin(pCurData[nInd],8);
				strCurDataBin += _T(" ");
			}
		}

		// Determine binary form

		COverlayBufDlg dlgOverlay(NULL,bCurEn,nCurStart,nCurLen,strCurDataHex,strCurDataBin);
		// Set the call-back function
		dlgOverlay.SetCbBuf((void*)this,CJPEGsnoopDoc::CbWrap_B_Buf);

		if (dlgOverlay.DoModal() == IDOK) {

			// Convert and store the params
			nOffset  = dlgOverlay.m_nOffset;
			nValLen = dlgOverlay.m_nLen; // bits
			strValNew = dlgOverlay.m_sValueNewHex;

			for (unsigned nInd=0;nInd<_tcslen(strValNew)/2;nInd++)
			{
				strTmpByte = strValNew.Mid(nInd*2,2);
				nTmpByte = _tcstoul(strTmpByte,NULL,16);
				anValData[nInd] = (nTmpByte & 0xFF);
			}

			if (dlgOverlay.m_bEn) {
				// Note that we don't know the actual MCU, so
				// we'll just leave it at MCU [0,0] for now.
				// We can distinguish by nMcuLen = 0 (custom).
				m_pCore->B_OverlayInstall(0,anValData,nValLen,nOffset,
					0,0,0,0,0,0,0);
			} else {
				// Assume that if I'm using this dialog method to access the overlay
				// that I'm only ever using a single overlay! Therefore, to be safe
				// I'm going to call OverlayRemoveAll() instead of OverlayRemove() (which just
				// deletes last one).
				m_pCore->B_OverlayRemoveAll();
			}

			m_pCore->J_ImgSrcChanged();

			Reprocess();

		} else {
		}

		m_pCore->AnalyzeClose();

		if (!dlgOverlay.m_bApply) {
			bDone = true;
		}

	} // while
}


// Menu enable status for Tools -> File overlay
void CJPEGsnoopDoc::OnUpdateToolsFileoverlay(CCmdUI *pCmdUI)
{
	if (m_pCore->IsAnalyzed()) {
		pCmdUI->Enable(true);
	} else {
		pCmdUI->Enable(false);
	}
}

// Create static wrapper for I_LookupFilePosPix callback function
void CJPEGsnoopDoc::CbWrap_I_LookupFilePosPix(void* pWrapClass,
											  unsigned int nX, unsigned int nY, unsigned int &nByte, unsigned int &nBit)
{
	CJPEGsnoopDoc* mySelf = (CJPEGsnoopDoc*) pWrapClass;
	return mySelf->m_pCore->I_LookupFilePosPix(nX,nY,nByte,nBit);
}

// Menu command to look up an MCU's file offset
void CJPEGsnoopDoc::OnToolsLookupmcuoffset()
{
	// Don't need to use AnalyzeOpen() here as this function
	// simply checks the MCU map variable.

	unsigned nPicWidth,nPicHeight;
	m_pCore->I_GetImageSize(nPicWidth,nPicHeight);
	CLookupDlg lookupDlg(NULL,nPicWidth,nPicHeight);
	// Set the call-back function
	lookupDlg.SetCbLookup((void*)this,CJPEGsnoopDoc::CbWrap_I_LookupFilePosPix);

	if (lookupDlg.DoModal() == IDOK) {
	} else {
	}
}

// Menu enable status for Tools -> Lookup MCU offset
void CJPEGsnoopDoc::OnUpdateToolsLookupmcuoffset(CCmdUI *pCmdUI)
{
	if (m_pCore->IsAnalyzed()) {
		pCmdUI->Enable(true);
	} else {
		pCmdUI->Enable(false);
	}
}

// Menu command to enable/disable the MCU overlay grid
void CJPEGsnoopDoc::OnOverlaysMcugrid()
{
	m_pCore->I_SetPreviewOverlayMcuGridToggle();
	UpdateAllViews(NULL);
}


// Menu enable status for MCU overlay grid
void CJPEGsnoopDoc::OnUpdateOverlaysMcugrid(CCmdUI *pCmdUI)
{
	if (m_pCore->I_GetPreviewOverlayMcuGrid()) {
		pCmdUI->SetCheck(true);
	} else {
		pCmdUI->SetCheck(false);
	}
}





// Menu enable status for YCC indicator
void CJPEGsnoopDoc::OnUpdateIndicatorYcc(CCmdUI* pCmdUI)
{
	pCmdUI->Enable(TRUE);
	pCmdUI->SetText(m_pCore->I_GetStatusYccText());
}

// Menu enable status for MCU indicator
void CJPEGsnoopDoc::OnUpdateIndicatorMcu(CCmdUI* pCmdUI)
{
	pCmdUI->Enable(TRUE);
	pCmdUI->SetText(m_pCore->I_GetStatusMcuText());
}

// Menu enable status for file position indicator
void CJPEGsnoopDoc::OnUpdateIndicatorFilePos(CCmdUI* pCmdUI)
{
	pCmdUI->Enable(TRUE);
	pCmdUI->SetText(m_pCore->I_GetStatusFilePosText());
}


// Menu command for Detailed Decode settings
// - Take last two image click positions (marker) to define the begin and
//   end of the detailed decode region
// - Or allow user to specify the starting MCU and length
// - Update the decoder ranging for the next processing operation
//
void CJPEGsnoopDoc::OnScansegmentDetaileddecode()
{
	CDecodeDetailDlg dlgDetail(NULL);
	
	bool	bEn;
	m_pCore->I_GetDetailVlc(bEn,dlgDetail.m_nMcuX,dlgDetail.m_nMcuY,dlgDetail.m_nMcuLen);
	dlgDetail.m_bEn = bEn;
	

	// Sequence of markers:
	//   #1 - Start MCU
	//   #2 - End MCU
	CPoint		ptScan1,ptScan2;

	unsigned	nStartMcuX=0;
	unsigned	nStartMcuY=0;
	unsigned	nEndMcuX=0;
	unsigned	nEndMcuY=0;
	int			nMcuRngLen=0;

	unsigned	nMarkerCnt;
	CPoint		ptMcuStart,ptMcuEnd;
	unsigned	nStartMcu,nEndMcu;

	nMarkerCnt = m_pCore->I_GetMarkerCount();

	// Double-point, gives range
	if (nMarkerCnt >= 2) {
		// Get last two block selections
		ptScan1 = m_pCore->I_GetMarkerBlk(nMarkerCnt-2);
		ptScan2 = m_pCore->I_GetMarkerBlk(nMarkerCnt-1);
		// Convert block index to MCU
		ptScan1.x *= BLK_SZ_X;
		ptScan1.y *= BLK_SZ_Y;
		ptScan2.x *= BLK_SZ_X;
		ptScan2.y *= BLK_SZ_Y;
		ptMcuStart	= m_pCore->I_PixelToMcu(ptScan1);
		ptMcuEnd	= m_pCore->I_PixelToMcu(ptScan2);
		nStartMcuX	= ptMcuStart.x;
		nStartMcuY	= ptMcuStart.y;
		nEndMcuX	= ptMcuEnd.x;
		nEndMcuY	= ptMcuEnd.y;

		// Check to see if order needs to be reversed
		if ( (nStartMcuY > nEndMcuY) || ( (nStartMcuY == nEndMcuY) && (nStartMcuX > nEndMcuX) ) ) {
			// Reverse order
			nStartMcu	= m_pCore->I_McuXyToLinear(ptMcuEnd);
			nEndMcu		= m_pCore->I_McuXyToLinear(ptMcuStart);
		} else {
			nStartMcu	= m_pCore->I_McuXyToLinear(ptMcuStart);
			nEndMcu		= m_pCore->I_McuXyToLinear(ptMcuEnd);
		}

		// Calculate length from linear positions
		nMcuRngLen = nEndMcu-nStartMcu + 1;

	// Single point, gives start point
	} else if (nMarkerCnt >= 1) {
		ptScan1 = m_pCore->I_GetMarkerBlk(nMarkerCnt-1);
		// Convert block index to MCU
		ptScan1.x *= BLK_SZ_X;
		ptScan1.y *= BLK_SZ_Y;
		ptMcuStart	= m_pCore->I_PixelToMcu(ptScan1);
		nStartMcuX	= ptMcuStart.x;
		nStartMcuY	= ptMcuStart.y;
		nMcuRngLen = 0;
	}

	// Set the "load" values from the last MCU click
	dlgDetail.m_nLoadMcuX = nStartMcuX;
	dlgDetail.m_nLoadMcuY = nStartMcuY;
	dlgDetail.m_nLoadMcuLen = nMcuRngLen;


	// If the user completed the configuration dialog then proceed
	// to update the MCU ranging for the next decode process
	if (dlgDetail.DoModal() == IDOK) {
		m_pCore->I_SetDetailVlc((dlgDetail.m_bEn!=0),dlgDetail.m_nMcuX,dlgDetail.m_nMcuY,dlgDetail.m_nMcuLen);
	}
}

// Menu enable status for Scan Segment -> Detailed Decode
void CJPEGsnoopDoc::OnUpdateScansegmentDetaileddecode(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(true);
}


// Menu command for Export to TIFF
// - Export the currently-decoded JPEG file as a TIFF
//
void CJPEGsnoopDoc::OnToolsExporttiff()
{

	// Get filename
	CString		strFnameOut;

	strFnameOut = m_strPathName + _T(".tif");

	TCHAR aszFilter[] =
		_T("TIFF (*.tif)|*.tif|")\
		_T("All Files (*.*)|*.*||");

	CFileDialog FileDlg(FALSE, _T(".tif"), strFnameOut, OFN_OVERWRITEPROMPT, aszFilter);

	CString strTitle;
	CString strFileName;
	strTitle = _T("Output TIFF Filename");
//	VERIFY(strTitle.LoadString(IDS_CAL_FILESAVE));
	FileDlg.m_ofn.lpstrTitle = strTitle;
	
	if( FileDlg.DoModal() == IDOK )
	{
		strFnameOut = FileDlg.GetPathName();
	} else {
		return;
	}



	FileTiff		myTiff;
	unsigned char*	pBitmapRgb = NULL;
	short*			pBitmapYccY = NULL;
	short*			pBitmapYccCb = NULL;
	short*			pBitmapYccCr = NULL;
	unsigned char*	pBitmapSel8 = NULL;
	unsigned short*	pBitmapSel16 = NULL;
	
	unsigned		nSizeX,nSizeY;
	unsigned		nOffsetSrc,nOffsetDst;
	bool			bModeYcc;	// YCC (true), RGB (false)
	bool			bMode16b;	// 16b (true), 8b (false)
	short			nValY,nValCb,nValCr;
	unsigned short	nValR,nValG,nValB;

	// Initialize min/max range values (to 16-bit signed limits)
	short			nValMaxY  = -32768;
	short			nValMinY  = +32767;
	short			nValMaxCb = -32768;
	short			nValMinCb = +32767;
	short			nValMaxCr = -32768;
	short			nValMinCr = +32767;

	m_pCore->I_GetImageSize(nSizeX,nSizeY);
	m_pCore->I_GetBitmapPtr(pBitmapRgb);
	m_pCore->I_GetPixMapPtrs(pBitmapYccY,pBitmapYccCb,pBitmapYccCr);
	pBitmapSel8 = NULL;
	pBitmapSel16 = NULL;

	CExportTiffDlg	myTiffDlg;
	int rVal,nModeSel;
	myTiffDlg.m_sFname = strFnameOut;
	rVal = myTiffDlg.DoModal();
	nModeSel = myTiffDlg.m_nCtlFmt;

	switch(nModeSel) {
		default:
		case 0:
			bModeYcc = false;
			bMode16b = false;
			break;
		case 1:
			bModeYcc = false;
			bMode16b = true;
			break;
		case 2:
			bModeYcc = true;
			bMode16b = false;
			break;
	}

	if (bModeYcc && bMode16b) {
		AfxMessageBox(_T("ERROR: Can't output 16-bit YCC!"));
		return;
	}

	// Create a separate bitmap array
	if (bMode16b) {
		pBitmapSel16 = new unsigned short[nSizeX*nSizeY*3];
		ASSERT(pBitmapSel16);
		if (!pBitmapSel16) {
			AfxMessageBox(_T("ERROR: Insufficient memory for export"));
			return;
		}
	} else {
		pBitmapSel8 = new unsigned char[nSizeX*nSizeY*3];
		ASSERT(pBitmapSel8);
		if (!pBitmapSel8) {
			AfxMessageBox(_T("ERROR: Insufficient memory for export"));
			return;
		}
	}
	if (!bModeYcc) {
		// RGB mode
		for (unsigned nIndY=0;nIndY<nSizeY;nIndY++) {
			for (unsigned nIndX=0;nIndX<nSizeX;nIndX++) {
				nOffsetDst = (nIndY*nSizeX+nIndX)*3;
				// pBitmapRgb is actually the DIB, which is inverted vertically
				nOffsetSrc = ((nSizeY-1-nIndY)*nSizeX+nIndX)*4;
				nValR = (unsigned short)pBitmapRgb[nOffsetSrc+2];
				nValG = (unsigned short)pBitmapRgb[nOffsetSrc+1];
				nValB = (unsigned short)pBitmapRgb[nOffsetSrc+0];
				if (!bMode16b) {
					// Rearrange into file-order
					pBitmapSel8[nOffsetDst+0] = (nValR & 0x00FF);
					pBitmapSel8[nOffsetDst+1] = (nValG & 0x00FF);
					pBitmapSel8[nOffsetDst+2] = (nValB & 0x00FF);
				} else {
					// Rearrange into file-order
					// Need to do endian byte-swap when outputting
					// 16b values to disk.
					pBitmapSel16[nOffsetDst+0] = Swap16(nValR<<8);
					pBitmapSel16[nOffsetDst+1] = Swap16(nValG<<8);
					pBitmapSel16[nOffsetDst+2] = Swap16(nValB<<8);
				}
			}
		}
	} else {
		// YCC mode
		for (unsigned nIndY=0;nIndY<nSizeY;nIndY++) {
			for (unsigned nIndX=0;nIndX<nSizeX;nIndX++) {
				nOffsetDst = (nIndY*nSizeX+nIndX)*3;
				nOffsetSrc = (nIndY*nSizeX+nIndX)*1;
				nValY  = pBitmapYccY[nOffsetSrc];
				nValCb = pBitmapYccCb[nOffsetSrc];
				nValCr = pBitmapYccCr[nOffsetSrc];

				nValMinY = min(nValMinY,nValY);
				nValMaxY = max(nValMaxY,nValY);
				nValMinCb = min(nValMinCb,nValCb);
				nValMaxCb = max(nValMaxCb,nValCb);
				nValMinCr = min(nValMinCr,nValCr);
				nValMaxCr = max(nValMaxCr,nValCr);

				// Clip the YCC to -1024 .. +1023
				if (nValY  < -1024) { nValY  = -1024; }
				if (nValY  > +1023) { nValY  = +1023; }
				if (nValCb < -1024) { nValCb = -1024; }
				if (nValCb > +1023) { nValCb = +1023; }
				if (nValCr < -1024) { nValCr = -1024; }
				if (nValCr > +1023) { nValCr = +1023; }

				// Expect original YCC range is: -1024 .. +1023
				// For 8bit mode:
				// .. add +1024 = 0..2047
				// .. div /8    = 0..255
				if (!bMode16b) {
					// Rearrange into file-order
					pBitmapSel8[nOffsetDst+0] = (unsigned char)((0x0400+nValY)>>3);
					pBitmapSel8[nOffsetDst+1] = (unsigned char)((0x0400+nValCb)>>3);
					pBitmapSel8[nOffsetDst+2] = (unsigned char)((0x0400+nValCr)>>3);
				} else {
					ASSERT(false);
					// YCC-16b not defined!
					// Note that this error is trapped earlier
				}
			}
		}
	}

	if (bMode16b) {
		myTiff.WriteFile(strFnameOut,bModeYcc,bMode16b,(void*)pBitmapSel16,nSizeX,nSizeY);
	} else {
		myTiff.WriteFile(strFnameOut,bModeYcc,bMode16b,(void*)pBitmapSel8,nSizeX,nSizeY);
	}

	if (pBitmapSel8) {
		delete [] pBitmapSel8;
		pBitmapSel8 = NULL;
	}
	if (pBitmapSel16) {
		delete [] pBitmapSel16;
		pBitmapSel16 = NULL;
	}

}

// Menu enable status for Tools -> Export to TIFF
void CJPEGsnoopDoc::OnUpdateToolsExporttiff(CCmdUI *pCmdUI)
{
	pCmdUI->Enable(m_pCore->IsAnalyzed());
}


// -------------------------
// Public accessors

void CJPEGsnoopDoc::J_ImgSrcChanged()
{
	m_pCore->J_ImgSrcChanged();
}

void CJPEGsnoopDoc::I_ViewOnDraw(CDC* pDC,CRect rectClient,CPoint ptScrolledPos,CFont* pFont, CSize &szNewScrollSize)
{
	m_pCore->I_ViewOnDraw(pDC,rectClient,ptScrolledPos,pFont,szNewScrollSize);
}

void CJPEGsnoopDoc::I_GetPreviewPos(unsigned &nX,unsigned &nY)
{
	m_pCore->I_GetPreviewPos(nX,nY);
}

void CJPEGsnoopDoc::I_GetPreviewSize(unsigned &nX,unsigned &nY)
{
	m_pCore->I_GetPreviewSize(nX,nY);
}

float CJPEGsnoopDoc::I_GetPreviewZoom()
{
	return m_pCore->I_GetPreviewZoom();
}
